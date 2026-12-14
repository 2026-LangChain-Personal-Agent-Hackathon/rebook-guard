import os
import streamlit as st
from dotenv import load_dotenv

from agent.core import evaluate_event
from services.mock_booking import (
    execute_approved_rebook,
    get_bookings,
    get_decision_history,
    get_user_profile,
    list_events,
    record_decision,
    save_user_profile,
)

load_dotenv()

st.set_page_config(
    page_title="RebookGuard — 무료취소 갈아타기 퍼스널 에이전트",
    page_icon="🛡️",
    layout="wide",
)

st.title("🛡️ RebookGuard")
st.caption("LangChain Deep Agents 기반 항공권·숙소 무료취소 갈아타기 역전 감지 퍼스널 에이전트")

# Sidebar: API 상태 및 개인화 프로필 설정
with st.sidebar:
    st.header("⚙️ 에이전트 & 개인화 설정")
    has_key = bool(
        os.getenv("GOOGLE_API_KEY", "").strip()
        and os.getenv("GOOGLE_API_KEY", "").strip() != "your_google_api_key_here"
    )
    use_live = st.toggle(
        "Live Gemini Deep Agent 사용",
        value=has_key,
        help="GOOGLE_API_KEY가 .env에 설정되어 있으면 실제 LangChain Deep Agent(Gemini)를 호출합니다.",
    )
    if not has_key:
        st.info("현재 `.env`에 `GOOGLE_API_KEY`가 없어 로컬 시뮬레이션 모드로 동작합니다.")

    st.divider()
    st.subheader("👤 내 여행 선호 프로필")
    profile = get_user_profile()

    min_gain = st.number_input(
        "최소 순이익 기준 (원)",
        min_value=0,
        max_value=500000,
        step=10000,
        value=int(profile.get("min_net_gain_krw", 100000)),
        help="이 금액 이상 이득일 때만 에이전트가 개입합니다.",
    )
    allow_layover = st.checkbox("경유 항공편 허용", value=bool(profile.get("allow_layover", False)))
    require_breakfast = st.checkbox("호텔 조식 포함 필수", value=bool(profile.get("require_breakfast", True)))
    areas_str = st.text_input(
        "선호 호텔 지역 (쉼표 구분)",
        value=", ".join(profile.get("preferred_hotel_areas", ["신주쿠", "시부야"])),
    )

    if st.button("💾 프로필 저장", use_container_width=True):
        profile["min_net_gain_krw"] = int(min_gain)
        profile["allow_layover"] = allow_layover
        profile["require_breakfast"] = require_breakfast
        profile["preferred_hotel_areas"] = [a.strip() for a in areas_str.split(",") if a.strip()]
        save_user_profile(profile)
        st.success("프로필이 저장되었습니다! 이제 이벤트를 다시 실행해 보세요.")

# Main layout
col_left, col_right = st.columns([1.05, 1.35], gap="large")

with col_left:
    st.subheader("📩 가격 변동 알림 이벤트 재생")
    events = list_events()
    event_labels = [e["scenario_name"] for e in events]
    selected_idx = st.selectbox("테스트할 시나리오 선택", range(len(events)), format_func=lambda i: event_labels[i])
    selected_event = events[selected_idx]

    with st.expander("수신된 알림 메일 원문 보기", expanded=True):
        st.markdown(f"**출처**: `{selected_event['source']}` · **수신**: `{selected_event['received_at']}`")
        st.markdown(f"**제목**: {selected_event['raw_email_subject']}")
        st.write(selected_event["raw_email_body"])

    if st.button("🚀 RebookGuard 에이전트 실행", type="primary", use_container_width=True):
        with st.spinner("Deep Agent가 예약서·취소규정·선호·이력을 조회하고 판단 중..."):
            trace = evaluate_event(selected_event, use_live_llm=use_live)
            st.session_state["last_trace"] = trace
            st.session_state["last_event"] = selected_event

    st.divider()
    tab_bookings, tab_history = st.tabs(["📑 내 예약 장부", "🕒 판단·승인 이력"])
    with tab_bookings:
        for b in get_bookings():
            status_badge = "✅ 확정" if b["status"] == "confirmed" else f"🔄 {b['status']}"
            st.markdown(f"**{b['title']}** (`{b['booking_id']}` · {status_badge})")
            fee = b.get("cancellation_policy", {}).get("current_cancellation_fee_krw", 0)
            st.caption(f"{b['platform']} | 결제액: {b['total_price_krw']:,}원 | 현재 취소 수수료: {fee:,}원")
    with tab_history:
        for h in reversed(get_decision_history()):
            st.markdown(f"- `{h['event_id']}` **{h['action']}**: {h['reason']}")

