"""13F 계산: 분기별 테마 흐름·검증(backtest), 기관별 회전율·스타일, 평균단가, 화면용 us.json.

순매수액 = 주식 수 증감 × 분기말 가격(13F 보유금액÷주식 수 중앙값으로 역산). 분할은 가격 비율로 보정.
"""
from __future__ import annotations

import re
import statistics as stx
from collections import defaultdict

from . import config
from .names import KO, KO_CUSIP
from .themes_us import M

ETF = re.compile(r"ETF|TRUST|ISHARES|SPDR|VANGUARD|INVESCO|PROSHARES|DIREXION|SELECT SECTOR|FUND", re.I)
ETF_BUILD = re.compile(r"ETF|TRUST|ISHARES|SPDR|VANGUARD|FUND", re.I)
_CLS: dict[str, tuple | None] = {}


def classify(name: str):
    """(티커, 단계, 테마) 또는 None."""
    if name not in _CLS:
        _CLS[name] = next(((t, s, th) for t, rx, s, th in M if re.search(rx, name or "", re.I)), None)
    return _CLS[name]


def fund_ko(f: str) -> str:
    return config.FUNDS[f][1] if f in config.FUNDS else f


def buyers_of(h: dict) -> list[list]:
    """us.json 종목의 기관별 보유(h) → 매수 기관 [한글명, 신규/확대, 매수액 USD], 금액 순."""
    L = [[fund_ko(f), "확대" if x["shp"] > 0 else "신규", round(x["flow"])] for f, x in h.items() if x["sh"] > x["shp"]]
    return sorted(L, key=lambda w: -w[2])


class Ctx:
    """분기별 보유(H)에서 종목명·분기말 가격을 뽑아 둔다."""

    def __init__(self, Q: list[str], H: dict):
        self.Q, self.H = Q, H
        self.names: dict[str, str] = {}
        self.price: dict[str, dict[str, float]] = {}
        for q in Q:
            pq = defaultdict(list)
            for h in H[q].values():
                for cu, (v, sh, nm, *_) in h.items():
                    self.names[cu] = nm
                    if sh > 0 and v > 0:
                        pq[cu].append(v / sh)
            self.price[q] = {cu: stx.median(l) for cu, l in pq.items()}

    @staticmethod
    def split_k(p0: float, p1: float) -> float:
        r = p0 / p1
        for k in (2, 3, 4, 5, 8, 10, 20, 25, 40, 50):
            if abs(r / k - 1) < 0.12:
                return k
            if abs(r * k - 1) < 0.12:
                return 1 / k
        return 1

    def ret(self, cu: str, q0: str, q1: str):
        a, b = self.price[q0].get(cu), self.price[q1].get(cu)
        if not a or not b:
            return None
        r = b * self.split_k(a, b) / a - 1
        return r if -0.95 < r < 5 else None

    def dshares(self, cu: str, cur: dict, prev: dict, q: str, qp: str):
        """(주식 수 증감, 가격) — 분할 보정."""
        sh1 = cur.get(cu, [0, 0])[1]
        sh0 = prev.get(cu, [0, 0])[1]
        p1, p0 = self.price[q].get(cu), self.price[qp].get(cu)
        if p1 and p0 and sh0:
            sh0 *= self.split_k(p0, p1)
        return sh1 - sh0, (p1 or p0)


