"""Tests for local snapshot hotel discovery, rejected filtering, and state-backed price recheck."""

from fastapi.testclient import TestClient

from backend.alternatives import example, quote_key, review_hotels, select_hotel
from backend.domain import seed
from backend.hotel_feed import (
    discover_hotel_quotes,
    recheck_hotel_quote,
    recheck_proposal,
)
from backend.main import app


def test_discover_honest_meta_and_rejected_filtering():
    s = seed()
    old = s["bookings"][0]
    discovered = discover_hotel_quotes(old, s["profile"], s["now"])
    assert discovered["bookingId"] == old["id"]
    assert discovered["ranking"][0] == "A"
    quotes = discovered["search"]["quotes"]
    assert len(quotes) == 4

    # Real hotel gets a real Google Hotels search URL; synthetic demo hotels have no fake OTA link
    assert discovered["meta"]["A"]["isSynthetic"] is False
    assert discovered["meta"]["A"]["sourceUrl"].startswith(
        "https://www.google.com/travel/hotels?q="
    )
    assert discovered["meta"]["B"]["isSynthetic"] is True
    assert discovered["meta"]["B"]["sourceUrl"] is None

    # Preference reranking
    quality_ranked = discover_hotel_quotes(
        old, s["profile"], s["now"], priority="quality", min_rating=9.0
    )
    assert quality_ranked["ranking"] == ["C"]

    # Rejected quote must be excluded from discovery ranking
    offer_a = dict(
        old,
        id="quote-A",
        title=quotes[0]["title"],
        room=quotes[0]["room"],
        total=quotes[0]["total"],
        taxes=quotes[0]["taxes"],
        extra=0,
        breakfast=quotes[0]["breakfast"],
        until=old["until"],
        penalty=None,
    )
    after_reject = discover_hotel_quotes(
        old, s["profile"], s["now"], rejected=[quote_key(old, offer_a)]
    )
    assert "A" not in after_reject["ranking"]


def test_recheck_detects_real_deadline_and_latest_offer():
    s = seed()
    old = s["bookings"][0]
    quote_a = example(old).quotes[0].model_dump()

    # Unchanged under valid deadline
    same = recheck_hotel_quote(old, quote_a, s["now"], profile=s["profile"])
    assert same["changed"] is False
    assert same["decision"] == "PROPOSE_SWITCH"
    assert same["netGain"] == 180000

    # Detects newer price correction in latest_offer without simulate_change
    corrected = recheck_hotel_quote(
        old,
        quote_a,
        s["now"],
        profile=s["profile"],
        latest_offer={"title": old["title"], "total": 810000},
    )
    assert corrected["changed"] is True
    assert corrected["currentTotal"] == 810000
    assert corrected["decision"] != "PROPOSE_SWITCH"

    # Detects cancellation deadline expiry without simulate_change
    expired = recheck_hotel_quote(
        old, quote_a, "2027-01-13T01:00:00+09:00", profile=s["profile"]
    )
    assert expired["changed"] is True
    assert expired["fee"] == old["penalty"]
    assert expired["decision"] != "PROPOSE_SWITCH"

    # Simulate price increase
    sim = recheck_hotel_quote(
        old, quote_a, s["now"], profile=s["profile"], simulate_change=True
    )
    assert sim["changed"] is True
    assert sim["currentTotal"] > quote_a["total"]


