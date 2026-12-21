import json
import os
import re
from typing import Any

from deepagents import create_deep_agent
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

from agent.prompts import SYSTEM_PROMPT
from agent.tools import REBOOK_TOOLS
from services.mock_booking import (
    get_bookings,
    get_decision_history,
    get_user_profile,
    record_decision,
    save_trace,
)

load_dotenv()


def _extract_json_block(text: str) -> dict[str, Any]:
    match = re.search(r"```json\s*(\{.*?\})\s*```", text, re.DOTALL)
    raw = match.group(1) if match else text.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Fallback: try to find outermost braces
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def create_rebook_agent():
    """LangChain Deep Agents + Gemini API 기반 RebookGuard 에이전트 생성."""
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key or api_key == "your_google_api_key_here":
        raise ValueError("GOOGLE_API_KEY가 설정되지 않았습니다. .env 파일을 확인해 주세요.")

    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    llm = ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
    )
    return create_deep_agent(
        model=llm,
        tools=REBOOK_TOOLS,
        system_prompt=SYSTEM_PROMPT,
        name="RebookGuard",
    )


def _dry_run_evaluate(event: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """GOOGLE_API_KEY 없이도 전체 플로우를 검증할 수 있는 로컬 시뮬레이션 모드."""
    bookings = get_bookings()
    profile = get_user_profile()
    history = get_decision_history()

    tool_calls = [
        {"tool": "read_bookings", "summary": f"예약 {len(bookings)}건 조회"},
        {"tool": "read_user_profile", "summary": f"최소 순이익 기준 {profile['min_net_gain_krw']:,}원 확인"},
        {"tool": "read_decision_history", "summary": f"과거 이력 {len(history)}건 조회"},
    ]

    target_id = event["target_booking_id"]
    offer = event["offer"]
    fingerprint = event["offer_fingerprint"]

    booking = next((b for b in bookings if b["booking_id"] == target_id), None)
    if not booking or booking.get("status") != "confirmed":
        return {
            "decision": "SILENCE",
            "summary": "대상 예약이 없거나 이미 교체/취소된 상태입니다.",
            "reasoning": f"예약번호 {target_id}의 상태가 확정(confirmed)이 아니므로 개입하지 않습니다.",
            "net_gain_krw": 0,
            "existing_price_krw": 0,
            "new_price_krw": offer["new_total_price_krw"],
            "cancellation_fee_krw": 0,
            "checklist": [],
            "cancellation_email_draft": "",
            "booking_url": offer["booking_url"],
        }, tool_calls

    # 1. 중복/기처리 체크 (이미 사용자가 승인하거나 거절한 동일 특가만 중복으로 간주)
    dup = next(
        (
            h
            for h in history
            if h.get("offer_fingerprint") == fingerprint
            and h.get("action") in ("rejected_by_user", "approved_and_executed")
        ),
        None,
    )
    if dup:
        return {
            "decision": "SILENCE",
            "summary": "이미 검토/처리된 동일 특가 알림입니다 (중복 침묵).",
            "reasoning": f"이전 이력({dup['event_id']}, {dup['action']})에서 이미 처리된 특가({fingerprint})이므로 조용히 침묵합니다.",
            "net_gain_krw": 0,
            "existing_price_krw": booking["total_price_krw"],
            "new_price_krw": offer["new_total_price_krw"],
            "cancellation_fee_krw": booking["cancellation_policy"]["current_cancellation_fee_krw"],
            "checklist": [],
            "cancellation_email_draft": "",
            "booking_url": offer["booking_url"],
        }, tool_calls

    # 2. 순이익 계산
    existing_price = booking["total_price_krw"]
    new_price = offer["new_total_price_krw"]
    cancel_fee = booking["cancellation_policy"]["current_cancellation_fee_krw"]
    net_gain = (existing_price - new_price) - cancel_fee
    tool_calls.append(
        {
            "tool": "calculate_switch_net_gain",
            "summary": f"기존 {existing_price:,} - 신규 {new_price:,} - 수수료 {cancel_fee:,} = 순이익 {net_gain:,}원",
        }
    )

    if net_gain <= 0:
        return {
            "decision": "SILENCE",
            "summary": f"취소 수수료({cancel_fee:,}원) 반영 시 {abs(net_gain):,}원 손해이므로 침묵합니다.",
            "reasoning": f"표면 가격은 {existing_price - new_price:,}원 저렴하지만, 현재 취소 수수료 {cancel_fee:,}원을 빼면 순이익이 {net_gain:,}원으로 손실입니다.",
            "net_gain_krw": net_gain,
            "existing_price_krw": existing_price,
            "new_price_krw": new_price,
            "cancellation_fee_krw": cancel_fee,
            "checklist": [],
            "cancellation_email_draft": "",
            "booking_url": offer["booking_url"],
        }, tool_calls

    min_gain = profile["min_net_gain_krw"]
    if net_gain < min_gain:
        return {
            "decision": "SILENCE",
            "summary": f"순이익 +{net_gain:,}원이 사용자 최소 기준({min_gain:,}원) 미만이라 침묵합니다.",
            "reasoning": f"사용자 프로필의 최소 순이익 기준({min_gain:,}원)보다 낮아 불필요한 알림을 보내지 않습니다.",
            "net_gain_krw": net_gain,
            "existing_price_krw": existing_price,
            "new_price_krw": new_price,
            "cancellation_fee_krw": cancel_fee,
            "checklist": [],
            "cancellation_email_draft": "",
            "booking_url": offer["booking_url"],
        }, tool_calls

    # 3. 갈아타기 제안 (승인 대기)
    email_draft = (
        f"안녕하세요, {booking['platform']} 고객센터 담당자님.\n\n"
        f"예약번호 {booking['booking_id']} ({booking['title']}) 건에 대해 "
        f"무료 취소 기한({booking['cancellation_policy']['free_cancellation_until']}) 내 취소를 요청드립니다.\n"
        f"취소 처리 및 환불 완료 시 회신 부탁드립니다.\n\n"
        f"감사합니다.\n{profile['user_name']} 드림"
    )
    return {
        "decision": "PROPOSE_SWITCH",
        "summary": f"순이익 +{net_gain:,}원 갈아타기 기회 포착! (승인 대기)",
        "reasoning": (
            f"기존 예약({booking['title']}, {existing_price:,}원) 대비 신규 특가({offer['title']}, {new_price:,}원)로 "
            f"취소 수수료({cancel_fee:,}원)를 제외해도 +{net_gain:,}원의 순이익이 발생하며, "
            f"사용자 기준({min_gain:,}원 이상)과 선호 조건을 충족합니다."
        ),
        "net_gain_krw": net_gain,
        "existing_price_krw": existing_price,
        "new_price_krw": new_price,
        "cancellation_fee_krw": cancel_fee,
        "checklist": [
            f"1. 아래 [{offer['platform']} 신규 예약 화면]에서 날짜·객실 조건 확인 후 먼저 결제 확정",
            "2. 신규 예약번호 발급 확인",
            f"3. 기존 예약({booking['booking_id']}) 취소 요청 발송 및 취소 확인 메일 수신",
        ],
        "cancellation_email_draft": email_draft,
        "booking_url": offer["booking_url"],
    }, tool_calls


def evaluate_event(event: dict[str, Any], use_live_llm: bool = True) -> dict[str, Any]:
    """이벤트를 평가하고 구조화된 결과 + 실행 트레이스를 반환합니다."""
    tool_calls: list[dict[str, Any]] = []
    mode = "live_deep_agent"

    if use_live_llm:
        import time

        last_err: Exception | None = None
        for attempt in range(3):
            try:
                agent = create_rebook_agent()
                user_message = (
                    "새로운 가격 변동 알림 이벤트가 도착했습니다. "
                    "반드시 읽기 도구와 순이익 계산 도구를 호출한 뒤, 지침에 따라 JSON으로 판단 결과를 출력하세요.\n\n"
                    f"```json\n{json.dumps(event, ensure_ascii=False, indent=2)}\n```"
                )
                result = agent.invoke({"messages": [{"role": "user", "content": user_message}]})
                messages = result.get("messages", [])
                tool_calls = []
                for msg in messages:
                    if getattr(msg, "tool_calls", None):
                        for tc in msg.tool_calls:
                            tool_calls.append({"tool": tc["name"], "args": tc.get("args", {})})
                final_text = messages[-1].content if messages else ""
                if isinstance(final_text, list):
                    final_text = "".join(
                        part.get("text", "") if isinstance(part, dict) else str(part)
                        for part in final_text
                    )
                parsed = _extract_json_block(final_text)
                last_err = None
                break
            except Exception as e:  # noqa: BLE001 - any model failure falls back to a safe HOLD
                last_err = e
                if ("429" in str(e) or "RESOURCE_EXHAUSTED" in str(e)) and attempt < 2:
                    time.sleep(7)
                    continue
                break

        if last_err is not None:
            mode = f"live_error_hold ({last_err})"
            parsed = {
                "decision": "HOLD",
                "summary": "AI 판단 호출 중 일시적 오류가 발생하여 안전하게 보류(HOLD) 처리했습니다.",
                "reasoning": f"실제 Deep Agent 호출이 실패({last_err})하여 오판 및 잘못된 자동 실행을 방지하기 위해 보류합니다.",
                "net_gain_krw": 0,
                "existing_price_krw": 0,
                "new_price_krw": event["offer"].get("new_total_price_krw", 0),
                "cancellation_fee_krw": 0,
                "checklist": [],
                "cancellation_email_draft": "",
                "booking_url": event["offer"].get("booking_url", ""),
            }
    else:
        mode = "dry_run"
        parsed, tool_calls = _dry_run_evaluate(event)

    # SILENCE 또는 HOLD인 경우 이력에 자동 기록
    if parsed.get("decision") in ("SILENCE", "HOLD"):
        record_decision(
            event_id=event["event_id"],
            booking_id=event["target_booking_id"],
            offer_fingerprint=event["offer_fingerprint"],
            action="silenced" if parsed["decision"] == "SILENCE" else "held",
            reason=parsed.get("summary", "개입 불필요/보류"),
            net_gain_krw=parsed.get("net_gain_krw", 0),
        )

    trace_payload = {
        "event_id": event["event_id"],
        "scenario_name": event.get("scenario_name", ""),
        "mode": mode,
        "tool_calls": tool_calls,
        "result": parsed,
    }
    trace_path = save_trace(event["event_id"], trace_payload)
    trace_payload["trace_path"] = trace_path
    return trace_payload
