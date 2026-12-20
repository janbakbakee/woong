"""한·미 자금 흐름 지도 (주 1회 자동 갱신).

미국: SEC 13F(유명 기관 20곳)·Form 4·XBRL EPS + Yahoo 시세
한국: kstock이 매일 저장하는 외국인·기관 수급(docs/kstock/flows, data)
결과: docs/moneyflow/ (대시보드 + 주간 기록), docs/data/moneyflow_record.csv (신호 기록장)
"""
