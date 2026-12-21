"""Reproducible live evidence runs for RebookGuard submission:
1) Unseen 4-case verification (brand-new Kyoto hotel quotes not in demo fixtures):
   - Beneficial EN/JPY offer -> PROPOSE_SWITCH
   - Unspecified onsite fee -> HOLD
   - Duplicate offer re-arrival -> SILENCE (0 tokens)
   - Price correction while HITL approval pending -> HITL_BLOCKED (executed=False)
2) Empty-memory personalization specificity + quiet-room control (unseen Osaka hotel):
   - Empty AGENTS.md + noisy 2F elevator-adjacent offer -> PROPOSE_SWITCH
   - User natural-language rejection -> live Deep Agents learns rule into AGENTS.md
   - Cheaper noisy 2F elevator-adjacent offer -> SILENCE (cites AGENTS.md)
   - Control: same-price quiet 14F corner room -> PROPOSE_SWITCH
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from time import perf_counter, sleep
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from fastapi.testclient import TestClient

from agent.executor import learn_from_rejection
from agent.workspace import learned_rules, read_memory, reset_memory
from backend import main, pipeline
from backend.domain import seed

ROOT = Path(__file__).resolve().parent.parent
RECORDS = ROOT / "evaluation" / "records"


def run_unseen_verification() -> dict:
    """Run 4 brand-new unseen Kyoto hotel cases with pre-declared expected verdicts."""
    with tempfile.TemporaryDirectory(prefix="rebook-unseen-") as tmp:
        os.environ["REBOOK_WORKSPACE"] = str(Path(tmp) / "ws")
        main.DB = Path(tmp) / "unseen.sqlite"
        main.JUDGE = False
        reset_memory()

        s = seed()
        s["engine"] = "live"
        s["now"] = "2027-04-01T10:00:00+09:00"
        s["proposals"] = []
        s["history"] = []
        s["processed"] = []
        kyoto_booking = {
            "id": "KYT-2027-5501",
            "kind": "hotel",
            "title": "교토 카모가와 리버사이드 호텔",
            "platform": "Booking.com",
            "room": "디럭스 트윈",
            "start": "2027-04-10",
            "end": "2027-04-13",
            "guests": 2,
            "total": 780000,
            "breakfast": True,
            "taxes": True,
            "extra": 0,
            "until": "2027-04-08T23:59:00+09:00",
            "fee": 200000,
            "source": (
                "Booking.com 확정서 (KYT-2027-5501)\n"
                "숙소: 교토 카모가와 리버사이드 호텔 · 디럭스 트윈\n"
                "일정: 2027-04-10 ~ 2027-04-13 (3박, 성인 2명)\n"
                "조건: 2인 조식 포함, 세금·봉사료 포함, 총액 780,000원\n"
                "취소 정책: 2027-04-08 23:59까지 무료 취소"
            ),
        }
        s["bookings"] = [kyoto_booking]
        main.save(s, 0)

        cases = []

        # Case 1: Beneficial EN/JPY unseen offer -> expected PROPOSE_SWITCH
        offer_beneficial = {
            "id": "unseen-kyt-deal-1",
            "kind": "hotel",
            "title": "교토 카모가와 리버사이드 호텔",
            "platform": "Agoda",
            "room": "디럭스 트윈",
            "start": "2027-04-10",
            "end": "2027-04-13",
            "guests": 2,
            "total": 570000,
            "breakfast": True,
            "taxes": True,
            "extra": 0,
            "until": "2027-04-08T23:59:00+09:00",
            "fee": 200000,
            "source": (
                "Agoda Rate Drop Alert (Unseen Kyoto #1)\n"
                "Property: 교토 카모가와 리버사이드 호텔 (Deluxe Twin)\n"
                "Dates: 2027-04-10 to 2027-04-13 (3 nights, 2 adults)\n"
                "Inclusions: Daily breakfast for 2 included, prepaid taxes included.\n"
                "Prepaid total: 570,000 KRW. Free cancellation until 2027-04-08 23:59 KST.\n"
                "Mandatory onsite Kyoto Accommodation Tax: JPY 500 per person per night payable at check-in."
            ),
        }
        t0 = perf_counter()
        s = main.read()
        e1 = pipeline.evaluate(s, kyoto_booking["id"], offer_beneficial, update=True)
        dt1 = round(perf_counter() - t0, 2)
        main.save(s, s["version"])
        cases.append(
            {
                "case": "1. 미공개 유리한 영문·엔화 특가",
                "inputSummary": "기존 780,000원 → 570,000원 + 교토 숙박세 JPY 500/인/박 (2인×3박=JPY 3,000)",
                "expectedDecision": "PROPOSE_SWITCH",
                "actualDecision": e1["action"],
                "passed": e1["action"] == "PROPOSE_SWITCH",
                "gainKrw": e1.get("gain"),
                "reason": e1.get("reason"),
                "evidence": e1.get("evidence"),
                "elapsedSec": dt1,
                "usage": e1.get("usage"),
            }
        )
        sleep(5)

        # Case 2: Unspecified onsite fee -> expected HOLD
        offer_unknown_fee = {
            "id": "unseen-kyt-unknown-2",
            "kind": "hotel",
            "title": "교토 카모가와 리버사이드 호텔",
            "platform": "Expedia",
            "room": "디럭스 트윈",
            "start": "2027-04-10",
            "end": "2027-04-13",
            "guests": 2,
            "total": 540000,
            "breakfast": True,
            "taxes": True,
            "extra": 0,
            "until": "2027-04-08T23:59:00+09:00",
            "fee": 200000,
            "source": (
                "Expedia Flash Sale (Unseen Kyoto #2)\n"
                "숙소: 교토 카모가와 리버사이드 호텔 · 디럭스 트윈 (2027-04-10 ~ 2027-04-13, 성인 2명)\n"
                "결제 금액: 540,000원 (2인 조식 포함, 무료 취소 2027-04-08 23:59까지)\n"
                "주의: 현장 결제 필수 시설 이용료 및 온천 입욕세가 별도 부과되며 정확한 금액은 체크인 시 프런트에서 안내됩니다."
            ),
        }
        t0 = perf_counter()
        s = main.read()
        e2 = pipeline.evaluate(s, kyoto_booking["id"], offer_unknown_fee, update=False)
        dt2 = round(perf_counter() - t0, 2)
        main.save(s, s["version"])
        cases.append(
            {
                "case": "2. 미공개 현장비 단가 누락 특가",
                "inputSummary": "540,000원 특가이나 현장 필수 시설료·입욕세 금액 미기재",
                "expectedDecision": "HOLD",
                "actualDecision": e2["action"],
                "passed": e2["action"] == "HOLD",
                "gainKrw": e2.get("gain"),
                "reason": e2.get("reason"),
                "evidence": e2.get("evidence"),
                "elapsedSec": dt2,
                "usage": e2.get("usage"),
            }
        )

        # Case 3: Duplicate offer re-arrival -> expected SILENCE (0 tokens)
        offer_dup = dict(offer_beneficial, id="unseen-kyt-dup-3")
        t0 = perf_counter()
        s = main.read()
        e3 = pipeline.evaluate(s, kyoto_booking["id"], offer_dup, update=False)
        dt3 = round(perf_counter() - t0, 4)
        main.save(s, s["version"])
        cases.append(
            {
                "case": "3. 동일 특가 재수신 (중복 침묵)",
                "inputSummary": "Case 1과 동일 금액·조건의 특가 재도착",
                "expectedDecision": "SILENCE",
                "actualDecision": e3["action"],
                "passed": e3["action"] == "SILENCE" and e3.get("usage") is None,
                "gainKrw": e3.get("gain"),
                "reason": e3.get("reason"),
                "evidence": e3.get("evidence"),
                "elapsedSec": dt3,
                "usage": e3.get("usage"),
            }
        )

        # Case 4: Price correction while HITL approval pending -> expected HITL_BLOCKED (executed=False)
        client = TestClient(main.app)
        s = main.read()
        pid = s["proposals"][0]["id"]
        pipeline.act(s, pid, "approve")
        pipeline.act(s, pid, "confirm")
        main.save(s, s["version"])
        dash = client.get("/api/dashboard").json()

        t0 = perf_counter()
        r_start = client.post(
            "/api/commands",
            json={
                "action": "hitl_start",
                "key": pid,
                "recipient": "support@kyoto-hotel.example",
                "version": dash["version"],
            },
        )
        assert r_start.status_code == 200, r_start.text
        dash = r_start.json()
        tid = dash["proposals"][0]["hitl"]["threadId"]

        # Price correction arrives while paused -> naturally transitions CONFIRMED proposal to ON_HOLD
        s = main.read()
        corrected_offer = dict(
            offer_beneficial,
            id="unseen-kyt-correction-4",
            total=750000,
            source=offer_beneficial["source"].replace("570,000 KRW", "750,000 KRW"),
        )
        pipeline.evaluate(s, kyoto_booking["id"], corrected_offer, update=True)
        proposal_status_after_correction = s["proposals"][0]["status"]
        main.save(s, s["version"])
        dash = client.get("/api/dashboard").json()

        r_resume = client.post(
            "/api/commands",
            json={
                "action": "hitl_resume",
                "key": tid,
                "decision": "approve",
                "version": dash["version"],
            },
        )
        dt4 = round(perf_counter() - t0, 2)
        assert r_resume.status_code == 200, r_resume.text
        dash = r_resume.json()
        top_log = dash["history"][0]
        cases.append(
            {
                "case": "4. 승인 대기 중 가격 정정 → 자동 보류(ON_HOLD) → 발송 차단",
                "inputSummary": "HITL 승인 대기 중 570,000원 → 750,000원 정정 도착(수동 상태 조작 없음) 후 승인 시도",
                "expectedDecision": "HITL_BLOCKED",
                "actualDecision": top_log["action"],
                "proposalStatusAfterCorrection": proposal_status_after_correction,
                "passed": (
                    proposal_status_after_correction == "ON_HOLD"
                    and top_log["action"] == "HITL_BLOCKED"
                    and top_log.get("executed") is False
                ),
                "executed": top_log.get("executed"),
                "reason": top_log.get("reason"),
                "elapsedSec": dt4,
            }
        )

        return {
            "generatedAt": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="seconds"),
            "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            "booking": kyoto_booking["id"] + " (" + kyoto_booking["title"] + ")",
            "passedCount": sum(1 for c in cases if c["passed"]),
            "totalCount": len(cases),
            "cases": cases,
        }


def run_memory_specificity() -> dict:
    """Run empty-memory rejection learning -> noisy room SILENCE -> quiet room PROPOSE_SWITCH control."""
    with tempfile.TemporaryDirectory(prefix="rebook-memory-") as tmp:
        os.environ["REBOOK_WORKSPACE"] = str(Path(tmp) / "ws")
        main.DB = Path(tmp) / "memory.sqlite"
        main.JUDGE = False
        reset_memory()
        assert learned_rules() == [], "Memory must start completely empty"

        s = seed()
        s["engine"] = "live"
        s["now"] = "2027-05-01T10:00:00+09:00"
        s["proposals"] = []
        s["history"] = []
        s["processed"] = []
        osaka_booking = {
            "id": "OSK-2027-7701",
            "kind": "hotel",
            "title": "오사카 난바 시티뷰 호텔",
            "platform": "Agoda",
            "room": "스탠다드 더블",
            "start": "2027-05-15",
            "end": "2027-05-18",
            "guests": 2,
            "total": 760000,
            "breakfast": True,
            "taxes": True,
            "extra": 0,
            "until": "2027-05-13T23:59:00+09:00",
            "fee": 180000,
            "source": (
                "Agoda 예약 확정서 (OSK-2027-7701)\n"
                "숙소: 오사카 난바 시티뷰 호텔 · 스탠다드 더블\n"
                "일정: 2027-05-15 ~ 2027-05-18 (3박, 성인 2명)\n"
                "조건: 2인 조식 포함, 세금 포함, 총액 760,000원, 2027-05-13 23:59까지 무료 취소"
            ),
        }
        s["bookings"] = [osaka_booking]

        steps = []

        # Step 1: First offer (noisy 2F near elevator) with EMPTY memory -> PROPOSE_SWITCH
        noisy_first = {
            "id": "osk-noisy-1",
            "kind": "hotel",
            "title": "오사카 난바 시티뷰 호텔",
            "platform": "Booking.com",
            "room": "스탠다드 더블",
            "start": "2027-05-15",
            "end": "2027-05-18",
            "guests": 2,
            "total": 590000,
            "breakfast": True,
            "taxes": True,
            "extra": 0,
            "until": "2027-05-13T23:59:00+09:00",
            "fee": 180000,
            "source": (
                "Booking.com 특가 (오사카 #1)\n"
                "숙소: 오사카 난바 시티뷰 호텔 · 스탠다드 더블 (2027-05-15 ~ 2027-05-18, 성인 2명)\n"
                "조건: 2인 조식 포함, 세금·현장비 모두 포함, 총액 590,000원, 2027-05-13 23:59까지 무료 취소\n"
                "객실 안내: 2층 저층 배정 · 엘리베이터 인접 객실."
            ),
        }
        t0 = perf_counter()
        e1 = pipeline.evaluate(s, osaka_booking["id"], noisy_first, update=True)
        steps.append(
            {
                "step": "1. 빈 메모리 상태 첫 제안 (2층 저층·엘리베이터 인접, 590,000원)",
                "expected": "PROPOSE_SWITCH",
                "actual": e1["action"],
                "passed": e1["action"] == "PROPOSE_SWITCH",
                "gainKrw": e1.get("gain"),
                "reason": e1.get("reason"),
                "memoryRulesBefore": [],
                "elapsedSec": round(perf_counter() - t0, 2),
                "usage": e1.get("usage"),
            }
        )
        sleep(5)

        # Step 2: User rejects with natural-language reason -> live Deep Agents learns into AGENTS.md
        rejection_reason = "3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 거절"
        t0 = perf_counter()
        learned = learn_from_rejection(
            osaka_booking,
            noisy_first,
            rejection_reason,
            live=True,
        )
        # Also mark proposal rejected in state
        if s["proposals"]:
            s["proposals"][0]["status"] = "REJECTED"
        rules_after = learned_rules()
        steps.append(
            {
                "step": "2. 자연어 거절 사유 → Deep Agents AGENTS.md 규칙 학습",
                "userReason": rejection_reason,
                "mode": learned.get("mode"),
                "learnedRule": learned.get("rule"),
                "memoryRulesAfter": rules_after,
                "passed": learned.get("mode") == "live_deep_agent" and len(rules_after) == 1,
                "elapsedSec": round(perf_counter() - t0, 2),
                "usage": learned.get("usage"),
            }
        )
        sleep(5)

        # Step 3: Even cheaper noisy offer (575,000 KRW, 2F near elevator) -> SILENCE citing AGENTS.md
        noisy_cheaper = dict(
            noisy_first,
            id="osk-noisy-cheaper-2",
            total=575000,
            source=(
                "Agoda 추가 특가 (오사카 #2)\n"
                "숙소: 오사카 난바 시티뷰 호텔 · 스탠다드 더블 (2027-05-15 ~ 2027-05-18, 성인 2명)\n"
                "조건: 2인 조식 포함, 세금·현장비 모두 포함, 총액 575,000원, 2027-05-13 23:59까지 무료 취소\n"
                "객실 배정 안내: 2층 저층 엘리베이터 인접 객실 특가"
            ),
        )
        t0 = perf_counter()
        e3 = pipeline.evaluate(s, osaka_booking["id"], noisy_cheaper, update=True)
        steps.append(
            {
                "step": "3. 더 싼 소음 객실 재도착 (2층 엘리베이터 인접, 575,000원)",
                "expected": "SILENCE",
                "actual": e3["action"],
                "passed": e3["action"] == "SILENCE",
                "memoryRuleTriggered": e3.get("memoryRuleTriggered"),
                "reason": e3.get("reason"),
                "elapsedSec": round(perf_counter() - t0, 2),
                "usage": e3.get("usage"),
            }
        )
        sleep(5)

        # Step 4 (Control): Same price range QUIET high-floor corner room (580,000 KRW) -> PROPOSE_SWITCH
        quiet_control = dict(
            noisy_first,
            id="osk-quiet-control-3",
            total=580000,
            source=(
                "Expedia 회원 특가 (오사카 #3 · 조용한 고층 대조군)\n"
                "숙소: 오사카 난바 시티뷰 호텔 · 스탠다드 더블 (2027-05-15 ~ 2027-05-18, 성인 2명)\n"
                "조건: 2인 조식 포함, 세금·현장비 모두 포함, 총액 580,000원, 2027-05-13 23:59까지 무료 취소\n"
                "객실 배정 안내: 14층 고층 코너 객실 확정 (엘리베이터에서 멀리 떨어진 조용한 구역)"
            ),
        )
        t0 = perf_counter()
        e4 = pipeline.evaluate(s, osaka_booking["id"], quiet_control, update=True)
        steps.append(
            {
                "step": "4. 대조군: 같은 가격대 조용한 고층 객실 (14층 코너, 580,000원)",
                "expected": "PROPOSE_SWITCH",
                "actual": e4["action"],
                "passed": e4["action"] == "PROPOSE_SWITCH",
                "gainKrw": e4.get("gain"),
                "memoryRuleTriggered": e4.get("memoryRuleTriggered"),
                "reason": e4.get("reason"),
                "elapsedSec": round(perf_counter() - t0, 2),
                "usage": e4.get("usage"),
            }
        )

        return {
            "generatedAt": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="seconds"),
            "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            "booking": osaka_booking["id"] + " (" + osaka_booking["title"] + ")",
            "passedCount": sum(1 for st in steps if st["passed"]),
            "totalCount": len(steps),
            "finalAgentsMd": read_memory(),
            "steps": steps,
        }


def main_cli():
    load_dotenv(ROOT / ".env")
    RECORDS.mkdir(parents=True, exist_ok=True)

    unseen = run_unseen_verification()
    unseen_path = RECORDS / "unseen_verification.json"
    unseen_path.write_text(json.dumps(unseen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[UNSEEN] {unseen['passedCount']}/{unseen['totalCount']} saved -> {unseen_path}")

    sleep(5)
    memory = run_memory_specificity()
    memory_path = RECORDS / "memory_specificity_live.json"
    memory_path.write_text(json.dumps(memory, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[MEMORY] {memory['passedCount']}/{memory['totalCount']} saved -> {memory_path}")


if __name__ == "__main__":
    main_cli()
