"""한국 일일: 장 마감 뒤 종목별 흐름 상태를 날짜별로 영구 보관하고, 전날 대비 바뀐 종목을 찾는다.

- data/kr_daily/YYYY-MM.csv   날짜·종목별 상태와 외국인·기관 5·20·60·120일 합계(억원). 1년 보관(korea.prune_old), 한 달 한 파일(텍스트라 git 차분이 작음)
- kr_days/YYYYMMDD.json       그날 대시보드를 같은 페이지로 다시 보기 위한 한국 데이터 스냅샷(kr.json+테마 추이), 최근 PAGE_KEEP일만
- kr_daily.json               화면용 롤링 요약(최근 KEEP일): 날짜별 상태 개수, 새로 유입 시작·새로 이탈 종목
날짜별 HTML 복사본은 만들지 않는다. 주간 신호 기록장(moneyflow_record.csv)에는 넣지 않는다.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

from . import config

FIELDS = ["date", "code", "name", "mkt", "stage", "theme", "state",
          "f5", "i5", "f20", "i20", "f60", "i60", "f120", "i120"]
KEEP = 60                       # 화면용 요약에 남길 거래일 수
PAGE_KEEP = 10                  # 그날 화면 스냅샷을 남길 거래일 수 (사용자 요청 2026-12-21)
INFLOW = ("start", "in")
OUTFLOW = ("out", "sell")


def _dir(root: Path | None) -> Path:
    return (root or config.DATA) / "kr_daily"


def _read(p: Path) -> list[dict]:
    if not p.exists():
        return []
    with open(p, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _num(v) -> str:
    return "" if v is None else f"{v:g}"


def rows_of(kr: dict) -> list[dict]:
    """kr.json 종목 → 그날의 기록 행 (분류된 종목만, 상태가 없으면 빈칸)."""
    d = kr.get("fs_updated")
    out = []
    for s in sorted(kr["stocks"], key=lambda x: x["code"]):
        if not s.get("stage"):
            continue
        out.append({"date": d, "code": s["code"], "name": s["name"], "mkt": s.get("mkt") or "",
                    "stage": s["stage"], "theme": s["theme"], "state": s.get("state") or "",
                    **{k: _num(s.get(k)) for k in FIELDS[7:]}})
    return out


def has_day(date: str, root: Path | None = None) -> bool:
    return any(r["date"] == date for r in _read(_dir(root) / f"{date[:4]}-{date[4:6]}.csv"))


def save_day(kr: dict, root: Path | None = None) -> bool:
    """그날 행을 월 파일에 넣는다(같은 날짜는 교체). 반환: 파일이 바뀌었는지."""
    d = kr.get("fs_updated")
    if not d:
        return False
    p = _dir(root) / f"{d[:4]}-{d[4:6]}.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    old = _read(p)
    rows = [r for r in old if r["date"] != d] + rows_of(kr)
    rows.sort(key=lambda r: (r["date"], r["code"]))
    buf = io.StringIO()
    w = csv.DictWriter(buf, FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    text = buf.getvalue()
    if p.exists() and p.read_text(encoding="utf-8") == text:
        return False
    p.write_text(text, encoding="utf-8")
    return True


def backfill(kr: dict, root: Path | None = None, days: int = KEEP) -> int:
    """보관 파일이 비어 있을 때 한 번: 수급 이력(최근 130거래일)으로 지난 days거래일의 상태를 다시 계산해 채운다.
    종목 구성은 지금 대시보드 기준. 반환: 채운 날짜 수."""
    from .korea import _periods
    if any(_dir(root).glob("*.csv")):
        return 0
    dates = sorted({x[0] for s in kr["stocks"] for x in s.get("fs") or []})[-days - 1:-1]
    for d in dates:
        st = []
        for s in kr["stocks"]:
            fs = [x for x in s.get("fs") or [] if x[0] <= d]
            if fs and fs[-1][0] == d:
                st.append({**s, **_periods(fs)})
        save_day({"fs_updated": d, "stocks": st}, root)
    if kr.get("fs_updated"):        # 여기부터는 매일 실제로 기록한 날 (화면 설명용)
        (_dir(root) / "start.txt").write_text(kr["fs_updated"] + "\n", encoding="utf-8")
    return len(dates)


def all_days(root: Path | None = None, last_months: int = 4) -> dict[str, dict[str, dict]]:
    """{날짜: {코드: 행}} — 최근 몇 달 파일만 읽는다."""
    out: dict[str, dict[str, dict]] = {}
    for p in sorted(_dir(root).glob("*.csv"))[-last_months:]:
        for r in _read(p):
            out.setdefault(r["date"], {})[r["code"]] = r
    return dict(sorted(out.items()))


def _amt(r: dict, p: int) -> float | None:
    f, i = r.get(f"f{p}"), r.get(f"i{p}")
    return None if f in ("", None) or i in ("", None) else round(float(f) + float(i), 1)


def changes(prev: dict[str, dict] | None, cur: dict[str, dict]) -> dict:
    """전날 대비 새로 유입 시작(매도·없음 → 유입 시작), 새로 이탈(유입 → 이탈 중·유출 지속)."""
    if prev is None:
        return {"new_in": [], "new_out": []}
    ni, no = [], []
    for c, r in cur.items():
        a = (prev.get(c) or {}).get("state") or ""
        b = r["state"]
        item = [c, r["name"], r["theme"], int(r["stage"]), b, _amt(r, 5), _amt(r, 20)]
        if b == "start" and a not in INFLOW:
            ni.append(item)
        elif b in OUTFLOW and a in INFLOW:
            no.append(item)
    ni.sort(key=lambda x: -(x[5] or 0))
    no.sort(key=lambda x: x[5] or 0)
    return {"new_in": ni, "new_out": no}


def summary(root: Path | None = None, keep: int = KEEP) -> dict:
    """화면용 요약: 최신 날짜부터 keep일, 상태 개수와 바뀐 종목."""
    days = all_days(root)
    keys = list(days)
    out = []
    for i, d in enumerate(keys):
        cur = days[d]
        n = {k: sum(r["state"] == k for r in cur.values()) for k in ("start", "in", "out", "sell")}
        out.append({"d": d, "n": n, **changes(days[keys[i - 1]] if i else None, cur)})
    sp = _dir(root) / "start.txt"
    pd = (config.DOCS / "kr_days") if root is None else (root.parent / "kr_days")
    pages = sorted(p.stem for p in pd.glob("2*.json")) if pd.exists() else []
    return {"days": out[-keep:][::-1], "pages": pages[::-1], "first": keys[0] if keys else None,
            "since": sp.read_text(encoding="utf-8").strip() if sp.exists() else (keys[0] if keys else None)}


def message(day: dict, link: str, top: int = 8) -> str | None:
    """바뀐 종목이 있을 때만 짧은 텔레그램 문구. 없으면 None."""
    ni, no = day["new_in"], day["new_out"]
    if not ni and not no:
        return None
    d = day["d"]
    L = [f"🇰🇷 한국 수급 변화 — {d[:4]}-{d[4:6]}-{d[6:]} 장 마감", "외국인+기관, 5일 합계(억원)"]

    def line(x):
        return f"   {x[1]} {x[0]} · {x[2]} · 5일 {x[5]:+,.0f}억" if x[5] is not None else f"   {x[1]} {x[0]} · {x[2]}"

    if ni:
        L += ["", f"🟢 새로 유입 시작 {len(ni)}종목"] + [line(x) for x in ni[:top]]
        if len(ni) > top:
            L.append(f"   외 {len(ni) - top}종목")
    if no:
        L += ["", f"🔴 새로 이탈 {len(no)}종목"] + [line(x) for x in no[:top]]
        if len(no) > top:
            L.append(f"   외 {len(no) - top}종목")
    n = day["n"]
    L += ["", f"전체: 유입 시작 {n['start']} · 유입 중 {n['in']} · 이탈 중 {n['out']} · 유출 지속 {n['sell']}",
          f"🔗 {link}", "데이터 해석이며 투자 권유가 아닙니다."]
    return "\n".join(L)


def save_page(kr: dict, trend: dict, docs: Path | None = None, keep: int = PAGE_KEEP) -> list[str]:
    """그날 화면 스냅샷 kr_days/<날짜>.json 저장, 최근 keep일만 남긴다. 반환: 남은 날짜(최신 먼저)."""
    import json
    d = (docs or config.DOCS) / "kr_days"
    d.mkdir(parents=True, exist_ok=True)
    if kr.get("fs_updated"):
        (d / f"{kr['fs_updated']}.json").write_text(
            json.dumps({"kr": kr, "krtrend": trend}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    fs = sorted(d.glob("2*.json"))
    for p in fs[:-keep]:
        p.unlink()
    return [p.stem for p in fs[-keep:]][::-1]
