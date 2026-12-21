import re
from datetime import datetime, timedelta
from uuid import uuid4

from agent.executor import learn_from_rejection
from agent.review import has_unstructured_fx_terms, pop_last_meta, review
from agent.workspace import learned_rules

from .domain import (
    Reservation,
    compare,
    fingerprint,
    limited_breakfast,
    record,
    sample_offer,
    seed,
)
from .terms import inspect_terms

ACTIVE = {"PROPOSED", "APPROVED", "CONFIRMED", "REQUESTED", "CANCELLED", "ON_HOLD"}


def active(state, booking_id):
    return next(
        (
            p
            for p in state["proposals"]
            if p["old"]["id"] == booking_id and p["status"] in ACTIVE
        ),
        None,
    )


def evaluate(s, booking_id, offer, event_id=None, force_error=False, update=False):
    old = next((b for b in s["bookings"] if b["id"] == booking_id), None)
    if not old:
        raise ValueError("기존 예약을 확인할 수 없어요.")
    if event_id and event_id in s["processed"]:
        return
    if event_id:
        s["processed"].append(event_id)
    offer = Reservation.model_validate(offer).model_dump(mode="json")
    terms = inspect_terms(offer)
    if terms.get("deposit"):
        offer["deposit"] = terms["deposit"]
    key = booking_id + fingerprint(offer)
    legacy_key = key
    if limited_breakfast(offer) or terms["items"]:
        legacy_key += "|partial:" + offer["source"]
        if terms["items"] and not terms["hold"] and not limited_breakfast(offer):
            key = booking_id + fingerprint(dict(offer, extra=terms["extra"]))
        else:
            key = legacy_key
    rejected = key in s["rejected"] or legacy_key in s["rejected"]
    p = active(s, booking_id)
    duplicate = p and p["key"] in {key, legacy_key}
    same_product = p and all(
        p["offer"][k] == offer[k]
        for k in ("title", "room", "platform", "start", "end", "guests")
    )
    if (
        update
        and same_product
        and p["status"] in {"CONFIRMED", "REQUESTED"}
        and not duplicate
    ):
        pause_cancellation(
            s,
            p,
            "신규 확정 뒤 견적이 정정됐어요. 기존 예약을 취소하기 전에 두 예약을 확인하세요.",
        )
    if p and p["status"] in {"APPROVED", "PROPOSED"}:
        selected = p.get("alternative", False)
        if (selected and not (update and same_product)) or (
            p["status"] == "APPROVED" and not update
        ):
            return record(
                s,
                "SILENCE",
                "선택한 변경안을 유지하고 독립 특가를 보관했어요.",
                old,
                offer=offer,
                proposalId=p["id"],
                eventId=event_id,
            )
    if (
        update
        and p
        and not duplicate
        and rejected
        and p["status"] in {"APPROVED", "PROPOSED"}
    ):
        p["status"] = "WITHDRAWN"
        record(
            s,
            "WITHDRAW_PROPOSAL",
            "거절한 특가로 정정되어 제안을 철회했어요.",
            old,
            proposalId=p["id"],
        )
    if duplicate or rejected:
        return record(
            s,
            "SILENCE",
            "이미 거절한 특가예요." if rejected else "이미 제안한 동일 특가예요.",
            old,
            suppression="rejected" if rejected else "duplicate",
            offer=offer,
            eventId=event_id,
            proposalId=p["id"]
            if p
            else next(
                (q["id"] for q in s["proposals"] if q["key"] in {key, legacy_key}), None
            ),
        )
    if p and p["status"] in {"CONFIRMED", "REQUESTED", "CANCELLED", "ON_HOLD"}:
        return record(
            s, "SILENCE", "신규 예약이 확정되어 추가 제안을 멈췄어요.", old, offer=offer
        )
    raw_offer = offer
    offer = dict(offer, extra=terms["extra"])
    outcome = compare(old, offer, s["profile"], s["now"])
    trace = []
    plan = [
        "최종 결제 금액과 취소 기한을 확인하세요.",
        "새 예약을 확정한 뒤 기존 예약의 취소를 승인하세요.",
    ]
    evidence = [old["source"], offer["source"]]
    error = None
    partial = limited_breakfast(offer) and s["profile"]["breakfast"]
    fx_terms = has_unstructured_fx_terms(offer)
    mem_rules = learned_rules()
    if partial and terms["items"]:
        terms["hold"] = "조식과 현장 비용의 중복 여부를 확인해 주세요."
    if terms["hold"]:
        outcome.update(decision="HOLD", reason=terms["hold"], gain=None)
    elif terms["items"]:
        outcome["reason"] = (
            f"현장 필수 비용 {offer['extra']:,}원 반영 · " + outcome["reason"]
        )
    needs_review = not terms["hold"] and (
        outcome["decision"] == "PROPOSE_SWITCH" or partial or fx_terms
    )
    meta_out = {}
    if (s["engine"] == "live" and needs_review) or force_error:
        history = [
            {k: h[k] for k in ("action", "reason", "at", "profile")}
            for h in s["history"]
            if h["bookingId"] == booking_id
        ][:5]
        try:
            if force_error:
                raise TimeoutError()
            v = review(old, offer, s["profile"], history, s["now"], trace)
            meta_out.update(pop_last_meta())
            charges = [t["result"] for t in trace if t["tool"] == "price_breakfast"]
            if charges:
                if len({c["extra"] for c in charges}) != 1:
                    raise ValueError("조식 비용 충돌")
                offer = dict(offer, extra=charges[0]["extra"], breakfast=True)
                outcome = compare(old, offer, s["profile"], s["now"])
                outcome["reason"] = (
                    f"조식 추가비 {offer['extra']:,}원 반영 · " + outcome["reason"]
                )
                evidence = v.evidence
            elif s["profile"]["breakfast"] and limited_breakfast(offer):
                raise ValueError("부분 조식 검증 필요")
            if fx_terms and meta_out.get("fxExtraKrw"):
                fx_extra = int(meta_out["fxExtraKrw"])
                offer = dict(offer, extra=(offer.get("extra") or 0) + fx_extra)
                outcome = compare(old, offer, s["profile"], s["now"])
                outcome["reason"] = (
                    f"외화·영문 현장비 {fx_extra:,}원 환산 반영 · "
                    + (v.reason or outcome["reason"])
                )
                if v.decision in {"SILENCE", "HOLD"}:
                    outcome["decision"] = v.decision
                plan = v.plan or plan
                evidence = v.evidence
            elif outcome["decision"] == "PROPOSE_SWITCH":
                outcome.update(decision=v.decision, reason=v.reason)
                plan = v.plan
                evidence = v.evidence
        except Exception as exc:  # noqa: BLE001 - any model failure must prevent approval
            error = type(exc).__name__
            outcome.update(
                decision="HOLD", reason="AI 검토가 완료되지 않아 변경을 보류했어요."
            )
    if s["engine"] != "live" and limited_breakfast(offer) and s["profile"]["breakfast"]:
        outcome.update(decision="HOLD", reason="부분 조식 약관은 AI 검토가 필요해요.")
    elif s["engine"] != "live" and fx_terms and outcome["decision"] == "PROPOSE_SWITCH":
        outcome.update(
            decision="HOLD",
            reason="영문·외화 현장 비용 약관은 Deep Agents(Gemini) 실시간 환산 검토가 필요해요.",
            gain=None,
        )
    elif mem_rules and outcome["decision"] == "PROPOSE_SWITCH":
        matched_rule = _match_local_memory_rule(offer.get("room", "") + "\n" + offer.get("source", ""), mem_rules)
        if matched_rule:
            outcome.update(
                decision="SILENCE",
                reason=f"개인 메모리(AGENTS.md) 학습 규칙에 따라 침묵했어요 · {matched_rule}",
            )
            meta_out["memoryRuleTriggered"] = matched_rule
    decision = outcome.pop("decision")
    reason = outcome.pop("reason")
    if p and update:
        p["status"] = "WITHDRAWN"
        record(
            s,
            "WITHDRAW_PROPOSAL",
            "기존 특가 조건이 바뀌어 제안을 철회했어요.",
            old,
            proposalId=p["id"],
        )
    elif p and decision == "PROPOSE_SWITCH":
        if outcome["gain"] <= p["gain"]:
            decision, reason = "SILENCE", "현재 제안보다 유리하지 않아요."
        else:
            p["status"] = "WITHDRAWN"
            record(
                s,
                "WITHDRAW_PROPOSAL",
                "더 유리한 특가로 교체했어요.",
                old,
                proposalId=p["id"],
            )
    # An unrelated low-value message must not replace the offer the user is reviewing.
    if (not error or update) and (not p or update or decision == "PROPOSE_SWITCH"):
        s["offers"][booking_id] = raw_offer
    entry = record(
        s,
        decision,
        reason,
        old,
        offer=offer,
        original=old,
        engine=s["engine"] if trace or error else "local",
        terms=terms["items"],
        trace=trace,
        evidence=evidence,
        eventId=event_id or uuid4().hex,
        error=error,
        usage=meta_out.get("usage"),
        workspace=meta_out.get("workspace"),
        briefingPath=meta_out.get("briefingPath"),
        memoryRuleTriggered=meta_out.get("memoryRuleTriggered"),
        **outcome,
    )
    if decision == "HOLD" and terms["hold"]:
        from .followup import inquiry_for

        entry["inquiry"] = inquiry_for(old, raw_offer, terms)
    if decision == "PROPOSE_SWITCH":
        s["proposals"].insert(
            0,
            dict(
                id=entry["id"],
                old=dict(old),
                offer=dict(offer),
                reviewedInput=dict(raw_offer),
                key=key,
                status="PROPOSED",
                reason=reason,
                ceiling=ceiling(old, outcome["fee"], s["profile"], offer),
                plan=plan,
                at=s["now"],
                **outcome,
            ),
        )
    return entry


