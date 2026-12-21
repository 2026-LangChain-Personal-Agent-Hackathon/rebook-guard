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


def append(mail, folder, subject, body, *, fixture=False):
    message = EmailMessage()
    message["From"] = "RebookGuard IMAP TEST <fixture@trip.com>" if fixture else os.environ["GMAIL_USER"]
    message["To"] = os.environ["GMAIL_USER"]
    message["Date"] = formatdate(localtime=True)
    message["Subject"] = subject
    message["Message-ID"] = f"<{uuid4().hex}@rebookguard.example>"
    message.set_content(body)
    check_reply(mail.append(folder, None, None, message.as_bytes()), "APPEND")


def run():
    folder = "RebookGuard-Test-" + uuid4().hex[:10]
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
        check_reply(mail.create(folder), "CREATE")
        append(mail, folder, "RebookGuard TEST booking confirmation", confirmation)
        append(mail, folder, "RebookGuard TEST price alert", price)
        print(f"Synthetic messages in {folder}", flush=True)

    state = seed()
    state["bookings"] = []
    state["engine"] = "live"
    report = {"mailbox": folder, "mode": "real_imap_gemini", "checks": {}}
    try:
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
        sync_mail(state)
        report["checks"]["duplicate_suppressed"] = (
            len(state["history"]) == history_count
        )

        from backend.followup import confirm_receipt
        from backend.main import Receipt
        from backend.mail import check_cancellation
        pid = proposal["id"]
        act(state, pid, "approve")
        confirm_receipt(state, pid, Receipt(number="TEST-NEW-9900", total=660000, terms_checked=True))
        act(state, pid, "request")

        def put_notice(body):
            with imaplib.IMAP4_SSL("imap.gmail.com", timeout=25) as conn:
                conn.login(os.environ["GMAIL_USER"], os.environ["GMAIL_APP_PASSWORD"])
                append(conn, folder, "RebookGuard TEST Booking cancellation confirmed", body, fixture=True)

        put_notice(f"Booking {booking_id} is active. Your taxi booking has been cancelled.")
        report["checks"]["partial_blocked"] = not check_cancellation(state, pid, mailbox=folder)
        put_notice(f"Booking {booking_id} has been cancelled. Refund pending.")
        report["checks"]["full_verified"] = check_cancellation(state, pid, mailbox=folder)
        assert proposal.get("cancellationProof", {}).get("geminiVerified"), proposal.get("cancelCheckMessage")
        act(state, pid, "refund", refund_amount=800000)
        report["checks"]["shortfall"] = proposal["gain"] == 140000 and proposal["expectedGain"] == 180000

        report["checks"]["actual_target_used_in_draft"] = booking_id in proposal.get(
            "draft", ""
        ) and "AUTO_MATCH" not in proposal.get("draft", "")
        report["checks"]["simulated_completion"] = (
            proposal["status"] == "COMPLETED"
            and state["bookings"][0]["total"] == 660000
        )
        assert all(report["checks"].values()), "One or more integrated checks failed"
        print("Gmail + Gemini integration OK", flush=True)
    finally:
        report["history"] = state["history"]
        target = ROOT / "local" / "evaluation" / "gmail" / (folder + ".json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report["checks"], ensure_ascii=False), flush=True)
        print(f"Report: {target.name}", flush=True)


if __name__ == "__main__":
    run()
