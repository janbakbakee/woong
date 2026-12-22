"""한국: kstock이 매일 저장하는 수급으로 화면용 kr.json·테마 추이를 만들고, 원자료를 1년(KEEP_DAYS) 보관한다.

- docs/kstock/data/<날짜>.json   추천 종목(목표가·점수·근거 포함), 최근 10거래일만 남음
- docs/kstock/flows/history.json  전 후보 종목 일별 외국인·기관 순매수(억원), 최근 130거래일
- docs/kstock/flows/<날짜>.json   전 후보 종목 요약(종목명·업종·5/20일 합계), 최근 60거래일
화면 기간: 5·20·60·120거래일 누계(이평선과 같은 기준). 이력이 기간보다 짧으면 None(데이터 없음).
보관(오늘부터 1년 전까지, prune_old): data/kr_flows/YYYYMM.csv.gz (종목·날짜·외국인·기관), data/kr_picks.csv (추천 기록, 검증용), data/kr_daily/ (날짜별 흐름 상태)
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import statistics as stx
from collections import defaultdict
from pathlib import Path

from . import config
from .krmap import KR_YAHOO, T


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def latest_flows(ks: Path) -> dict | None:
    fs = sorted((ks / "flows").glob("2*.json"))
    return _load(fs[-1]) if fs else None


def history(ks: Path) -> dict:
    p = ks / "flows" / "history.json"
    return _load(p) if p.exists() else {"updated": None, "d": {}}


PERIODS = (5, 20, 60, 120)
PNOTE = {5: "막 들어오는 돈·매매 타이밍용. 하루 큰 거래에도 흔들려 노이즈가 큼",
         20: "현재 주된 흐름(약 1개월). 기본 기준",
         60: "분기 큰 흐름(약 3개월). 미국 13F와 같은 기간이라 함께 보기 좋음",
         120: "반기 흐름 참고용(약 6개월). 느려서 방향 전환을 늦게 보여 줌"}
STATE = {"start": "유입 시작", "in": "유입 중", "out": "이탈 중", "sell": "유출 지속"}


def _sum(fs: list, n: int, idx: int) -> float | None:
    """최근 n거래일 합계(억원). 이력이 n일보다 짧으면 None."""
    if len(fs) < n:
        return None
    return round(sum(x[idx] for x in fs[-n:]), 1)


def flow_state(a5: float | None, a20: float | None, a60: float | None) -> str | None:
    """기간 비교로 흐름 단계를 정한다. 기준은 60일(없으면 20일).
    - 이탈 중: 20일 또는 60일은 순매수인데 5일은 순매도 (사던 돈이 빠지기 시작)
    - 유출 지속: 5·20·60일 모두 순매도
    - 유입 시작: 5일 순매수인데 기준이 순매도이거나, 5일 하루 평균이 기준 하루 평균의 2배 이상
    - 유입 중: 기준·5일 모두 순매수
    """
    base, n = (a60, 60) if a60 is not None else (a20, 20)
    if a5 is None or base is None or not a5:
        return None
    if a5 < 0:
        return "out" if any(x is not None and x > 0 for x in (a20, a60)) else "sell"
    if base <= 0 or a5 / 5 >= 2 * base / n:
        return "start"
    return "in"


def _periods(fs: list) -> dict:
    o = {"nd": len(fs)}
    for p in PERIODS:
        o[f"f{p}"], o[f"i{p}"] = _sum(fs, p, 1), _sum(fs, p, 2)
    t = {p: (None if o[f"f{p}"] is None else round(o[f"f{p}"] + o[f"i{p}"], 1)) for p in (5, 20, 60)}
    o["state"] = flow_state(t[5], t[20], t[60])
    return o


def build_kr(ks: Path) -> dict:
    """추천 종목 + 분류표(T)에 있는 대형주를 합쳐 화면용 kr.json을 만든다."""
    U: dict[str, dict] = {}
    days: list[str] = []
    for f in sorted((ks / "data").glob("2*.json")):
        j = _load(f)
        days.append(j["date"])
        for m, md in j["markets"].items():
            for p in md["picks"]:
                s = p.get("series") or []
                o = p.get("opinion") or {}
                stg, th, _ = T.get(p["name"], (0, "기타", ""))
                prev = U.get(p["code"], {}).get("days", [])
                U[p["code"]] = dict(
                    code=p["code"], name=p["name"], mkt=m, stage=stg, theme=th, date=j["date"], days=prev + [j["date"]],
                    close=p["close"], chg=p["chg"], mcap=p["mcap"], f5=round(p["frgn5"], 1), i5=round(p["orgn5"], 1),
                    f20=round(sum(x.get("f") or 0 for x in s[-20:]), 1), i20=round(sum(x.get("i") or 0 for x in s[-20:]), 1),
                    score=p["score"], rank=p["rank"], tp=o.get("avg"),
                    up=round(o["upside"], 1) if o.get("upside") is not None else None, ops=o.get("n"),
                    sector=(p.get("profile") or {}).get("sector"), why=p.get("why", [])[:3], streak=p.get("streak"),
                    fs=[[x["d"], x.get("f") or 0, x.get("i") or 0] for x in s])
    H = history(ks)
    lf = latest_flows(ks)
    meta = {x["code"]: x for x in (lf or {}).get("stocks", [])}
    code_of = {v.split(".")[0]: n for n, v in KR_YAHOO.items()}           # 코드 → 이름 (체인 대표 종목)
    code_of.update({c: x["name"] for c, x in meta.items()})
    for code, fs in H["d"].items():
        if code in U:
            U[code]["fs"] = fs
            continue
        name = code_of.get(code)
        if not name or name not in T or T[name][0] == 0:
            continue
        x = meta.get(code, {})
        mkt = x.get("market") or ("KOSDAQ" if KR_YAHOO.get(name, "").endswith(".KQ") else "KOSPI")
        U[code] = dict(code=code, name=name, mkt=mkt, stage=T[name][0], theme=T[name][1], date=H["updated"], days=[],
                       close=x.get("close"), chg=x.get("chg"), mcap=x.get("mcap"),
                       score=None, rank=None, tp=None, up=None, ops=None, sector=x.get("sector"), why=[],
                       streak=None, fs=fs, flow_only=True)
    for s in U.values():           # 5·20·60·120일 합계는 이력 기준으로 다시 (추천 종목도 같은 기준)
        if s["fs"]:
            s.update(_periods(s["fs"]))
        else:
            s.update(nd=0, f60=None, i60=None, f120=None, i120=None,
                     state=flow_state(s["f5"] + s["i5"], s["f20"] + s["i20"], None))
    nd = max((s["nd"] for s in U.values()), default=0)
    return {"days": days, "stocks": list(U.values()), "fs_updated": H["updated"], "nd": nd,
            "periods": [{"p": p, "note": PNOTE[p], "ok": nd >= p} for p in PERIODS]}


def kr_trend(kr: dict, n: int = 30) -> dict:
    """테마별 외국인+기관 누적 순매수(억원), 최근 n거래일."""
    days = sorted({x[0] for s in kr["stocks"] for x in s["fs"]})[-n:]
    th: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for s in kr["stocks"]:
        if not s["stage"]:
            continue
        for d, f, i in s["fs"]:
            if d in days:
                th[s["theme"]][d] += f + i
    out = {}
    for t, m in th.items():
        acc, run = [], 0.0
        for d in days:
            run += m.get(d, 0)
            acc.append(round(run, 1))
        out[t] = acc
    return {"days": days, "themes": out}


def archive_flows(ks: Path, root: Path | None = None) -> int:
    """history.json(130거래일만 유지)을 월별 csv.gz로 영구 보관. 반환: 갱신한 월 수."""
    d = (root or config.DATA) / "kr_flows"
    d.mkdir(parents=True, exist_ok=True)
    by_month: dict[str, dict] = defaultdict(dict)
    for code, fs in history(ks)["d"].items():
        for day, f, i in fs:
            by_month[day[:6]][(code, day)] = (f, i)
    n = 0
    for ym, rows in by_month.items():
        p = d / f"{ym}.csv.gz"
        old = {}
        if p.exists():
            with gzip.open(p, "rt", encoding="utf-8", newline="") as fh:
                old = {(r["code"], r["date"]): (float(r["frgn"]), float(r["inst"])) for r in csv.DictReader(fh)}
        merged = {**old, **rows}
        if merged == old:
            continue
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["code", "date", "frgn", "inst"])
        for (code, day) in sorted(merged):
            f, i = merged[(code, day)]
            w.writerow([code, day, f, i])
        with open(p, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
            gz.write(buf.getvalue().encode("utf-8"))
        n += 1
    return n


PICK_FIELDS = ["date", "market", "code", "name", "rank", "close", "flow5"]


def archive_picks(ks: Path, root: Path | None = None) -> list[dict]:
    """kstock 추천 기록(10거래일만 남음)을 data/kr_picks.csv에 누적. 반환: 전체 기록."""
    p = (root or config.DATA) / "kr_picks.csv"
    rows = []
    if p.exists():
        with open(p, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    have = {(r["date"], r["code"]) for r in rows}
    for f in sorted((ks / "data").glob("2*.json")):
        j = _load(f)
        for m, md in j["markets"].items():
            for x in md["picks"]:
                if (j["date"], x["code"]) not in have:
                    rows.append({"date": j["date"], "market": m, "code": x["code"], "name": x["name"], "rank": x["rank"],
                                 "close": x["close"], "flow5": round(x["frgn5"] + x["orgn5"], 1)})
    rows.sort(key=lambda r: (r["date"], r["market"], int(r["rank"])))
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, PICK_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return rows


def bt_kr(picks: list[dict], closes: dict[str, dict[str, float]], index: dict[str, dict[str, float]]) -> dict:
    """추천 종목을 추천일 종가에 샀다면 1·3·5·10거래일 뒤 지수 대비 초과수익. closes/index: {코드|시장: {날짜: 종가}}."""
    TD = sorted(set(index.get("KOSPI", {})))
    pos = {d: i for i, d in enumerate(TD)}

    def fwd(series, d, n):
        i = pos.get(d)
        if i is None or i + n >= len(TD):
            return None
        a, b = series.get(d), series.get(TD[i + n])
        return b / a - 1 if a and b else None

    out = {"days": sorted({r["date"] for r in picks}), "n": {}}
    for n in (1, 3, 5, 10):
        rs, ex, top, elig = [], [], [], 0
        for r in picks:
            ir = fwd(index.get(r["market"], {}), r["date"], n)
            if ir is None:
                continue
            elig += 1
            x = fwd(closes.get(r["code"], {}), r["date"], n)
            if x is None:
                continue
            rs.append(x)
            ex.append(x - ir)
            if int(r["rank"]) <= 3:
                top.append(x - ir)
        out["n"][n] = dict(elig=elig, cov=len(rs), avg=round(stx.mean(rs) * 100, 2) if rs else None,
                           excess=round(stx.mean(ex) * 100, 2) if ex else None,
                           win=round(sum(e > 0 for e in ex) / len(ex) * 100) if ex else None,
                           top3_excess=round(stx.mean(top) * 100, 2) if top else None, top3_n=len(top))
    return out


KEEP_DAYS = 365     # 한국 보관 데이터는 오늘부터 1년 전까지만 남긴다 (사용자 요청 2026-12-21)


def prune_old(today, root: Path | None = None, days: int = KEEP_DAYS) -> int:
    """data/kr_flows·kr_daily·kr_picks.csv에서 (오늘 - days일)보다 오래된 날짜 행을 지운다. 반환: 지운 행 수."""
    from datetime import timedelta
    base = root or config.DATA
    cut = (today - timedelta(days=days)).strftime("%Y%m%d")
    n = 0
    for p in sorted((base / "kr_flows").glob("*.csv.gz")):
        if p.name[:6] > cut[:6]:
            continue
        with gzip.open(p, "rt", encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        keep = [r for r in rows[1:] if r[1] >= cut]
        if len(keep) == len(rows) - 1:
            continue
        n += len(rows) - 1 - len(keep)
        if not keep:
            p.unlink()
            continue
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows([rows[0]] + keep)
        with open(p, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
            gz.write(buf.getvalue().encode("utf-8"))
    for p in sorted((base / "kr_daily").glob("*.csv")):
        if p.stem.replace("-", "") > cut[:6]:
            continue
        lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
        keep = [x for x in lines[1:] if x[:8] >= cut]
        if len(keep) == len(lines) - 1:
            continue
        n += len(lines) - 1 - len(keep)
        if keep:
            p.write_text("".join(lines[:1] + keep), encoding="utf-8")
        else:
            p.unlink()
    p = base / "kr_picks.csv"
    if p.exists():
        lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
        keep = [x for x in lines[1:] if x[:8] >= cut]
        if len(keep) < len(lines) - 1:
            n += len(lines) - 1 - len(keep)
            p.write_text("".join(lines[:1] + keep), encoding="utf-8")
    return n


def set_closes(kr: dict, ohlc: dict) -> int:
    """종가·등락률을 시세(Yahoo 일봉)의 마지막 거래일로 맞춘다. 추천 당시 종가가 남아 있지 않게. 반환: 맞춘 종목 수."""
    n = 0
    for s in kr["stocks"]:
        rows = ohlc.get(s["code"]) or []
        if not rows:
            continue
        s["close"], s["close_d"] = rows[-1][4], rows[-1][0]
        s["chg"] = round((rows[-1][4] / rows[-2][4] - 1) * 100, 2) if len(rows) > 1 and rows[-2][4] else s.get("chg")
        n += 1
    return n
