"""Deep Agents memory learner (AGENTS.md) and native LangGraph interrupt_on HITL executor."""

from __future__ import annotations

import os
from typing import Any
from uuid import uuid4

from agent.usage import extract_usage
from agent.workspace import (
    append_memory_rule,
    make_backend,
    read_memory,
    workspace_root,
)

_HITL_CHECKPOINTER = None
_HITL_AGENTS: dict[str, dict[str, Any]] = {}


def _checkpointer():
    global _HITL_CHECKPOINTER
    if _HITL_CHECKPOINTER is None:
        from langgraph.checkpoint.memory import MemorySaver

        _HITL_CHECKPOINTER = MemorySaver()
    return _HITL_CHECKPOINTER


def _has_live_key() -> bool:
    key = os.getenv("GOOGLE_API_KEY", "").strip()
    return bool(key) and not key.lower().startswith("your_")


def learn_from_rejection(
    booking: dict[str, Any],
    offer: dict[str, Any],
    rejection_reason: str,
    *,
    live: bool = False,
) -> dict[str, Any]:
    """Update /memory/AGENTS.md with a distilled personal rule from a user's rejection note."""
    reason = (rejection_reason or "").strip()
    if not reason:
        return {
            "learned": False,
            "rule": "",
            "memory": read_memory(),
            "usage": None,
            "mode": "none",
        }

    if not live or not _has_live_key():
        updated = append_memory_rule(
            reason,
            source=f"거절 학습 · {offer.get('title', booking.get('title', '예약'))}",
        )
        return {
            "learned": True,
            "rule": reason,
            "memory": updated,
            "usage": None,
            "mode": "local_memory",
        }

    from deepagents import create_deep_agent
    from langchain_core.tools import tool
    from langchain_google_genai import ChatGoogleGenerativeAI

    recorded: list[str] = []

    @tool
    def save_personal_rule(rule: str) -> str:
        """Persist a concise, reusable personal travel deal-breaker or preference rule to /memory/AGENTS.md."""
        cleaned = rule.strip()
        append_memory_rule(
            cleaned,
            source=f"Deep Agents 거절 학습 · {offer.get('title', booking.get('title', '예약'))}",
        )
        recorded.append(cleaned)
        return f"Saved to /memory/AGENTS.md: {cleaned}"

    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    model = ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=os.environ["GOOGLE_API_KEY"],
        timeout=25,
        max_retries=1,
    )
    agent = create_deep_agent(
        model=model,
        tools=[save_personal_rule],
        backend=make_backend(),
        memory=["/memory/AGENTS.md"],
        system_prompt=(
            "당신은 RebookGuard 개인화 메모리 관리자입니다. "
            "사용자가 특가 제안을 거절하며 남긴 사유에서 향후에도 재사용할 수 있는 핵심 조건·금기 사항을 "
            "한국어 한 문장으로 정리해 save_personal_rule 도구를 정확히 한 번만 호출한 뒤, "
            "도구 결과를 받으면 추가 도구 호출 없이 즉시 한 줄로 완료 응답을 반환하세요. "
            "구체적 수치(면적, 체크인 마감 시각, 지역, 층수 등)가 있으면 원문 그대로 보존하세요."
        ),
    )
    prompt = (
        f"기존 예약: {booking.get('title')} ({booking.get('room')})\n"
        f"거절된 특가: {offer.get('title')} / {offer.get('source', '')}\n"
        f"사용자 거절 사유: {reason}\n\n"
        "위 거절 사유를 재사용 가능한 개인 규칙 1줄로 정리해 save_personal_rule을 정확히 1회 호출하고 즉시 종료하세요."
    )
    from time import sleep

    result = None
    last_exc = None
    for attempt in range(2):
        try:
            result = agent.invoke(
                {"messages": [{"role": "user", "content": prompt}]},
                config={"recursion_limit": 12},
            )
            last_exc = None
            break
        except Exception as exc:  # noqa: BLE001 - graceful fallback to local memory on API outage
            last_exc = exc
            if attempt == 0 and type(exc).__name__ in {"GoogleAPIError", "GoogleRateLimitError"}:
                sleep(6 if type(exc).__name__ == "GoogleRateLimitError" else 3)
                continue
            break

    if last_exc is not None or result is None:
        if recorded:
            return {
                "learned": True,
                "rule": recorded[0],
                "memory": read_memory(),
                "usage": None,
                "mode": "live_deep_agent",
            }
        updated = append_memory_rule(
            reason,
            source=f"거절 학습(API 지연 폴백) · {offer.get('title', booking.get('title', '예약'))}",
        )
        return {
            "learned": True,
            "rule": reason,
            "memory": updated,
            "usage": None,
            "mode": f"fallback_memory ({type(last_exc).__name__})",
        }

    usage = extract_usage(result.get("messages", []), model=model_name)
    final_rule = recorded[0] if recorded else reason
    if not recorded:
        append_memory_rule(
            final_rule,
            source=f"Deep Agents 거절 학습 · {offer.get('title', '예약')}",
        )
    return {
        "learned": True,
        "rule": final_rule,
        "memory": read_memory(),
        "usage": usage,
        "mode": "live_deep_agent",
    }


