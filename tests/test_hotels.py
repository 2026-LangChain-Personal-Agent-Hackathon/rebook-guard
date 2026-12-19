import json

import pytest

from backend import alternatives as hotels
from backend.domain import ROOT, compare, seed
from backend.pipeline import act, change_profile, initial


def prepare(priority="price"):
    s = initial()
    old = s["bookings"][0]
    search = hotels.example(old)
    search.priority = priority
    hotels.review_hotels(s, old["id"], search, "archive")
    return s


def test_same_quotes_different_priorities():
    assert prepare()["history"][0]["ranking"] == ["A", "B", "C"]
    s = prepare("quality")
    assert s["history"][0]["ranking"] == ["C", "B", "A"]
    hotels.select_hotel(s, s["comparison"])
    p = s["proposals"][0]
    assert p["offer"]["title"] == "요츠바 스테이"
    assert (
        compare(p["old"], p["offer"], s["profile"], s["now"])["decision"] == "SILENCE"
    )
    for step in ("approve", "confirm", "request", "cancelled", "refund"):
        act(s, p["id"], step)
    assert p["old"]["id"] in p["draft"]
    assert s["bookings"][0]["title"] == p["offer"]["title"]


def test_expired_or_replaced_review_cannot_be_selected():
    s = prepare()
    s["now"] = "2027-01-13T00:00:00+09:00"
    with pytest.raises(ValueError):
        hotels.select_hotel(s, s["comparison"])
    s = prepare()
    change_profile(s, dict(s["profile"], minimum=210000))
    with pytest.raises(ValueError):
        hotels.select_hotel(s, s["comparison"])


def test_changed_input_and_missing_evidence():
    s = seed()
    old = s["bookings"][0]
    search = hotels.example(old)
    search.quotes[0].bill = "견적 수정"
    with pytest.raises(ValueError):
        hotels.review_hotels(s, old["id"], search, "archive")
    data = json.loads(
        (ROOT / "evaluation/records/demo.json").read_text(encoding="utf8")
    )
    for item in data["review"]["assessments"]:
        item["evidence"] = []
    result = hotels.rank(old, s["profile"], s["now"], search, data["review"])
    assert not result["ranking"]


def test_outage_cannot_replace_active_proposal(monkeypatch):
    def offline(*args):
        raise TimeoutError()

    monkeypatch.setattr(hotels, "investigate", offline)
    s = initial()
    s["engine"] = "live"
    old = s["bookings"][0]
    hotels.review_hotels(s, old["id"], hotels.example(old), "live")
    assert s["history"][0]["error"] == "TimeoutError"
    with pytest.raises(ValueError):
        hotels.select_hotel(s, s["comparison"])
    assert s["proposals"][0]["status"] == "PROPOSED"