def backtest(cx: Ctx, F: dict) -> dict:
    """분기별: 테마·단계 흐름, 매수 상위, 다음 분기 수익률(r_look=공시 전, r_real=공시 뒤), 기관별 회전율."""
    Q, H, names = cx.Q, cx.H, cx.names
    rows = []
    for i in range(1, len(Q)):
        q, qp = Q[i], Q[i - 1]
        flow, buy, sell, held = defaultdict(float), defaultdict(int), defaultdict(int), defaultdict(int)
        who = defaultdict(list)     # 종목별 매수 기관 [한글명, 신규/확대, 매수액 USD]
        for f in H[q]:
            cur, prev = H[q][f], H[qp].get(f, {})
            for cu in set(cur) | set(prev):
                d, p = cx.dshares(cu, cur, prev, q, qp)
                if not p or abs(d) < 1e-6:
                    continue
                flow[cu] += d * p
                if d > 0:
                    buy[cu] += 1
                    who[cu].append([fund_ko(f), "확대" if prev.get(cu, [0, 0])[1] > 0 else "신규", round(d * p)])
                else:
                    sell[cu] += 1
                if cur.get(cu, [0, 0])[1] > 0:
                    held[cu] += 1
        uni = [cu for cu in cx.price[q] if held[cu] >= 2 and not ETF.search(names.get(cu, ""))]
        stocks = [cu for cu in flow if not ETF.search(names.get(cu, ""))]
        groups = {
            "cons_buy": [cu for cu in stocks if buy[cu] >= 3 and flow[cu] > 0],
            "cons_sell": [cu for cu in stocks if sell[cu] >= 3 and flow[cu] < 0],
            "top10": sorted(stocks, key=lambda c: -flow[c])[:10],
            "bot10": sorted(stocks, key=lambda c: flow[c])[:10],
            "universe": uni,
        }
        th, thm, stg, stm = defaultdict(float), defaultdict(list), defaultdict(float), defaultdict(list)
        for cu in set(stocks) | set(uni):
            c = classify(names.get(cu, ""))
            if not c:
                continue
            th[c[2]] += flow.get(cu, 0)
            thm[c[2]].append(cu)
            stg[c[1]] += flow.get(cu, 0)
            stm[c[1]].append(cu)
        rk = sorted(th, key=lambda t: -th[t])
        groups["theme_top3"] = [cu for t in rk[:3] for cu in thm[t]]
        groups["theme_bot3"] = [cu for t in rk[-3:] for cu in thm[t]]
        row = {
            "q": q, "filed": max(F[f][q]["filed"] for f in F if q in F[f]),
            "themes": [(t, round(th[t] / 1e6)) for t in rk],
            "stage_flow": {s: round(v / 1e6) for s, v in stg.items()},
            "top10": [(names[c], round(flow[c] / 1e6), buy[c], sorted(who[c], key=lambda w: -w[2]))
                      for c in groups["top10"]],
            "cons_buy_n": len(groups["cons_buy"]),
            "cons_buy": [names[c] for c in sorted(groups["cons_buy"], key=lambda c: -flow[c])[:10]],
        }
        for lag, (a, b) in {"r_look": (i, i + 1), "r_real": (i + 1, i + 2)}.items():
            if b >= len(Q):
                continue
            row[lag] = {}
            for g, l in groups.items():
                rs = [r for r in (cx.ret(cu, Q[a], Q[b]) for cu in l) if r is not None]
                row[lag][g] = (round(stx.mean(rs) * 100, 2), len(rs)) if rs else None
            row[lag]["stage"] = {}
            for s in stm:
                rs = [r for r in (cx.ret(cu, Q[a], Q[b]) for cu in stm[s]) if r is not None]
                row[lag]["stage"][s] = round(stx.mean(rs) * 100, 2) if rs else None
        tf = defaultdict(float)
        for cu, fl in flow.items():
            c = classify(names.get(cu, ""))
            if c:
                tf[c[0]] += fl
        row["tflow"] = {k: round(v / 1e6, 1) for k, v in tf.items()}
        tff, TO = {}, {}
        for f in H[q]:
            cur, prev = H[q][f], H[qp].get(f, {})
            b = s_ = 0.0
            th_ = defaultdict(float)
            for cu in set(cur) | set(prev):
                d, p = cx.dshares(cu, cur, prev, q, qp)
                if not p:
                    continue
                d *= p
                if d > 0:
                    b += d
                else:
                    s_ -= d
                c = classify(names.get(cu, ""))
                if c and not ETF.search(names.get(cu, "")):
                    th_[c[2]] += d
            a1 = sum(v[0] for v in cur.values())
            a0 = sum(v[0] for v in prev.values())
            if prev:
                TO[f] = {
                    "to": round(min(b, s_) / ((a0 + a1) / 2) * 100, 1) if a0 + a1 else None,
                    "buy": round(b / 1e6), "sell": round(s_ / 1e6), "aum": round(a1 / 1e6), "n": len(cur),
                    "top10": round(sum(sorted((v[0] for v in cur.values()), reverse=True)[:10]) / a1 * 100, 1) if a1 else None,
                    "new": sum(1 for cu in cur if cu not in prev), "gone": sum(1 for cu in prev if cu not in cur),
                }
            tff[f] = {k: round(v / 1e6) for k, v in th_.items() if abs(v) >= 5e5}
        row["tf_fund"], row["turn"] = tff, TO
        rows.append(row)
    return {"quarters": Q, "rows": rows}


