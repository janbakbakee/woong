"""텔레그램(또는 ntfy) 주간 요약. GitHub Secrets의 TELEGRAM_BOT_TOKEN·TELEGRAM_CHAT_ID를 COT·국장 알림과 같이 쓴다.

    python -m moneyflow.notify                 # 최신 주간 기록 전송
    python -m moneyflow.notify --failure URL   # 실패 알림
    python -m moneyflow.notify --daily         # 한국 일일: 상태가 바뀐 종목이 있을 때만 전송
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date

import requests

from . import config, korea, krdaily, report

log = logging.getLogger("moneyflow.notify")


def _d(x: str | None) -> str:
    return f"{x[:4]}-{x[4:6]}-{x[6:]}" if x and len(x) == 8 else (x or "데이터 없음")


def _st(t: dict) -> str:
    """테마 흐름 단계 (5·20·60일 비교). 없으면 빈 문자열."""
    return f" [{korea.STATE[t['state']]}]" if t.get("state") else ""


def message(s: dict, matured: list[dict] | None = None) -> str:
    u, k = s["us"], s["kr"]
    link = f"{config.site_url()}/moneyflow/"
    L = [f"🧭 돈의 흐름 주간 — {s['date']} ({s['week'][-3:]})", ""]
    if s.get("new13f"):
        names = ", ".join(x["fund"] for x in s["new13f"][:5])
        more = f" 외 {len(s['new13f']) - 5}곳" if len(s["new13f"]) > 5 else ""
        L += [f"🆕 13F 새 공시: {names}{more} ({s['new13f'][0]['q']})", ""]
    L += [f"🇺🇸 {u['conclusion']}", f"   13F {u['q']} 보유 · 기관 {u['funds']}곳"]
    L += [f"   {i}. {t['theme']} {report.money_us(t['flow'])} · {', '.join(t['lead'])}" for i, t in enumerate(u["in"], 1)]
    L += ["", f"🇰🇷 {k['conclusion']}", f"   외국인+기관 20거래일 · 기준 {_d(k['date'])}"]
    L += [f"   {i}. {t['theme']} {report.money_kr(t['flow'])}{_st(t)} · {', '.join(t['lead'])}" for i, t in enumerate(k["in"], 1)]
    if matured:
        L += ["", "📒 신호 결과 (1순위 테마, 동일 비중)"]
        for r in matured:
            wk = r["wk"]
            L.append(f"   {r['date']} {r['market']} {r['theme']}: {wk}주 {float(r[f'ret{wk}w']):+.1f}% "
                     f"(벤치마크 대비 {float(r[f'ex{wk}w']):+.1f}%p)")
    L += ["", f"🔗 {link}", "데이터 해석이며 투자 권유가 아닙니다. 13F는 45일 늦은 롱 포지션 공시입니다."]
    return "\n".join(L)


def send(text: str) -> bool:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    sent = False
    if token and chat:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20,
                          json={"chat_id": chat, "text": text, "disable_web_page_preview": True})
        r.raise_for_status()
        sent = True
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        title, _, body = text.partition("\n")
        requests.post("https://ntfy.sh/", timeout=20, json={"topic": topic, "title": title, "message": body.strip(),
                                                           "click": f"{config.site_url()}/moneyflow/"}).raise_for_status()
        sent = True
    return sent


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--failure", metavar="RUN_URL")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--daily", action="store_true")
    a = ap.parse_args(argv)
    if a.failure:
        what = "한국 수급 일일 업데이트" if a.daily else "돈의 흐름 주간 리포트 생성"
        text = f"⚠️ {what} 실패\n지난 데이터는 그대로 두었습니다. 실행 로그를 확인해 주세요.\n🔗 {a.failure}"
    elif a.daily:
        p = config.DOCS / "kr_daily.json"
        days = json.loads(p.read_text(encoding="utf-8"))["days"] if p.exists() else []
        text = krdaily.message(days[0], f"{config.site_url()}/moneyflow/#hist") if days else None
        if not text:
            log.info("상태가 바뀐 종목이 없어 보내지 않습니다")
            return 0
    else:
        idx = json.loads((config.REPORTS / "index.json").read_text(encoding="utf-8"))
        s = json.loads((config.REPORTS / f"{idx[0]['date']}.json").read_text(encoding="utf-8"))
        text = message(s, report.matured_this_week(report.read_record(), date.fromisoformat(s["date"])))
    if a.dry_run:
        print(text)
        return 0
    if not send(text):
        log.warning("TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID(또는 NTFY_TOPIC)가 없어 전송하지 않았습니다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