def ceiling(old, fee, prefs, offer=None):
    target = old["total"] - fee - max(1, prefs["minimum"])
    limit = prefs.get("payment_limit")
    return min(target, limit - (offer or {}).get("deposit", 0)) if limit else target


def refresh_clock(s):
    if s.get("clock") == "real":
        from zoneinfo import ZoneInfo

        s["now"] = datetime.now(ZoneInfo("Asia/Seoul")).isoformat()


def recovery(s, p):
    now = datetime.fromisoformat(s["now"])

    def cost(b):
        if not b["until"]:
            return None
        return 0 if now < datetime.fromisoformat(b["until"]) else b["penalty"]

    return {
        "oldFee": cost(p["old"]),
        "newFee": cost(p["offer"]),
        "draft": f"{p['offer']['title']} {p['offer']['start']} 신규 예약 {p.get('receipt', {}).get('number', '[확정 번호 입력]')}의 취소 비용과 환불 가능액을 확인 부탁드립니다. 기존 예약은 유지해 주세요.",
    }


def pause_cancellation(s, p, reason):
    p["status"] = "ON_HOLD"
    p.pop("draft", None)
    s["offers"].pop(p["old"]["id"], None)
    record(s, "HOLD", reason, p["old"], proposalId=p["id"])


def approval_verdict(s, p):
    """Compare reviewed inputs before trusting an AI-adjusted amount."""
    booking = next((b for b in s["bookings"] if b["id"] == p["old"]["id"]), None)
    reviewed = p.get("reviewedInput", p["offer"])
    latest = s.get("offers", {}).get(p["old"]["id"])
    if p.get("alternative") and latest and latest.get("id") != reviewed.get("id"):
        latest = None
    approval_profile = dict(s["profile"], minimum=0) if p.get("alternative") and p.get("manualChoice") else s["profile"]
    result = compare(
        p["old"],
        p["offer"],
        approval_profile,
        s["now"],
        alternative=p.get("alternative", False),
    )
    if p.get("alternative"):
        quote = p.get("quote")
        if not quote:
            review = next(
                (h for h in s["history"] if h["id"] == p.get("reviewId")), None
            )
            if review:
                quote = next(
                    (
                        r["quote"]
                        for r in review.get("rows", [])
                        if r.get("offer") == p["offer"]
                    ),
                    None,
                )
        prefs = s["profile"]
        if quote:
            from .hotel_memory import hotel_memory_conflict
            memory = hotel_memory_conflict(quote)
            if memory:
                result.update(decision="HOLD", reason="기억한 거절 조건과 충돌해요. " + memory["rule"])
        if quote and (
            (prefs.get("hotel_area") and quote["area"] != prefs["hotel_area"])
            or (
                prefs.get("hotel_min_rating") is not None
                and quote["rating"] < prefs["hotel_min_rating"]
            )
            or (
                prefs.get("hotel_max_walk") is not None
                and quote["walk"] > prefs["hotel_max_walk"]
            )
        ):
            result.update(
                decision="HOLD",
                reason="저장한 숙박 지역, 평점 또는 도보 조건에 맞지 않아요.",
            )
    elif p["old"]["kind"] == "hotel":
        offer = p["offer"]
        match = _match_local_memory_rule(offer.get("room", "") + "\n" + offer.get("source", ""), learned_rules())
        if match:
            result.update(decision="HOLD", reason="기억한 거절 조건과 충돌해요. " + match)
    if booking != p["old"]:
        result.update(decision="HOLD", reason="기존 예약이 변경되었거나 장부에 없어요.")
    elif latest is not None and latest != reviewed:
        result.update(decision="HOLD", reason="수신 견적 금액 또는 약관이 변경되어 새 분석이 필요해요.")
    elif result["gain"] != p["gain"] or result["fee"] != p["fee"]:
        result.update(decision="HOLD", reason="수수료 또는 순절약액이 바뀌었어요.")
    return dict(result, currentTotal=(latest if latest != reviewed and latest else p["offer"]).get("total"),
                source="저장 견적과 수신 내역 대조" if latest else "저장 견적 기준")


