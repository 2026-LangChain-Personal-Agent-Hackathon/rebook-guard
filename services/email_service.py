import email
import html
import imaplib
import os
import re
import smtplib
from email.header import decode_header
from email.mime.multipart import MIMEMultipart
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


def _strip_html(raw_html: str) -> str:
    """HTML 메일에서 style/script를 제거하고 읽기 쉬운 텍스트로 변환합니다."""
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|tr|li|h[1-6])>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def _extract_booking_url(text_or_html: str) -> str:
    """메일 본문/HTML에서 실제 OTA(아고다·트립닷컴·스카이스캐너·구글 트래블 등) 예약 링크를 추출합니다."""
    urls = re.findall(r"https?://[^\s\"'<>()]+", text_or_html)
    priority_domains = (
        "agoda.com",
        "trip.com",
        "skyscanner",
        "google.com/travel",
        "booking.com",
        "expedia",
        "hotels.com",
    )
    for u in urls:
        if any(d in u.lower() for d in priority_domains):
            return u.rstrip(".,;)")
    return urls[0].rstrip(".,;)") if urls else "https://www.agoda.com/"


def _extract_body_and_url(msg: email.message.Message) -> tuple[str, str]:
    plain_text = ""
    html_text = ""
    if msg.is_multipart():
        for part in msg.walk():
            if "attachment" in str(part.get("Content-Disposition")):
                continue
            ctype = part.get_content_type()
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            decoded = payload.decode(
                part.get_content_charset() or "utf-8", errors="replace"
            )
            if ctype == "text/plain" and not plain_text:
                plain_text = decoded
            elif ctype == "text/html" and not html_text:
                html_text = decoded
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            decoded = payload.decode(
                msg.get_content_charset() or "utf-8", errors="replace"
            )
            if msg.get_content_type() == "text/html":
                html_text = decoded
            else:
                plain_text = decoded

    raw_for_url = html_text or plain_text
    extracted_url = _extract_booking_url(raw_for_url)
    # plain_text가 비어 있거나 너무 짧으면 HTML에서 텍스트 추출
    final_body = plain_text.strip() or _strip_html(html_text)
    return final_body[:2000], extracted_url


def is_gmail_configured() -> bool:
    user = os.getenv("GMAIL_USER", "").strip()
    pw = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    return bool(user and pw and pw != "your_16_char_gmail_app_password")


def send_real_email(
    to_addr: str,
    subject: str,
    body: str,
    html_body: str | None = None,
) -> dict[str, Any]:
    """Gmail SMTP를 통해 실제 메일(Plain + 선택적 HTML 카드)을 발송합니다."""
    user = os.getenv("GMAIL_USER", "").strip()
    pw = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    if not is_gmail_configured():
        return {
            "sent": False,
            "mode": "mock_outbox",
            "reason": "GMAIL_USER / GMAIL_APP_PASSWORD 미설정",
        }

    actual_to = to_addr.strip() or user

    if html_body:
        msg = MIMEMultipart("alternative")
        msg.attach(MIMEText(body, "plain", _charset="utf-8"))
        msg.attach(MIMEText(html_body, "html", _charset="utf-8"))
    else:
        msg = MIMEText(body, _charset="utf-8")

    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = actual_to

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
        server.login(user, pw)
        server.sendmail(user, [actual_to], msg.as_string())

    return {"sent": True, "mode": "real_gmail_smtp", "to": actual_to}