with col_right:
    st.subheader("🤖 에이전트 판단 결과 & 승인 통제")
    trace = st.session_state.get("last_trace")
    last_event = st.session_state.get("last_event")

    if not trace:
        st.info("왼쪽에서 시나리오를 선택하고 **[RebookGuard 에이전트 실행]** 버튼을 눌러보세요.")
    else:
        res = trace["result"]
        decision = res.get("decision", "SILENCE")

        st.caption(f"실행 모드: `{trace['mode']}` | 트레이스 저장: `{trace['trace_path']}`")

        if decision == "SILENCE":
            st.info(f"🤫 **조용히 침묵 (개입 불필요)** — {res.get('summary', '')}")
            st.write(res.get("reasoning", ""))
        else:
            st.success(f"💡 **갈아타기 제안 (승인 대기)** — {res.get('summary', '')}")
            st.write(res.get("reasoning", ""))

            m1, m2, m3 = st.columns(3)
            m1.metric("기존 예약가", f"{res.get('existing_price_krw', 0):,}원")
            m2.metric("신규 특가가", f"{res.get('new_price_krw', 0):,}원")
            m3.metric("순이익 (수수료 반영)", f"+{res.get('net_gain_krw', 0):,}원")

            st.markdown("#### ✅ 안전 갈아타기 체크리스트")
            for item in res.get("checklist", []):
                st.markdown(f"- {item}")

            booking_url = res.get("booking_url", last_event["offer"]["booking_url"])
            st.link_button("🔗 신규 특가 예약 화면 바로 열기 (딥링크)", booking_url, use_container_width=True)

            email_draft = st.text_area(
                "✉️ 기존 예약 취소 요청 메일 초안 (승인 전 수정 가능)",
                value=res.get("cancellation_email_draft", ""),
                height=150,
            )

            st.markdown("#### 🛡️ Human-in-the-loop 최종 승인")
            c_approve, c_reject = st.columns(2)
            with c_approve:
                if st.button("✅ 승인: 기존 예약 취소 & 장부 갱신", type="primary", use_container_width=True):
                    exec_res = execute_approved_rebook(
                        event=last_event,
                        cancellation_email_draft=email_draft,
                        net_gain_krw=int(res.get("net_gain_krw", 0)),
                    )
                    st.success(
                        f"승인 완료! 기존 예약 `{exec_res['cancelled_booking_id']}` 취소 요청이 발송되었고, "
                        f"신규 예약(`{exec_res['new_booking_id']}`)이 장부에 등록되었습니다."
                    )
                    st.caption(f"취소 메일 Outbox: `{exec_res['outbox_path']}`")
            with c_reject:
                reject_reason = st.text_input("거절 사유", value="기존 숙소 위치가 더 마음에 듦")
                if st.button("❌ 거절 (실행 중단)", use_container_width=True):
                    record_decision(
                        event_id=last_event["event_id"],
                        booking_id=last_event["target_booking_id"],
                        offer_fingerprint=last_event["offer_fingerprint"],
                        action="rejected_by_user",
                        reason=f"사용자 거절: {reject_reason}",
                        net_gain_krw=int(res.get("net_gain_krw", 0)),
                    )
                    st.warning("갈아타기 실행을 중단하고 거절 사유를 이력에 기록했습니다.")

        with st.expander("🔍 에이전트 도구 호출 추적 (Tool Trace)"):
            st.json(trace.get("tool_calls", []))
