"""Optional local IMAP reader. Never sends mail or writes to the Git repository."""

import argparse
from datetime import datetime
from time import sleep
from zoneinfo import ZoneInfo

from backend.mail import sync_mail
from backend.main import read, save
from backend.pipeline import check_deadlines
from services.email_service import is_gmail_configured, send_proactive_alert_email


def run_once():
    if not is_gmail_configured():
        raise RuntimeError("Configure GMAIL_USER and GMAIL_APP_PASSWORD in .env first.")
    state = read()
    if state["engine"] != "live":
        raise RuntimeError("Select Gemini in the application before starting IMAP.")
    before_ids = {p["id"] for p in state.get("proposals", [])}
    check_deadlines(state, datetime.now(ZoneInfo("Asia/Seoul")))
    sync_mail(state)
    save(state, state["version"])

    for p in state.get("proposals", []):
        if p["id"] not in before_ids and p.get("status") == "PROPOSED":
            send_proactive_alert_email(
                summary=f"{p['old'].get('title', '예약')} 갈아타기 기회 (+{p.get('gain', 0):,}원)",
                reasoning=p.get("reason", ""),
                net_gain_krw=int(p.get("gain", 0)),
                booking_url=p.get("offer", {}).get("source", "http://127.0.0.1:8501"),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Read Gmail booking alerts using Gemini and update local SQLite."
    )
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=int, default=300)
    args = parser.parse_args()
    while True:
        try:
            run_once()
        except Exception as exc:
            if args.once:
                raise
            print("Mailbox sync deferred:", type(exc).__name__)
        if args.once:
            break
        sleep(max(30, args.interval))
