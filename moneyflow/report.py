"""주간 기록: 결론 한 줄·상위 테마·대장주 요약(reports/YYYY-MM-DD.json·.md), 목록(reports/index.json),
신호 기록장(docs/data/moneyflow_record.csv — 4주·13주 뒤 수익률을 벤치마크와 비교해 자동 기입)."""
from __future__ import annotations

import csv
import json
import statistics as stx
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from . import config, korea, net, us13f


def _bat(w: str) -> int:
    c = ord((w or " ").strip()[-1:] or " ") - 0xAC00
    return c % 28 if 0 <= c < 11172 else -1


def ro(w: str) -> str:
    b = _bat(w)
    return w + ("으로" if b > 0 and b != 8 else "로")


def themes(rows: list[dict]) -> list[dict]:
    T: dict[str, dict] = {}
    for r in rows:
        if not r["stage"]:
            continue
        t = T.setdefault(r["theme"], {"theme": r["theme"], "stage": r["stage"], "flow": 0.0, "rows": []})
        t["flow"] += r["flow"]
        t["rows"].append(r)
    for t in T.values():
        t["rows"].sort(key=lambda r: -r["flow"])
    return sorted(T.values(), key=lambda t: -t["flow"])


def us_rows(us: dict) -> list[dict]:
    out = []
    for k, s in us["stocks"].items():
        hs = list(s["h"].values())
        out.append({"k": k, "t": s["t"], "name": s.get("ko") or s["name"], "stage": s["stage"], "theme": s["theme"],
                    "flow": sum(h["flow"] for h in hs), "buyers": sum(1 for h in hs if h["sh"] > h["shp"]),
                    "y": config.PRICE_SYM.get(k) or (s.get("val") or {}).get("y")
                         or (config.YAHOO_FIX.get(s["t"], s["t"]) if s["t"] else None)})
    return out


def _fi(s: dict, p: int) -> float | None:
    f, i = s.get(f"f{p}"), s.get(f"i{p}")
    return None if f is None or i is None else f + i


def kr_rows(kr: dict) -> list[dict]:
    return [{"k": s["code"], "name": s["name"], "stage": s["stage"], "theme": s["theme"], "flow": _fi(s, 20) or 0,
             "a5": _fi(s, 5), "a60": _fi(s, 60),
             "y": s["code"] + (".KQ" if s["mkt"] == "KOSDAQ" else ".KS")} for s in kr["stocks"]]


def theme_state(t: dict) -> str | None:
    """테마의 5·20·60일 합계로 유입 시작/유입 중/이탈 중/유출 지속 판정 (korea.flow_state와 같은 기준)."""
    rs = t["rows"]
    a5 = sum(r["a5"] for r in rs if r.get("a5") is not None) if any(r.get("a5") is not None for r in rs) else None
    a60 = sum(r["a60"] for r in rs if r.get("a60") is not None) if any(r.get("a60") is not None for r in rs) else None
    return korea.flow_state(a5, t["flow"], a60)


def us_conclusion(L: list[dict]) -> str:
    if not L:
        return "미국 13F 데이터 없음"
    a, b, o = L[0], (L[1] if len(L) > 1 else None), L[-1]
    tail = ro(f"·{b['stage']}단계 {b['theme']}" if b else "")
    if o["flow"] < 0:
        return f"돈이 지금 {o['stage']}단계 {o['theme']}에서 빠져 {a['stage']}단계 {a['theme']}{tail} 이동 중입니다"
    return f"돈이 지금 {a['stage']}단계 {a['theme']}{tail} 들어가고 있습니다"


def kr_conclusion(L: list[dict]) -> str:
    if len(L) < 2:
        return "한국 수급 데이터 없음"
    return f"한국은 돈이 지금 {L[0]['stage']}단계 {L[0]['theme']}·{ro(str(L[1]['stage']) + '단계 ' + L[1]['theme'])} 들어오는 중입니다"


