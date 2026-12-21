import json
from unittest.mock import Mock

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

import cloud_watch
from agent import alternatives as agent_hotels
from backend import alternatives as hotels
from backend import mail, main, pipeline
from backend.domain import ROOT, fingerprint, sample_offer, seed
from services import email_service, github_actions


@pytest.mark.parametrize("fault", ["unit", "missing", "refund", "duplicate"])
def test_cannot_rank_unsafe_model_clear(fault):
    s = seed()
    old = s["bookings"][0]
    search = hotels.example(old)
    review = json.loads(
        (ROOT / "evaluation/records/demo.json").read_text(encoding="utf8")
    )["review"]
    item = next(x for x in review["assessments"] if x["code"] == "B")
    if fault == "unit":
        item["charges"][0]["unit"] = "stay"
    elif fault == "missing":
        item["charges"] = []
    elif fault == "duplicate":
        item["charges"] *= 2
    else:
        search.quotes[1].policy += " 기한 내 취소에도 예약금 절반을 공제합니다."
    result = hotels.rank(old, s["profile"], s["now"], search, review)
    assert "B" not in result["ranking"]
    assert result["rows"][1]["decision"] == "HOLD"


def select_quality():
    s = pipeline.initial()
    old = s["bookings"][0]
    search = hotels.example(old)
    search.priority = "quality"
    hotels.review_hotels(s, old["id"], search, "archive")
    hotels.select_hotel(s, s["comparison"])
    return s, s["proposals"][0]


@pytest.mark.parametrize("approved", [False, True])
def test_independent_offer_preserves_user_selection(approved):
    s, p = select_quality()
    if approved:
        pipeline.act(s, p["id"], "approve")
    deal = dict(sample_offer("deal"), total=400000)
    pipeline.evaluate(s, p["old"]["id"], deal, "new")
    mail.route_offer(s, p["old"], deal, "corrected", 100, True)
    assert pipeline.active(s, p["old"]["id"]) is p
    assert p["status"] == ("APPROVED" if approved else "PROPOSED")


def test_approved_standard_offer_survives_unrelated_vendor():
    s = pipeline.initial()
    p = s["proposals"][0]
    pipeline.act(s, p["id"], "approve")
    deal = dict(sample_offer("deal"), total=400000, platform="other")
    mail.route_offer(s, p["old"], deal, "new", 100, False)
    mail.route_offer(s, p["old"], deal, "update", 101, True)
    assert p["status"] == "APPROVED"
    pipeline.replay(s, "increase")
    assert p["status"] == "WITHDRAWN"


def test_rejected_hotel_stays_rejected_after_relabelling():
    s, p = select_quality()
    legacy = p["old"]["id"] + fingerprint(p["offer"])
    pipeline.act(s, p["id"], "reject")
    offer = dict(p["offer"], platform="비교 견적 F", id="quote-F")
    for rejected in (s["rejected"], [legacy]):
        assert hotels.rejected_quote(p["old"], offer, rejected)
        assert not hotels.rejected_quote(p["old"], dict(offer, total=100000), rejected)


