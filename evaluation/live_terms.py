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
        base = price.replace("별도 추가 비용 없음.", "")
        for name, clause in [
            ("onsite", "현장 필수 결제 · 시설 이용료 1인 1박당 15,000원 별도"),
            ("conflict", "특가 약관 · 결제 즉시 전액 환불 불가"),
            ("unclear", "현장 필수 결제 · 시설 이용료 별도"),
        ]:
            append(
                mail,
                folder,
                "RebookGuard TEST price alert " + name,
                base + "\n" + clause,
            )
    print(folder, flush=True)
    verify(folder, booking_id)


def verify(folder, booking_id):
    import re

    assert re.fullmatch("RebookGuard-Test-[a-f0-9]{10}", folder)
    os.environ["GMAIL_MAILBOX"] = folder
    state = seed()
    state.update(engine="live", bookings=[])
    sync_mail(state)
    if any(h.get("error") == "GoogleRateLimitError" for h in state["history"]):
        from time import sleep
        sleep(60)
        sync_mail(state)
    checks = {
        "registered": any(b["id"] == booking_id for b in state["bookings"]),
        "no_proposal": not state["proposals"],
    }
    for name in ("onsite", "conflict", "unclear"):
        entry = next(
            (
                h
                for h in state["history"]
                if name in h.get("offer", {}).get("source", "")
            ),
            {},
        )
        checks[name] = (
            bool(entry.get("terms"))
            and entry["action"] == ("SILENCE" if name == "onsite" else "HOLD")
            and entry["gain"] == (90000 if name == "onsite" else None)
        )
    path = (
        ROOT
        / "local/evaluation/gmail"
        / (folder + "-" + uuid4().hex[:6] + "-terms.json")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"checks": checks, "history": state["history"]},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )
    print(path.name, checks)
    assert all(checks.values())


if __name__ == "__main__":
    run()
