"""moneyflow 합성 데이터 테스트 (네트워크 불필요)."""
from __future__ import annotations

import json
from datetime import date

from moneyflow import config, korea, notify, report, sec13f, us13f

XML = """<?xml version="1.0"?><informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
{rows}</informationTable>"""
ROW = """<infoTable><nameOfIssuer>{n}</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>{c}</cusip>
<value>{v}</value><shrsOrPrnAmt><sshPrnamt>{s}</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>{pc}</infoTable>"""


def _xml(rows):
    return XML.format(rows="".join(ROW.format(n=n, c=c, v=v, s=s, pc=pc) for n, c, v, s, pc in rows)).encode()


def test_parse_xml_skips_options_and_scales_thousands():
    h = sec13f.parse_xml(_xml([("MICRON TECHNOLOGY INC", "595112103", 1000, 10, ""),
                               ("MICRON TECHNOLOGY INC", "595112103", 500, 5, ""),
                               ("NVIDIA CORP", "67066G104", 9, 1, "<putCall>Call</putCall>")]))
    assert list(h) == ["595112103"]
    assert h["595112103"][:2] == [1500.0, 15.0]
    # 천 달러 단위 공시(단가 중앙값 < 2) → 1000배
    k = sec13f.parse_xml(_xml([("APPLE INC", "037833100", 20, 100, "")]))
    assert k["037833100"][0] == 20000.0


def test_quarter_roundtrip(tmp_path):
    assert sec13f.qkey("2026-09-30") == "2026Q3" and sec13f.qdate("2026Q3") == "2026-09-30"
    q = {"Berkshire": {"filed": "2026-11-14", "h": {"595112103": [1500.0, 15.0, "MICRON TECHNOLOGY INC", "COM"]}}}
    sec13f.write_quarter("2026Q3", q, tmp_path)
    assert sec13f.read_quarter("2026Q3", tmp_path) == q
    assert sec13f.stored_quarters(tmp_path) == ["2026Q3"]


def _H():
    """3분기, 기관 2곳: 둘 다 마이크론을 늘리고 애플을 줄임."""
    mu, aa = "595112103", "037833100"
    def h(mu_sh, mu_px, aa_sh, aa_px):
        mu_sh, aa_sh = mu_sh * 1e5, aa_sh * 1e5      # 테마 흐름은 백만 달러 단위로 반올림
        return {mu: [mu_sh * mu_px, mu_sh, "MICRON TECHNOLOGY INC", "COM"], aa: [aa_sh * aa_px, aa_sh, "APPLE INC", "COM"],
                config.SPY_CUSIP: [100 * 500.0, 100, "SPDR S&P 500 ETF TR", "ETF"]}
    Q = ["2026-03-31", "2026-06-30", "2026-09-30"]
    H = {Q[0]: {"Berkshire": h(10, 100, 50, 200), "ARK": h(5, 100, 20, 200)},
         Q[1]: {"Berkshire": h(20, 120, 40, 210), "ARK": h(10, 120, 10, 210)},
         Q[2]: {"Berkshire": h(30, 150, 30, 190), "ARK": h(15, 150, 10, 190)}}
    F = {f: {q: {"filed": q} for q in Q} for f in ("Berkshire", "ARK")}
    return Q, H, F


def test_backtest_flows_and_avg_cost():
    Q, H, F = _H()
    cx = us13f.Ctx(Q, H)
    bt = us13f.backtest(cx, F)
    last = bt["rows"][-1]
    th = dict(last["themes"])
    assert th["메모리·스토리지"] > 0 > th["빅테크"]
    assert last["turn"]["Berkshire"]["n"] == 3
    # 매수 상위 종목마다 매수 기관 목록(한글명, 신규/확대, 매수액 USD) — "N곳 매수" 펼치기용
    mu = next(t for t in last["top10"] if t[0] == "MICRON TECHNOLOGY INC")
    assert mu[2] == 2 and mu[3][0] == ["버크셔 해서웨이", "확대", round(10e5 * 150)]
    avg = us13f.avg_cost(cx)
    # 버크셔 마이크론: 10주@100 + 10주@120 + 10주@150 → 평균 123.33
    sh, cost, q0 = avg["MU"]["Berkshire"]
    assert sh == 30e5 and round(cost / sh, 2) == 123.33 and q0 == Q[0]
    us = us13f.build_us(Q, H, F)
    assert us["funds"]["ARK"]["cur"] == Q[2]
    assert us["stocks"]["MU"]["h"]["ARK"]["flow"] == 5e5 * 150


