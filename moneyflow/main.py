"""주 1회 실행: 수집 → 계산 → docs/moneyflow 갱신 → 주간 기록·신호 기록장.
평일 장 마감 뒤에는 한국 부분만 다시 계산하고 날짜별 흐름 상태를 쌓는다(daily).

    python -m moneyflow.main run            # 오늘·어제 기록이 이미 있으면 건너뜀
    python -m moneyflow.main run --force    # 다시 생성
    python -m moneyflow.main run --fast     # Form 4(내부자, 10분 이상 걸림) 건너뛰고 지난 값 유지
    python -m moneyflow.main daily          # 한국만: 새 수급 날짜가 있을 때만 갱신 (--force로 다시)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import chains, config, korea, krdaily, market, report, sec13f, us13f
from .krmap import CH, KR_YAHOO

log = logging.getLogger("moneyflow")
KST = timezone(timedelta(hours=9))


def _dump(name: str, obj) -> None:
    config.DOCS.mkdir(parents=True, exist_ok=True)
    (config.DOCS / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _load(name: str):
    p = config.DOCS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _gh_output(**kv) -> None:
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")


def run(force: bool = False, fast: bool = False) -> bool:
    today = datetime.now(KST).date()
    # 정시 실행은 일 20:00 KST, 백업은 일 21:37·월 01:37 KST라 어제(일) 기록도 이번 주 기록으로 본다
    done = [d for d in (today, today - timedelta(days=1)) if (config.REPORTS / f"{d.isoformat()}.json").exists()]
    if done and not force:
        log.info("이번 주(%s) 기록이 이미 있어 건너뜀 (--force로 다시 생성)", done[0])
        _gh_output(ran="false")
        return False

    # 1) 미국 13F: 새 공시만 받아 data/13f/ 에 보관 → 전체 분기로 계산
    added = sec13f.update()
    Q, H, F = sec13f.load()
    if len(Q) < 3:
        raise SystemExit("13F 보관 분기가 3개 미만입니다")
    cx = us13f.Ctx(Q, H)
    bt = us13f.backtest(cx, F)
    us = us13f.build_us(Q, H, F)
    tickers = market.sec_tickers()
    val = market.valuations(market.val_targets(us, tickers, us13f.shown_keys(us)), tickers, today)
    us13f.enrich(us, us13f.avg_cost(cx), val, bt)
    sty = us13f.style_bt(cx, {f: x["style"] for f, x in us["funds"].items() if "style" in x})
    log.info("13F: %d분기 · 기관 %d곳 · 종목 %d · 새 공시 %d건", len(Q), len(us["funds"]), len(us["stocks"]), len(added))

    # 2) 미국 내부자 매수 (Form 4, 최근 3개월)
    if fast and _load("form4.json"):
        f4 = _load("form4.json")
    else:
        f4 = market.form4(sorted({s["t"] for s in us["stocks"].values() if s["t"] and s["stage"]}), tickers, today)

    # 3) 한국: kstock 수급 → kr.json, 원자료 영구 보관
    kr = korea.build_kr(config.KSTOCK)
    korea.archive_flows(config.KSTOCK)
    korea.prune_old(today)                  # 한국 보관 데이터는 1년만
    picks = korea.archive_picks(config.KSTOCK)

    # 4) 시세 (화면용, 덮어씀)
    us_syms = {k: s["val"]["y"] for k, s in us["stocks"].items() if s.get("val") and s["stage"]}
    us_syms["SKHYNIX"] = "000660.KS"     # 13F의 SK하이닉스는 한국 상장 주가로 표시
    kr_syms = {s["code"]: s["code"] + (".KQ" if s["mkt"] == "KOSDAQ" else ".KS") for s in kr["stocks"]}
    daily, uo, ko = market.price_sets(us_syms, kr_syms, {"KR:" + n: y for n, y in KR_YAHOO.items()})
    korea.set_closes(kr, ko)            # 종가는 추천 당시 값이 아니라 시세 마지막 거래일로

    # 5) 한국 추천 검증 (추천일 종가 → n거래일 뒤, 지수 대비)
    pick_codes = {r["code"]: r["code"] + (".KQ" if r["market"] == "KOSDAQ" else ".KS") for r in picks}
    cl = {c: {d: v for d, v in market.net.closes(y, "1y")} for c, y in pick_codes.items()}
    idx = {m: {d: v for d, v in market.net.closes(y, "1y")} for m, y in (("KOSPI", "^KS11"), ("KOSDAQ", "^KQ11"))}
    btk = korea.bt_kr(picks, cl, idx)

    # 6) 밸류체인·단계 간 주가 연결
    ch = chains.chains(bt)
    wk_syms = {t: config.YAHOO_FIX.get(t, t) for c in CH for tier in c["us"] for t in tier}
    wk_syms = {k: v for k, v in wk_syms.items() if v}
    wk_syms.update(KR_YAHOO)
    ll = chains.leadlag(market.weekly(wk_syms), ch)

    fx, fxd = market.fx_usdkrw()
    px_dates = [v[-1][0] for v in uo.values() if v]
    meta = {"built": datetime.now(KST).isoformat(timespec="minutes"), "week": today.isoformat(),
            "fx": fx or (_load("meta.json") or {}).get("fx") or 1350, "fxd": fxd,
            "px_date": max(px_dates) if px_dates else None,
            "kr_px": max((v[-1][0] for v in ko.values() if v), default=None), "kr_date": kr.get("fs_updated"),
            "q13": max(f["cur"] for f in us["funds"].values()), "filed13": max(f["filed"] for f in us["funds"].values()),
            "f4_to": f4.get("to"), "new13f": [{"fund": f, "ko": config.FUNDS[f][1], "q": q} for f, q in added]}
    for name, obj in (("us.json", us), ("kr.json", kr), ("bt.json", bt), ("bt_kr.json", btk), ("chains.json", ch),
                      ("leadlag.json", ll), ("form4.json", f4), ("daily.json", daily), ("krtrend.json", korea.kr_trend(kr)),
                      ("style_bt.json", sty), ("usohlc.json", uo), ("krohlc.json", ko), ("meta.json", meta)):
        _dump(name, obj)

    _save_kr_daily(kr)

    # 7) 주간 기록 + 신호 기록장
    s = report.summarize(today, us, kr, added)
    report.write_report(s)
    rows = report.add_signals(report.read_record(), s)
    filled = report.evaluate(rows, today)
    report.write_record(rows)
    _dump("record.json", report.record_summary(rows))
    log.info("주간 기록 %s 저장, 신호 결과 %d칸 기입", s["date"], filled)
    _gh_output(ran="true", date=s["date"], new13f=len(added))
    return True


def _save_kr_daily(kr: dict) -> dict:
    """날짜별 한국 흐름 상태 보관 + 화면용 요약(kr_daily.json). 반환: 최신 날짜 요약."""
    if (n := krdaily.backfill(kr)):
        log.info("한국 일일 보관이 비어 있어 수급 이력으로 지난 %d거래일 상태를 채움", n)
    krdaily.save_day(kr)
    sm = krdaily.summary()
    _dump("kr_daily.json", sm)
    return sm["days"][0] if sm["days"] else {}


def daily(force: bool = False) -> bool:
    """한국 일일: kstock 수급 → kr.json·한국 시세·테마 추이 갱신, 날짜별 상태 보관. 미국 13F는 건드리지 않는다."""
    H = korea.history(config.KSTOCK)
    d = H.get("updated")
    if not d:
        raise SystemExit("kstock 수급 이력(docs/kstock/flows/history.json)이 없습니다")
    if not _load("meta.json"):
        raise SystemExit("주간 리포트를 먼저 한 번 실행해야 합니다 (meta.json 없음)")
    if krdaily.has_day(d) and not force:
        log.info("한국 수급 %s 기록이 이미 있어 건너뜀 (--force로 다시 생성)", d)
        _gh_output(ran="false")
        return False

    kr = korea.build_kr(config.KSTOCK)
    korea.archive_flows(config.KSTOCK)
    korea.archive_picks(config.KSTOCK)
    day = _save_kr_daily(kr)                # 상태 기록을 먼저 (아래 시세가 실패해도 남도록)
    if (n := korea.prune_old(datetime.now(KST).date())):
        log.info("1년 지난 한국 보관 데이터 %d행 삭제", n)
    kr_syms = {s["code"]: s["code"] + (".KQ" if s["mkt"] == "KOSDAQ" else ".KS") for s in kr["stocks"]}
    _, _, ko = market.price_sets({}, kr_syms, {})
    old_ko = _load("krohlc.json") or {}
    ko = {c: ko.get(c) or old_ko[c] for c in kr_syms if ko.get(c) or old_ko.get(c)}   # 시세 실패 종목은 지난 값
    korea.set_closes(kr, ko)                # 종가는 추천 당시 값이 아니라 시세 마지막 거래일로
    dy = _load("daily.json") or {}
    dy.update({c: [[r[0], r[4]] for r in v] for c, v in ko.items()})
    ex = market.price_sets({}, {}, {"KR:" + n: y for n, y in KR_YAHOO.items()})[0]   # 밸류체인 한국 대표 종목
    dy.update({k: v for k, v in ex.items() if v})
    meta = _load("meta.json")
    kpx = [v[-1][0] for v in ko.values() if v]
    meta.update(kr_px=max(kpx) if kpx else meta.get("kr_px"), kr_date=kr.get("fs_updated"), kr_built=datetime.now(KST).isoformat(timespec="minutes"))
    # 미국 현재가도 매일 (13F 보유는 주간에만 다시 받음): 밸류에이션 가격·PER·평단 대비, 차트 일봉
    us = _load("us.json")
    if us:
        # 화면 Top10에 나오는데 가격이 없는 종목은 여기서 채운다 (EPS 포함)
        tk = market.sec_tickers()
        miss = {k: t for k, t in market.val_targets(us, tk, us13f.shown_keys(us)).items() if not us["stocks"][k].get("val")}
        if miss:
            for k, v in market.valuations(miss, tk, datetime.now(KST).date()).items():
                if v.get("px"):
                    us["stocks"][k]["val"] = us13f.judge(v, us["stocks"][k].get("p930"))
            log.info("미국 가격 없던 화면 종목 %d개 조회", len(miss))
        vk = {k: s["val"]["y"] for k, s in us["stocks"].items() if s.get("val")}
        with ThreadPoolExecutor(6) as ex:
            qs = dict(zip(vk, ex.map(market.net.quote, vk.values())))
        qd = {k: (px, datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")) for k, (px, ts) in qs.items() if px and ts}
        log.info("미국 현재가 %d/%d종목 갱신", us13f.refresh_px(us, qd), len(vk))
        u_syms = {k: v for k, v in vk.items() if us["stocks"][k]["stage"]}
        if "SKHYNIX" in us["stocks"]:
            u_syms["SKHYNIX"] = "000660.KS"     # 13F의 SK하이닉스는 한국 상장 주가로 표시
        uo = market.price_sets(u_syms, {}, {})[1]
        old_uo = _load("usohlc.json") or {}
        uo = {**old_uo, **{k: v for k, v in uo.items() if v}}
        dy.update({k: [[r[0], r[4]] for r in v] for k, v in uo.items()})
        upx = [v[-1][0] for k, v in uo.items() if v and k != "SKHYNIX"]
        meta["px_date"] = max(upx) if upx else meta.get("px_date")
        _dump("us.json", us)
        _dump("usohlc.json", uo)
    trend = korea.kr_trend(kr)
    for name, obj in (("kr.json", kr), ("krohlc.json", ko), ("daily.json", dy),
                      ("krtrend.json", trend), ("meta.json", meta)):
        _dump(name, obj)
    krdaily.save_page(kr, trend)            # 그날 화면 스냅샷 (최근 10일)
    _save_kr_daily(kr)                      # 요약에 스냅샷 날짜 목록 반영
    log.info("한국 일일 %s: 새로 유입 시작 %d · 새로 이탈 %d", d, len(day.get("new_in", [])), len(day.get("new_out", [])))
    _gh_output(ran="true", date=d, changed=len(day.get("new_in", [])) + len(day.get("new_out", [])))
    return True


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    ap = argparse.ArgumentParser(prog="moneyflow")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--force", action="store_true")
    r.add_argument("--fast", action="store_true")
    dl = sub.add_parser("daily")
    dl.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run(a.force, a.fast)
    elif a.cmd == "daily":
        daily(a.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
