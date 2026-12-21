from copy import deepcopy

from fastapi.testclient import TestClient

from backend import main
from backend.domain import Reservation, seed
from backend.onboarding import confirm_bookings, setup_state, stage_manual


def test_staged_flight_must_be_confirmed():
    state = seed()
    flight = dict(
        state["bookings"][1], id="new-flight", end=state["bookings"][1]["start"]
    )
    stage_manual(state, Reservation.model_validate(flight))
    assert all(b["id"] != "new-flight" for b in state["bookings"])
    assert setup_state(state)["candidates"][0]["id"] == "new-flight"
    confirm_bookings(state, ["new-flight"])
    assert state["setup"]["selected"] == ["new-flight"]
    assert any(b["id"] == "new-flight" for b in state["bookings"])


def test_setup_demo_monitor_does_not_use_email(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "JUDGE", True)
    monkeypatch.setattr(main, "DB", tmp_path / "judge.sqlite")
    client = TestClient(main.app)
    state = client.get("/api/dashboard").json()
    old = state["bookings"][0]

    def command(action, **body):
        nonlocal state
        res = client.post(
            "/api/commands",
            json={"version": state["version"], "action": action, **body},
        )
        assert res.status_code == 200, res.text
        state = res.json()

    profile = dict(
        state["profile"],
        destination="Test",
        trip_start=old["start"],
        trip_end=old["end"],
        travelers=old["guests"],
    )
    command("setup_plan", profile=profile)
    assert state["setup"]["step"] == 2
    response = client.post(
        "/api/commands", json={"version": state["version"], "action": "setup_import"}
    )
    assert response.status_code == 422
    command("setup_confirm", selected=[old["id"]])
    command("monitor_start")
    assert state["monitor"]["mode"] == "demo" and state["monitor"]["active"]
    command("monitor_check")
    assert state["monitor"]["status"] == "ok"
    command("monitor_stop")
    assert not state["monitor"]["active"] and state["setup"]["step"] == 3


def test_scheduled_monitor_scopes_selected_bookings(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "JUDGE", False)
    monkeypatch.setattr(main, "DB", tmp_path / "scheduled.sqlite")
    monkeypatch.setattr(main, "manual_session", lambda: None)
    state = main.read()
    bid = state["bookings"][0]["id"]
    state["monitor"] = {
        "active": True,
        "mode": "live",
        "bookingIds": [bid],
        "nextAt": 0,
    }
    state["engine"] = "live"
    main.save(state, state["version"])
    calls = []
    from backend import mail

    def sync(s, **kwargs):
        calls.append(deepcopy(kwargs))

    monkeypatch.setattr(mail, "sync_mail", sync)
    from time import monotonic, sleep

    with TestClient(main.app):
        deadline = monotonic() + 6
        while not calls and monotonic() < deadline:
            sleep(0.05)
        while main.read()["monitor"].get("status") != "ok" and monotonic() < deadline:
            sleep(0.05)
    assert calls == [
        {"mailbox": None, "booking_ids": {bid}, "include_confirmations": False}
    ]
    assert main.read()["monitor"]["status"] == "ok"
    main.scheduled_monitor()
    assert len(calls) == 1


def test_scheduled_monitor_notifies_without_calling_unscoped_watcher(
    tmp_path, monkeypatch
):
    import watcher
    from backend import mail
    from services import email_service

    monkeypatch.setattr(main, "JUDGE", False)
    monkeypatch.setattr(main, "DB", tmp_path / "notify.sqlite")
    monkeypatch.setattr(main, "manual_session", lambda: None)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("REBOOK_APP_URL", raising=False)

    state = main.read()
    bid = state["bookings"][0]["id"]
    state["monitor"] = {
        "active": True,
        "mode": "live",
        "bookingIds": [bid],
        "nextAt": 0,
    }
    state["engine"] = "live"
    main.save(state, state["version"])

    def fail_watcher(*_args, **_kwargs):
        raise AssertionError("scheduled_monitor must not call unscoped watcher.run_once")

    monkeypatch.setattr(watcher, "run_once", fail_watcher)

    def fake_sync(s, **_kwargs):
        s["proposals"].append(
            {
                "id": "prop-new-1",
                "old": s["bookings"][0],
                "offer": s["bookings"][0],
                "gain": 120000,
                "fee": 0,
                "status": "PROPOSED",
                "reason": "테스트 절약",
                "plan": [],
                "at": s["now"],
            }
        )

    monkeypatch.setattr(mail, "sync_mail", fake_sync)
    monkeypatch.setattr(email_service, "is_gmail_configured", lambda: True)
    sent = []
    monkeypatch.setattr(
        email_service,
        "send_proactive_alert_email",
        lambda **kwargs: sent.append(kwargs) or {"sent": True},
    )

    main.scheduled_monitor()
    assert len(sent) == 1
    assert sent[0]["net_gain_krw"] == 120000
    assert sent[0]["booking_url"] == "http://127.0.0.1:8765"
    final_state = main.read()
    new_prop = next(p for p in final_state["proposals"] if p["id"] == "prop-new-1")
    assert new_prop["alertPending"] is False
    assert any(h["action"] == "ALERT_SENT" for h in final_state["history"])


