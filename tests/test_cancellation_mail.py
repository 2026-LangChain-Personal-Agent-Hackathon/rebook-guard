from email.utils import formatdate
from time import time

import pytest

from backend import pipeline
from backend.domain import seed
from backend.mail import check_cancellation


@pytest.fixture
def waiting(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path))
    state = seed()
    pipeline.replay(state, "deal")
    p = state["proposals"][0]
    pipeline.act(state, p["id"], "approve")
    pipeline.act(state, p["id"], "confirm")
    p["receipt"] = {"number": "NEW-123", "total": p["offer"]["total"]}
    pipeline.act(state, p["id"], "request")
    return state, p


def notice(p, **changes):
    return dict({
        "subject": "Booking cancellation confirmed",
        "sender": "Agoda <confirmation@agoda.com>",
        "date": formatdate(time(), usegmt=True),
        "body": f"Booking {p['old']['id']}\nYour booking has been cancelled.",
    }, **changes)


def test_cancellation_matches_original(waiting):
    state, p = waiting
    assert check_cancellation(state, p["id"], messages=[notice(p)])
    assert p["status"] == "CANCELLED"
    assert p["cancellationProof"]["bookingId"] == p["old"]["id"]
    assert "refund" not in p
    with pytest.raises(ValueError):
        check_cancellation(state, p["id"], messages=[notice(p)])


@pytest.mark.parametrize("changes", [
    {"body": "Booking NEW-123 has been cancelled."},
    {"body": "Your booking has been cancelled. Booking AGD-2026-884123"},
    {"sender": "Agoda <confirmation@agoda.com.evil.test>"},
    {"date": formatdate(time()-86400, usegmt=True)},
    {"subject": "Cancellation request received"},
    {"body": "Your booking is not cancelled. AGD-2026-88412"},
    {"body": "AGD-2026-88412 cancellation request pending"},
    {"body": "AGD-2026-88412 cancellation pending"},
    {"body": "Pending cancellation for AGD-2026-88412"},
    {"body": "Booking OTHER-999 has been cancelled. Your booking AGD-2026-88412 remains confirmed."},
    {"body": "Booking 99887766 has been cancelled. Related itinerary AGD-2026-88412."},
    {"body": "Booking TRP-2026-55190 has been cancelled. Reference AGD-2026-88412."},
    {
        "subject": "예약 취소 완료 안내",
        "body": "예약번호 BKG-77777이 취소되었습니다. 기존 예약 AGD-2026-88412는 정상 유지됩니다.",
    },
    {"body": "Your airport transfer booking has been cancelled. Booking AGD-2026-88412 remains confirmed."},
])
def test_ambiguous_notice_keeps_waiting(waiting, changes):
    state, p = waiting
    assert not check_cancellation(state, p["id"], messages=[notice(p, **changes)])
    assert p["status"] == "REQUESTED"


@pytest.mark.parametrize("changes", [
    {
        "subject": "Booking cancellation confirmed",
        "body": "Booking AGD-2026-88412 has been cancelled. Refund pending (5-7 business days).",
    },
    {
        "subject": "예약 취소 완료 안내",
        "body": "예약번호 AGD-2026-88412가 취소되었습니다. 예약 840000원 전액 환불 예정(5~7일 대기). 체크인 2027-01-15. 문의 02-1234-5678",
    },
])
def test_confirmed_cancellation_with_refund_pending_succeeds(waiting, changes):
    state, p = waiting
    assert check_cancellation(state, p["id"], messages=[notice(p, **changes)])
    assert p["status"] == "CANCELLED"
    assert p["cancellationProof"]["bookingId"] == p["old"]["id"]


@pytest.mark.parametrize("body", [
    "예약번호 {id} 조식 옵션만 취소되었습니다. 숙박은 유효합니다.",
    "Booking {id} is active. Your taxi booking has been cancelled.",
    "Booking {id} has been cancelled for one night only.",
    "Booking {id} has been cancelled. Breakfast only.",
    "Booking {id} has not been cancelled.",
    "Booking {id} has been cancelled. Remaining nights are confirmed.",
])
def test_not_the_entire_stay(waiting, body):
    s, p = waiting
    email = notice(p, body=body.format(id=p["old"]["id"]))
    assert not check_cancellation(s, p["id"], messages=[email])
    assert p["status"] == "REQUESTED" and not p.get("cancellationProof")


def test_actual_refund_needs_valid_amount_and_tracks_shortfall(waiting):
    s, p = waiting
    body = f"Booking {p['old']['id']} has been cancelled. Cancellation code: CAN-89372"
    assert check_cancellation(s, p["id"], messages=[notice(p, body=body)])
    for invalid in (None, -1, True, 840001, 1.2):
        with pytest.raises(ValueError):
            pipeline.act(s, p["id"], "refund", refund_amount=invalid)
        assert p["status"] == "CANCELLED"
        assert s["bookings"][0]["id"] == p["old"]["id"]
    pipeline.act(s, p["id"], "refund", refund_amount=800000)
    assert p["expectedGain"] == 180000 and p["gain"] == 140000
    assert p["refundMethod"] == "user_confirmed"
    assert s["history"][0]["refund"] == 800000
    with pytest.raises(ValueError):
        pipeline.act(s, p["id"], "refund", refund_amount=840000)


@pytest.mark.parametrize("answer", [True, False, None])
def test_live_confirmation_must_agree(waiting, monkeypatch, answer):
    s,p = waiting
    s["engine"] = "live"
    def verify(body, number, kind, evidence):
        assert number == p["old"]["id"] and evidence in body
        if answer is None:
            raise TimeoutError
        return answer
    monkeypatch.setattr("backend.mail._gemini_full_notice", verify)
    assert check_cancellation(s, p["id"], messages=[notice(p)]) is bool(answer)
    assert p["status"] == ("CANCELLED" if answer else "REQUESTED")


def test_structured_notice_requires_exact_evidence(monkeypatch):
    import langchain_google_genai
    from backend.mail import _gemini_full_notice
    from unittest.mock import Mock

    model = Mock()
    monkeypatch.setattr(langchain_google_genai, "ChatGoogleGenerativeAI", lambda **kwargs: model)
    body = "Booking AGD-123 has been cancelled. Contact us only if necessary."
    evidence = body.split(".")[0]
    for scope, phrase, accepted in [("FULL", evidence, True), ("FULL", "invented", False), ("PARTIAL", evidence, False)]:
        def bind(schema, _scope=scope, _phrase=phrase):
            output = schema(booking_id="AGD-123", scope=_scope, status="CANCELLED", evidence=_phrase)
            return Mock(invoke=Mock(return_value=output))
        model.with_structured_output.side_effect = bind
        assert _gemini_full_notice(body, "AGD-123", "hotel", evidence) is accepted
