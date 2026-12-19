import pytest

from backend import pipeline
from backend.domain import sample_offer, seed
from backend.terms import inspect_terms


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("breakfast", "SILENCE"),
        ("unknown", "HOLD"),
        ("onsite", "SILENCE"),
        ("conflict", "HOLD"),
        ("unclear", "HOLD"),
    ],
)
def test_rules_during_outage(monkeypatch, key, expected):
    s = seed()
    s["engine"] = "live"
    monkeypatch.setattr(
        pipeline, "review", lambda *args: pytest.fail("unexpected model call")
    )
    event = pipeline.replay(s, key)
    assert event["action"] == expected and not event["error"] and not s["proposals"]


def test_fee_not_counted_twice():
    offer = dict(sample_offer("onsite"), extra=90000)
    assert inspect_terms(offer)["extra"] == 90000
    assert inspect_terms(dict(offer, extra=50000))["hold"]


def test_after_deadline_is_not_conflict():
    offer = sample_offer("deal")
    offer["source"] += "\n무료 취소 종료 이후 환불 불가"
    assert not inspect_terms(offer)["hold"]


def test_revision_during_outage(monkeypatch):
    s = seed()
    pipeline.replay(s, "deal")
    p = s["proposals"][0]
    pipeline.act(s, p["id"], "approve")
    s["engine"] = "live"
    monkeypatch.setattr(
        pipeline, "review", lambda *args: pytest.fail("unexpected model call")
    )
    pipeline.replay(s, "increase")
    assert p["status"] == "WITHDRAWN"
    with pytest.raises(ValueError):
        pipeline.act(s, p["id"], "confirm")


def test_conflict_after_another_sentence():
    offer = sample_offer("deal")
    offer["source"] += " 무료 취소 종료 후 수수료 부과. 결제 즉시 환불 불가"
    assert inspect_terms(offer)["hold"]


def test_known_fee_under_budget_requires_review(monkeypatch):
    state = seed()
    state["engine"] = "live"
    state["profile"]["minimum"] = 50000

    def unavailable(*args):
        assert args[1]["extra"] == 90000
        raise TimeoutError()

    monkeypatch.setattr(pipeline, "review", unavailable)
    event = pipeline.replay(state, "onsite")
    assert event["action"] == "HOLD" and event["error"] == "TimeoutError"
    assert not state["proposals"]
