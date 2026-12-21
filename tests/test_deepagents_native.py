"""Tests for Deep Agents native workspace, AGENTS.md memory learning, FX/English terms, token telemetry, and interrupt_on HITL."""

from __future__ import annotations

import langchain_google_genai
from fastapi.testclient import TestClient
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agent.executor import resume_hitl_cancellation, start_hitl_cancellation
from agent.review import has_unstructured_fx_terms
from agent.usage import extract_usage, summarize_history_usage
from agent.workspace import append_memory_rule, learned_rules, read_memory, reset_memory
from backend import main, pipeline
from backend.domain import sample_offer, seed

CORE_TOOLS = ["read_booking", "read_offer", "read_profile", "read_history", "verify_terms"]


def test_workspace_memory_and_skill_sync(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    reset_memory()
    assert learned_rules() == []
    assert (tmp_path / "ws" / "skills" / "ota-terms-audit" / "SKILL.md").is_file()
    append_memory_rule("18㎡ 미만 초소형 객실은 거절한다", source="테스트")
    assert len(learned_rules()) == 1
    assert "18㎡ 미만" in read_memory()


def test_fx_english_offer_and_token_telemetry(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setenv("GOOGLE_API_KEY", "test")
    reset_memory()

    class FxScriptedModel(BaseChatModel):
        @property
        def _llm_type(self):
            return "test-fx"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, **kwargs):
            tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
            if not tool_msgs:
                calls = [{"id": n, "name": n, "args": {}} for n in CORE_TOOLS] + [
                    {
                        "id": "fx1",
                        "name": "convert_currency",
                        "args": {"amount": 200, "currency": "JPY", "multiplier": 6},
                    },
                    {
                        "id": "fx2",
                        "name": "convert_currency",
                        "args": {"amount": 1500, "currency": "JPY", "multiplier": 3},
                    },
                ]
                msg = AIMessage(
                    content="",
                    tool_calls=calls,
                    usage_metadata={"input_tokens": 3200, "output_tokens": 240, "total_tokens": 3440},
                )
            else:
                call = {
                    "id": "verdict",
                    "name": "UnstructuredVerdict",
                    "args": {
                        "decision": "PROPOSE_SWITCH",
                        "reason": "도쿄 숙박세·시설비 JPY 환산(53,010원) 반영 후에도 순이익 176,990원",
                        "evidence": ["BOOKING:1", "OFFER:3"],
                        "plan": ["최종 결제액과 현장 숙박세 JPY 5,700 확인"],
                        "extra_fee_krw": 53010,
                        "memory_rule_triggered": None,
                    },
                }
                msg = AIMessage(
                    content="",
                    tool_calls=[call],
                    usage_metadata={"input_tokens": 4100, "output_tokens": 180, "total_tokens": 4280},
                )
            return ChatResult(generations=[ChatGeneration(message=msg)])

    monkeypatch.setattr(
        langchain_google_genai, "ChatGoogleGenerativeAI", lambda **kw: FxScriptedModel()
    )
    offer = sample_offer("en_jpy_tax")
    assert has_unstructured_fx_terms(offer)

    s = seed()
    s["engine"] = "live"
    entry = pipeline.replay(s, "en_jpy_tax")
    assert entry["action"] == "PROPOSE_SWITCH", entry.get("error")
    assert entry["gain"] == 840000 - 610000 - 53010
    assert entry["usage"]["totalTokens"] == 7720
    assert entry["usage"]["llmCalls"] == 2
    assert entry["usage"]["estimatedKrw"] > 0
    assert entry["briefingPath"].startswith("/briefings/")


def test_rejection_learns_memory_and_silences_next_deal(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    reset_memory()

    s = seed()
    first = pipeline.replay(s, "memory_deal")
    assert first["action"] == "PROPOSE_SWITCH"
    pid = s["proposals"][0]["id"]

    rejected = pipeline.act(
        s,
        pid,
        "reject",
        reason="3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 안 감",
    )
    assert rejected["action"] == "REJECTED"
    assert "저층" in (rejected.get("learnedRule") or "")
    assert len(learned_rules()) == 1

    # Different offer (different price) with the same 2nd floor / near-elevator deal-breaker
    similar = sample_offer("memory_deal")
    similar["total"] = 665000
    similar["source"] = similar["source"].replace("670,000원", "665,000원")
    second = pipeline.evaluate(s, "AGD-2026-88412", similar, update=True)
    assert second["action"] == "SILENCE"
    assert second.get("memoryRuleTriggered")
    assert "AGENTS.md" in second["reason"]


def test_native_hitl_interrupt_on_approve_and_reject(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    reset_memory()

    s = seed()
    pipeline.replay(s, "deal")
    pid = s["proposals"][0]["id"]
    pipeline.act(s, pid, "approve")
    pipeline.act(s, pid, "confirm")
    proposal = s["proposals"][0]

    # 1) Start HITL -> natively paused by Deep Agents interrupt_on before send_cancellation_email
    paused = start_hitl_cancellation(proposal, "support@agoda-test.example", live=False)
    assert paused["status"] == "INTERRUPTED"
    assert paused["interruptCount"] >= 1

    # Reject path -> tool must NOT execute
    rejected = resume_hitl_cancellation(paused["threadId"], "reject", note="직접 전화로 취소할 예정")
    assert rejected["status"] == "RESUMED_REJECTED"
    assert rejected["executed"] is False

    # 2) Approve path -> tool executes and writes outbox draft
    paused2 = start_hitl_cancellation(proposal, "support@agoda-test.example", live=False)
    assert paused2["status"] == "INTERRUPTED"
    approved = resume_hitl_cancellation(paused2["threadId"], "approve")
    assert approved["status"] == "RESUMED_APPROVED"
    assert approved["executed"] is True
    assert approved["dispatch"]["savedPath"].startswith("/drafts/cancel_")


def test_memory_and_hitl_api_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(main, "DB", tmp_path / "api.sqlite")
    reset_memory()

    client = TestClient(main.app)
    dash = client.get("/api/dashboard").json()
    assert "agentMemory" in dash
    assert "tokenSummary" in dash
    assert dash["tokenSummary"]["zeroTokenFiltered"] >= 1

    r = client.post("/api/memory", json={"action": "append", "rule": "체크인 21시 마감 숙소 제외"})
    assert r.status_code == 200
    assert len(r.json()["rules"]) == 1

    usage = extract_usage([AIMessage(content="ok", usage_metadata={"input_tokens": 1000, "output_tokens": 200, "total_tokens": 1200})])
    assert usage["totalTokens"] == 1200
    summary = summarize_history_usage([{"action": "PROPOSE_SWITCH", "usage": usage}])
    assert summary["liveRuns"] == 1 and summary["totalTokens"] == 1200


def test_replay_works_while_real_monitor_active_with_imported_bookings(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(main, "DB", tmp_path / "real_clock.sqlite")
    reset_memory()

    s = seed()
    s["clock"] = "real"
    s["bookings"][0]["id"] = "AGD-2026-99101"
    s["bookings"][1]["id"] = "TRP-2026-99202"
    s["monitor"] = {"active": True, "bookingIds": ["AGD-2026-99101", "TRP-2026-99202"]}
    main.save(s, 0)

    client = TestClient(main.app)
    r_deal = client.post(
        "/api/commands",
        json={"action": "replay", "key": "deal", "version": main.read()["version"]},
    )
    assert r_deal.status_code == 200
    dash = r_deal.json()
    assert any(p["old"]["id"] == "AGD-2026-99101" for p in dash["proposals"])

    r_clock = client.post(
        "/api/commands",
        json={"action": "replay", "key": "deadline", "version": dash["version"]},
    )
    assert r_clock.status_code == 422


def test_hitl_resume_blocks_when_proposal_withdrawn_or_duplicate(tmp_path, monkeypatch):
    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(main, "DB", tmp_path / "hitl_guard.sqlite")
    reset_memory()

    s = seed()
    pipeline.replay(s, "deal")
    pid = s["proposals"][0]["id"]
    pipeline.act(s, pid, "approve")
    pipeline.act(s, pid, "confirm")
    main.save(s, 0)

    client = TestClient(main.app)
    dash = client.get("/api/dashboard").json()

    # 1) Pause HITL before cancellation email
    r_start = client.post(
        "/api/commands",
        json={
            "action": "hitl_start",
            "key": pid,
            "recipient": "support@agoda-test.example",
            "version": dash["version"],
        },
    )
    assert r_start.status_code == 200
    dash = r_start.json()
    thread_id = dash["proposals"][0]["hitl"]["threadId"]

    # Simulate price correction withdrawing the proposal while HITL approval is pending
    state = main.read()
    state["proposals"][0]["status"] = "WITHDRAWN"
    main.save(state, state["version"])
    dash = client.get("/api/dashboard").json()

    # Approving must be blocked by pre-send revalidation and logged as HITL_BLOCKED
    r_resume = client.post(
        "/api/commands",
        json={
            "action": "hitl_resume",
            "key": thread_id,
            "decision": "approve",
            "version": dash["version"],
        },
    )
    assert r_resume.status_code == 200
    dash = r_resume.json()
    assert dash["proposals"][0]["hitl"]["status"] == "BLOCKED"
    assert dash["proposals"][0]["hitl"]["executed"] is False
    assert dash["history"][0]["action"] == "HITL_BLOCKED"
    assert dash["history"][0]["executed"] is False
    assert "차단" in dash["history"][0]["reason"]

    # 2) Duplicate send guard: once mailAttempted is set, hitl_start is rejected
    state = main.read()
    state["proposals"][0]["status"] = "CONFIRMED"
    state["proposals"][0]["mailAttempted"] = True
    main.save(state, state["version"])
    dash = client.get("/api/dashboard").json()
    r_dup = client.post(
        "/api/commands",
        json={
            "action": "hitl_start",
            "key": pid,
            "recipient": "support@agoda-test.example",
            "version": dash["version"],
        },
    )
    assert r_dup.status_code == 422


def test_hitl_smtp_dispatch_approve_once_reject_and_correction_zero(tmp_path, monkeypatch):
    import services.email_service as email_service

    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(main, "DB", tmp_path / "hitl_smtp.sqlite")
    monkeypatch.setattr(main, "JUDGE", False)
    reset_memory()

    sent_calls: list[dict] = []
    monkeypatch.setattr(email_service, "is_gmail_configured", lambda: True)

    def fake_send_real_email(*, to_addr: str, subject: str, body: str):
        sent_calls.append({"to_addr": to_addr, "subject": subject, "body": body})
        return {"sent": True, "to": to_addr}

    monkeypatch.setattr(email_service, "send_real_email", fake_send_real_email)

    s = seed()
    pipeline.replay(s, "deal")
    pid = s["proposals"][0]["id"]
    pipeline.act(s, pid, "approve")
    pipeline.act(s, pid, "confirm")
    s["proposals"][0]["receipt"] = {"id": "NEW-999", "total": 660000, "verified": True}
    main.save(s, 0)

    client = TestClient(main.app)
    dash = client.get("/api/dashboard").json()

    # 1) Reject -> 0 SMTP sends
    r1 = client.post(
        "/api/commands",
        json={"action": "hitl_start", "key": pid, "recipient": "hotel@example.com", "version": dash["version"]},
    )
    assert r1.status_code == 200
    dash = r1.json()
    tid1 = dash["proposals"][0]["hitl"]["threadId"]
    r1_rej = client.post(
        "/api/commands",
        json={"action": "hitl_resume", "key": tid1, "decision": "reject", "version": dash["version"]},
    )
    assert r1_rej.status_code == 200
    assert len(sent_calls) == 0

    # 2) Approve -> exactly 1 SMTP send with to_addr= and pre-recorded MAIL_ATTEMPT
    dash = r1_rej.json()
    r2 = client.post(
        "/api/commands",
        json={"action": "hitl_start", "key": pid, "recipient": "hotel@example.com", "version": dash["version"]},
    )
    assert r2.status_code == 200
    dash = r2.json()
    tid2 = dash["proposals"][0]["hitl"]["threadId"]
    r2_ok = client.post(
        "/api/commands",
        json={"action": "hitl_resume", "key": tid2, "decision": "approve", "version": dash["version"]},
    )
    assert r2_ok.status_code == 200
    dash = r2_ok.json()
    assert len(sent_calls) == 1
    assert sent_calls[0]["to_addr"] == "hotel@example.com"
    assert dash["proposals"][0]["hitl"]["dispatch"]["mode"] == "gmail_smtp_sent"
    assert dash["proposals"][0]["mailAttempted"] is True
    assert any(h["action"] == "MAIL_ATTEMPT" for h in dash["history"])


def test_hitl_smtp_disconnect_marks_delivery_unknown_and_blocks_resend(tmp_path, monkeypatch):
    import services.email_service as email_service

    monkeypatch.setenv("REBOOK_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(main, "DB", tmp_path / "hitl_disconnect.sqlite")
    monkeypatch.setattr(main, "JUDGE", False)
    reset_memory()

    monkeypatch.setattr(email_service, "is_gmail_configured", lambda: True)

    def broken_smtp(*, to_addr: str, subject: str, body: str):
        raise ConnectionError("SMTP connection dropped mid-flight")

    monkeypatch.setattr(email_service, "send_real_email", broken_smtp)

    s = seed()
    pipeline.replay(s, "deal")
    pid = s["proposals"][0]["id"]
    pipeline.act(s, pid, "approve")
    pipeline.act(s, pid, "confirm")
    s["proposals"][0]["receipt"] = {"id": "NEW-999", "total": 660000, "verified": True}
    main.save(s, 0)

    client = TestClient(main.app)
    dash = client.get("/api/dashboard").json()

    r_start = client.post(
        "/api/commands",
        json={"action": "hitl_start", "key": pid, "recipient": "hotel@example.com", "version": dash["version"]},
    )
    assert r_start.status_code == 200
    dash = r_start.json()
    tid = dash["proposals"][0]["hitl"]["threadId"]

    r_resume = client.post(
        "/api/commands",
        json={"action": "hitl_resume", "key": tid, "decision": "approve", "version": dash["version"]},
    )
    assert r_resume.status_code == 200
    dash = r_resume.json()
    assert dash["proposals"][0]["hitl"]["status"] == "DELIVERY_UNKNOWN"
    assert dash["proposals"][0]["hitl"]["executed"] is False
    assert dash["proposals"][0]["mailAttempted"] is True
    assert dash["history"][0]["action"] == "HITL_DELIVERY_UNKNOWN"
    assert "보낸편지함" in dash["history"][0]["reason"]

    # Retry must remain blocked to prevent duplicate send
    r_retry = client.post(
        "/api/commands",
        json={"action": "hitl_start", "key": pid, "recipient": "hotel@example.com", "version": dash["version"]},
    )
    assert r_retry.status_code == 422



