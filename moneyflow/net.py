"""HTTP 도우미: SEC(연락처 User-Agent, 초당 10회 제한)와 Yahoo 시세."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import requests

from . import config

log = logging.getLogger("moneyflow.net")
_S = requests.Session()


def get(url: str, *, ua: str | None = None, tries: int = 3, timeout: int = 60, raw: bool = False):
    """성공하면 JSON(또는 bytes), 끝내 실패하면 None."""
    for i in range(tries):
        try:
            r = _S.get(url, headers={"User-Agent": ua or config.SEC_UA}, timeout=timeout)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.content if raw else r.json()
        except Exception as e:  # noqa: BLE001 - 네트워크 오류는 재시도 후 None
            log.info("retry %s (%s)", url, e)
            time.sleep(1.5 * (i + 1))
    return None


def sec(url: str, raw: bool = False):
    time.sleep(0.12)     # SEC 초당 10회 제한
    return get(url, raw=raw)


def yahoo_chart(sym: str, rng: str = "6mo", interval: str = "1d") -> dict | None:
    j = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval={interval}",
            ua=config.YAHOO_UA, timeout=30)
    try:
        return j["chart"]["result"][0]
    except (TypeError, KeyError, IndexError):
        return None


def ymd(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y%m%d")


def ohlcv(sym: str, rng: str = "6mo") -> list[list]:
    """[[YYYYMMDD, 시, 고, 저, 종, 거래량], ...]"""
    r = yahoo_chart(sym, rng)
    if not r or "timestamp" not in r:
        return []
    q = r["indicators"]["quote"][0]
    out = []
    for t, o, h, l, c, v in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]):
        if None in (o, h, l, c):
            continue
        out.append([ymd(t), round(o, 2), round(h, 2), round(l, 2), round(c, 2), int(v or 0)])
    return out


def closes(sym: str, rng: str = "6mo", interval: str = "1d", adj: bool = False) -> list[list]:
    """[[YYYYMMDD, 종가], ...]"""
    r = yahoo_chart(sym, rng, interval)
    if not r or "timestamp" not in r:
        return []
    ind = r["indicators"]
    c = ind["adjclose"][0]["adjclose"] if adj and "adjclose" in ind else ind["quote"][0]["close"]
    return [[ymd(t), round(x, 2)] for t, x in zip(r["timestamp"], c) if x]


def quote(sym: str) -> tuple[float | None, int | None]:
    r = yahoo_chart(sym, "5d")
    try:
        m = r["meta"]
        return m["regularMarketPrice"], m["regularMarketTime"]
    except (TypeError, KeyError):
        return None, None
