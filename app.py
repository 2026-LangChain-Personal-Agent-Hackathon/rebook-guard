import os
import streamlit as st
from dotenv import load_dotenv

from agent.booking_parser import parse_and_add_booking
from agent.core import evaluate_event
from services.email_service import (
    fetch_gmail_booking_confirmations,
    fetch_gmail_price_alerts,
    is_gmail_configured,
    send_proactive_alert_email,
)
from services.github_actions import (
    get_cloud_watch_state,
    is_github_token_configured,
    set_cloud_watch_enabled,
)
from services.mock_booking import (
    execute_approved_rebook,
    get_bookings,
    get_decision_history,
    get_user_profile,
    list_events,
    record_decision,
    reset_demo_data,
    save_user_profile,
)

load_dotenv()

st.set_page_config(
    page_title="RebookGuard — 무료취소 갈아타기 퍼스널 에이전트",
    page_icon="🛡️",
    layout="wide",
)

# 깔끔한 카드·타이포그래피 스타일
st.markdown(
    """
    <style>
    .block-container { padding-top: 3.2rem; padding-bottom: 2rem; }
    .rg-card {
        border: 1px solid rgba(128, 128, 128, 0.22);
        border-radius: 12px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.8rem;
        background: rgba(250, 250, 252, 0.65);
    }
    .rg-badge-ok {
        display: inline-block; padding: 2px 8px; border-radius: 999px;
        background: #e6f4ea; color: #137333; font-size: 0.78rem; font-weight: 600;
    }
    .rg-badge-muted {
        display: inline-block; padding: 2px 8px; border-radius: 999px;
        background: #f1f3f4; color: #5f6368; font-size: 0.78rem; font-weight: 600;
    }
    .rg-badge-blue {
        display: inline-block; padding: 2px 8px; border-radius: 999px;
        background: #e8f0fe; color: #1967d2; font-size: 0.78rem; font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Header
h_col1, h_col2 = st.columns([3, 1])
with h_col1:
    st.title("🛡️ RebookGuard")
    st.caption("LangChain Deep Agents 기반 항공권·숙소 무료취소 갈아타기 역전 감지 퍼스널 에이전트")
with h_col2:
    bookings_now = get_bookings()
    total_saved = sum(b.get("estimated_net_gain_krw", 0) for b in bookings_now)
    st.metric("누적 확보 순이익", f"+{total_saved:,}원")

# Sidebar: API 상태 · 개인화 프로필 · 데모 초기화
with st.sidebar:
    st.header("⚙️ 에이전트 설정")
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
        st.info("`.env`에 `GOOGLE_API_KEY`가 없어 로컬 시뮬레이션 모드로 동작합니다.")
    if is_gmail_configured():
        st.success("📬 Gmail 실제 수신/발송 연동됨")
        auto_watch = st.toggle(
            "🤖 자동 감시 모드",
            value=False,
            help="켜두면 버튼을 누르지 않아도 설정한 주기마다 새 Gmail 가격 알림을 자동 감지해 에이전트를 실행합니다.",
        )
        watch_interval = st.selectbox(
            "감시 주기",
            options=[15, 60, 300, 900],
            index=0,
            format_func=lambda s: f"{s}초 (데모용)" if s == 15 else f"{s // 60}분",
            disabled=not auto_watch,
            help="실사용 시에는 5분~15분을 권장합니다. 15초는 데모 테스트용입니다.",
        )
    else:
        st.caption("📬 Gmail 미연동 (로컬 이벤트 & Outbox 모드)")
        auto_watch = False
        watch_interval = 60

    # 24시간 클라우드 감시 (GitHub Actions) 원격 ON/OFF
    if is_github_token_configured():
        try:
            cloud_active, _ = get_cloud_watch_state()
            new_cloud_state = st.toggle(
                "☁️ 24시간 클라우드 감시 (GitHub)",
                value=cloud_active,
                help="PC가 꺼져 있어도 1시간마다 GitHub Actions가 자동 감시합니다.",
            )
            if new_cloud_state != cloud_active:
                set_cloud_watch_enabled(new_cloud_state)
                st.toast(
                    "24시간 클라우드 감시가 켜졌습니다!" if new_cloud_state else "24시간 클라우드 감시가 꺼졌습니다.",
                    icon="☁️",
                )
                st.rerun()
        except Exception as exc:
            st.caption(f"☁️ 클라우드 감시 상태 조회 실패: {exc}")
    else:
        st.caption("☁️ 클라우드 감시 원격 제어: `.env`에 `GITHUB_TOKEN` 추가 시 활성화")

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
        st.toast("프로필이 저장되었습니다!", icon="💾")

    st.divider()
    if st.button("🔄 데모 데이터 초기화", use_container_width=True, help="예약 장부·프로필·이력을 초기 상태로 되돌립니다."):
        reset_demo_data()
        st.session_state.pop("last_trace", None)
        st.session_state.pop("last_event", None)
        st.session_state.pop("gmail_events", None)
        st.session_state["flash"] = ("info", "데모 데이터가 초기 상태로 리셋되었습니다.")
        st.rerun()

# 자동 감시 모드: 새 메일이 오면 클릭 없이 자동으로 Deep Agent 실행
if auto_watch and is_gmail_configured():
    @st.fragment(run_every=watch_interval)
    def _auto_watch_gmail():
        seen_ids: set[str] = st.session_state.setdefault("auto_seen_gmail_ids", set())
        # 1) 새 예약 확정/확인서 메일 자동 감지 → 장부 자동 등록
        seen_conf_ids: set[str] = st.session_state.setdefault("auto_seen_conf_ids", set())
        existing_msg_ids = {b.get("raw_email", {}).get("message_id", "") for b in get_bookings()}
        try:
            confs = fetch_gmail_booking_confirmations(limit=5)
            if not st.session_state.get("auto_watch_initialized", False):
                for c in confs:
                    seen_conf_ids.add(c["id"])
            else:
                for c in confs:
                    if c["id"] not in seen_conf_ids and c["id"] not in existing_msg_ids:
                        seen_conf_ids.add(c["id"])
                        added = parse_and_add_booking(c["body"], email_meta=c)
                        st.session_state["flash"] = (
                            "success",
                            f"📥 [자동 등록] 새 예약 확인서 '{added.get('title', c['subject'])}' ({added.get('total_price_krw', 0):,}원)을 장부에 자동 추가했습니다!",
                        )
                        st.rerun()
        except Exception:
            pass

        # 2) 새 가격 변동 알림 메일 자동 감지 → Deep Agent 판단
        try:
            fetched = fetch_gmail_price_alerts(limit=5)
        except Exception:
            return
        st.session_state["gmail_events"] = fetched
        # 처음 켰을 때는 기존 메일을 이미 본 것으로 등록해두고, 이후 새로 도착한 메일만 자동 실행
        if not st.session_state.get("auto_watch_initialized", False):
            for evt in fetched:
                seen_ids.add(evt["event_id"])
            st.session_state["auto_watch_initialized"] = True
            return

        for evt in fetched:
            if evt["event_id"] not in seen_ids:
                seen_ids.add(evt["event_id"])
                trace = evaluate_event(evt, use_live_llm=use_live)
                st.session_state["last_trace"] = trace
                st.session_state["last_event"] = evt
                if trace["result"].get("decision") == "PROPOSE_SWITCH":
                    res_data = trace["result"]
                    send_proactive_alert_email(
                        summary=res_data.get("summary", ""),
                        reasoning=res_data.get("reasoning", ""),
                        net_gain_krw=int(res_data.get("net_gain_krw", 0)),
                        booking_url=res_data.get("booking_url", evt["offer"]["booking_url"]),
                    )
                    st.session_state["flash"] = (
                        "success",
                        f"🤖 [자동 감지 + 알림 발송] 새 메일 '{evt['raw_email_subject']}'에서 갈아타기 기회를 포착해 본인 메일로 알림을 보냈습니다!",
                    )
                else:
                    st.session_state["flash"] = (
                        "info",
                        f"🤖 [자동 감지] 새 메일 '{evt['raw_email_subject']}'을 확인했으나 침묵(개입 불필요) 처리했습니다.",
                    )
                st.rerun()

    _auto_watch_gmail()
    interval_label = f"{watch_interval}초" if watch_interval < 60 else f"{watch_interval // 60}분"
    st.caption(f"🟢 자동 감시 중 — 새 가격 알림 메일이 도착하면 클릭 없이 자동으로 판단합니다 ({interval_label} 주기)")
else:
    st.session_state["auto_watch_initialized"] = False

# Main layout
col_left, col_right = st.columns([1.05, 1.35], gap="large")

with col_left:
    h_evt1, h_evt2 = st.columns([2, 1.2])
    with h_evt1:
        st.subheader("📩 가격 변동 알림 이벤트")
    with h_evt2:
        if st.button("📬 실제 Gmail 불러오기", use_container_width=True, disabled=not is_gmail_configured()):
            try:
                fetched = fetch_gmail_price_alerts(limit=5)
                st.session_state["gmail_events"] = fetched
                if fetched:
                    st.toast(f"실제 Gmail 알림 {len(fetched)}건을 불러왔습니다!", icon="📬")
                else:
                    st.toast("최근 메일 중 가격 알림 키워드와 일치하는 메일이 없습니다.", icon="ℹ️")
            except Exception as exc:
                st.error(f"Gmail 조회 오류: {exc}")

    events = list_events() + st.session_state.get("gmail_events", [])
    event_labels = [e["scenario_name"] for e in events]
    selected_idx = st.selectbox("테스트할 시나리오 선택", range(len(events)), format_func=lambda i: event_labels[i])
    selected_event = events[selected_idx]

    with st.container(border=True):
        st.caption(f"출처: {selected_event['source']} · 수신: {selected_event['received_at']}")
        st.markdown(f"**{selected_event['raw_email_subject']}**")
        st.write(selected_event["raw_email_body"])

    if st.button("🚀 RebookGuard 에이전트 실행", type="primary", use_container_width=True):
        with st.spinner("Deep Agent가 예약서·취소규정·선호·이력을 조회하고 판단 중..."):
            trace = evaluate_event(selected_event, use_live_llm=use_live)
            st.session_state["last_trace"] = trace
            st.session_state["last_event"] = selected_event
            st.session_state.pop("flash", None)
            st.rerun()

    st.divider()
    tab_bookings, tab_add, tab_history = st.tabs(["📑 내 예약 장부", "➕ 예약 자동 등록", "🕒 판단·승인 이력"])
    with tab_bookings:
        for b in get_bookings():
            status = b["status"]
            if status == "confirmed":
                badge = '<span class="rg-badge-ok">확정</span>'
            elif status == "ready_to_checkout":
                badge = '<span class="rg-badge-blue">신규 예약 대기</span>'
            else:
                badge = '<span class="rg-badge-muted">교체 취소됨</span>'
            fee = b.get("cancellation_policy", {}).get("current_cancellation_fee_krw", 0)
            created_at = str(b.get("created_at", "")).replace("T", " ")[:19] or "초기 샘플"
            st.markdown(
                f"""<div class="rg-card">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong>{b['title']}</strong> {badge}
                </div>
                <div style="font-size:0.85rem;color:#555;margin-top:4px;">
                    <code>{b['booking_id']}</code> · {b['platform']} · 결제액 <strong>{b['total_price_krw']:,}원</strong> · 취소 수수료 {fee:,}원
                </div>
                <div style="font-size:0.78rem;color:#888;margin-top:3px;">
                    🕒 등록 시각: {created_at}
                </div>
                </div>""",
                unsafe_allow_html=True,
            )
            if b.get("raw_email"):
                raw_e = b["raw_email"]
                with st.expander(f"📄 예약 확인 이메일 원본 보기 ({b['booking_id']})"):
                    st.caption(f"제목: {raw_e.get('subject', '')} | 보낸사람: {raw_e.get('sender', '')} | 일시: {raw_e.get('date', '')}")
                    st.text(raw_e.get("body", ""))
    with tab_add:
        st.caption("Gmail에서 예약 확인서를 바로 불러오거나, 바우처 내용을 붙여넣으면 AI가 장부에 등록하고 원본도 함께 보관합니다.")
        if st.button("📥 Gmail에서 예약 확인서 불러오기", use_container_width=True, disabled=not is_gmail_configured()):
            try:
                confs = fetch_gmail_booking_confirmations(limit=5)
                st.session_state["gmail_confirmations"] = confs
                if confs:
                    st.toast(f"예약 확인서 메일 {len(confs)}건을 불러왔습니다!", icon="📥")
                else:
                    st.toast("최근 메일 중 예약 확인서 메일이 없습니다.", icon="ℹ️")
            except Exception as exc:
                st.error(f"Gmail 조회 오류: {exc}")

        selected_conf_meta = None
        default_booking_text = ""
        gmail_confs = st.session_state.get("gmail_confirmations", [])
        if gmail_confs:
            conf_idx = st.selectbox(
                "불러온 예약 확인서 선택",
                range(len(gmail_confs)),
                format_func=lambda i: f"{gmail_confs[i]['subject'][:42]} ({gmail_confs[i]['date'][:22]})",
            )
            selected_conf_meta = gmail_confs[conf_idx]
            st.caption(f"🕒 메일 수신 시각: `{selected_conf_meta.get('date', '')}`")
            default_booking_text = selected_conf_meta["body"]

        raw_booking_text = st.text_area(
            "예약 확인 메일 / 바우처 텍스트",
            value=default_booking_text,
            height=140,
            placeholder="예: [아고다 예약 확정] 예약번호 AGD-99102 / 오사카 난바 오리엔탈 호텔 / 2027-02-10~02-12 (2박, 조식 포함) / 결제액 480,000원 / 2027-02-07까지 무료취소",
            label_visibility="collapsed",
        )
        if st.button("✨ AI로 예약 자동 추출 & 등록", use_container_width=True):
            if not raw_booking_text.strip():
                st.warning("예약 확인 텍스트를 입력하거나 Gmail에서 불러와 주세요.")
            else:
                with st.spinner("Gemini가 예약 정보를 추출하고 원본 메일과 함께 저장 중..."):
                    try:
                        added = parse_and_add_booking(raw_booking_text, email_meta=selected_conf_meta)
                        st.session_state["flash"] = (
                            "success",
                            f"새 예약 '{added.get('title', '')}' ({added.get('total_price_krw', 0):,}원)이 등록되었습니다! (등록 시각: {added.get('created_at', '')})",
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"예약 파싱 오류: {exc}")
    with tab_history:
        for h in reversed(get_decision_history()):
            ts = str(h.get("timestamp", "")).replace("T", " ")[:19]
            st.markdown(f"- `{ts}` · `{h['event_id']}` **{h['action']}** — {h['reason']}")

with col_right:
    st.subheader("🤖 에이전트 판단 결과 & 승인 통제")

    if "flash" in st.session_state:
        kind, msg = st.session_state.pop("flash")
        if kind == "success":
            st.success(msg)
        elif kind == "warning":
            st.warning(msg)
        else:
            st.info(msg)

    trace = st.session_state.get("last_trace")
    last_event = st.session_state.get("last_event")

    if not trace:
        st.info("왼쪽에서 시나리오를 선택하고 **[🚀 RebookGuard 에이전트 실행]** 버튼을 눌러보세요.")
    else:
        res = trace["result"]
        decision = res.get("decision", "SILENCE")

        st.caption(f"실행 모드: `{trace['mode']}` · 트레이스: `{os.path.basename(trace['trace_path'])}`")

        if decision == "SILENCE":
            with st.container(border=True):
                st.info(f"🤫 **조용히 침묵 (개입 불필요)** — {res.get('summary', '')}")
                st.write(res.get("reasoning", ""))
        elif decision == "HOLD":
            with st.container(border=True):
                st.warning(f"⏸️ **보류 (근거 부족 / 확인 필요)** — {res.get('summary', '')}")
                st.write(res.get("reasoning", ""))
                st.caption("※ 필수 조건이나 총비용 근거가 확인되지 않아 승인 요청을 생성하지 않았습니다.")
        else:
            with st.container(border=True):
                st.success(f"💡 **갈아타기 제안 (승인 대기)** — {res.get('summary', '')}")
                st.write(res.get("reasoning", ""))

                m1, m2, m3 = st.columns(3)
                m1.metric("기존 예약가", f"{res.get('existing_price_krw', 0):,}원")
                m2.metric("신규 특가가", f"{res.get('new_price_krw', 0):,}원")
                m3.metric("순이익 (수수료 반영)", f"+{res.get('net_gain_krw', 0):,}원")

            with st.container(border=True):
                st.markdown("#### ✅ 안전 갈아타기 체크리스트")
                for item in res.get("checklist", []):
                    st.markdown(f"- {item}")

                booking_url = res.get("booking_url", last_event["offer"]["booking_url"])
                st.link_button("🔗 신규 특가 예약 화면 바로 열기 (딥링크)", booking_url, use_container_width=True)

            with st.container(border=True):
                email_draft = st.text_area(
                    "✉️ 기존 예약 취소 요청 메일 초안 (승인 전 수정 가능)",
                    value=res.get("cancellation_email_draft", ""),
                    height=135,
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
                        st.session_state["flash"] = (
                            "success",
                            f"승인 완료! 기존 예약 `{exec_res['cancelled_booking_id']}` 취소 요청 발송 및 "
                            f"신규 예약(`{exec_res['new_booking_id']}`)이 장부에 등록되었습니다.",
                        )
                        st.rerun()
                with c_reject:
                    reject_reason = st.text_input("거절 사유", value="기존 숙소 위치가 더 마음에 듦", label_visibility="collapsed")
                    if st.button("❌ 거절 (실행 중단)", use_container_width=True):
                        record_decision(
                            event_id=last_event["event_id"],
                            booking_id=last_event["target_booking_id"],
                            offer_fingerprint=last_event["offer_fingerprint"],
                            action="rejected_by_user",
                            reason=f"사용자 거절: {reject_reason}",
                            net_gain_krw=int(res.get("net_gain_krw", 0)),
                        )
                        st.session_state["flash"] = (
                            "warning",
                            f"갈아타기 실행을 중단하고 거절 사유('{reject_reason}')를 이력에 기록했습니다.",
                        )
                        st.rerun()

        with st.expander("🔍 에이전트 도구 호출 추적 (Tool Trace)"):
            st.json(trace.get("tool_calls", []))
