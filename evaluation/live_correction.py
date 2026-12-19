"""End-to-end Gmail IMAP + Gemini integration with a dedicated synthetic mailbox."""

import imaplib
import json
import os
from email.message import EmailMessage
from email.utils import formatdate
from uuid import uuid4

from dotenv import load_dotenv

from backend.domain import ROOT, seed
from backend.mail import sync_mail
from backend.pipeline import act

load_dotenv(ROOT / ".env")


def check_reply(response, operation):
    if response[0] != "OK":
        raise RuntimeError(f"Gmail IMAP {operation} failed")


def append(mail, folder, subject, body):
    message = EmailMessage()
    message["From"] = os.environ["GMAIL_USER"]
    message["To"] = os.environ["GMAIL_USER"]
    message["Date"] = formatdate(localtime=True)
    message["Subject"] = subject
    message["Message-ID"] = f"<{uuid4().hex}@rebookguard.example>"
    message.set_content(body)
    check_reply(mail.append(folder, None, None, message.as_bytes()), "APPEND")


def run(existing=None):
    folder = existing or "RebookGuard-Test-" + uuid4().hex[:10]
    os.environ["GMAIL_MAILBOX"] = folder
    booking_id = "RG-IMAP-" + uuid4().hex[:8]
    context = """숙소명: 리북가드 도쿄 테스트 호텔
예약처: Trip.com
객실명: 스탠다드 더블룸
체크인: 2027-01-15
체크아웃: 2027-01-18
인원: 성인 2명
조식 포함. 세금 포함. 별도 추가 비용 없음.
무료 취소 종료 시각: 2027-01-13 23:59:00 JST (+09:00).
"""
    confirmation = (
        context
        + f"기존 예약 번호: {booking_id}. 예약 총액: 840,000원(KRW). "
        + "무료 취소 종료 후 취소 수수료 총 280,000원."
    )
    price = (
        context
        + "신규 특가 총액: 660,000원(KRW). "
        + "무료 취소 종료 후 취소 수수료 총 660,000원."
    )

    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=25) as mail:
        mail.login(os.environ["GMAIL_USER"], os.environ["GMAIL_APP_PASSWORD"])
        print("Gmail IMAP login OK", flush=True)
        if existing:
            import re

            from services.email_service import fetch_gmail_booking_confirmations

            assert re.fullmatch("RebookGuard-Test-[0-9a-f]{10}", existing)
            booking_id = re.search(
                "RG-IMAP-[0-9a-f]{8}", fetch_gmail_booking_confirmations()[0]["body"]
            )[0]
        else:
            check_reply(mail.create(folder), "CREATE")
            append(mail, folder, "RebookGuard TEST booking confirmation", confirmation)
            append(mail, folder, "RebookGuard TEST price alert", price)
        print(f"Synthetic messages in {folder}", flush=True)

    state = seed()
    state["bookings"] = []
    state["engine"] = "live"
    report = {"mailbox": folder, "mode": "real_imap_gemini", "checks": {}}
    try:
        from time import sleep
        from unittest.mock import patch

        from backend.mail import fetch_gmail_price_alerts

        alerts = fetch_gmail_price_alerts()
        original = [a for a in alerts if "correction" not in a["raw_email_subject"]]
        with patch("backend.mail.fetch_gmail_price_alerts", return_value=original):
            sync_mail(state)
            if not state["proposals"]:
                sleep(6)
                sync_mail(state)
        report["checks"]["booking_registered"] = any(
            b["id"] == booking_id for b in state["bookings"]
        )
        report["checks"]["proposal_created"] = len(state["proposals"]) == 1
        assert all(report["checks"].values()), "Booking extraction or matching failed"
        proposal = state["proposals"][0]
        report["checks"]["correct_booking_id"] = proposal["old"]["id"] == booking_id
        report["checks"]["correct_price_and_gain"] = (
            proposal["offer"]["total"] == 660000 and proposal["gain"] == 180000
        )
        decision = next(h for h in state["history"] if h["action"] == "PROPOSE_SWITCH")
        report["checks"]["live_tool_calls"] = len(
            {t["tool"] for t in decision["trace"]}
        ) >= 5 and not decision.get("error")
        history_count = len(state["history"])
        with patch("backend.mail.fetch_gmail_price_alerts", return_value=original):
            sync_mail(state)
        report["checks"]["duplicate_suppressed"] = (
            len(state["history"]) == history_count
        )

        act(state, proposal["id"], "approve")
        with imaplib.IMAP4_SSL("imap.gmail.com", timeout=25) as mail:
            mail.login(os.environ["GMAIL_USER"], os.environ["GMAIL_APP_PASSWORD"])
            if len(original) == len(alerts):
                append(
                    mail,
                    folder,
                    "RebookGuard TEST price correction",
                    price.replace("660,000", "810,000"),
                )
        sync_mail(state)
        if state["history"][0].get("error"):
            sleep(8)
            sync_mail(state)
        report["checks"]["withdrawn"] = proposal["status"] == "WITHDRAWN"
        report["checks"]["corrected_amount"] = any(
            h.get("correction")
            and h.get("offer", {}).get("total") == 810000
            and h["action"] == "SILENCE"
            for h in state["history"]
        )
        try:
            act(state, proposal["id"], "confirm")
        except ValueError:
            report["checks"]["blocked"] = True
        else:
            report["checks"]["blocked"] = False
        assert all(report["checks"].values())
    finally:
        target = (
            ROOT
            / "local/evaluation/gmail"
            / (folder + "-" + uuid4().hex[:6] + "-correction.json")
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                dict(report, history=state["history"]), ensure_ascii=False, indent=2
            ),
            encoding="utf8",
        )
        print(target.name, report["checks"])


if __name__ == "__main__":
    run()
