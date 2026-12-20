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
