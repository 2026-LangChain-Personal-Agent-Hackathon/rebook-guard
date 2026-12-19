"""Regression for raw Gmail AUTO_MATCH placeholders reaching the approval flow."""

import pytest

from backend import mail, pipeline
from backend.domain import Verdict, sample_offer, seed


@pytest.fixture
def gmail_alert(monkeypatch):
    state = seed()
    state["engine"] = "live"
    offer = sample_offer("deal")
    raw_alert = {
        "target_booking_id": "AUTO_MATCH",
        "offer": {"new_total_price_krw": 0},
        "raw_email_subject": "숙소 가격 하락",
        "raw_email_body": offer["source"],
    }
    monkeypatch.setattr(mail, "fetch_gmail_booking_confirmations", lambda: [])
    monkeypatch.setattr(mail, "fetch_gmail_price_alerts", lambda: [raw_alert])
    monkeypatch.setattr(mail, "extract", lambda _: dict(offer))
    monkeypatch.setattr(
        pipeline,
        "review",
        lambda *args: Verdict(
            decision="PROPOSE_SWITCH",
            reason="동일 조건",
            evidence=[offer["source"]],
            plan=["신규 예약 확정 후 기존 예약 취소"],
        ),
    )
    return state


def test_gmail_approval_uses_resolved_booking_and_price(gmail_alert):
    state = gmail_alert
    hotel, flight = state["bookings"]
    mail.sync_mail(state)

    proposal = state["proposals"][0]
    assert proposal["old"]["id"] == hotel["id"]
    assert proposal["offer"]["total"] == 660000
    assert proposal["gain"] == 180000
    assert state["history"][0]["bookingId"] == hotel["id"]

    for action in ("approve", "confirm", "request", "cancelled", "refund"):
        pipeline.act(state, proposal["id"], action)
        if action == "request":
            assert hotel["id"] in proposal["draft"]
            assert "AUTO_MATCH" not in proposal["draft"]
        if action != "refund":
            assert state["bookings"][0] == hotel

    assert proposal["status"] == "COMPLETED"
    assert state["bookings"][0]["total"] == 660000
    assert state["bookings"][0]["id"] != hotel["id"]
    assert state["bookings"][1] == flight


@pytest.mark.parametrize("unique_matches", [0, 2])
def test_gmail_match_must_identify_one_booking(gmail_alert, unique_matches):
    state = gmail_alert
    hotel, flight = state["bookings"]
    state["bookings"] = (
        [flight]
        if unique_matches == 0
        else [hotel, dict(hotel, id="ANOTHER-HOTEL-BOOKING"), flight]
    )

    mail.sync_mail(state)

    assert state["history"][0]["action"] == "HOLD"
    assert not state["proposals"]