def summarize(today: date, us: dict, kr: dict, added: list[tuple[str, str]]) -> dict:
    UL, KL = themes(us_rows(us)), themes(kr_rows(kr))
    ur = sorted((r for r in us_rows(us) if r["stage"]), key=lambda r: -r["flow"])
    kr_ = sorted((r for r in kr_rows(kr) if r["stage"]), key=lambda r: -r["flow"])
    fq = [f["cur"] for f in us["funds"].values()]
    # 월요일 새벽 백업 실행은 전날(일) 주간 리포트로 본다 (ISO 주는 월요일에 바뀜)
    y, w, _ = (today - timedelta(days=1) if today.weekday() == 0 else today).isocalendar()

    def th(t):
        return {"theme": t["theme"], "stage": t["stage"], "flow": round(t["flow"]),
                "lead": [r["name"] for r in t["rows"][:2]], "members": [r["y"] for r in t["rows"][:5] if r["y"]]}

    return {
        "date": today.isoformat(), "week": f"{y}-W{w:02d}",
        "us": {"q": max(fq) if fq else None, "funds": len(us["funds"]),
               "filed": max((f["filed"] for f in us["funds"].values()), default=None),
               "conclusion": us_conclusion(UL), "in": [th(t) for t in UL[:3]],
               "out": [th(t) for t in UL[::-1][:3] if t["flow"] < 0],
               "leaders": [{"name": r["name"], "t": r["t"], "flow": round(r["flow"]), "buyers": r["buyers"],
                            "who": us13f.buyers_of(us["stocks"][r["k"]]["h"])} for r in ur[:5]]},
        "kr": {"date": kr.get("fs_updated"), "conclusion": kr_conclusion(KL),
               "in": [{**th(t), "state": theme_state(t)} for t in KL[:3]],
               "out": [th(t) for t in KL[::-1][:3] if t["flow"] < 0],
               "leaders": [{"name": r["name"], "code": r["k"], "flow": round(r["flow"], 1)} for r in kr_[:5]]},
        "new13f": [{"fund": config.FUNDS[f][1], "q": q} for f, q in added],
    }


def money_us(x: float) -> str:
    a = abs(x)
    s = f"{a / 1e9:.2f}B" if a >= 1e9 else f"{a / 1e6:.0f}M"
    return ("+" if x >= 0 else "-") + "$" + s


def money_kr(x: float) -> str:
    return f"{x:+,.0f}억"


def to_md(s: dict) -> str:
    u, k = s["us"], s["kr"]
    L = [f"# 돈의 흐름 주간 기록 — {s['date']} ({s['week']})", "",
         f"## 미국 (13F {u['q']} 보유, 유명 기관 {u['funds']}곳, 공시 ~{u['filed']})", f"**{u['conclusion']}**", "",
         "| 순위 | 테마 | 단계 | 순매수 | 대장주 |", "|---|---|---|---|---|"]
    L += [f"| {i} | {t['theme']} | {t['stage']} | {money_us(t['flow'])} | {', '.join(t['lead'])} |" for i, t in enumerate(u["in"], 1)]
    L += ["", "| 종목 | 순매수 | 매수 기관 수 |", "|---|---|---|"]
    L += [f"| {r['name']} ({r['t'] or '-'}) | {money_us(r['flow'])} | {r['buyers']} |" for r in u["leaders"]]
    L += ["", f"## 한국 (외국인+기관 20거래일, 기준 {k['date']})", f"**{k['conclusion']}**", "",
          "| 순위 | 테마 | 단계 | 순매수 | 대장주 |", "|---|---|---|---|---|"]
    L += [f"| {i} | {t['theme']} | {t['stage']} | {money_kr(t['flow'])} | {', '.join(t['lead'])} |" for i, t in enumerate(k["in"], 1)]
    if s["new13f"]:
        L += ["", "## 이번 주 새 13F", ", ".join(f"{x['fund']}({x['q']})" for x in s["new13f"])]
    L += ["", "13F는 롱 포지션만, 분기말 45일 뒤 공시라 늦은 정보입니다. 데이터 해석이며 투자 권유가 아닙니다.", ""]
    return "\n".join(L)


def write_report(s: dict, root: Path | None = None) -> None:
    d = root or config.REPORTS
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{s['date']}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / f"{s['date']}.md").write_text(to_md(s), encoding="utf-8")
    idx_p = d / "index.json"
    idx = json.loads(idx_p.read_text(encoding="utf-8")) if idx_p.exists() else []
    idx = [x for x in idx if x["date"] != s["date"]]
    idx.append({"date": s["date"], "week": s["week"], "us": s["us"]["conclusion"], "kr": s["kr"]["conclusion"],
                "q": s["us"]["q"], "kr_date": s["kr"]["date"],
                "us_top": [t["theme"] for t in s["us"]["in"]], "kr_top": [t["theme"] for t in s["kr"]["in"]],
                "new13f": len(s["new13f"])})
    idx.sort(key=lambda x: x["date"], reverse=True)
    idx_p.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")