def avg_cost(cx: Ctx) -> dict:
    """기관·종목별 추정 평균단가: 늘린 주식은 그 분기말 가격으로 더하고, 줄이면 비례 차감."""
    Q, H = cx.Q, cx.H
    cost: dict[tuple, list] = {}
    for i, q in enumerate(Q):
        for f in H[q]:
            cur = H[q][f]
            for cu in set(cur) | {c for (ff, c) in cost if ff == f}:
                sh1 = cur.get(cu, [0, 0])[1]
                p = cx.price[q].get(cu)
                st_ = cost.get((f, cu))
                if st_ and i > 0:
                    p0 = cx.price[Q[i - 1]].get(cu)
                    if p0 and p:
                        k = cx.split_k(p0, p)
                        if k != 1:
                            st_[0] *= k
                if not st_:
                    if sh1 > 0 and p:
                        cost[(f, cu)] = [sh1, sh1 * p, q]
                    continue
                sh0 = st_[0]
                if sh1 <= 0:
                    del cost[(f, cu)]
                    continue
                if sh1 > sh0 and p:
                    st_[1] += (sh1 - sh0) * p
                elif sh1 < sh0:
                    st_[1] *= sh1 / sh0
                st_[0] = sh1
    avg: dict[str, dict] = {}
    for (f, cu), (sh, c, q0) in cost.items():
        k = classify(cx.names.get(cu, ""))
        key = k[0] if k else cu
        a = avg.setdefault(key, {})
        if f in a:
            a[f] = [a[f][0] + sh, a[f][1] + c, min(a[f][2], q0)]
        else:
            a[f] = [sh, c, q0]
    return avg


def build_us(Q: list[str], H: dict, F: dict) -> dict:
    """기관별 최근 두 분기 비교 → 화면용 us.json 뼈대 (funds, stocks[키].h[기관])."""
    out: dict = {"funds": {}, "stocks": {}}
    for f in config.FUNDS:
        qs = [q for q in Q if f in H[q]]
        if len(qs) < 2:
            continue
        qp, qc = qs[-2], qs[-1]
        prev, cur = H[qp][f], H[qc][f]
        tp = sum(v[0] for v in prev.values())
        tc = sum(v[0] for v in cur.values())
        out["funds"][f] = {"cur": qc, "prev": qp, "filed": F[f][qc]["filed"], "aum": tc, "aum_prev": tp, "n": len(cur)}
        for cu in set(prev) | set(cur):
            p = prev.get(cu, [0, 0, "", ""])
            c = cur.get(cu, [0, 0, "", ""])
            name, cls_ = c[2] or p[2], c[3] or p[3]
            px = c[0] / c[1] if c[1] else (p[0] / p[1] if p[1] else 0)
            flow = (c[1] - p[1]) * px
            k = classify(name)
            key = k[0] if k else cu
            st = out["stocks"].setdefault(key, {
                "t": k[0] if k else None, "name": name, "stage": k[1] if k else 0, "theme": k[2] if k else "기타",
                "ko": KO.get(k[0]) if k else KO_CUSIP.get(cu),
                "etf": bool(ETF_BUILD.search(f"{name or ''} {cls_ or ''}")) and not k, "h": {}})
            h = st["h"].setdefault(f, {"v": 0, "vp": 0, "sh": 0, "shp": 0, "flow": 0})
            h["v"] += c[0]
            h["vp"] += p[0]
            h["sh"] += c[1]
            h["shp"] += p[1]
            h["flow"] += flow
    keep = {}
    for k, s in out["stocks"].items():
        gross = sum(abs(h["flow"]) for h in s["h"].values())
        v = sum(h["v"] for h in s["h"].values())
        if s["stage"] or gross > 5e7 or v > 1e9:
            for h in s["h"].values():
                for kk in h:
                    h[kk] = round(h[kk])
            keep[k] = s
    out["stocks"] = keep
    return out


