import email
import imaplib
import os
import smtplib
from email.header import decode_header
from email.mime.text import MIMEText
from typing import Any


def _decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for text, charset in parts:
        if isinstance(text, bytes):
            decoded.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(str(text))
    return "".join(decoded)


def is_gmail_configured() -> bool:
    user = os.getenv("GMAIL_USER", "").strip()
    pw = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    return bool(user and pw and pw != "your_16_char_gmail_app_password")


def send_real_email(to_addr: str, subject: str, body: str) -> dict[str, Any]:
    """Gmail SMTP를 통해 실제 취소 요청 메일을 발송합니다."""
    user = os.getenv("GMAIL_USER", "").strip()
    pw = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    if not is_gmail_configured():
        return {"sent": False, "mode": "mock_outbox", "reason": "GMAIL_USER / GMAIL_APP_PASSWORD 미설정"}

    # 안전장치: CANCEL_RECIPIENT_EMAIL이 설정되어 있으면 테스트를 위해 본인 메일로 발송
    actual_to = os.getenv("CANCEL_RECIPIENT_EMAIL", "").strip() or to_addr

    msg = MIMEText(body, _charset="utf-8")
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = actual_to

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
        server.login(user, pw)
        server.sendmail(user, [actual_to], msg.as_string())

    return {"sent": True, "mode": "real_gmail_smtp", "to": actual_to}


def send_proactive_alert_email(summary: str, reasoning: str, net_gain_krw: int, booking_url: str) -> dict[str, Any]:
    """갈아타기 이득(PROPOSE_SWITCH) 포착 시 사용자 본인 메일(휴대폰 푸시)로 요약 알림을 발송합니다."""
    if not is_gmail_configured():
        return {"sent": False, "mode": "mock"}

    user = os.getenv("GMAIL_USER", "").strip()
    subject = f"[RebookGuard 알림] +{net_gain_krw:,}원 갈아타기 기회 포착! (승인 대기)"
    body = (
        f"RebookGuard가 새로운 가격 역전 기회를 포착했습니다.\n\n"
        f"■ 요약: {summary}\n"
        f"■ 예상 순이익 (취소 수수료 반영): +{net_gain_krw:,}원\n"
        f"■ 판단 근거:\n{reasoning}\n\n"
        f"■ 신규 특가 예약 화면:\n{booking_url}\n\n"
        f"※ 실제 취소 메일 발송은 사용자 승인 전까지 실행되지 않습니다.\n"
        f"RebookGuard 대시보드(http://localhost:8501)에서 [승인] 또는 [거절]을 선택해 주세요."
    )
    return send_real_email(user, subject, body)


def fetch_gmail_price_alerts(limit: int = 5) -> list[dict[str, Any]]:
    """Gmail 받은편지함(IMAP)에서 최근 가격 알림/여행 특가 메일을 가져와 이벤트 형식으로 변환합니다."""
    if not is_gmail_configured():
        raise ValueError("GMAIL_USER와 GMAIL_APP_PASSWORD를 .env에 먼저 설정해 주세요.")

    user = os.getenv("GMAIL_USER", "").strip()
    pw = os.getenv("GMAIL_APP_PASSWORD", "").strip()

    alerts: list[dict[str, Any]] = []
    with imaplib.IMAP4_SSL("imap.gmail.com") as mail:
        mail.login(user, pw)
        mail.select("INBOX")

        # 최근 메일 검색 (전체 중 최신 30통에서 키워드 필터링)
        status, data = mail.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return []

        msg_ids = data[0].split()[-30:]
        keywords = ("agoda", "아고다", "trip.com", "트립닷컴", "skyscanner", "스카이스캐너", "가격", "특가", "할인", "rebookguard")

        for mid in reversed(msg_ids):
            if len(alerts) >= limit:
                break
            st, msg_data = mail.fetch(mid, "(RFC822)")
            if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                continue

            msg = email.message_from_bytes(msg_data[0][1])
            subject = _decode_mime_header(msg.get("Subject"))
            sender = _decode_mime_header(msg.get("From"))
            date_str = msg.get("Date", "")

            # RebookGuard가 스스로 보낸 알림/취소 메일은 무시 (무한 루프 방지)
            if "[RebookGuard 알림]" in subject or "[예약 취소 요청]" in subject:
                continue

            combined_check = f"{subject} {sender}".lower()
            if not any(k in combined_check for k in keywords):
                continue

            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition")):
                        payload = part.get_payload(decode=True)
                        if payload:
                            body = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                            break
            else:
                payload = msg.get_payload(decode=True)
                if payload:
                    body = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")

            mid_str = mid.decode()
            alerts.append(
                {
                    "event_id": f"GMAIL-{mid_str}",
                    "scenario_name": f"[실제 Gmail] {subject[:42]}",
                    "source": f"Gmail IMAP ({sender[:30]})",
                    "received_at": date_str,
                    "target_booking_id": "AGD-2026-88412",
                    "offer_fingerprint": f"gmail:{mid_str}:{subject[:20]}",
                    "offer": {
                        "type": "hotel",
                        "platform": "Gmail Alert",
                        "title": subject,
                        "new_total_price_krw": 0,
                        "booking_url": "https://www.agoda.com/",
                    },
                    "raw_email_subject": subject,
                    "raw_email_body": body[:1200] if body else "(본문 텍스트 없음)",
                }
            )

    return alerts
