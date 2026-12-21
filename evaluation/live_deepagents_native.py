"""Live Gemini Deep Agents verification for English/FX terms, AGENTS.md memory learning, and interrupt_on HITL.

Usage:
    python -m evaluation.live_deepagents_native
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from time import perf_counter, sleep

from dotenv import load_dotenv

from agent.executor import resume_hitl_cancellation, start_hitl_cancellation
from agent.workspace import learned_rules, read_memory, reset_memory
from backend import pipeline
from backend.domain import ROOT, sample_offer, seed

OUT_PATH = ROOT / "evaluation" / "records" / "deepagents_native_live.json"


def run_live_proof() -> dict:
    load_dotenv(ROOT / ".env")
    if not os.getenv("GOOGLE_API_KEY", "").strip():
        raise RuntimeError("GOOGLE_API_KEY가 .env에 설정되어 있지 않습니다.")

    with tempfile.TemporaryDirectory(prefix="rebook_live_ws_") as tmp:
        os.environ["REBOOK_WORKSPACE"] = tmp
        reset_memory()
        results: dict = {
            "capturedAt": datetime.now().isoformat(timespec="seconds"),
            "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            "scenarios": [],
        }

        # 1. Unstructured English + JPY onsite taxes (City tax + Facility fee)
        t0 = perf_counter()
        s1 = seed()
        s1["engine"] = "live"
        ev1 = pipeline.replay(s1, "en_jpy_tax")
        results["scenarios"].append(
            {
                "id": "1_english_jpy_terms",
                "title": "영문·엔화(JPY) 현장 필수비 교차 독해 & 환산",
                "action": ev1["action"],
                "gain": ev1.get("gain"),
                "reason": ev1.get("reason"),
                "error": ev1.get("error"),
                "tools": [t["tool"] for t in ev1.get("trace", [])],
                "usage": ev1.get("usage"),
                "briefingPath": ev1.get("briefingPath"),
                "elapsedSec": round(perf_counter() - t0, 2),
                "passed": ev1["action"] == "PROPOSE_SWITCH"
                and not ev1.get("error")
                and ev1.get("gain") == 840000 - 610000 - 53010,
            }
        )
        print("[1/3] en_jpy_tax done:", ev1["action"], ev1.get("gain"), ev1.get("usage"), flush=True)
        sleep(15)

        # 2. Rejection -> Deep Agents updates AGENTS.md -> Next similar deal autonomously silenced
        t0 = perf_counter()
        s2 = seed()
        s2["engine"] = "live"
        ev2a = pipeline.replay(s2, "memory_deal")
        pid = s2["proposals"][0]["id"] if s2["proposals"] else None
        rej = None
        ev2b = None
        if pid:
            sleep(15)
            rej = pipeline.act(
                s2,
                pid,
                "reject",
                reason="3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 안 감",
            )
            sleep(15)
            similar = sample_offer("memory_deal")
            similar["total"] = 660000
            similar["source"] = similar["source"].replace("670,000원", "660,000원")
            ev2b = pipeline.evaluate(s2, "AGD-2026-88412", similar, update=True)
        print("[2/3] memory flow done:", ev2a["action"], "->", rej.get("learnedRule") if rej else None, "->", ev2b["action"] if ev2b else None, flush=True)
        results["scenarios"].append(
            {
                "id": "2_memory_learning_and_silence",
                "title": "거절 사유 AGENTS.md 자연어 학습 → 다음 특가 자율 침묵",
                "beforeAction": ev2a["action"],
                "beforeError": ev2a.get("error"),
                "beforeReason": ev2a.get("reason"),
                "beforeUsage": ev2a.get("usage"),
                "learnedRule": rej.get("learnedRule") if rej else None,
                "learnUsage": rej.get("usage") if rej else None,
                "afterAction": ev2b["action"] if ev2b else None,
                "afterReason": ev2b.get("reason") if ev2b else None,
                "afterMemoryRuleTriggered": ev2b.get("memoryRuleTriggered") if ev2b else None,
                "afterUsage": ev2b.get("usage") if ev2b else None,
                "learnedRulesSnapshot": learned_rules(),
                "memorySnapshot": read_memory(),
                "elapsedSec": round(perf_counter() - t0, 2),
                "passed": ev2a["action"] == "PROPOSE_SWITCH"
                and bool(rej and rej.get("learnedRule"))
                and bool(ev2b and ev2b["action"] == "SILENCE"),
            }
        )
        sleep(18)

        # 3. Native LangGraph / Deep Agents interrupt_on pause & resume (reject + approve)
        t0 = perf_counter()
        # Isolate authorization from preferences learned in scenario 2.
        reset_memory()
        s3 = seed()
        pipeline.replay(s3, "deal")
        if not s3["proposals"]:
            raise RuntimeError("HITL fixture did not create a proposal")
        pid3 = s3["proposals"][0]["id"]
        pipeline.act(s3, pid3, "approve")
        pipeline.act(s3, pid3, "confirm")
        prop3 = s3["proposals"][0]

        paused = start_hitl_cancellation(prop3, "support@agoda-demo.example", live=True, allow_smtp=False)
        resumed_reject = (
            resume_hitl_cancellation(paused["threadId"], "reject", note="직접 고객센터로 취소하겠습니다.")
            if paused["status"] == "INTERRUPTED"
            else None
        )
        sleep(15)
        paused2 = start_hitl_cancellation(prop3, "support@agoda-demo.example", live=True, allow_smtp=False)
        resumed_approve = (
            resume_hitl_cancellation(paused2["threadId"], "approve")
            if paused2["status"] == "INTERRUPTED"
            else None
        )
        print("[3/3] HITL done:", paused["status"], resumed_reject["status"] if resumed_reject else None, resumed_approve["status"] if resumed_approve else None, flush=True)
        results["scenarios"].append(
            {
                "id": "3_native_hitl_interrupt_on",
                "title": "네이티브 interrupt_on 일시정지 → 거절/승인 그래프 재개",
                "rejectPath": {"paused": paused, "resumed": resumed_reject},
                "approvePath": {"paused": paused2, "resumed": resumed_approve},
                "elapsedSec": round(perf_counter() - t0, 2),
                "passed": paused["status"] == "INTERRUPTED"
                and bool(resumed_reject and not resumed_reject["executed"])
                and paused2["status"] == "INTERRUPTED"
                and bool(resumed_approve and resumed_approve["executed"])
                and resumed_approve["dispatch"]["mode"] == "simulated_outbox",
            }
        )

        # Aggregate live token & cost telemetry
        usages = []
        for sc in results["scenarios"]:
            for k in ("usage", "beforeUsage", "learnUsage", "afterUsage"):
                if isinstance(sc.get(k), dict) and sc[k].get("totalTokens"):
                    usages.append(sc[k])
            for branch in ("rejectPath", "approvePath"):
                b = sc.get(branch) or {}
                for step in ("paused", "resumed"):
                    u = (b.get(step) or {}).get("usage")
                    if isinstance(u, dict) and u.get("totalTokens"):
                        usages.append(u)
        total_in = sum(u["inputTokens"] for u in usages)
        total_out = sum(u["outputTokens"] for u in usages)
        total_tok = sum(u["totalTokens"] for u in usages)
        total_krw = round(sum(u["estimatedKrw"] for u in usages), 2)
        results["tokenSummary"] = {
            "measuredSteps": len(usages),
            "totalInputTokens": total_in,
            "totalOutputTokens": total_out,
            "totalTokens": total_tok,
            "totalEstimatedKrw": total_krw,
            "avgTokensPerStep": round(total_tok / len(usages)) if usages else 0,
            "avgKrwPerStep": round(total_krw / len(usages), 2) if usages else 0.0,
        }
        results["allPassed"] = all(sc["passed"] for sc in results["scenarios"])

    OUT_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    data = run_live_proof()
    print(json.dumps({"allPassed": data["allPassed"], "tokenSummary": data["tokenSummary"], "scenarios": [{k: v for k, v in s.items() if k != "memorySnapshot"} for s in data["scenarios"]]}, ensure_ascii=False, indent=2))
