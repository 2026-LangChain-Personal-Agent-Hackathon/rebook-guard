import json
import os
import re
from typing import Any

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

from services.mock_booking import DATA_DIR, get_bookings, save_json

load_dotenv()

BOOKING_PARSE_PROMPT = """아래는 사용자의 호텔 또는 항공권 예약 확인 메일(또는 바우처 텍스트)입니다.
핵심 예약 정보를 추출해 반드시 아래 JSON 형식만 출력하세요.

## 중요 추출 규칙
- **퍼센트(%) 취소 수수료 계산**: "예약 요금의 67%가 취소 요금으로 부과"처럼 비율로 적혀 있으면 `total_price_krw * 0.67`을 반올림한 **정수(KRW)**로 `fee_after_deadline_krw`에 반드시 계산해서 넣으세요.
- **부분 환불 / 환불 불가**: "부분 환불 가능"이거나 "환불 불가"라면 `current_cancellation_fee_krw`에도 해당 취소 수수료 금액을 넣으세요. 무료취소 가능 기간이 남아 있을 때만 `0`입니다.
- **고객센터/숙소 이메일**: 본문에 숙소나 고객센터 이메일(예: `support@hotel-example.com`)이 있으면 그대로 `support_email`에 넣으세요.

```json
{
  "booking_id": "예약번호 (없으면 USER-BOOKING-01)",
  "type": "hotel" | "flight",
  "platform": "Agoda / Trip.com / 대한항공 등",
  "title": "숙소명 또는 항공 노선명",
  "location": "지역 (예: 도쿄 신주쿠)",
  "room_type": "객실 타입 또는 좌석 등급",
  "check_in": "YYYY-MM-DD",
  "check_out": "YYYY-MM-DD",
  "total_price_krw": 0,
  "cancellation_policy": {
    "free_cancellation_until": "YYYY-MM-DDT23:59:00+09:00",
    "fee_after_deadline_krw": 0,
    "current_cancellation_fee_krw": 0
  },
  "support_email": "본문 내 숙소/고객센터 이메일 (없으면 support@ota.example.com)",
  "status": "confirmed",
  "notes": "조식 포함 여부, 수하물, 취소 정책 원문 요약"
}
```

[입력 텍스트]
"""


def parse_and_add_booking(
    raw_text: str,
    email_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """예약 확인 메일/바우처 텍스트를 Gemini로 파싱해 원본 메일과 함께 bookings.json에 추가합니다."""
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key or api_key == "your_google_api_key_here":
        raise ValueError("예약 자동 파싱을 위해 .env에 GOOGLE_API_KEY가 필요합니다.")

    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    llm = ChatGoogleGenerativeAI(model=model_name, google_api_key=api_key)
    resp = llm.invoke(BOOKING_PARSE_PROMPT + raw_text)
    content = resp.content
    if isinstance(content, list):
        content = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)

    match = re.search(r"```json\s*(\{.*?\})\s*```", content, re.DOTALL)
    raw_json = match.group(1) if match else content.strip()
    parsed = json.loads(raw_json)
    from datetime import datetime, timedelta, timezone

    kst = timezone(timedelta(hours=9))
    parsed["status"] = "confirmed"
    parsed["created_at"] = datetime.now(kst).strftime("%Y-%m-%d %H:%M:%S")
    parsed["raw_email"] = {
        "message_id": (email_meta or {}).get("id", ""),
        "subject": (email_meta or {}).get("subject", "직접 입력한 예약 확인서"),
        "sender": (email_meta or {}).get("sender", "직접 입력"),
        "date": (email_meta or {}).get("date", ""),
        "body": raw_text,
    }

    bookings = get_bookings()
    bookings.append(parsed)
    save_json(DATA_DIR / "bookings.json", bookings)
    return parsed
