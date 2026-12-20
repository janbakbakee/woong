"""시세·밸류에이션·내부자 거래 (Yahoo + SEC). 시세는 화면용으로 매주 덮어쓰고 보관하지 않는다."""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from . import config, net

log = logging.getLogger("moneyflow.market")


def fx_usdkrw() -> tuple[float | None, str | None]:
    px, ts = net.quote("KRW=X")
    return (round(px, 1), datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")) if px else (None, None)


def sec_tickers() -> dict[str, dict]:
    j = net.sec("https://www.sec.gov/files/company_tickers.json") or {}
    return {x["ticker"]: x for x in j.values()}


_NORM = re.compile(r"\b(INC|CORP|CORPORATION|CO|LTD|PLC|HLDGS|HOLDINGS|GROUP|THE|NEW|DEL|COM|CL A|SA|NV|AG|SE)\b")


def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", _NORM.sub("", s.upper()))


def val_targets(us: dict, tickers: dict) -> dict[str, str]:
    """밸류에이션을 볼 종목 → Yahoo 티커 (분류 종목 + 3곳 이상 매수 + 4억 달러 이상 증감)."""
    by_name: dict[str, dict] = {}
    for x in tickers.values():
        by_name.setdefault(_norm(x["title"]), x)
    out = {}
    for k, s in us["stocks"].items():
        if s["etf"]:
            continue
        buyers = sum(1 for h in s["h"].values() if h["sh"] > h["shp"])
        flow = sum(h["flow"] for h in s["h"].values())
        if not (s["stage"] or (buyers >= 3 and flow > 0) or abs(flow) > 4e8):
            continue
        if s["t"]:
            t = config.YAHOO_FIX.get(s["t"], s["t"])
        else:
            x = by_name.get(_norm(s["name"] or ""))
            t = x["ticker"] if x else None
        if t:
            out[k] = t
    return out


def ttm_eps(cik: int, today: date) -> dict | None:
    """SEC XBRL 희석 EPS로 최근 4분기 합(eps)과 그 전 4분기 합(eps_prev). 연간값에서 4분기를 역산."""
    D = date.fromisoformat
    f = None
    for concept in ("EarningsPerShareDiluted", "EarningsPerShareBasic"):
        f = net.sec(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{concept}.json")
        if f:
            break
    if not f:
        return None
    Q, A = {}, {}
    for u in f["units"].get("USD/shares", []):
        if not u.get("start"):
            continue
        n = (D(u["end"]) - D(u["start"])).days
        if 80 <= n <= 100:
            Q[u["end"]] = u["val"]
        elif 350 <= n <= 380:
            A[u["end"]] = (u["start"], u["val"])
    for e, (s, v) in A.items():
        if e not in Q:
            qs = [q for q in Q if D(s) < D(q) < D(e)]
            if len(qs) == 3:
                Q[e] = v - sum(Q[q] for q in qs)
    ks = sorted(Q)
    l8 = ks[-8:]
    if (len(l8) == 8 and all(75 <= (D(b) - D(a)).days <= 105 for a, b in zip(l8, l8[1:]))
            and (today - D(l8[-1])).days <= 200):
        return {"eps": round(sum(Q[q] for q in l8[4:]), 2), "eps_prev": round(sum(Q[q] for q in l8[:4]), 2), "eps_to": l8[-1]}
    return _frames_eps(f)


def _frames_eps(f: dict) -> dict | None:
    """대안: SEC 달력 분기 프레임(CYyyyyQn)으로 최근 8분기 (연간 프레임에서 4분기 역산)."""
    us = [u for u in f["units"].get("USD/shares", []) if u.get("fp") == "FY" or u.get("form") in ("10-K", "10-Q")]
    Qs = {u["frame"]: u["val"] for u in us if u.get("frame") and re.fullmatch(r"CY\d{4}Q\d", u["frame"])}
    Ys = {u["frame"]: u["val"] for u in us if u.get("frame") and re.fullmatch(r"CY\d{4}", u["frame"])}
    for y, v in Ys.items():
        qs = [Qs.get(f"{y}Q{i}") for i in (1, 2, 3)]
        if all(x is not None for x in qs) and f"{y}Q4" not in Qs:
            Qs[f"{y}Q4"] = v - sum(qs)
    ks = sorted(Qs, key=lambda s: (int(s[2:6]), int(s[-1])))
    if len(ks) < 8:
        return None
    n = [int(k[2:6]) * 4 + int(k[-1]) for k in ks[-8:]]
    if any(b - a != 1 for a, b in zip(n, n[1:])):
        return None
    return {"eps": round(sum(Qs[k] for k in ks[-4:]), 2), "eps_prev": round(sum(Qs[k] for k in ks[-8:-4]), 2), "eps_to": ks[-1]}


def valuations(targets: dict[str, str], tickers: dict, today: date) -> dict:
    """{키: {y, px, d, eps, eps_prev, eps_to, per, g, peg}}"""
    def one(item):
        k, t = item
        px, ts = net.quote(t)
        return k, {"y": t, "px": px, "ts": ts,
                   "d": datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d") if ts else None}
    with ThreadPoolExecutor(6) as ex:
        out = dict(ex.map(one, targets.items()))
    for k, o in out.items():
        x = tickers.get(o["y"].replace("-", ".")) or tickers.get(o["y"])
        e = ttm_eps(x["cik_str"], today) if x else None
        if e:
            o.update(e)
        if o.get("px") and o.get("eps") and o["eps"] > 0:
            o["per"] = round(o["px"] / o["eps"], 1)
            if o.get("eps_prev") and o["eps_prev"] > 0:
                g = (o["eps"] / o["eps_prev"] - 1) * 100
                o["g"] = round(g, 1)
                if g > 0:
                    o["peg"] = round(o["per"] / g, 2)
    return out


def price_sets(us_syms: dict[str, str], kr_syms: dict[str, str], extra_daily: dict[str, str]):
    """(daily 종가, 미국 OHLCV, 한국 OHLCV) — 6개월."""
    with ThreadPoolExecutor(8) as ex:
        uo = dict(zip(us_syms, ex.map(net.ohlcv, us_syms.values())))
        ko = dict(zip(kr_syms, ex.map(net.ohlcv, kr_syms.values())))
        ed = dict(zip(extra_daily, ex.map(net.closes, extra_daily.values())))
    daily = {k: [[r[0], r[4]] for r in v] for k, v in {**uo, **ko}.items() if v}
    daily.update({k: v for k, v in ed.items() if v})
    return daily, {k: v for k, v in uo.items() if v}, {k: v for k, v in ko.items() if v}


def weekly(syms: dict[str, str]) -> dict[str, dict]:
    """2년 주간 수정종가 {키: {YYYY-MM-DD: 값}} (단계 간 주가 연결 계산용)."""
    def one(s):
        return {f"{d[:4]}-{d[4:6]}-{d[6:]}": c for d, c in net.closes(s, "2y", "1wk", adj=True)} or None
    with ThreadPoolExecutor(8) as ex:
        return dict(zip(syms, ex.map(one, syms.values())))


def form4(tickers_us: list[str], tickers: dict, today: date, days: int = 90) -> dict:
    """최근 3개월 Form 4 장내 매수(P)·매도(S) 합계와 매수자."""
    since = (today - timedelta(days=days)).isoformat()
    out = {}
    for t in tickers_us:
        x = tickers.get(t.replace(".", "-")) or tickers.get(t)
        if not x:
            continue
        cik = x["cik_str"]
        s = net.sec(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
        if not s:
            continue
        r = s["filings"]["recent"]
        buy = sell = 0.0
        nb = ns = 0
        who = set()
        for i, f in enumerate(r["form"]):
            if r["filingDate"][i] < since:
                break
            if f != "4":
                continue
            doc = r["primaryDocument"][i].split("/")[-1]
            acc = r["accessionNumber"][i].replace("-", "")
            raw = net.sec(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}", raw=True)
            if not raw:
                continue
            try:
                root = ET.fromstring(raw)
            except ET.ParseError:
                continue
            name = (root.findtext(".//reportingOwner/reportingOwnerId/rptOwnerName") or "").strip()
            title = (root.findtext(".//reportingOwnerRelationship/officerTitle") or "").strip()
            for tr in root.findall(".//nonDerivativeTransaction"):
                code = tr.findtext(".//transactionCoding/transactionCode")
                try:
                    sh = float(tr.findtext(".//transactionAmounts/transactionShares/value") or 0)
                    px = float(tr.findtext(".//transactionAmounts/transactionPricePerShare/value") or 0)
                except ValueError:
                    continue
                if code == "P":
                    buy += sh * px
                    nb += 1
                    who.add((name, title))
                elif code == "S":
                    sell += sh * px
                    ns += 1
        out[t] = {"buy": round(buy), "sell": round(sell), "nb": nb, "ns": ns, "who": sorted(who)[:4]}
    return {"since": since, "to": today.isoformat(), "d": out}