def test_cloud_cache_encrypted_account_bound(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_STATE_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("GMAIL_USER", "demo@example.org")
    checkpoint = tmp_path / "state.enc"
    calls = []

    def tick(*, notify):
        data = main.read()
        assert (
            data["clock"] == "real"
            and data["engine"] == "live"
            and not data["bookings"]
        )
        assert data["processed"] == calls
        calls.append("gmail-event")
        data["processed"].append("gmail-event")
        main.save(data, data["version"])
        assert not notify

    monkeypatch.setattr(cloud_watch, "run_once", tick)
    db = main.DB
    cloud_watch.run(checkpoint)
    cloud_watch.run(checkpoint)
    assert len(calls) == 2 and main.DB == db
    assert b"gmail-event" not in checkpoint.read_bytes()
    monkeypatch.setenv("GMAIL_USER", "else@example.org")
    with pytest.raises(RuntimeError):
        cloud_watch.run(checkpoint)


def test_cloud_watch_syncs_and_restores_local_profile_and_memory(tmp_path, monkeypatch):
    from agent.workspace import append_memory_rule, learned_rules

    monkeypatch.setenv("REBOOK_STATE_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("GMAIL_USER", "demo@example.org")
    local_db = tmp_path / "local.sqlite"
    local_ws = tmp_path / "local-ws"
    checkpoint = tmp_path / "state.enc"
    monkeypatch.setattr(main, "DB", local_db)
    monkeypatch.setenv("REBOOK_WORKSPACE", str(local_ws))

    state = main.read()
    state["profile"]["minimum"] = 50000
    main.save(state, state["version"])
    append_memory_rule("22㎡ 미만 객실은 거절", source="테스트")

    cloud_watch.sync_local_to_checkpoint(checkpoint)
    assert "22㎡ 미만".encode() not in checkpoint.read_bytes()

    observed = {}

    def tick(*, notify):
        observed["minimum"] = main.read()["profile"]["minimum"]
        observed["rules"] = learned_rules()

    monkeypatch.setattr(cloud_watch, "run_once", tick)
    cloud_watch.run(checkpoint)
    assert observed["minimum"] == 50000
    assert any("22㎡ 미만 객실은 거절" in r for r in observed["rules"])


def test_cancel_draft_is_approved_once(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "demo.db")
    monkeypatch.setenv("GMAIL_USER", "demo@example.org")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "test")
    monkeypatch.setenv("CANCEL_RECIPIENT_EMAIL", "other@example.org")
    smtp = Mock()
    smtp.return_value.__enter__ = Mock(return_value=smtp)
    smtp.return_value.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", smtp)
    client = TestClient(main.app)
    s = main.read()
    p = s["proposals"][0]
    payload = {"to": "target@example.org", "proposal_id": p["id"]}

    def send(**updates):
        return client.post("/api/send-email", json=dict(payload, **updates)).status_code

    assert send() == 409
    for step in ("approve", "confirm", "request"):
        pipeline.act(s, p["id"], step)
    main.save(s, s["version"])
    payload["body"] = p["draft"]
    assert send(body="wrong") == 409
    assert send(to="a@example.org,b@example.org") == 422
    assert send() == 409
    smtp.assert_not_called()
    s = pipeline.initial()
    p = s["proposals"][0]
    pipeline.act(s, p["id"], "approve")
    main.confirm_receipt(
        s, p["id"], main.Receipt(number="TEST-NEW", total=660000, terms_checked=True)
    )
    pipeline.act(s, p["id"], "request")
    main.save(s, main.read()["version"])
    payload.update(proposal_id=p["id"], body=p["draft"])
    assert send() == 200
    assert send() == 409
    assert [h["action"] for h in main.read()["history"][:2]] == [
        "MAIL_SENT",
        "MAIL_ATTEMPT",
    ]
    smtp.sendmail.assert_called_once()
    assert smtp.sendmail.call_args.args[1] == [payload["to"]]


def test_settings_and_cloud_controls(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", "demo-token")
    monkeypatch.setenv("GMAIL_USER", "demo@example.org")
    monkeypatch.setenv("GOOGLE_API_KEY", "demo")
    client = TestClient(main.app)
    response = client.post(
        "/api/env-config", json={"google_api_key": "fake-test-value"}
    )
    assert response.status_code == 200 and "fake-test-value" not in response.text
    assert response.json()["gmail_user"] == "demo@example.org"
    assert (
        client.post(
            "/api/env-config", json={"github_token": "token\nOTHER=value"}
        ).status_code
        == 422
    )
    assert (tmp_path / ".env").read_text().strip() == "GOOGLE_API_KEY=fake-test-value"
    remote = Mock()
    remote.get.return_value.json.return_value = {"state": "active"}
    monkeypatch.setattr(github_actions, "requests", remote)
    assert client.get("/api/cloud-watch").json()["active"]
    assert not client.post("/api/cloud-watch", json={"enabled": False}).json()["active"]
    assert remote.put.call_args.args[0].endswith("/disable")


@pytest.mark.parametrize("recover", [True, False])
def test_transient_model_error_retries_once(monkeypatch, recover):
    class GoogleAPIError(Exception):
        pass

    calls = []

    def attempt(context, quotes, trace):
        calls.append(1)
        trace.append({"tool": "read_trip", "result": len(calls)})
        if len(calls) == 1 or not recover:
            raise GoogleAPIError()
        return json.loads(
            (ROOT / "evaluation/records/demo.json").read_text(encoding="utf8")
        )["review"]

    monkeypatch.setattr(agent_hotels, "_investigate", attempt)
    monkeypatch.setattr("time.sleep", lambda _: None)
    s = seed()
    old = s["bookings"][0]
    result = hotels.run(old, s["profile"], s["now"], hotels.example(old))
    assert len(calls) == 2
    assert result["trace"][0]["tool"] == "retry"
    assert result["trace"][1]["result"] == 2
    assert result["ranking"] == (["A", "B", "C"] if recover else [])


def test_watcher_only_notifies_for_new_proposals(monkeypatch):
    import watcher

    state = seed()
    state["engine"] = "live"
    notify = Mock()
    monkeypatch.setattr(watcher, "is_gmail_configured", lambda: True)
    monkeypatch.setattr(watcher, "read", lambda: state)
    monkeypatch.setattr(watcher, "check_deadlines", Mock())
    monkeypatch.setattr(watcher, "save", Mock())
    monkeypatch.setattr(watcher, "send_proactive_alert_email", notify)

    def next_proposal(data):
        data["proposals"].append(
            dict(pipeline.initial()["proposals"][0], id=str(len(data["proposals"])))
        )

    monkeypatch.setattr(watcher, "sync_mail", next_proposal)
    watcher.run_once()
    notify.assert_not_called()
    watcher.run_once(notify=True)
    notify.assert_called_once()
    assert state["clock"] == "real"


def test_encrypted_cloud_selection(tmp_path, monkeypatch):
    import json
    import watcher
    key = Fernet.generate_key()
    monkeypatch.setenv("REBOOK_STATE_KEY", key.decode())
    monkeypatch.setenv("GMAIL_USER", "owner@example.org")
    monkeypatch.setattr(main, "DB", tmp_path / "local.db")
    state = main.read()
    bid = state["bookings"][0]["id"]
    state["monitor"] = {"active": True, "mode": "live", "bookingIds": [bid]}
    main.save(state, state["version"])
    sync = Mock()
    monkeypatch.setattr(watcher, "is_gmail_configured", lambda: True)
    monkeypatch.setattr(watcher, "sync_mail", sync)
    monkeypatch.setattr(watcher, "check_deadlines", Mock())
    def tick():
        prefs = cloud_watch.local_preferences()
        token = Fernet(key).encrypt(json.dumps(prefs).encode()).decode()
        monkeypatch.setenv("REBOOK_SCOPE_ENC", token)
        cloud_watch.run(tmp_path / "cloud.enc")
    tick()
    assert sync.call_args.kwargs == {"booking_ids": {bid}, "include_confirmations": False}
    assert [b["id"] for b in sync.call_args.args[0]["bookings"]] == [bid]
    state = main.read()
    state["monitor"]["active"] = False
    main.save(state, state["version"])
    tick()
    assert sync.call_count == 1


def test_opt_in_publisher_sends_only_ciphertext(monkeypatch):
    import json
    import requests
    key = Fernet.generate_key()
    monkeypatch.setenv("REBOOK_STATE_KEY", key.decode())
    monkeypatch.setenv("GITHUB_TOKEN", "fake-local-test")
    patch = Mock(return_value=Mock(status_code=404))
    post = Mock(return_value=Mock(status_code=201))
    monkeypatch.setattr(requests, "patch", patch)
    monkeypatch.setattr(requests, "post", post)
    prefs = {"memory": "private text", "bookings": [{"id": "private-booking"}]}
    cloud_watch.publish_preferences(prefs)
    for call in (patch, post):
        value = call.call_args.kwargs["json"]["value"]
        assert "private" not in value
        assert json.loads(Fernet(key).decrypt(value.encode())) == prefs