def test_hotel_discover_recheck_audit_and_proposal_recheck(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_DB", str(tmp_path / "feed.sqlite"))
    client = TestClient(app)
    dash = client.get("/api/dashboard").json()
    dash = client.post(
        "/api/commands", json={"version": dash["version"], "action": "clear"}
    ).json()

    res = client.post(
        "/api/hotels/discover",
        json={"booking_id": "AGD-2026-88412", "priority": "quality", "min_rating": 9.0},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ranking"] == ["C"]
    quote_a = body["search"]["quotes"][0]

    # Compare archive first so comparison review_id is set
    dash = client.get("/api/dashboard").json()
    s_compare = client.post(
        "/api/commands",
        json={
            "version": dash["version"],
            "action": "compare_hotels",
            "key": "AGD-2026-88412",
            "mode": "archive",
            "search": example(seed()["bookings"][0]).model_dump(),
        },
    ).json()
    review_id = s_compare["history"][0]["id"]

    # Unchanged recheck logs PRICE_RECHECK and allows select_hotel
    recheck_same = client.post(
        "/api/hotels/recheck",
        json={
            "booking_id": "AGD-2026-88412",
            "quote": quote_a,
            "simulate_change": False,
        },
    )
    assert recheck_same.status_code == 200
    assert recheck_same.json()["changed"] is False

    dash = client.get("/api/dashboard").json()
    assert dash["history"][0]["action"] == "PRICE_RECHECK"

    # Select hotel to create a proposal, then recheck by proposal_id
    selected = client.post(
        "/api/commands",
        json={"version": dash["version"], "action": "select_hotel", "key": review_id},
    )
    assert selected.status_code == 200
    proposal_id = selected.json()["proposals"][0]["id"]

    prop_recheck = client.post(
        "/api/hotels/recheck",
        json={"booking_id": "AGD-2026-88412", "proposal_id": proposal_id},
    )
    assert prop_recheck.status_code == 200
    assert prop_recheck.json()["changed"] is False
    assert prop_recheck.json()["netGain"] == 180000

    # New comparison + changed recheck blocks stale select_hotel
    dash = client.get("/api/dashboard").json()
    s_compare2 = client.post(
        "/api/commands",
        json={
            "version": dash["version"],
            "action": "compare_hotels",
            "key": "AGD-2026-88412",
            "mode": "archive",
            "search": example(seed()["bookings"][0]).model_dump(),
        },
    ).json()
    review_id2 = s_compare2["history"][0]["id"]

    recheck_changed = client.post(
        "/api/hotels/recheck",
        json={
            "booking_id": "AGD-2026-88412",
            "quote": quote_a,
            "simulate_change": True,
        },
    )
    assert recheck_changed.status_code == 200
    assert recheck_changed.json()["changed"] is True

    dash = client.get("/api/dashboard").json()
    blocked = client.post(
        "/api/commands",
        json={"version": dash["version"], "action": "select_hotel", "key": review_id2},
    )
    assert blocked.status_code == 422
    assert "변동" in blocked.json()["detail"]

    missing = client.post("/api/hotels/discover", json={"booking_id": "NO-SUCH-ID"})
    assert missing.status_code == 404


def test_recheck_proposal_detects_expiry_and_select_allows_unchanged():
    s = seed()
    old = s["bookings"][0]
    review_hotels(s, old["id"], example(old), "archive")
    review_id = s["history"][0]["id"]
    s["history"].insert(
        0,
        {
            "id": "recheck-1",
            "at": s["now"],
            "action": "PRICE_RECHECK",
            "reason": "변동 없음",
            "title": old["title"],
            "changed": False,
        },
    )
    select_hotel(s, review_id)
    proposal = s["proposals"][0]
    assert proposal["status"] == "PROPOSED"

    # Advance clock past free cancellation deadline -> proposal recheck detects change
    s["now"] = "2027-01-13T01:00:00+09:00"
    expired = recheck_proposal(s, proposal)
    assert expired["changed"] is True
    assert expired["fee"] == old["penalty"]


def test_flight_replay_scenarios():
    from backend.pipeline import replay

    s = seed()
    layover = replay(s, "flight_layover")
    assert layover["action"] == "SILENCE"
    assert not s["proposals"]

    deal = replay(s, "flight_deal")
    assert deal["action"] == "PROPOSE_SWITCH"
    assert s["proposals"][0]["old"]["kind"] == "flight"
    assert s["proposals"][0]["gain"] == 120000
    assert s["proposals"][0]["fee"] == 100000

