import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

KST = timezone(timedelta(hours=9))
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
EVENTS_DIR = DATA_DIR / "events"
LOGS_DIR = BASE_DIR / "logs"
TRACES_DIR = LOGS_DIR / "traces"
OUTBOX_DIR = LOGS_DIR / "outbox"


def _now_kst_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_bookings() -> list[dict[str, Any]]:
    return load_json(DATA_DIR / "bookings.json")


def get_user_profile() -> dict[str, Any]:
    return load_json(DATA_DIR / "user_profile.json")


def save_user_profile(profile: dict[str, Any]) -> None:
    save_json(DATA_DIR / "user_profile.json", profile)


def get_decision_history() -> list[dict[str, Any]]:
    return load_json(DATA_DIR / "decision_history.json")


def list_events() -> list[dict[str, Any]]:
    events = []
    for p in sorted(EVENTS_DIR.glob("*.json")):
        evt = load_json(p)
        evt["_file"] = p.name
        events.append(evt)
    return events


def record_decision(
    event_id: str,
    booking_id: str,
    offer_fingerprint: str,
    action: str,
    reason: str,
    net_gain_krw: int = 0,
) -> dict[str, Any]:
    history = get_decision_history()
    entry = {
        "event_id": event_id,
        "timestamp": _now_kst_iso(),
        "booking_id": booking_id,
        "offer_fingerprint": offer_fingerprint,
        "action": action,
        "reason": reason,
        "net_gain_krw": net_gain_krw,
    }
    history.append(entry)
    save_json(DATA_DIR / "decision_history.json", history)
    return entry


def execute_approved_rebook(
    event: dict[str, Any],
    cancellation_email_draft: str,
    net_gain_krw: int,
) -> dict[str, Any]:
    """승인 후 실행: 기존 예약 취소(Mock API + 취소 메일 Outbox) 및 신규 예약 딥링크 활성화."""
    bookings = get_bookings()
    target_id = event["target_booking_id"]
    offer = event["offer"]
    updated_booking = None

    for b in bookings:
        if b["booking_id"] == target_id:
            b["status"] = "cancelled_for_rebook"
            b["cancelled_at"] = _now_kst_iso()
            updated_booking = b
            break

    # 신규 예약(결제 대기 / 딥링크 오픈) 레코드 추가
    new_booking_id = f"REBOOK-{datetime.now(KST).strftime('%H%M%S')}"
    new_record = {
        "booking_id": new_booking_id,
        "type": offer["type"],
        "platform": offer["platform"],
        "title": offer["title"],
        "location": offer.get("location", ""),
        "room_type": offer.get("room_type", ""),
        "check_in": offer.get("check_in", offer.get("departure_date", "")),
        "check_out": offer.get("check_out", offer.get("return_date", "")),
        "total_price_krw": offer["new_total_price_krw"],
        "booking_url": offer["booking_url"],
        "status": "ready_to_checkout",
        "replaces_booking_id": target_id,
        "estimated_net_gain_krw": net_gain_krw,
        "created_at": _now_kst_iso(),
    }
    bookings.append(new_record)
    save_json(DATA_DIR / "bookings.json", bookings)

    # 취소 요청 메일 발송 (Gmail SMTP 설정 시 실제 발송 + 로컬 Outbox 기록)
    from services.email_service import send_real_email

    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    outbox_file = OUTBOX_DIR / f"{target_id}_cancel_{datetime.now(KST).strftime('%Y%m%d_%H%M%S')}.txt"
    support_email = updated_booking["support_email"] if updated_booking else "support@mock.example.com"
    subject = f"[예약 취소 요청] 예약번호 {target_id}"

    email_result = send_real_email(support_email, subject, cancellation_email_draft)
    status_label = f"SENT via Gmail SMTP to {email_result.get('to')}" if email_result.get("sent") else "SAVED (Mock Outbox)"

    email_content = (
        f"To: {email_result.get('to', support_email)}\n"
        f"Subject: {subject}\n"
        f"Sent-At: {_now_kst_iso()}\n"
        f"Status: {status_label}\n"
        f"{'-' * 50}\n"
        f"{cancellation_email_draft}\n"
    )
    outbox_file.write_text(email_content, encoding="utf-8")

    # 의사결정 이력 기록
    record_decision(
        event_id=event["event_id"],
        booking_id=target_id,
        offer_fingerprint=event["offer_fingerprint"],
        action="approved_and_executed",
        reason=f"사용자 승인 완료 — 기존 예약({target_id}) 취소 요청({status_label}) 및 신규 예약 딥링크 오픈 (순이익 +{net_gain_krw:,}원)",
        net_gain_krw=net_gain_krw,
    )

    return {
        "cancelled_booking_id": target_id,
        "new_booking_id": new_booking_id,
        "booking_url": offer["booking_url"],
        "outbox_path": str(outbox_file),
        "email_result": email_result,
        "net_gain_krw": net_gain_krw,
    }