def recheck(s, p):
    result = approval_verdict(s, p)
    p["approvalCheck"] = dict(result, checkedAt=s["now"], externalLookup=False)
    if result["decision"] != "PROPOSE_SWITCH":
        if p["status"] in {"CONFIRMED", "REQUESTED"}:
            pause_cancellation(s, p, "예약 조건이 달라졌어요. " + result["reason"])
            return False
        p["status"] = "WITHDRAWN"
        record(
            s,
            "WITHDRAW_PROPOSAL",
            "예약 조건이 달라졌어요. " + result["reason"],
            p["old"],
            proposalId=p["id"],
        )
        return False
    p["ceiling"] = ceiling(p["old"], result["fee"], dict(s["profile"], minimum=0) if p.get("manualChoice") else s["profile"], p["offer"])
    return True


def change_profile(s, profile):
    if s["profile"] == profile:
        return
    previous = s["profile"]
    s["profile"] = profile
    for b in s["bookings"]:
        p = active(s, b["id"])
        before = len(s["history"])
        if p and p["status"] in {"PROPOSED", "APPROVED", "CONFIRMED", "REQUESTED"}:
            recheck(s, p)
        elif not p and b["id"] in s["offers"]:
            offer = s["offers"][b["id"]]
            last = next(
                (
                    h
                    for h in s["history"]
                    if h.get("bookingId") == b["id"]
                    and h.get("offer", {}).get("id") == offer["id"]
                ),
                None,
            )
            current = evaluate(s, b["id"], offer)
            if last:
                current["previousDecisionId"] = last["id"]
        if len(s["history"]) > before:
            s["history"][0]["previousProfile"] = previous


