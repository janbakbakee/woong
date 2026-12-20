"""SEC 13F-HR 수집·보관.

분기마다 docs/moneyflow/data/13f/YYYYQn.csv.gz 한 파일에 20개 기관 보유를 저장한다
(fund, filed, cusip, name, cls, value(USD), shares). 이미 저장된 기관·분기는 다시 받지 않으므로
평소 주간 실행은 기관별 공시 목록 20건만 확인하고 끝난다. 정정 공시(13F-HR/A)는 쓰지 않는다.
"""
from __future__ import annotations

import csv
import gzip
import io
import logging
import statistics
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from . import config, net

log = logging.getLogger("moneyflow.13f")
FIELDS = ["fund", "filed", "cusip", "name", "cls", "value", "shares"]


def qkey(report_date: str) -> str:
    y, m = report_date[:4], int(report_date[5:7])
    return f"{y}Q{(m - 1) // 3 + 1}"


def qdate(key: str) -> str:
    y, q = key[:4], int(key[-1])
    return f"{y}-{['03-31', '06-30', '09-30', '12-31'][q - 1]}"


def parse_xml(data: bytes) -> dict[str, list]:
    """Information Table → {cusip: [value, shares, name, class]} (보통주 SH만, 옵션 제외).
    일부 기관은 아직 천 달러 단위로 적어서 종목 단가 중앙값이 2달러 미만이면 1000배 한다(SCALEFIX)."""
    agg: dict[str, list] = defaultdict(lambda: [0.0, 0.0, "", ""])
    for _, it in ET.iterparse(io.BytesIO(data)):
        if not it.tag.endswith("infoTable"):
            continue
        d = {c.tag.split("}")[-1]: (c.text or "").strip() for c in it.iter()}
        it.clear()
        if d.get("putCall") or d.get("sshPrnamtType") != "SH":
            continue
        try:
            v, sh = float(d["value"]), float(d["sshPrnamt"])
        except (KeyError, ValueError):
            continue
        a = agg[d["cusip"].upper()]
        a[0] += v
        a[1] += sh
        a[2] = d.get("nameOfIssuer", "")
        a[3] = d.get("titleOfClass", "")
    px = [a[0] / a[1] for a in agg.values() if a[0] > 0 and a[1] > 0]
    if px and statistics.median(px) < 2:
        for a in agg.values():
            a[0] *= 1000
    return dict(agg)


def _path(key: str, root: Path | None = None) -> Path:
    return (root or config.DATA) / "13f" / f"{key}.csv.gz"


def read_quarter(key: str, root: Path | None = None) -> dict[str, dict]:
    """{fund: {'filed': str, 'h': {cusip: [v, sh, name, cls]}}}"""
    p = _path(key, root)
    out: dict[str, dict] = {}
    if not p.exists():
        return out
    with gzip.open(p, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            fd = out.setdefault(r["fund"], {"filed": r["filed"], "h": {}})
            fd["h"][r["cusip"]] = [float(r["value"]), float(r["shares"]), r["name"], r["cls"]]
    return out


def write_quarter(key: str, funds: dict[str, dict], root: Path | None = None) -> None:
    p = _path(key, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(FIELDS)
    for fund in sorted(funds):
        fd = funds[fund]
        for cu in sorted(fd["h"]):
            v, sh, nm, cl = fd["h"][cu]
            w.writerow([fund, fd["filed"], cu, nm, cl, round(v), round(sh)])
    # mtime=0: 내용이 같으면 파일도 같게 (불필요한 커밋 방지)
    with open(p, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
        gz.write(buf.getvalue().encode("utf-8"))


def stored_quarters(root: Path | None = None) -> list[str]:
    d = (root or config.DATA) / "13f"
    return sorted(p.name[:6] for p in d.glob("*.csv.gz")) if d.exists() else []


def list_filings(cik: int) -> dict[str, tuple[str, str]]:
    """{reportDate: (filingDate, accession)} — 13F-HR 원공시, 같은 분기는 최신 1건."""
    s = net.sec(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    if not s:
        return {}
    r = s["filings"]["recent"]
    out: dict[str, tuple[str, str]] = {}
    for i, form in enumerate(r["form"]):
        if form == "13F-HR" and r["reportDate"][i] not in out:   # 최신순 목록이라 첫 건이 최신
            out[r["reportDate"][i]] = (r["filingDate"][i], r["accessionNumber"][i])
    return out


def fetch_table(cik: int, acc: str) -> bytes | None:
    a = acc.replace("-", "")
    idx = net.sec(f"https://www.sec.gov/Archives/edgar/data/{cik}/{a}/index.json")
    if not idx:
        return None
    items = [f for f in idx["directory"]["item"]
             if f["name"].lower().endswith(".xml") and "primary_doc" not in f["name"].lower()]
    if not items:
        return None
    best = max(items, key=lambda f: int(f.get("size") or 0))
    return net.sec(f"https://www.sec.gov/Archives/edgar/data/{cik}/{a}/{best['name']}", raw=True)


def update(root: Path | None = None) -> list[tuple[str, str]]:
    """새로 나온 13F를 받아 저장. 반환: 새로 저장한 [(기관, 분기키)]."""
    cache: dict[str, dict] = {}
    added: list[tuple[str, str]] = []
    for fund, (cik, _) in config.FUNDS.items():
        fl = list_filings(cik)
        if not fl:
            log.warning("%s: 공시 목록 조회 실패 — 이번 주는 건너뜀", fund)
            continue
        for rd, (filed, acc) in sorted(fl.items()):
            if rd < config.FIRST_QUARTER:
                continue
            key = qkey(rd)
            q = cache.setdefault(key, read_quarter(key, root))
            if fund in q:
                continue
            data = fetch_table(cik, acc)
            if not data:
                log.warning("%s %s: 보유 내역 파일 없음", fund, key)
                continue
            q[fund] = {"filed": filed, "h": parse_xml(data)}
            added.append((fund, key))
            log.info("13F 저장: %s %s (공시 %s, %d종목)", fund, key, filed, len(q[fund]["h"]))
    for key in {k for _, k in added}:
        write_quarter(key, cache[key], root)
    return added


def load(root: Path | None = None) -> tuple[list[str], dict, dict]:
    """(분기말 날짜 목록, H[q][fund][cusip]=[v,sh,name,cls], F[fund][q]={'filed'})"""
    H, F = {}, defaultdict(dict)
    for key in stored_quarters(root):
        q = qdate(key)
        H[q] = {}
        for fund, fd in read_quarter(key, root).items():
            if fund not in config.FUNDS:
                continue
            H[q][fund] = fd["h"]
            F[fund][q] = {"filed": fd["filed"]}
    return sorted(H), H, dict(F)
