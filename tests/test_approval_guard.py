from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage

from agent.executor import resume_hitl_cancellation, start_hitl_cancellation
from agent.usage import extract_usage
from backend import pipeline
from backend.domain import seed
from backend.hotel_feed import recheck_proposal


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path))
    state = seed()
    pipeline.replay(state, "deal")
    return state, state["proposals"][0]


@pytest.mark.parametrize("change", ["price", "terms", "missing", "booking"])
def test_approval_blocks_changed_input(demo, change):
    state, p = demo
    latest = state["offers"][p["old"]["id"]]
    if change == "price":
        latest["total"] += 5000
    elif change == "terms":
        latest["source"] += " 환불 불가"
    elif change == "missing":
        state["bookings"].clear()
    else:
        next(b for b in state["bookings"] if b["id"] == p["old"]["id"])["total"] += 1000
    preview = recheck_proposal(state, p)
    assert preview["changed"] and preview["decision"] == "HOLD"
    pipeline.act(state, p["id"], "approve")
    assert p["status"] == "WITHDRAWN"
    assert p["approvalCheck"]["externalLookup"] is False


@pytest.mark.parametrize("sent", [True, False, None])
def test_smtp_receipt_and_single_dispatch(demo, monkeypatch, sent):
    _, p = demo
    monkeypatch.setenv("GMAIL_USER", "sender@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "dummy")
    with patch("smtplib.SMTP_SSL") as smtp:
        if sent is False:
            smtp.return_value.__enter__.return_value.sendmail.side_effect = OSError()
        if sent is None:
            monkeypatch.setenv("GMAIL_APP_PASSWORD", "")
        t = start_hitl_cancellation(p, "test@example.com", allow_smtp=True)
        assert t["mode"] == "local_hitl_graph" and t["allowSmtp"]
        smtp.assert_not_called()
        r = resume_hitl_cancellation(t["threadId"], "approve")
        assert r["executed"] is bool(sent)
        assert r["dispatch"]["mode"] == ("gmail_smtp_sent" if sent else "gmail_smtp_unknown")
        with pytest.raises(ValueError):
            resume_hitl_cancellation(t["threadId"], "approve")
        if sent:
            call = smtp.return_value.__enter__.return_value.sendmail
            call.assert_called_once()
            assert call.call_args.args[1] == ["test@example.com"]


def test_cost():
    usage = extract_usage([AIMessage(content="x", usage_metadata={
        "input_tokens": 1000, "output_tokens": 200, "total_tokens": 1200})])
    assert usage["estimatedKrw"] == 1.12


def test_final_pause_rechecks_before_dispatch(demo, tmp_path, monkeypatch):
    from backend import main
    state, p = demo
    monkeypatch.setenv("REBOOK_DB", str(tmp_path / "guard.sqlite"))
    monkeypatch.setattr(main, "DB", tmp_path / "guard.sqlite")
    monkeypatch.setattr(main, "JUDGE", True)
    pipeline.act(state, p["id"], "approve")
    pipeline.act(state, p["id"], "confirm")
    main.save(state, 0)
    main.command(main.Command(version=1, action="hitl_start", key=p["id"], recipient="test@example.com"))
    saved = main.read()
    paused = saved["proposals"][0]["hitl"]
    assert paused["allowSmtp"] is False
    saved["offers"][p["old"]["id"]]["total"] += 1000
    main.save(saved, 2)
    with patch("backend.main.resume_hitl_cancellation") as resume:
        main.command(main.Command(version=3, action="hitl_resume", key=paused["threadId"], decision="approve"))
        resume.assert_not_called()
    assert main.read()["proposals"][0]["status"] == "ON_HOLD"
    resume_hitl_cancellation(paused["threadId"], "reject")


def test_hitl_pending_survives_server_restart(demo):
    import agent.executor as executor

    _, p = demo
    paused = start_hitl_cancellation(p, "restart-test@example.com", allow_smtp=False)
    tid = paused["threadId"]

    # Simulate full process restart: clear in-memory checkpointer & pending registry
    executor._HITL_AGENTS.clear()
    executor._HITL_CHECKPOINTER = None

    restored = executor.get_hitl_thread(tid)
    assert restored is not None and restored["proposalId"] == p["id"]
    resumed = resume_hitl_cancellation(tid, "approve")
    assert resumed["status"] == "RESUMED_APPROVED"
    assert resumed["mode"] == "rehydrated_hitl_graph"
    assert resumed["executed"] is True
    assert executor.get_hitl_thread(tid) is None
    with pytest.raises(ValueError):
        resume_hitl_cancellation(tid, "approve")


def test_index_returns_helpful_503_when_dist_missing(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from backend import main

    monkeypatch.setattr(main, "DIST", tmp_path / "missing-dist")
    client = TestClient(main.app)
    res = client.get("/")
    assert res.status_code == 503
    assert "npm.cmd run build" in res.text


def test_hitl_start_discards_previous_thread_and_blocks_old_recipient(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import agent.executor as executor
    import backend.main as main

    monkeypatch.setattr(main, "DB", tmp_path / "hitl-supersede.sqlite")
    monkeypatch.setattr(main, "JUDGE", False)
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))

    sent = []

    def fake_send_real_email(to_addr, subject, body):
        sent.append((to_addr, subject, body))
        return {"sent": True}

    import services.email_service as email_service

    monkeypatch.setattr(email_service, "send_real_email", fake_send_real_email)

    s = main.read()
    p = s["proposals"][0]
    p["status"] = "REQUESTED"
    p["receipt"] = {"number": "NEW-9001", "total": 660000, "at": s["now"]}
    main.save(s, s["version"])

    client = TestClient(main.app)
    s1 = client.post(
        "/api/commands",
        json={
            "action": "hitl_start",
            "key": p["id"],
            "recipient": "old@partner.org",
            "version": client.get("/api/dashboard").json()["version"],
        },
    )
    assert s1.status_code == 200
    old_tid = s1.json()["proposals"][0]["hitl"]["threadId"]

    s2 = client.post(
        "/api/commands",
        json={
            "action": "hitl_start",
            "key": p["id"],
            "recipient": "new@partner.org",
            "version": s1.json()["version"],
        },
    )
    assert s2.status_code == 200
    new_tid = s2.json()["proposals"][0]["hitl"]["threadId"]
    assert old_tid != new_tid

    # Old thread must be purged from both memory and disk immediately.
    assert executor.get_hitl_thread(old_tid) is None

    # Attempting to approve the old thread must fail without calling SMTP.
    r_old = client.post(
        "/api/commands",
        json={
            "action": "hitl_resume",
            "key": old_tid,
            "decision": "approve",
            "version": s2.json()["version"],
        },
    )
    assert r_old.status_code == 422
    assert sent == []

    # Current active thread still succeeds and sends ONLY to new@partner.org.
    r_new = client.post(
        "/api/commands",
        json={
            "action": "hitl_resume",
            "key": new_tid,
            "decision": "approve",
            "version": client.get("/api/dashboard").json()["version"],
        },
    )
    assert r_new.status_code == 200
    assert len(sent) == 1
    assert sent[0][0] == "new@partner.org"


def test_hitl_resume_blocks_superseded_thread_even_if_present_on_disk(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import agent.executor as executor
    import backend.main as main

    monkeypatch.setattr(main, "DB", tmp_path / "hitl-race.sqlite")
    monkeypatch.setattr(main, "JUDGE", False)
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))

    sent = []

    def fake_send_real_email(to_addr, subject, body):
        sent.append((to_addr, subject, body))
        return {"sent": True}

    import services.email_service as email_service

    monkeypatch.setattr(email_service, "send_real_email", fake_send_real_email)

    s = main.read()
    p = s["proposals"][0]
    p["status"] = "REQUESTED"
    p["receipt"] = {"number": "NEW-9002", "total": 660000, "at": s["now"]}
    main.save(s, s["version"])

    client = TestClient(main.app)
    s1 = client.post(
        "/api/commands",
        json={
            "action": "hitl_start",
            "key": p["id"],
            "recipient": "old@partner.org",
            "version": client.get("/api/dashboard").json()["version"],
        },
    )
    old_tid = s1.json()["proposals"][0]["hitl"]["threadId"]
    # Snapshot old thread disk payload before superseding it
    old_disk_path = executor._hitl_store_path(old_tid)
    old_disk_payload = old_disk_path.read_text(encoding="utf-8")

    s2 = client.post(
        "/api/commands",
        json={
            "action": "hitl_start",
            "key": p["id"],
            "recipient": "new@partner.org",
            "version": s1.json()["version"],
        },
    )
    new_tid = s2.json()["proposals"][0]["hitl"]["threadId"]
    assert not old_disk_path.exists()

    # Re-inject stale thread file on disk to simulate race/replay condition
    old_disk_path.write_text(old_disk_payload, encoding="utf-8")

    r_old = client.post(
        "/api/commands",
        json={
            "action": "hitl_resume",
            "key": old_tid,
            "decision": "approve",
            "version": s2.json()["version"],
        },
    )
    assert r_old.status_code == 200
    assert sent == []
    state_after = r_old.json()
    assert state_after["proposals"][0]["hitl"]["threadId"] == new_tid
    assert state_after["proposals"][0].get("mailAttempted") is not True
    assert any(h["action"] == "HITL_BLOCKED" and h.get("threadId") == old_tid for h in state_after["history"])
    assert not old_disk_path.exists()