def test_judge_rules():
    v = {"y": "MU", "px": 100, "per": 10, "peg": 0.5, "g": 20}
    assert us13f.judge(v, 98)["j"] == "저평가"
    assert us13f.judge(v, 30)["j"] == "판단 보류"            # 분기말 가격과 3배 차이 → 확인 필요
    assert us13f.judge({**v, "per": None}, 98)["j"] == "판단 보류"
    assert us13f.style_of(1200, 3) == "quant" and us13f.style_of(50, 3) == "long" and us13f.style_of(50, 30) == "short"


def test_korean_particle():
    assert report.ro("메모리·스토리지") == "메모리·스토리지로"
    assert report.ro("2단계 반도체 소부장") == "2단계 반도체 소부장으로"
    assert report.ro("우주·방산") == "우주·방산으로" and report.ro("서울") == "서울로"


def _ks(tmp_path):
    ks = tmp_path / "kstock"
    (ks / "data").mkdir(parents=True)
    (ks / "flows").mkdir()
    pick = {"rank": 1, "code": "298040", "name": "효성중공업", "close": 2200000, "chg": 1.0, "mcap": 200000, "score": 80,
            "frgn5": 10, "orgn5": 5, "opinion": {"avg": 3000000, "upside": 36.4, "n": 5}, "profile": {"sector": "전기"},
            "why": ["a"], "streak": 2, "series": [{"d": "20261218", "f": 1, "i": 2}]}
    (ks / "data" / "20261218.json").write_text(json.dumps(
        {"date": "20261218", "markets": {"KOSPI": {"close": 1, "picks": [pick]}}}), encoding="utf-8")
    hist = {"updated": "20261218", "d": {"298040": [["20261217", 100, 50], ["20261218", 200, -20]],
                                         "005930": [["20261217", -300, 100], ["20261218", -100, 50]],
                                         "999999": [["20261218", 1, 1]]}}
    (ks / "flows" / "history.json").write_text(json.dumps(hist), encoding="utf-8")
    return ks


def test_build_kr_adds_mapped_large_caps_and_archives(tmp_path):
    ks = _ks(tmp_path)
    kr = korea.build_kr(ks)
    by = {s["code"]: s for s in kr["stocks"]}
    assert set(by) == {"298040", "005930"}                      # 분류표에 없는 999999는 제외
    assert by["298040"]["up"] == 36.4 and by["298040"]["nd"] == 2
    assert by["298040"]["f20"] is None and by["298040"]["f120"] is None   # 이력 2일뿐 → 20일 이상은 데이터 없음
    assert by["005930"]["flow_only"] and by["005930"]["theme"] == "반도체 대형" and by["005930"]["f5"] is None
    assert kr["nd"] == 2 and [x["ok"] for x in kr["periods"]] == [False] * 4
    tr = korea.kr_trend(kr)
    assert tr["themes"]["전력기기·전선"] == [150, 330]
    assert korea.archive_flows(ks, tmp_path) == 1
    assert korea.archive_flows(ks, tmp_path) == 0               # 같은 내용이면 다시 쓰지 않음
    rows = korea.archive_picks(ks, tmp_path)
    assert len(rows) == 1 and len(korea.archive_picks(ks, tmp_path)) == 1