def send_proactive_alert_email(
    summary: str,
    reasoning: str,
    net_gain_krw: int,
    booking_url: str,
    *,
    recipient: str = "",
) -> dict[str, Any]:
    """갈아타기 이득(PROPOSE_SWITCH) 포착 시 PC·모바일 모두 읽기 편한 HTML 카드로 알림을 발송합니다."""
    if not is_gmail_configured():
        return {"sent": False, "mode": "mock"}

    user = os.getenv("GMAIL_USER", "").strip()
    clean_summary = summary.strip() or f"예약 변경 시 {net_gain_krw:,}원 절약 가능"
    subject = f"[RebookGuard] {clean_summary}"
    plain_body = (
        f"안녕하세요.\n\n"
        f"{clean_summary}\n"
        f"예상 절약 금액: {net_gain_krw:,}원 (취소 수수료 반영)\n\n"
        f"{reasoning}\n\n"
        f"상세 확인: {booking_url}\n\n"
        f"기존 예약의 변경이나 취소는 직접 확인 후 승인하기 전까지 진행되지 않습니다."
    )

    safe_summary = html.escape(clean_summary)
    safe_reasoning = html.escape(reasoning).replace("\n", "<br>")
    safe_url = html.escape(booking_url)

    html_body = f"""<!DOCTYPE html>
<html lang="ko">
<body style="margin:0;padding:32px 16px;background-color:#f7f7f8;font-family:'Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',-apple-system,BlinkMacSystemFont,sans-serif;color:#191f28;-webkit-font-smoothing:antialiased;">
  <div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e5e8eb;border-radius:8px;padding:32px 28px;">
    <div style="font-size:13px;font-weight:600;color:#6b7684;letter-spacing:-0.01em;margin-bottom:16px;">RebookGuard</div>
    <h1 style="margin:0 0 20px 0;font-size:20px;font-weight:700;line-height:1.4;color:#191f28;letter-spacing:-0.02em;">{safe_summary}</h1>
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-top:1px solid #e5e8eb;border-bottom:1px solid #e5e8eb;margin-bottom:20px;">
      <tr>
        <td style="padding:14px 0;font-size:14px;color:#4e5968;">예상 절약 금액</td>
        <td align="right" style="padding:14px 0;font-size:18px;font-weight:700;color:#191f28;font-variant-numeric:tabular-nums;">{net_gain_krw:,}원</td>
      </tr>
      <tr>
        <td style="padding:0 0 14px 0;font-size:13px;color:#8b95a1;">기준</td>
        <td align="right" style="padding:0 0 14px 0;font-size:13px;color:#4e5968;">기존 취소 수수료 및 확인된 추가 비용 반영</td>
      </tr>
    </table>
    <p style="margin:0 0 24px 0;font-size:14px;line-height:1.7;color:#333d4b;">{safe_reasoning}</p>
    <div style="margin-bottom:28px;">
      <a href="{safe_url}" style="display:inline-block;background:#191f28;color:#ffffff;text-decoration:none;font-weight:600;font-size:14px;padding:12px 20px;border-radius:6px;">예약 상세 확인하기</a>
    </div>
    <div style="border-top:1px solid #f2f4f6;padding-top:16px;font-size:12px;line-height:1.6;color:#8b95a1;">
      설정한 예약 가격 알림에 따라 발송된 안내 메일입니다.<br>
      기존 예약의 변경이나 취소는 직접 확인하고 승인하기 전까지 진행되지 않습니다.
    </div>
  </div>
</body>
</html>"""
    return send_real_email(
        recipient or os.getenv("CANCEL_RECIPIENT_EMAIL", "").strip() or user,
        subject,
        plain_body,
        html_body=html_body,
    )


def fetch_gmail_price_alerts(
    limit: int = 5, *, mailbox: str | None = None
) -> list[dict[str, Any]]:
    """Gmail 받은편지함(IMAP)에서 최근 가격 알림/여행 특가 메일(HTML 포함)을 가져와 이벤트 형식으로 변환합니다."""
    if not is_gmail_configured():
        raise ValueError("GMAIL_USER와 GMAIL_APP_PASSWORD를 .env에 먼저 설정해 주세요.")

    user = os.getenv("GMAIL_USER", "").strip()
    pw = os.getenv("GMAIL_APP_PASSWORD", "").strip()

    alerts: list[dict[str, Any]] = []
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=25) as mail:
        mail.login(user, pw)
        status, _ = mail.select(
            mailbox or os.getenv("GMAIL_MAILBOX", "INBOX"), readonly=True
        )
        if status != "OK":
            raise RuntimeError("Gmail IMAP mailbox selection failed")

        status, data = mail.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return []

        msg_ids = data[0].split()[-30:]
        keywords = (
            "agoda",
            "아고다",
            "trip.com",
            "트립닷컴",
            "skyscanner",
            "스카이스캐너",
            "google flights",
            "가격",
            "특가",
            "할인",
            "rebookguard",
        )

        for mid in reversed(msg_ids):
            if len(alerts) >= limit:
                break
            st, msg_data = mail.fetch(mid, "(BODY.PEEK[])")
            if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                continue

            msg = email.message_from_bytes(msg_data[0][1])
            subject = _decode_mime_header(msg.get("Subject"))
            sender = _decode_mime_header(msg.get("From"))
            date_str = msg.get("Date", "")

            if (
                "[RebookGuard]" in subject
                or "[RebookGuard 알림]" in subject
                or "[예약 취소 요청]" in subject
                or "[취소 조건 문의]" in subject
                or "[데모]" in subject
            ):
                continue
            if any(
                k in subject.lower()
                for k in (
                    "취소 완료",
                    "취소 확인",
                    "취소 확정",
                    "cancellation confirmed",
                    "cancellation confirmation",
                    "booking cancelled",
                    "booking canceled",
                    "예약 확정",
                    "예약 확인",
                    "booking confirmation",
                    "e-ticket",
                    "itinerary",
                    "전자항공권",
                    "항공권 발권",
                    "바우처",
                )
            ):
                continue

            combined_check = f"{subject} {sender}".lower()
            if not any(k in combined_check for k in keywords):
                continue

            body, extracted_url = _extract_body_and_url(msg)
            mid_str = mid.decode()
            alerts.append(
                {
                    "event_id": f"GMAIL-{mid_str}",
                    "scenario_name": f"[실제 Gmail] {subject[:42]}",
                    "source": f"Gmail IMAP ({sender[:30]})",
                    "received_at": date_str,
                    "target_booking_id": "AUTO_MATCH",
                    "offer_fingerprint": f"gmail:{mid_str}:{subject[:20]}",
                    "offer": {
                        "type": "hotel",
                        "platform": "Gmail Alert",
                        "title": subject,
                        "new_total_price_krw": 0,
                        "booking_url": extracted_url,
                    },
                    "raw_email_subject": subject,
                    "raw_email_body": body if body else "(본문 텍스트 없음)",
                }
            )

    return alerts


