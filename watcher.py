"""IMAP reader with opt-in notification delivery."""

import argparse
from datetime import datetime
from time import sleep
from zoneinfo import ZoneInfo

from backend.mail import sync_mail
from backend.main import read, save
from backend.pipeline import check_deadlines
from services.email_service import is_gmail_configured, send_proactive_alert_email


def run_once(*, notify=False):
    if not is_gmail_configured():
        raise RuntimeError("Configure GMAIL_USER and GMAIL_APP_PASSWORD in .env first.")
    state = read()
    if state["engine"] != "live":
        raise RuntimeError("Select Gemini in the application before starting IMAP.")
    state["clock"] = "real"
    before_ids = {p["id"] for p in state.get("proposals", [])}
    check_deadlines(state, datetime.now(ZoneInfo("Asia/Seoul")))
    scope = state.get("watchIds")
    if scope is None and "monitor" in state:
        monitor = state.get("monitor") or {}
        scope = monitor.get("bookingIds", []) if monitor.get("active") and monitor.get("mode") == "live" else []
    if scope is None:
        sync_mail(state)
    elif scope:
        sync_mail(state, booking_ids=set(scope), include_confirmations=False)
    save(state, state["version"])

    if not notify:
        return
    for p in state.get("proposals", []):
        if scope is not None and p["old"]["id"] not in scope:
            continue
        if p["id"] not in before_ids and p.get("status") == "PROPOSED":
            import os

            send_proactive_alert_email(
                summary=f"{p['old'].get('title', '예약')} 갈아타기 기회 (+{p.get('gain', 0):,}원)",
                reasoning=p.get("reason", ""),
                net_gain_krw=int(p.get("gain", 0)),
                booking_url=os.getenv("REBOOK_APP_URL", "http://127.0.0.1:8765"),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Read Gmail booking alerts using Gemini and update local SQLite."
    )
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=int, default=300)
    parser.add_argument(
        "--notify", action="store_true", help="새 제안을 등록된 주소로 발송"
    )
    args = parser.parse_args()
    while True:
        try:
            run_once(notify=args.notify)
        except Exception as exc:
            if args.once:
                raise
            print("Mailbox sync deferred:", type(exc).__name__)
        if args.once:
            break
        sleep(max(30, args.interval))
