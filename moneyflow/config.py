"""경로·추적 기관·공통 상수."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs" / "moneyflow"          # 대시보드(index.html)와 화면용 JSON
DATA = DOCS / "data"                        # 영구 보관 원자료 (13F 보유, 한국 수급, 한국 추천 기록)
REPORTS = DOCS / "reports"                  # 주간 기록 YYYY-MM-DD.json / .md + index.json
RECORD_CSV = ROOT / "docs" / "data" / "moneyflow_record.csv"   # 신호 기록장 (4주·13주 뒤 결과 자동 기입)
KSTOCK = ROOT / "docs" / "kstock"           # kstock이 매일 쌓는 국장 데이터

# SEC는 자동 요청에 연락처가 든 User-Agent를 요구한다. 저장소 변수 SEC_USER_AGENT로 바꿀 수 있다.
SEC_UA = os.environ.get("SEC_USER_AGENT") or "woong-moneyflow research contact@example.com"
YAHOO_UA = "Mozilla/5.0"

# 추적 기관 20곳 (이름: (CIK, 한글명)). 퍼싱스퀘어는 최근 13F가 2026-03, 사이언은 공시 중단이라 제외.
FUNDS = {
    "Berkshire": (1067983, "버크셔 해서웨이"), "Baupost": (1061768, "바우포스트"),
    "Himalaya": (1709323, "히말라야(리루)"), "Akre": (1112520, "아크레"),
    "Fundsmith": (1569205, "펀드스미스"), "Duquesne": (1536411, "듀케인(드러켄밀러)"),
    "Appaloosa": (1656456, "애팔루사(테퍼)"), "ThirdPoint": (1040273, "서드포인트"),
    "Elliott": (1791786, "엘리엇"), "TigerGlobal": (1167483, "타이거 글로벌"),
    "Coatue": (1135730, "코튜"), "Viking": (1103804, "바이킹"),
    "LonePine": (1061165, "론파인"), "D1": (1747057, "D1 캐피털"),
    "ARK": (1697748, "ARK(캐시 우드)"), "Soros": (1029160, "소로스 펀드"),
    "Bridgewater": (1350694, "브리지워터"), "Renaissance": (1037389, "르네상스"),
    "Citadel": (1423053, "시타델"), "TwoSigma": (1179392, "투시그마"),
}
FIRST_QUARTER = "2024-06-30"    # 평균단가 누적 시작 분기

# 스타일 분류: 종목 900개 이상이면 퀀트·대형 분산, 아니면 최근 8분기 회전율 중앙값으로
STYLE_QUANT_N = 900
STYLE_LONG_MAX = 5.0
STYLE_MID_MAX = 20.0

# 미국 시세 티커 보정 (13F 이름 매핑 키 → Yahoo 티커, None은 비상장)
# 스페이스X는 2026-06 나스닥 상장(SPCX), SK하이닉스는 2026-07 나스닥 ADR(SKHY). 13F는 이 ADR 보유라 달러 가격으로 맞춘다.
YAHOO_FIX = {"BRK.B": "BRK-B", "METTLER": "MTD", "SPACEX": "SPCX", "SKHYNIX": "SKHY"}
SPY_CUSIP = "78462F103"
# 신호 기록장 수익률 계산용 시세 티커 (13F 키가 미국 상장 티커가 아닌 경우)
PRICE_SYM = {"SKHYNIX": "000660.KS"}


def site_url() -> str:
    repo = os.environ.get("GITHUB_REPOSITORY", "janbakbakee/woong")
    owner, name = repo.split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}"