def check_deadlines(s, now, *, booking_ids=None):
    s["now"] = now.isoformat()
    for b in s["bookings"]:
        if (booking_ids is not None and b["id"] not in booking_ids) or not b["until"]:
            continue
        remaining = datetime.fromisoformat(b["until"]) - now
        p = active(s, b["id"])
        if (
            p
            and p["status"] in {"PROPOSED", "APPROVED", "CONFIRMED", "REQUESTED"}
            and not recheck(s, p)
        ):
            continue
        if timedelta(0) < remaining <= timedelta(hours=3):
            key = "deadline-" + b["id"] + b["until"]
            if key not in s["processed"]:
                s["processed"].append(key)
                if p and p["status"] in {"APPROVED", "CONFIRMED"}:
                    record(
                        s,
                        "DEADLINE",
                        "무료 취소 종료까지 3시간 이내예요. 진행 중인 예약을 확인하세요.",
                        b,
                    )
                else:
                    record(
                        s, "SILENCE", "취소 기한이 가깝지만 진행 중인 변경이 없어요.", b
                    )


STEPS = {
    "approve": (
        "PROPOSED",
        "APPROVED",
        "변경 계획을 승인했어요. 기존 예약은 유지됩니다.",
    ),
    "confirm": (
        "APPROVED",
        "CONFIRMED",
        "새 예약이 확정됐어요. 기존 예약을 확인해 주세요.",
    ),
    "request": ("CONFIRMED", "REQUESTED", "예약 관리 페이지에서 기존 예약을 직접 취소하고 확인 메일을 대조하세요."),
    "cancelled": (
        "REQUESTED",
        "CANCELLED",
        "기존 예약 취소가 확인됐어요. 환불을 기다리고 있어요.",
    ),
    "refund": ("CANCELLED", "COMPLETED", "모의 환불이 완료됐어요."),
    "fail": ("APPROVED", "FAILED", "새 예약에 실패해 기존 예약을 유지했어요."),
}