def test_scheduled_monitor_records_alert_failure_and_retries_next_cycle(
    tmp_path, monkeypatch
):
    from backend import mail
    from services import email_service

    monkeypatch.setattr(main, "JUDGE", False)
    monkeypatch.setattr(main, "DB", tmp_path / "retry.sqlite")
    monkeypatch.setattr(main, "manual_session", lambda: None)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    state = main.read()
    bid = state["bookings"][0]["id"]
    state["monitor"] = {
        "active": True,
        "mode": "live",
        "bookingIds": [bid],
        "nextAt": 0,
    }
    state["engine"] = "live"
    main.save(state, state["version"])

    created = False

    def fake_sync(s, **_kwargs):
        nonlocal created
        if created:
            return
        created = True
        s["proposals"].append(
            {
                "id": "prop-retry-1",
                "old": s["bookings"][0],
                "offer": s["bookings"][0],
                "gain": 150000,
                "fee": 0,
                "status": "PROPOSED",
                "reason": "재시도 테스트",
                "plan": [],
                "at": s["now"],
            }
        )

    monkeypatch.setattr(mail, "sync_mail", fake_sync)
    monkeypatch.setattr(email_service, "is_gmail_configured", lambda: True)

    attempts = {"count": 0}

    def flaky_alert(**_kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise OSError("temporary smtp timeout")
        return {"sent": True}

    monkeypatch.setattr(email_service, "send_proactive_alert_email", flaky_alert)

    # First tick: SMTP fails -> recorded as ALERT_FAILED and kept pending.
    main.scheduled_monitor()
    after_fail = main.read()
    prop_fail = next(p for p in after_fail["proposals"] if p["id"] == "prop-retry-1")
    assert attempts["count"] == 1
    assert prop_fail["alertPending"] is True
    assert prop_fail["alertAttempts"] == 1
    assert prop_fail["alertError"] == "OSError"
    assert any(h["action"] == "ALERT_FAILED" for h in after_fail["history"])

    # Force next scheduled cycle -> pending alert is retried and succeeds.
    after_fail["monitor"]["nextAt"] = 0
    main.save(after_fail, after_fail["version"])
    main.scheduled_monitor()
    after_retry = main.read()
    prop_retry = next(p for p in after_retry["proposals"] if p["id"] == "prop-retry-1")
    assert attempts["count"] == 2
    assert prop_retry["alertPending"] is False
    assert prop_retry["alertAttempts"] == 2
    assert "alertError" not in prop_retry
    assert any(h["action"] == "ALERT_SENT" for h in after_retry["history"])


def test_pending_alert_not_retried_after_booking_removed_from_monitor(
    tmp_path, monkeypatch
):
    from backend import mail
    from services import email_service

    monkeypatch.setattr(main, "JUDGE", False)
    monkeypatch.setattr(main, "DB", tmp_path / "unscoped-retry.sqlite")
    monkeypatch.setattr(main, "manual_session", lambda: None)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    state = main.read()
    hotel_id = state["bookings"][0]["id"]
    flight_id = state["bookings"][1]["id"]
    state["monitor"] = {
        "active": True,
        "mode": "live",
        "bookingIds": [hotel_id],
        "nextAt": 0,
    }
    state["engine"] = "live"
    state["proposals"].append(
        {
            "id": "prop-removed-1",
            "old": state["bookings"][0],
            "offer": state["bookings"][0],
            "gain": 150000,
            "fee": 0,
            "status": "PROPOSED",
            "reason": "제외될 예약 알림",
            "plan": [],
            "at": state["now"],
            "alertPending": True,
            "alertAttempts": 1,
        }
    )
    # Remove hotel_id from monitored list; monitor only flight_id now.
    state["monitor"]["bookingIds"] = [flight_id]
    main.save(state, state["version"])

    monkeypatch.setattr(mail, "sync_mail", lambda _s, **_kw: None)
    monkeypatch.setattr(email_service, "is_gmail_configured", lambda: True)
    sent = []
    monkeypatch.setattr(
        email_service,
        "send_proactive_alert_email",
        lambda **kwargs: sent.append(kwargs) or {"sent": True},
    )

    main.scheduled_monitor()
    assert sent == []


def test_import_does_not_register_on_model_failure(monkeypatch):
    from backend import mail, onboarding
    from services import email_service

    state = seed()
    monkeypatch.setattr(
        email_service,
        "fetch_gmail_booking_confirmations",
        lambda **kw: [{"subject": "Booking confirmation", "body": "test"}],
    )

    class GoogleRateLimitError(Exception):
        pass

    def fail(_text):
        raise GoogleRateLimitError()

    monkeypatch.setattr(mail, "extract", fail)
    onboarding.import_bookings(state)
    assert state["setup"]["failed"] == 1
    assert state["setup"]["errors"] == ["GoogleRateLimitError"]
    assert state["setup"]["candidates"] == []
    assert len(state["bookings"]) == 2