def test_periods_5_20_60_120_and_state(tmp_path):
    ks = _ks(tmp_path)
    days = [f"d{i:03d}" for i in range(130)]
    # 120일 동안 매일 +1(외국인), 마지막 5일은 -10 → 20·60일은 순매수, 5일 순매도 = 이탈 중
    fs = [[d, 1.0, 0.0] for d in days[:-5]] + [[d, -10.0, 0.0] for d in days[-5:]]
    hist = {"updated": "d129", "d": {"298040": fs, "005930": [[d, 0.0, 1.0] for d in days[-70:]]}}
    (ks / "flows" / "history.json").write_text(json.dumps(hist), encoding="utf-8")
    kr = korea.build_kr(ks)
    by = {s["code"]: s for s in kr["stocks"]}
    h = by["298040"]
    assert (h["f5"], h["f20"], h["f60"], h["f120"]) == (-50, -35, 5, 65) and h["state"] == "out"
    assert by["005930"]["i60"] == 60 and by["005930"]["i120"] is None and by["005930"]["state"] == "in"
    assert kr["nd"] == 130 and all(x["ok"] for x in kr["periods"]) and "반기" in kr["periods"][3]["note"]
    fl = korea.flow_state
    assert fl(10, 5, -30) == "start"          # 60일 순매도였는데 5일 순매수
    assert fl(50, 60, 120) == "start"         # 5일 하루 평균 10 ≥ 60일 하루 평균 2의 2배
    assert fl(5, 20, 120) == "in"
    assert fl(-5, -20, -60) == "sell" and fl(None, 1, 1) is None and fl(5, None, None) is None


def test_bt_kr_excess_vs_index():
    picks = [{"date": "20261201", "market": "KOSPI", "code": "A", "rank": "1"}]
    days = [f"202612{d:02d}" for d in range(1, 13)]
    idx = {"KOSPI": {d: 100.0 for d in days}}
    cl = {"A": {d: 100.0 + i for i, d in enumerate(days)}}
    out = korea.bt_kr(picks, cl, idx)
    assert out["n"][1]["excess"] == 1.0 and out["n"][10]["win"] == 100


def test_summary_record_and_message(tmp_path):
    Q, H, F = _H()
    us = us13f.build_us(Q, H, F)
    kr = korea.build_kr(_ks(tmp_path))
    s = report.summarize(date(2026, 12, 19), us, kr, [("Berkshire", "2026Q3")])
    assert s["us"]["in"][0]["theme"] == "메모리·스토리지"
    mu = next(x for x in s["us"]["leaders"] if x["t"] == "MU")
    assert len(mu["who"]) == mu["buyers"] == 2 and mu["who"][0][:2] == ["버크셔 해서웨이", "확대"]
    assert s["us"]["conclusion"].startswith("돈이 지금 1단계 빅테크에서 빠져 2단계 메모리·스토리지")
    report.write_report(s, tmp_path)
    idx = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert idx[0]["date"] == "2026-12-19" and (tmp_path / "2026-12-19.md").exists()

    rows = report.add_signals([], s)
    assert {r["market"] for r in rows} == {"US", "KR"}
    px = {"MU": [["20261218", 100], ["20261221", 100], ["20270115", 110], ["20270320", 120]],
          "SPY": [["20261221", 500], ["20270115", 505], ["20270320", 510]],
          "298040.KS": [["20261221", 10], ["20270115", 9]], "^KS11": [["20261221", 100], ["20270115", 100]]}
    assert report.evaluate(rows, date(2027, 1, 10), lambda s_: px.get(s_, [])) == 0      # 아직 4주 안 됨
    n = report.evaluate(rows, date(2027, 1, 20), lambda s_: px.get(s_, []))
    us1 = next(r for r in rows if r["market"] == "US" and r["rank"] == 1)
    assert n >= 1 and us1["ret4w"] == 10.0 and us1["ex4w"] == 9.0
    p = tmp_path / "rec.csv"
    report.write_record(rows, p)
    back = report.read_record(p)
    assert back[0]["date"] == "2026-12-19" and report.record_summary(back)["stat"]["US"][4]["n"] == 1
    mat = report.matured_this_week(back, date(2027, 1, 20))
    msg = notify.message(s, mat)
    assert "🆕 13F 새 공시: 버크셔 해서웨이" in msg and "🇺🇸 돈이 지금" in msg and "4주 +10.0%" in msg
    assert "투자 권유가 아닙니다" in msg