def _match_local_memory_rule(source, rules):
    from .hotel_memory import match_source
    return match_source(source, rules)


def act(s, pid, action, *, reason: str = "", refund_amount=None):
    p = next((p for p in s["proposals"] if p["id"] == pid), None)
    if not p or p["status"] not in ACTIVE:
        raise ValueError("이미 처리되었거나 만료된 제안이에요.")
    refresh_clock(s)
    old = p["old"]
    if p.get("alternative") and action in {"reject", "resolve_new_cancelled"}:
        from .alternatives import quote_key

        p["key"] = quote_key(old, p["offer"])
    if p["status"] == "ON_HOLD" and action == "resolve_new_cancelled":
        p["status"] = "RECOVERED"
        s["rejected"].append(p["key"])
        return record(
            s,
            "RECOVERED",
            "신규 예약 취소 확인을 기록하고 기존 예약을 유지했어요. 외부 취소는 실행하지 않았어요.",
            old,
            proposalId=pid,
            recovery=recovery(s, p),
        )
    if action == "reject" and p["status"] in {"PROPOSED", "APPROVED"}:
        p["status"] = "REJECTED"
        s["rejected"].append(p["key"])
        learned = None
        if reason and reason.strip():
            learning_offer = dict(p["offer"])
            if p.get("quote"):
                q = p["quote"]
                learning_offer["source"] += f"\n평점 {q['rating']}점 · 역 도보 {q['walk']}분 · 객실 {q['size']}㎡ · 지역 {q['area']}"
            learned = learn_from_rejection(
                old,
                learning_offer,
                reason.strip(),
                live=(s.get("engine") == "live"),
            )
        msg = (
            f"변경을 중단하고 개인 메모리(AGENTS.md)에 새 규칙을 학습했어요 · {learned['rule']}"
            if learned and learned.get("learned")
            else "변경을 중단하고 같은 특가의 재알림을 껐어요."
        )
        from .hotel_memory import conditions
        return record(
            s,
            "REJECTED",

            msg,
            old,
            proposalId=pid,
            rejectionReason=reason.strip() or None,
            learnedConditions=conditions(learned["rule"]) if learned and learned.get("learned") else [],
            learnedRule=learned["rule"] if learned and learned.get("learned") else None,
            learningMode=learned.get("mode") if learned else None,
            usage=learned.get("usage") if learned else None,
        )
    if action not in STEPS or STEPS[action][0] != p["status"]:
        raise ValueError("현재 단계에서 가능한 작업이 아니에요.")
    if action in {"approve", "confirm", "request"} and not recheck(s, p):
        return
    _, status, message = STEPS[action]
    if action == "request":
        from time import time

        p["cancelCheckSince"] = time()
        p["draft"] = (
            f"안녕하세요. {old['title']} 예약 {old['id']}의 취소 조건을 문의합니다.\n"
            f"이용 일정은 {old['start']} ~ {old['end']}이며 {old['room']}, {old['guests']}명입니다.\n"
            f"예상 취소 수수료 {p['fee']:,}원, 예상 환불액 {old['total'] - p['fee']:,}원입니다. "
            "실제 수수료나 환불액이 다르면 처리 전에 알려 주세요. 아직 취소하지 말고 취소 가능 여부와 환불 예정일을 알려 주세요."
        )
    if action == "refund":
        expected = old["total"] - p["fee"]
        actual = bool(p.get("receipt")) and (p.get("cancellationProof") or {}).get("method") != "simulated_notice"
        if actual:
            if type(refund_amount) is not int or not 0 <= refund_amount <= old["total"]:
                raise ValueError("기존 예약 결제액 범위 안에서 실제 입금된 최종 환불액을 입력하세요.")
            p.update(expectedGain=p["gain"], expectedRefund=expected,
                     gain=refund_amount - p["receipt"]["total"], refundMethod="user_confirmed")
            message = f"직접 확인한 환불액 {refund_amount:,}원으로 정산했어요. 예상과의 차액 {refund_amount-expected:+,}원"
        else:
            p["refundMethod"] = "simulation"
        new = dict(
            p["offer"], id=p.get("receipt", {}).get("number") or "NEW-" + pid[:8]
        )
        s["bookings"] = [new if b["id"] == old["id"] else b for b in s["bookings"]]
        for tracking, field in (
            (s.get("setup"), "selected"),
            (s.get("monitor"), "bookingIds"),
        ):
            if tracking and field in tracking:
                tracking[field] = [
                    new["id"] if bid == old["id"] else bid for bid in tracking[field]
                ]
        p["refund"] = refund_amount if actual else expected
    p["status"] = status
    entry = record(s, status, message, old, proposalId=pid)
    if p.get("approvalCheck"):
        entry["approvalCheck"] = p["approvalCheck"]
    if action == "confirm":
        entry["simulation"] = True
    if action == "request":
        entry.update(
            draft=p["draft"], fee=p["fee"], expectedRefund=old["total"] - p["fee"]
        )
    if action == "refund":
        entry.update(refundMethod=p["refundMethod"], expectedRefund=expected, refund=p["refund"], gain=p["gain"], replacementId=new["id"])


