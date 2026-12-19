from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend import main, pipeline
from backend.domain import compare, sample_offer, seed
from backend.pipeline import act, change_profile, initial, replay


def test_first_screen_and_no_answer_hints():
    state = initial()
    p = state["proposals"][0]
    assert p["gain"] == 180000
    assert "scenario_name" not in str(state)
    assert len(state["history"]) == 5


def test_duplicate_after_rejection_even_when_profitable():
    s = initial()
    act(s, s["proposals"][0]["id"], "reject")
    result = replay(s, "deal")
    assert result["action"] == "SILENCE" and len(s["proposals"]) == 1


def test_profile_reconsiders_silenced_offer():
    s = seed()
    assert replay(s, "small")["action"] == "SILENCE"
    change_profile(s, dict(s["profile"], minimum=30000))
    assert s["proposals"][0]["gain"] == 55000


def test_irrelevant_offers_do_not_revoke():
    s = initial()
    replay(s, "breakfast")
    replay(s, "unknown")
    assert s["proposals"][0]["status"] == "PROPOSED"


def test_price_correction_blocks_old_approval():
    s = initial()
    p = s["proposals"][0]
    act(s, p["id"], "approve")
    replay(s, "increase")
    assert p["status"] == "WITHDRAWN"
    with pytest.raises(ValueError):
        act(s, p["id"], "confirm")


def test_deadline():
    s = initial()
    p = s["proposals"][0]
    act(s, p["id"], "approve")
    replay(s, "deadline")
    assert s["history"][0]["action"] == "DEADLINE"
    replay(s, "expiry")
    assert p["status"] == "WITHDRAWN"
    assert replay(s, "deal")["fee"] == 280000


def test_no_cancellation_before_confirmation_and_no_double_action():
    s = initial()
    p = s["proposals"][0]
    for action in ["approve", "confirm", "request", "cancelled", "refund"]:
        if action == "confirm":
            with pytest.raises(ValueError):
                act(s, p["id"], "request")
        act(s, p["id"], action)
        with pytest.raises(ValueError):
            act(s, p["id"], action)
    assert p["refund"] == 840000 and s["bookings"][0]["total"] == 660000
    assert "draft" in p


def test_failure_keeps_original():
    s = initial()
    p = s["proposals"][0]
    act(s, p["id"], "approve")
    act(s, p["id"], "fail")
    assert "draft" not in p and s["bookings"][0] == p["old"]


@pytest.mark.parametrize(
    "key,action",
    [
        ("flight", "SILENCE"),
        ("unknown", "HOLD"),
        ("error", "HOLD"),
        ("breakfast", "SILENCE"),
        ("deal", "PROPOSE_SWITCH"),
    ],
)
def test_decisions(key, action):
    s = seed()
    result = replay(s, key)
    assert result["action"] == action


def test_agent_error_never_falls_back(monkeypatch):
    def fail(*args):
        raise RuntimeError()

    monkeypatch.setattr(pipeline, "review", fail)
    s = seed()
    s["engine"] = "live"
    assert replay(s, "deal")["action"] == "HOLD"
    assert not s["proposals"]


def test_savings_include_charges():
    s = seed()
    offer = sample_offer("deal")
    offer["extra"] = 30000
    assert compare(s["bookings"][0], offer, s["profile"], s["now"])["gain"] == 150000


def test_competing_clicks_and_reload(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "data.db")
    with TestClient(main.app) as c:
        state = c.get("/api/dashboard").json()
        command = {
            "action": "approve",
            "key": state["proposals"][0]["id"],
            "version": 0,
        }
        with ThreadPoolExecutor(2) as pool:
            codes = list(
                pool.map(
                    lambda _: c.post("/api/commands", json=command).status_code,
                    range(2),
                )
            )
        assert sorted(codes) == [200, 409]
        assert c.get("/api/dashboard").json()["proposals"][0]["status"] == "APPROVED"