def style_of(n: int, med_turnover: float) -> str:
    if n >= config.STYLE_QUANT_N:
        return "quant"
    if med_turnover < config.STYLE_LONG_MAX:
        return "long"
    return "mid" if med_turnover < config.STYLE_MID_MAX else "short"


def judge(v: dict, p930: float | None) -> dict:
    """밸류에이션 판단: 저평가/적정/고평가/판단 보류 + 근거 1줄."""
    o = {"y": v["y"], "px": v["px"], "d": v.get("d"), "per": v.get("per"), "peg": v.get("peg"),
         "g": v.get("g"), "eps_to": v.get("eps_to")}
    o["chk"] = (not p930) or not (0.5 < v["px"] / p930 < 2)
    per, peg, g = o["per"], o["peg"], o["g"]
    if o["chk"]:
        o["j"] = "판단 보류"
        o["why"] = ("분기말 가격과 현재가 차이가 커서(분할·데이터 오류 가능) 확인 필요" if p930
                    else "기관별 공시 가격이 서로 달라 기준 가격 확인 필요")
    elif not per:
        o["j"], o["why"] = "판단 보류", "최근 4분기 EPS가 없거나 적자"
    elif g and g > 100:
        o["j"] = "저평가" if per < 15 else ("고평가" if per > 30 else "적정")
        o["why"] = f"PER {per} 기준(EPS +{g:.0f}% 급증이라 PEG는 왜곡, 이익 정점일 수 있음)"
    elif peg:
        o["j"] = "저평가" if peg < 1 else ("고평가" if peg > 2 else "적정")
        o["why"] = f"PEG {peg} (PER {per}, EPS 성장 {g:+.0f}%)"
    else:
        o["j"] = "저평가" if per < 15 else ("고평가" if per > 30 else "적정")
        o["why"] = f"PER {per} 기준(EPS {g:+.0f}% 감소라 PEG 계산 불가)" if g is not None else f"PER {per} 기준"
    return o


def enrich(us: dict, avg: dict, val: dict, bt: dict) -> dict:
    """기관 스타일·회전율, 종목별 평균단가·밸류에이션을 붙인다."""
    R = bt["rows"][-8:]
    for f, x in us["funds"].items():
        to = [r["turn"][f]["to"] for r in R if f in r.get("turn", {}) and r["turn"][f]["to"] is not None]
        last = next((r["turn"][f] for r in reversed(R) if f in r.get("turn", {})), None)
        if not to or not last:
            continue
        m = stx.median(to)
        x.update(ko=config.FUNDS[f][1], style=style_of(last["n"], m), to=round(m, 1),
                 hold=round(3 / (m / 100)) if m else None, top10=last["top10"], new=last["new"], gone=last["gone"],
                 toq=[[r["q"], r["turn"][f]["to"]] for r in R if f in r.get("turn", {})])
    for k, s in us["stocks"].items():
        a = avg.get(k, {})
        pr = [h["v"] / h["sh"] for h in s["h"].values() if h["sh"] > 0 and h["v"] > 0]
        if pr and (max(pr) / min(pr) - 1) < 0.03:
            s["p930"] = round(stx.median(pr), 2)
        for f, h in s["h"].items():
            if f in a and h["sh"] > 0:
                h["cost"] = round(a[f][1])
                h["c0"] = a[f][2]
        v = val.get(k)
        if v and v.get("px"):
            s["val"] = judge(v, s.get("p930"))
    return us