def save_trace(event_id: str, trace_payload: dict[str, Any]) -> str:
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(KST).strftime("%Y%m%d_%H%M%S")
    path = TRACES_DIR / f"{event_id}_{ts}.json"
    save_json(path, trace_payload)
    return str(path)


def reset_demo_data() -> None:
    """데모 시나리오 재현을 위해 예약 장부·프로필·이력을 초기 상태로 되돌립니다."""
    initial_bookings = [
        {
            "booking_id": "AGD-2026-88412",
            "type": "hotel",
            "platform": "Agoda",
            "title": "호텔 그레이서리 신주쿠 (Hotel Gracery Shinjuku)",
            "location": "도쿄 신주쿠 (역 도보 5분)",
            "room_type": "스탠다드 더블룸 (조식 포함)",
            "check_in": "2027-01-15",
            "check_out": "2027-01-18",
            "nights": 3,
            "guests": 2,
            "total_price_krw": 840000,
            "cancellation_policy": {
                "free_cancellation_until": "2026-12-17T23:59:00+09:00",
                "fee_after_deadline_krw": 280000,
                "current_cancellation_fee_krw": 0,
            },
            "support_email": "kr-support@agoda-mock.example.com",
            "status": "confirmed",
            "notes": "신주쿠 중심가 위치 최우선으로 예약함 (무료취소 D-3 기준)",
        },
        {
            "booking_id": "TRP-2026-55190",
            "type": "flight",
            "platform": "Trip.com",
            "title": "인천(ICN) ↔ 도쿄 나리타(NRT) 왕복 직항",
            "airline": "대한항공 (KE703 / KE704)",
            "departure_date": "2027-01-15",
            "return_date": "2027-01-18",
            "direct": True,
            "departure_time": "10:10",
            "arrival_time": "12:35",
            "passengers": 2,
            "total_price_krw": 620000,
            "cancellation_policy": {
                "free_cancellation_until": "2026-12-01T23:59:00+09:00",
                "fee_after_deadline_krw": 100000,
                "current_cancellation_fee_krw": 100000,
            },
            "support_email": "flight-support@trip-mock.example.com",
            "status": "confirmed",
            "notes": "취소 수수료 1인당 5만 원(총 10만 원) 발생 구간",
        },
    ]
    initial_profile = {
        "user_name": "지훈",
        "min_net_gain_krw": 100000,
        "allow_layover": False,
        "avoid_red_eye_flights": True,
        "require_breakfast": True,
        "preferred_hotel_areas": ["신주쿠", "시부야"],
        "max_walk_minutes_to_station": 10,
        "notification_tone": "간결하고 근거 중심 (한국어)",
        "auto_cancel_without_approval": False,
    }
    initial_history = [
        {
            "event_id": "EVT-2026-000",
            "timestamp": "2026-12-13T14:20:00+09:00",
            "booking_id": "AGD-2026-88412",
            "offer_fingerprint": "agoda:gracery-shinjuku:2027-01-15:680000",
            "action": "rejected_by_user",
            "reason": "16만 원 저렴하지만 카드 프로모션 조건이 번거로워 이미 거절함",
        }
    ]
    save_json(DATA_DIR / "bookings.json", initial_bookings)
    save_json(DATA_DIR / "user_profile.json", initial_profile)
    save_json(DATA_DIR / "decision_history.json", initial_history)