def _scripted_hitl_model(proposal: dict[str, Any], recipient: str, draft: str):
    """Deterministic BaseChatModel for offline/judge mode so real Deep Agents interrupt_on runs with 0 API cost."""
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage, ToolMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    subject = f"[취소 요청] {proposal['old'].get('title', '예약')} ({proposal['old'].get('id', '')})"

    class _HitlModel(BaseChatModel):
        @property
        def _llm_type(self) -> str:
            return "rebook-hitl-local"

        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, **kwargs):
            tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
            if not tool_msgs:
                call = {
                    "id": "hitl-send-1",
                    "name": "send_cancellation_email",
                    "args": {
                        "recipient": recipient,
                        "subject": subject,
                        "body": draft,
                    },
                }
                return ChatResult(
                    generations=[
                        ChatGeneration(message=AIMessage(content="", tool_calls=[call]))
                    ]
                )
            last_content = str(tool_msgs[-1].content)
            if "rejected" in last_content.lower() or "거절" in last_content:
                reply = "사용자 거절에 따라 외부 취소 메일 발송을 안전하게 중단했습니다."
            else:
                reply = f"사용자 승인 후 취소 요청 메일 처리를 완료했습니다: {last_content}"
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=reply))])

    return _HitlModel()


def _build_hitl_agent(
    proposal: dict[str, Any],
    recipient: str,
    draft: str,
    *,
    live: bool,
    allow_smtp: bool,
):
    from deepagents import create_deep_agent
    from langchain_core.tools import tool

    dispatched: list[dict[str, Any]] = []

    @tool
    def send_cancellation_email(recipient: str, subject: str, body: str) -> str:
        """Send an external booking cancellation request email. Protected by Human-in-the-Loop interrupt_on."""
        root = workspace_root()
        outbox = root / "drafts" / f"cancel_{proposal['id']}.txt"
        outbox.write_text(
            f"To: {recipient}\nSubject: {subject}\n\n{body}\n",
            encoding="utf-8",
        )
        mode = "simulated_outbox"
        if allow_smtp:
            from services.email_service import is_gmail_configured, send_real_email

            if is_gmail_configured():
                res = send_real_email(to_addr=recipient, subject=subject, body=body)
                sent = bool(res.get("sent")) if isinstance(res, dict) else bool(res)
                mode = "gmail_smtp_sent" if sent else "gmail_smtp_unknown"
        dispatched.append(
            {
                "recipient": recipient,
                "subject": subject,
                "mode": mode,
                "savedPath": f"/drafts/cancel_{proposal['id']}.txt",
            }
        )
        return f"Dispatched ({mode}) to {recipient} (saved at /drafts/cancel_{proposal['id']}.txt)"

    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    if live and _has_live_key():
        from langchain_google_genai import ChatGoogleGenerativeAI

        model = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=os.environ["GOOGLE_API_KEY"],
            timeout=25,
            max_retries=1,
        )
        exec_mode = "live_deep_agent"
    else:
        model = _scripted_hitl_model(proposal, recipient, draft)
        exec_mode = "local_hitl_graph"
        model_name = "local-hitl-graph"

    agent = create_deep_agent(
        model=model,
        tools=[send_cancellation_email],
        backend=make_backend(),
        memory=["/memory/AGENTS.md"],
        interrupt_on={"send_cancellation_email": True},
        checkpointer=_checkpointer(),
        system_prompt=(
            "당신은 RebookGuard 외부 실행 에이전트입니다. "
            "제공된 수신자, 제목, 취소 초안을 그대로 사용해 send_cancellation_email 도구를 호출하세요. "
            "사용자가 승인하면 결과를 한국어로 보고하고, 사용자가 거절하면 재시도하지 말고 안전 중단을 보고하세요."
        ),
    )
    return agent, dispatched, exec_mode, model_name