def replay(s, key):
    if s.get("clock") == "real":
        refresh_clock(s)
    else:
        s["now"] = (datetime.fromisoformat(s["now"]) + timedelta(minutes=1)).isoformat()
    if key in {"deadline", "expiry"}:
        now = datetime.fromisoformat(s["now"])
        check_deadlines(s, now + timedelta(hours=4 if key == "deadline" else 7))
        return
    if key not in {
        "onsite",
        "conflict",
        "unclear",
        "partial",
        "deal",
        "flight",
        "flight_deal",
        "flight_layover",
        "small",
        "unknown",
        "breakfast",
        "increase",
        "better",
        "error",
        "duplicate",
        "en_jpy_tax",
        "memory_deal",
        "memory_deal_retry",
    }:
        raise ValueError("알 수 없는 이벤트예요.")
    is_flight = key in {"flight", "flight_deal", "flight_layover"}
    target = "TRP-2026-55190" if is_flight else "AGD-2026-88412"
    matched = next((b for b in s["bookings"] if b["id"] == target), None)
    if not matched:
        replaced = any(
            p.get("status") == "REFUNDED" and p["old"]["id"] == target
            for p in s.get("proposals", [])
        )
        if not replaced:
            kind = "flight" if is_flight else "hotel"
            monitored_ids = set((s.get("monitor") or {}).get("bookingIds") or [])
            matched = next(
                (
                    b
                    for b in s["bookings"]
                    if b["kind"] == kind and b["id"] in monitored_ids
                ),
                None,
            ) or next((b for b in s["bookings"] if b["kind"] == kind), None)
    if not matched:
        return record(s, "SILENCE", "이미 교체한 예약에 관한 알림이에요.")
    target = matched["id"]
    p = active(s, target)
    if key in {"duplicate", "increase"} and not p:
        raise ValueError("먼저 호텔 특가 제안을 생성하세요.")
    offer = p["offer"] if key == "duplicate" else sample_offer(key)
    if key not in {"duplicate", "increase"} and target not in {
        "AGD-2026-88412",
        "TRP-2026-55190",
    }:
        offer = dict(
            offer,
            title=matched["title"],
            room=matched["room"],
            start=matched["start"],
            end=matched["end"],
            guests=matched["guests"],
        )
    if key == "increase":
        offer = dict(
            p["offer"],
            total=810000,
            source="정정 안내 · 동일 상품의 세금 포함 최종 요금 810,000원",
        )
    return evaluate(
        s,
        target,
        offer,
        force_error=key == "error",
        update=key in {"increase", "partial", "onsite", "conflict", "unclear", "en_jpy_tax", "memory_deal", "memory_deal_retry"},
    )


def initial():
    s = seed()
    start = datetime.fromisoformat(s["now"])
    for i, key in enumerate(["flight", "breakfast", "unknown", "small", "deal"]):
        s["now"] = (start - timedelta(minutes=(4 - i) * 13 + 1)).isoformat()
        replay(s, key)
    return s