def style_bt(cx: Ctx, styles: dict[str, str], topn: int = 10) -> dict:
    """스타일별 매수 상위 N종목을 공시 뒤 첫 분기말에 샀다고 가정, 1~4분기 보유 시 SPY 대비 초과수익(%p)."""
    Q, H, names = cx.Q, cx.H, cx.names
    out = {}
    for sty in ("long", "mid", "short", "quant", "all"):
        fs = [f for f in styles if sty == "all" or styles[f] == sty]
        acc = {h: [] for h in (1, 2, 3, 4)}
        for i in range(1, len(Q) - 1):
            q, qp = Q[i], Q[i - 1]
            flow: dict[str, float] = defaultdict(float)
            for f in fs:
                if f not in H[q]:
                    continue
                cur, prev = H[q][f], H[qp].get(f, {})
                for cu in set(cur) | set(prev):
                    if ETF.search(names.get(cu, "")):
                        continue
                    d, p = cx.dshares(cu, cur, prev, q, qp)
                    if p:
                        flow[cu] += d * p
            picks = [c for c in sorted(flow, key=lambda c: -flow[c]) if flow[c] > 0][:topn]
            e = i + 1
            for h in acc:
                if e + h >= len(Q):
                    continue
                spy = cx.ret(config.SPY_CUSIP, Q[e], Q[e + h])
                rs = [r for r in (cx.ret(cu, Q[e], Q[e + h]) for cu in picks) if r is not None]
                if rs and spy is not None:
                    acc[h].append(((stx.mean(rs) - spy) * 100, stx.median(rs) * 100 - spy * 100))
        out[sty] = {h: {"avg": round(stx.mean(x for x, _ in L), 1), "med": round(stx.mean(y for _, y in L), 1),
                        "win": sum(1 for x, _ in L if x > 0), "n": len(L)} for h, L in acc.items() if L}
    return {"note": "스타일별 매수 상위 10종목을 13F 공개 뒤 첫 분기말에 샀다고 가정, 1~4분기 보유 시 S&P500(SPY, "
                    "13F 역산 가격) 대비 초과수익(%p). 분기말 가격은 13F 역산.", "topn": topn, "res": out}


def shown_keys(us: dict, topn: int = 10) -> set[str]:
    """대시보드 Top10(전체·스타일별·기관별, 매수·매도)에 나올 수 있는 종목 키. 종가를 꼭 받아야 하는 목록."""
    S, F = us["stocks"], list(us["funds"])
    groups = [F] + [[f] for f in F]
    by_sty: dict[str, list] = {}
    for f, x in us["funds"].items():
        by_sty.setdefault(x.get("style"), []).append(f)
    groups += list(by_sty.values())
    out: set[str] = set()
    for fs in groups:
        fl = {k: sum(s["h"][f]["flow"] for f in fs if f in s["h"]) for k, s in S.items() if any(f in s["h"] for f in fs)}
        L = sorted((k for k, v in fl.items() if v), key=lambda k: -fl[k])
        out |= set(L[:topn]) | set(L[-topn:])
    return out


def refresh_px(us: dict, quotes: dict[str, tuple]) -> int:
    """매일 미국 현재가만 갱신: px·기준일을 바꾸고 PER·PEG를 같은 EPS로 다시 계산해 판단을 새로 붙인다. 반환: 갱신 수."""
    n = 0
    for k, s in us["stocks"].items():
        v, q = s.get("val"), quotes.get(k)
        if not v or not q or not q[0] or not v.get("px"):
            continue
        px, d = q
        r = px / v["px"]
        nv = {**v, "px": round(px, 3), "d": d}
        if v.get("per"):
            nv["per"] = round(v["per"] * r, 1)
            if v.get("peg"):
                nv["peg"] = round(nv["per"] / v["g"], 2) if v.get("g") else v["peg"]
        s["val"] = judge(nv, s.get("p930"))
        n += 1
    return n