def fetch_gmail_booking_confirmations(
    limit: int = 5, *, mailbox: str | None = None, cancellation: bool = False
) -> list[dict[str, Any]]:
    """Gmail 받은편지함(IMAP)에서 예약 확인서/확정서 메일을 가져옵니다."""
    if not is_gmail_configured():
        raise ValueError("GMAIL_USER와 GMAIL_APP_PASSWORD를 .env에 먼저 설정해 주세요.")

    user = os.getenv("GMAIL_USER", "").strip()
    pw = os.getenv("GMAIL_APP_PASSWORD", "").strip()

    confirmations: list[dict[str, Any]] = []
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=25) as mail:
        mail.login(user, pw)
        status, _ = mail.select(
            mailbox or os.getenv("GMAIL_MAILBOX", "INBOX"), readonly=True
        )
        if status != "OK":
            raise RuntimeError("Gmail IMAP mailbox selection failed")

        status, data = mail.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return []

        msg_ids = data[0].split()[-100:]
        keywords = (
            "예약 확정",
            "예약 확인",
            "예약 완료",
            "예약번호",
            "예약 번호",
            "booking confirmation",
            "itinerary",
            "e-ticket",
            "바우처",
            "전자항공권",
            "항공권 발권",
            "ticket confirmation",
        )

        cancellation_keywords = ("취소", "cancell", "cancelled", "canceled")
        if cancellation:
            keywords = cancellation_keywords

        for mid in reversed(msg_ids):
            if len(confirmations) >= limit:
                break
            st_h, hdr_data = mail.fetch(
                mid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)])"
            )
            if st_h != "OK" or not hdr_data or not isinstance(hdr_data[0], tuple):
                continue
            hdr_msg = email.message_from_bytes(hdr_data[0][1])
            subject = _decode_mime_header(hdr_msg.get("Subject"))
            if (
                "[RebookGuard]" in subject
                or "[RebookGuard 알림]" in subject
                or "[예약 취소 요청]" in subject
                or "[취소 조건 문의]" in subject
                or "[데모]" in subject
            ):
                continue
            if not any(k in subject.lower() for k in keywords):
                continue
            if not cancellation and any(k in subject.lower() for k in cancellation_keywords):
                continue

            st, msg_data = mail.fetch(mid, "(BODY.PEEK[])")
            if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                continue

            msg = email.message_from_bytes(msg_data[0][1])
            sender = _decode_mime_header(msg.get("From"))
            date_str = msg.get("Date", "")

            body, extracted_url = _extract_body_and_url(msg)
            confirmations.append(
                {
                    "id": mid.decode(),
                    "subject": subject,
                    "sender": sender,
                    "date": date_str,
                    "body": body if body else "(본문 텍스트 없음)",
                    "url": extracted_url,
                }
            )

    return confirmations
