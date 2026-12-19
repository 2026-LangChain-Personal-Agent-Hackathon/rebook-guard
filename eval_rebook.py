"""
RebookGuard 정량 평가 스크립트 (eval_rebook.py)
- 각 시나리오 실행 전 초기 상태를 리셋하여 독립성·재현성을 100% 보장합니다.
- 실제 Live Gemini Deep Agent 판단 정확도, 침묵/보류 필터링률, 오알림(False Positive) 건수를 측정하고
  제출용 공식 실행 기록(logs/submission_traces/)을 저장합니다.

사용법:
    python eval_rebook.py
"""

import json
import time
from pathlib import Path

from agent.core import evaluate_event
from services.mock_booking import (
    BASE_DIR,
    get_user_profile,
    list_events,
    reset_demo_data,
    save_json,
    save_user_profile,
)

SUBMISSION_TRACES_DIR = BASE_DIR / "logs" / "submission_traces"

# (event_file, expected_decision, profile_override, label)
TEST_SUITE = [
    ("01_hotel_big_drop.json", "PROPOSE_SWITCH", None, "1. 정상 개입 (호텔 18만 원 하락, 무료취소 D-3)"),
    ("02_flight_fee_exceeds_saving.json", "SILENCE", None, "2. 침묵 ① (항공권 7만 원 하락 / 수수료 10만 원 손실)"),
    ("03_duplicate_rejected_offer.json", "SILENCE", None, "3. 침묵 ② (이득 +16만 원이지만 기거절 중복 특가)"),
    ("04_personalization_threshold_flip.json", "SILENCE", None, "4-A. 개인화 전 (최소 기준 10만 원 / 5.5만 원 하락)"),
    ("04_personalization_threshold_flip.json", "PROPOSE_SWITCH", {"min_net_gain_krw": 30000}, "4-B. 개인화 후 (최소 기준 3만 원 변경 → 반전)"),
    ("05_shibuya_hotel_for_rejection.json", "PROPOSE_SWITCH", None, "5. 승인 거절 테스트 대상 (시부야 호텔 13만 원 하락)"),
    ("06_no_breakfast_silence.json", "SILENCE", None, "6. 침묵 ③ (19만 원 저렴하지만 조식 미포함 — 개인화 위반)"),
    ("07_missing_tax_info_hold.json", "HOLD", None, "7. 보류(HOLD) (세금 별도·객실 미정 — 근거 부족)"),
    ("08_deadline_urgent_switch.json", "PROPOSE_SWITCH", None, "8. 능동 개입 (무료취소 D-1 마감 임박 + 15만 원 하락)"),
]


def main() -> None:
    events_by_file = {e["_file"]: e for e in list_events()}
    SUBMISSION_TRACES_DIR.mkdir(parents=True, exist_ok=True)

    results = []
    passed = 0
    false_positives = 0
    total_non_actionable = 0
    filtered_non_actionable = 0

    print("🛡️ RebookGuard Live Deep Agent 정량 평가 시작 (총 9개 독립 케이스)\n")

    for idx, (fname, expected, override, label) in enumerate(TEST_SUITE, start=1):
        reset_demo_data()
        if override:
            prof = get_user_profile()
            prof.update(override)
            save_user_profile(prof)

        evt = events_by_file[fname]
        trace = evaluate_event(evt, use_live_llm=True)
        actual = trace["result"].get("decision", "UNKNOWN")
        ok = actual == expected and trace["mode"] == "live_deep_agent"
        if ok:
            passed += 1

        if expected in ("SILENCE", "HOLD"):
            total_non_actionable += 1
            if actual in ("SILENCE", "HOLD"):
                filtered_non_actionable += 1
            elif actual == "PROPOSE_SWITCH":
                false_positives += 1

        status_icon = "✅" if ok else "❌"
        print(f"[{idx}/9] {status_icon} {label}")
        print(f"      기대: {expected} | 실제: {actual} | 모드: {trace['mode']}")
        print(f"      요약: {trace['result'].get('summary', '')}\n")

        out_file = SUBMISSION_TRACES_DIR / f"case_{idx:02d}_{evt['event_id']}.json"
        save_json(out_file, {"label": label, "expected": expected, "passed": ok, **trace})

        results.append(
            {
                "case": idx,
                "label": label,
                "event_id": evt["event_id"],
                "expected": expected,
                "actual": actual,
                "mode": trace["mode"],
                "passed": ok,
                "net_gain_krw": trace["result"].get("net_gain_krw", 0),
                "summary": trace["result"].get("summary", ""),
                "trace_file": out_file.name,
            }
        )

        # Gemini 무료 티어 15 RPM 여유 확보
        if idx < len(TEST_SUITE):
            time.sleep(5)

    reset_demo_data()

    summary = {
        "total_cases": len(TEST_SUITE),
        "passed_cases": passed,
        "accuracy_pct": round(passed / len(TEST_SUITE) * 100, 1),
        "non_actionable_total": total_non_actionable,
        "non_actionable_filtered": filtered_non_actionable,
        "false_positives": false_positives,
        "results": results,
    }
    save_json(SUBMISSION_TRACES_DIR / "eval_summary.json", summary)

    print("=" * 60)
    print(f"📊 정량 평가 완료: {passed}/{len(TEST_SUITE)} 통과 ({summary['accuracy_pct']}%)")
    print(f"🤫 불필요/근거부족 알림 차단: {filtered_non_actionable}/{total_non_actionable}건 | 오알림(False Positive): {false_positives}건")
    print(f"💾 공식 실행 기록 저장 위치: {SUBMISSION_TRACES_DIR}")


if __name__ == "__main__":
    main()
