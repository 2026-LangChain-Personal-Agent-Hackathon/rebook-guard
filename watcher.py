"""
RebookGuard 백그라운드 상시 감시 워처 (브라우저 없이 터미널/서버에서 실행)
사용법:
    python watcher.py --interval 300
"""

import argparse
import time
from datetime import datetime

from dotenv import load_dotenv

from agent.core import evaluate_event
from services.email_service import (
    fetch_gmail_price_alerts,
    is_gmail_configured,
    send_proactive_alert_email,
)

load_dotenv()


def run_watcher(interval_sec: int) -> None:
    if not is_gmail_configured():
        print("[오류] .env에 GMAIL_USER와 GMAIL_APP_PASSWORD를 먼저 설정해 주세요.")
        return

    print(f"🛡️ RebookGuard 백그라운드 워처 시작 (감시 주기: {interval_sec}초)")
    seen_ids: set[str] = set()

    # 초기 기존 메일은 이미 본 것으로 등록
    try:
        initial = fetch_gmail_price_alerts(limit=10)
        for evt in initial:
            seen_ids.add(evt["event_id"])
        print(f"[초기화] 기존 알림 메일 {len(seen_ids)}건 등록 완료. 새 메일 대기 중...")
    except Exception as e:
        print(f"[초기화 오류] {e}")

    while True:
        time.sleep(interval_sec)
        now = datetime.now().strftime("%H:%M:%S")
        try:
            fetched = fetch_gmail_price_alerts(limit=5)
            new_events = [e for e in fetched if e["event_id"] not in seen_ids]
            if not new_events:
                print(f"[{now}] 새 가격 알림 없음 (침묵 유지)")
                continue

            for evt in new_events:
                seen_ids.add(evt["event_id"])
                print(f"[{now}] 📩 새 메일 감지: {evt['raw_email_subject']}")
                trace = evaluate_event(evt, use_live_llm=True)
                res = trace["result"]
                decision = res.get("decision", "SILENCE")
                print(f"   → 판단: {decision} | {res.get('summary', '')}")

                if decision == "PROPOSE_SWITCH":
                    send_proactive_alert_email(
                        summary=res.get("summary", ""),
                        reasoning=res.get("reasoning", ""),
                        net_gain_krw=int(res.get("net_gain_krw", 0)),
                        booking_url=res.get("booking_url", evt["offer"]["booking_url"]),
                    )
                    print("   → 📬 사용자 Gmail로 갈아타기 알림 발송 완료!")
        except KeyboardInterrupt:
            print("\n워처를 종료합니다.")
            break
        except Exception as e:
            print(f"[{now}] [오류] {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RebookGuard Headless Background Watcher")
    parser.add_argument("--interval", type=int, default=300, help="Gmail 감시 주기(초), 기본 300초(5분)")
    args = parser.parse_args()
    run_watcher(args.interval)