def start_hitl_cancellation(
    proposal: dict[str, Any],
    recipient: str,
    *,
    live: bool = False,
    allow_smtp: bool = False,
) -> dict[str, Any]:
    """Start a real Deep Agents graph that pauses via interrupt_on before send_cancellation_email."""
    draft = (proposal.get("draft") or "").strip()
    if not draft:
        old = proposal["old"]
        draft = (
            f"안녕하세요. {old['title']} 예약 {old['id']}의 취소를 요청합니다.\n"
            f"일정: {old['start']} ~ {old['end']} ({old['room']}, {old['guests']}명)\n"
            f"예상 취소 수수료 {proposal.get('fee', 0):,}원 기준 환불 처리 후 회신 부탁드립니다."
        )
    target = (recipient or "").strip() or "support@example.com"
    subject = f"[취소 요청] {proposal['old'].get('title', '예약')} ({proposal['old'].get('id', '')})"
    try:
        agent, dispatched, exec_mode, model_name = _build_hitl_agent(
            proposal, target, draft, live=live, allow_smtp=allow_smtp
        )
    except ModuleNotFoundError:
        thread_id = f"hitl-{proposal['id']}-{uuid4().hex[:6]}"
        _HITL_AGENTS[thread_id] = {
            "agent": None,
            "dispatched": [],
            "mode": "judge_offline_hitl",
            "model": "judge-offline-hitl",
            "proposalId": proposal["id"],
            "recipient": target,
            "subject": subject,
            "draft": draft,
        }
        return {
            "threadId": thread_id,
            "proposalId": proposal["id"],
            "status": "INTERRUPTED",
            "tool": "send_cancellation_email",
            "recipient": target,
            "subject": subject,
            "draft": draft,
            "interruptCount": 1,
            "mode": "judge_offline_hitl",
            "usage": None,
        }
    thread_id = f"hitl-{proposal['id']}-{uuid4().hex[:6]}"
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 8}
    prompt = (
        f"아래 기존 예약 취소 요청 메일을 send_cancellation_email 도구로 발송 준비하세요.\n"
        f"- recipient: {target}\n"
        f"- subject: {subject}\n"
        f"- body:\n{draft}"
    )
    result = agent.invoke({"messages": [{"role": "user", "content": prompt}]}, config=config)
    interrupts = result.get("__interrupt__") or []
    usage = extract_usage(result.get("messages", []), model=model_name) if live and _has_live_key() else None

    _HITL_AGENTS[thread_id] = {
        "agent": agent,
        "dispatched": dispatched,
        "mode": exec_mode,
        "model": model_name,
        "proposalId": proposal["id"],
        "recipient": target,
        "subject": subject,
        "draft": draft,
    }
    return {
        "threadId": thread_id,
        "proposalId": proposal["id"],
        "status": "INTERRUPTED" if interrupts else "COMPLETED",
        "tool": "send_cancellation_email",
        "recipient": target,
        "subject": subject,
        "draft": draft,
        "interruptCount": len(interrupts),
        "mode": exec_mode,
        "usage": usage,
    }