def test_kr_daily_snapshot_changes_and_prune(tmp_path):
    from datetime import date
    from moneyflow import krdaily
    st = lambda code, state, f5: {"code": code, "name": "N" + code, "mkt": "KOSPI", "stage": 2, "theme": "T",
                                  "state": state, "f5": f5, "i5": 0.0, "f20": 1.0, "i20": 1.0,
                                  "f60": None, "i60": None, "f120": None, "i120": None}
    krdaily.save_day({"fs_updated": "20261217", "stocks": [st("A", "out", -1), st("B", "in", 1), st("C", "start", 1)]}, tmp_path)
    kr = {"fs_updated": "20261218", "stocks": [st("A", "start", 5), st("B", "out", -2), st("C", "in", 1),
                                               {**st("D", "", 0), "stage": 0}]}
    assert krdaily.save_day(kr, tmp_path) and not krdaily.save_day(kr, tmp_path)   # 같은 내용이면 다시 쓰지 않음
    assert krdaily.has_day("20261218", tmp_path)
    sm = krdaily.summary(tmp_path)
    d = sm["days"][0]
    assert d["d"] == "20261218" and d["n"] == {"start": 1, "in": 1, "out": 1, "sell": 0}
    assert [x[0] for x in d["new_in"]] == ["A"] and [x[0] for x in d["new_out"]] == ["B"]   # D(미분류)는 기록 안 함
    assert sm["days"][1]["new_in"] == [] and "새로 유입 시작 1종목" in krdaily.message(d, "L")
    assert krdaily.message({**d, "new_in": [], "new_out": []}, "L") is None     # 바뀐 종목 없으면 보내지 않음
    # 1년 보관: 2027-12-18 기준 → 20261217 행 삭제, 20261218은 남음
    (tmp_path / "kr_picks.csv").write_text("date,market\n20261217,KOSPI\n20261218,KOSPI\n", encoding="utf-8")
    assert korea.prune_old(date(2027, 12, 18), tmp_path) == 3 + 1
    assert not krdaily.has_day("20261217", tmp_path) and krdaily.has_day("20261218", tmp_path)
    assert korea.prune_old(date(2028, 12, 31), tmp_path) == 3 + 1 and not list((tmp_path / "kr_daily").glob("*.csv"))


def test_kr_day_page_snapshots_keep_10(tmp_path):
    from moneyflow import krdaily
    for i in range(12):
        left = krdaily.save_page({"fs_updated": f"202612{i + 1:02d}", "stocks": []}, {}, tmp_path)
    assert left == [f"202612{i:02d}" for i in range(12, 2, -1)] and len(list((tmp_path / "kr_days").glob("*.json"))) == 10


def test_set_closes_uses_latest_price_not_pick_day():
    kr = {"stocks": [{"code": "A", "close": 100.0, "chg": 1.0, "date": "20261209"}, {"code": "B", "close": 5.0}]}
    assert korea.set_closes(kr, {"A": [["20261221", 0, 0, 0, 110.0, 1], ["20261222", 0, 0, 0, 121.0, 1]]}) == 1
    a, b = kr["stocks"]
    assert (a["close"], a["close_d"], a["chg"]) == (121.0, "20261222", 10.0) and b["close"] == 5.0


def test_us_shown_keys_and_daily_price_refresh():
    from moneyflow import us13f, market
    h = lambda fl: {"flow": fl, "sh": 1, "shp": 1, "v": 1}
    us = {"funds": {"A": {"style": "long"}, "B": {"style": "quant"}},
          "stocks": {f"S{i}": {"h": {"A": h(i - 15)}, "stage": 0, "etf": False, "t": None, "name": f"N{i}"} for i in range(30)}}
    us["stocks"]["S29"]["h"]["B"] = h(-1000)
    sh = us13f.shown_keys(us)
    assert "S29" in sh and "S0" in sh and "S12" not in sh       # 매수 상위·매도 상위만
    assert market._norm2("UNION PAC CORP") == market._norm2("Union Pacific Corp")
    s = {"val": {"y": "X", "px": 100.0, "d": "2026-12-21", "per": 20.0, "peg": 1.0, "g": 20.0}, "p930": 90.0}
    us2 = {"stocks": {"X": s}}
    assert us13f.refresh_px(us2, {"X": (110.0, "2026-12-22")}) == 1
    assert (s["val"]["px"], s["val"]["d"], s["val"]["per"], s["val"]["peg"]) == (110.0, "2026-12-22", 22.0, 1.1)
