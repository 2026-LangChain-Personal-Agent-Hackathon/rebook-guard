from datetime import datetime

import pytest

from backend import mail, pipeline
from backend.domain import sample_offer, seed


def opened():
    s = seed()
    pipeline.replay(s, "deal")
    return s, s["proposals"][0]


def test_limit_reassessment():
    s, p = opened()
    assert p["ceiling"] == 740000
    pipeline.change_profile(s, dict(s["profile"], payment_limit=500000))
    assert p["status"] == "WITHDRAWN"
    pipeline.change_profile(s, dict(s["profile"], payment_limit=670000))
    assert s["proposals"][0]["ceiling"] == 670000


def test_real_approval_clock(monkeypatch):
    s, p = opened()
    s["clock"] = "real"

    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2027, 1, 13, 0, 0, tzinfo=tz)

    monkeypatch.setattr(pipeline, "datetime", Clock)
    pipeline.act(s, p["id"], "approve")
    assert p["status"] == "WITHDRAWN"


def test_recovery():
    s, p = opened()
    for step in ["approve", "confirm"]:
        pipeline.act(s, p["id"], step)
    pipeline.replay(s, "expiry")
    r = pipeline.recovery(s, p)
    assert (r["newFee"], r["oldFee"]) == (0, 280000)
    with pytest.raises(ValueError):
        pipeline.act(s, p["id"], "request")
    pipeline.act(s, p["id"], "resolve_new_cancelled")
    assert p["status"] == "RECOVERED" and s["bookings"][0] == p["old"]
    assert not pipeline.active(s, p["old"]["id"])


def test_mail_revision_and_stale_delivery(monkeypatch):
    s = seed()
    alerts = []
    monkeypatch.setattr(mail, "fetch_gmail_booking_confirmations", list)
    monkeypatch.setattr(mail, "fetch_gmail_price_alerts", lambda: alerts)
    monkeypatch.setattr(
        mail,
        "extract",
        lambda text: dict(sample_offer("deal"), total=int(text.splitlines()[-1])),
    )

    def push(subject, price, minute):
        alerts.insert(
            0,
            {
                "raw_email_subject": subject,
                "raw_email_body": str(price),
                "received_at": f"Sun, 20 Dec 2026 01:{minute:02}:00 +0900",
            },
        )
        mail.sync_mail(s)

    push("특가", 660000, 1)
    p = s["proposals"][0]
    pipeline.act(s, p["id"], "approve")
    push("가격 정정", 810000, 5)
    assert p["status"] == "WITHDRAWN"
    with pytest.raises(ValueError):
        pipeline.act(s, p["id"], "confirm")
    push("가격 정정", 610000, 3)
    assert not pipeline.active(s, p["old"]["id"])
    assert s["history"][0]["action"] == "SILENCE"


def test_independent_vendor():
    s, p = opened()
    mail.route_offer(
        s,
        p["old"],
        dict(sample_offer("deal"), platform="Other", total=810000),
        "mail-2",
        2,
        False,
    )
    assert p["status"] == "PROPOSED"


def test_unverified_breakfast():
    s, p = opened()
    event = pipeline.replay(s, "partial")
    assert event["action"] == "HOLD" and p["status"] == "WITHDRAWN"


def test_agent_supplement(monkeypatch):
    from backend.domain import Verdict

    def review(*args):
        args[-1].append({"tool": "price_breakfast", "result": {"extra": 105000}})
        return Verdict(
            decision="PROPOSE_SWITCH", reason="test", plan=["test"], evidence=["test"]
        )

    monkeypatch.setattr(pipeline, "review", review)
    s = seed()
    s["engine"] = "live"
    event = pipeline.replay(s, "partial")
    assert (
        event["action"] == "SILENCE" and event["gain"] == 75000 and not s["proposals"]
    )


def test_delayed_confirmation(monkeypatch):
    s = seed()
    hotel = s["bookings"].pop(0)
    monkeypatch.setattr(
        mail,
        "fetch_gmail_booking_confirmations",
        lambda: [{"subject": "booking", "body": "a"}],
    )
    monkeypatch.setattr(
        mail,
        "fetch_gmail_price_alerts",
        lambda: [{"raw_email_subject": "deal", "raw_email_body": "b"}],
    )

    def extract(text):
        if text.startswith("booking"):
            raise TimeoutError()
        return sample_offer("deal")

    monkeypatch.setattr(mail, "extract", extract)
    mail.sync_mail(s)
    assert not s["processed"]
    monkeypatch.setattr(
        mail,
        "extract",
        lambda text: hotel if text.startswith("booking") else sample_offer("deal"),
    )
    mail.sync_mail(s)
    assert s["proposals"][0]["old"]["id"] == hotel["id"]


def test_correction_after_confirmation_blocks_cancellation():
    s, p = opened()
    for step in ("approve", "confirm"):
        pipeline.act(s, p["id"], step)
    mail.route_offer(
        s, p["old"], dict(sample_offer("deal"), total=810000), "mail-3", 3, True
    )
    assert p["status"] == "ON_HOLD"
    with pytest.raises(ValueError):
        pipeline.act(s, p["id"], "request")


def test_archive_is_synthetic_and_complete():
    import json

    from backend.domain import ROOT

    captures = json.loads(
        (ROOT / "frontend/public/captures.json").read_text(encoding="utf8")
    )
    assert len(captures) == 6
    for run in captures:
        assert run["bookingId"] in {"AGD-2026-88412", "TRP-2026-55190"}
        assert run["engine"] == "live" and not run["error"]
        assert {
            "read_booking",
            "read_offer",
            "read_history",
            "read_profile",
            "verify_terms",
        } <= {t["tool"] for t in run["trace"]}
        assert "@gmail.com" not in json.dumps(run).lower()
    assert captures[0]["gain"] == 75000 and captures[0]["offer"]["extra"] == 105000


def test_ambiguous_revision_does_not_approve():
    s = seed()
    b = s["bookings"][0]
    mail.route_offer(s, b, sample_offer("deal"), "mail-original", 42, False)
    p = s["proposals"][0]
    mail.route_offer(s, b, sample_offer("better"), "mail-uncertain", 42, True)
    assert s["history"][0]["action"] == "HOLD"
    with pytest.raises(ValueError):
        pipeline.act(s, p["id"], "approve")


def test_exact_limit_is_allowed():
    s = seed()
    s["profile"]["payment_limit"] = 660000
    assert pipeline.replay(s, "deal")["action"] == "PROPOSE_SWITCH"
    assert s["proposals"][0]["ceiling"] == 660000