# ---- 신호 기록장 ----
REC_FIELDS = ["date", "market", "rank", "theme", "stage", "flow", "members", "bench",
              "ret4w", "bench4w", "ex4w", "ret13w", "bench13w", "ex13w"]
BENCH = {"US": "SPY", "KR": "^KS11"}


def read_record(path: Path | None = None) -> list[dict]:
    p = path or config.RECORD_CSV
    if not p.exists():
        return []
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_record(rows: list[dict], path: Path | None = None) -> None:
    p = path or config.RECORD_CSV
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, REC_FIELDS, lineterminator="\n")
        w.writeheader()
        for r in sorted(rows, key=lambda r: (r["date"], r["market"], int(r["rank"]))):
            w.writerow({k: r.get(k, "") for k in REC_FIELDS})


def add_signals(rows: list[dict], s: dict) -> list[dict]:
    """이번 주 신호(미국·한국 유입 상위 3테마와 그 대표 종목)를 기록. 같은 날짜는 덮어쓴다."""
    rows = [r for r in rows if r["date"] != s["date"]]
    for mk, key in (("US", "us"), ("KR", "kr")):
        for i, t in enumerate(s[key]["in"], 1):
            rows.append({"date": s["date"], "market": mk, "rank": i, "theme": t["theme"], "stage": t["stage"],
                         "flow": t["flow"], "members": ";".join(t["members"]), "bench": BENCH[mk]})
    return rows


def _px_at(series: list[list], day: str, after: bool) -> float | None:
    """day 이후 첫 거래일(after) 또는 이전 마지막 거래일 종가."""
    if after:
        return next((c for d, c in series if d >= day), None)
    return next((c for d, c in reversed(series) if d <= day), None)


def evaluate(rows: list[dict], today: date, fetch=None) -> int:
    """만기가 된 신호의 4주·13주 수익률(동일 비중)과 벤치마크 대비 초과(%p)를 채운다. 반환: 채운 칸 수."""
    fetch = fetch or (lambda sym: net.closes(sym, "2y"))
    cache: dict[str, list] = {}

    def series(sym):
        if sym not in cache:
            cache[sym] = fetch(sym)
        return cache[sym]

    n = 0
    for r in rows:
        for wk in (4, 13):
            if r.get(f"ex{wk}w") not in (None, ""):
                continue
            d0 = date.fromisoformat(r["date"])
            d1 = d0 + timedelta(weeks=wk)
            if d1 > today:
                continue
            a, b = d0.strftime("%Y%m%d"), d1.strftime("%Y%m%d")

            def ret(sym):
                s = series(sym)
                p0, p1 = _px_at(s, a, True), _px_at(s, b, False)
                return p1 / p0 - 1 if p0 and p1 else None

            rs = [x for x in (ret(m) for m in r["members"].split(";") if m) if x is not None]
            bm = ret(r["bench"])
            if not rs or bm is None:
                continue
            m = stx.mean(rs)
            r[f"ret{wk}w"], r[f"bench{wk}w"], r[f"ex{wk}w"] = round(m * 100, 2), round(bm * 100, 2), round((m - bm) * 100, 2)
            n += 1
    return n


def record_summary(rows: list[dict]) -> dict:
    """화면용: 기록 전체 + 시장·기간별 적중률(벤치마크를 이긴 비율)."""
    stat: dict[str, dict] = defaultdict(dict)
    for mk in ("US", "KR"):
        for wk in (4, 13):
            ex = [float(r[f"ex{wk}w"]) for r in rows if r["market"] == mk and r.get(f"ex{wk}w") not in (None, "")]
            stat[mk][wk] = {"n": len(ex), "win": sum(e > 0 for e in ex), "avg": round(stx.mean(ex), 2) if ex else None}
    return {"rows": sorted(rows, key=lambda r: (r["date"], r["market"], int(r["rank"])), reverse=True), "stat": stat}


def matured_this_week(rows: list[dict], today: date) -> list[dict]:
    """텔레그램용: 이번 주(최근 7일 안)에 4주·13주 만기가 된 1순위 신호."""
    out = []
    for r in rows:
        if str(r["rank"]) != "1":
            continue
        for wk in (4, 13):
            d1 = date.fromisoformat(r["date"]) + timedelta(weeks=wk)
            if today - timedelta(days=7) < d1 <= today and r.get(f"ex{wk}w") not in (None, ""):
                out.append({**r, "wk": wk})
    return out