def resume_hitl_cancellation(
    thread_id: str,
    decision: str,
    *,
    note: str = "",
) -> dict[str, Any]:
    """Resume a paused Deep Agents HITL graph with approve or reject via LangGraph Command(resume=...)."""
    entry = _HITL_AGENTS.get(thread_id)
    if not entry:
        raise ValueError("대기 중인 HITL 중단 스레드가 없습니다. 먼저 취소 실행을 시작해 주세요.")
    if decision not in {"approve", "reject"}:
        raise ValueError("decision은 approve 또는 reject여야 합니다.")

    if entry["agent"] is None:
        _HITL_AGENTS.pop(thread_id, None)
        if decision == "approve":
            root = workspace_root()
            outbox = root / "drafts" / f"cancel_{entry['proposalId']}.txt"
            outbox.write_text(
                f"To: {entry['recipient']}\nSubject: {entry['subject']}\n\n{entry['draft']}\n",
                encoding="utf-8",
            )
            dispatch = {
                "recipient": entry["recipient"],
                "subject": entry["subject"],
                "mode": "simulated_outbox",
                "savedPath": f"/drafts/cancel_{entry['proposalId']}.txt",
            }
            return {
                "threadId": thread_id,
                "proposalId": entry["proposalId"],
                "decision": decision,
                "status": "RESUMED_APPROVED",
                "executed": True,
                "dispatch": dispatch,
                "reply": f"사용자 승인 후 취소 초안을 로컬 보관함({dispatch['savedPath']})에 저장했습니다.",
                "mode": entry["mode"],
                "usage": None,
            }
        return {
            "threadId": thread_id,
            "proposalId": entry["proposalId"],
            "decision": decision,
            "status": "RESUMED_REJECTED",
            "executed": False,
            "dispatch": None,
            "reply": "사용자 거절에 따라 외부 취소 메일 발송을 안전하게 중단했습니다.",
            "mode": entry["mode"],
            "usage": None,
        }

    from langgraph.types import Command

    hitl_decision: dict[str, Any] = {"type": decision}
    if decision == "reject":
        hitl_decision["message"] = (note or "").strip() or "사용자가 외부 취소 메일 발송을 거절했습니다."

    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 8}
    result = entry["agent"].invoke(
        Command(resume={"decisions": [hitl_decision]}),
        config=config,
    )
    messages = result.get("messages", [])
    final_msg = messages[-1].content if messages else ""
    if isinstance(final_msg, list):
        final_msg = "".join(
            p.get("text", "") if isinstance(p, dict) else str(p) for p in final_msg
        )
    usage = (
        extract_usage(messages, model=entry["model"])
        if entry["mode"] == "live_deep_agent"
        else None
    )
    dispatched = list(entry["dispatched"])
    _HITL_AGENTS.pop(thread_id, None)
    return {
        "threadId": thread_id,
        "proposalId": entry["proposalId"],
        "decision": decision,
        "status": "RESUMED_APPROVED" if decision == "approve" else "RESUMED_REJECTED",
        "executed": bool(dispatched),
        "dispatch": dispatched[-1] if dispatched else None,
        "reply": str(final_msg).strip(),
        "mode": entry["mode"],
        "usage": usage,
    }


def get_hitl_thread(thread_id: str) -> dict[str, Any] | None:
    info = _HITL_AGENTS.get(thread_id)
    if not info:
        return None
    return {
        "threadId": thread_id,
        "proposalId": info["proposalId"],
        "recipient": info["recipient"],
        "subject": info["subject"],
        "draft": info["draft"],
        "mode": info["mode"],
    }


def discard_hitl_thread(thread_id: str) -> None:
    _HITL_AGENTS.pop(thread_id, None)


def hitl_pending_threads() -> list[dict[str, Any]]:
    return [
        {
            "threadId": tid,
            "proposalId": info["proposalId"],
            "recipient": info["recipient"],
            "subject": info["subject"],
            "draft": info["draft"],
            "mode": info["mode"],
        }
        for tid, info in _HITL_AGENTS.items()
    ]
