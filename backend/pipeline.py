from datetime import datetime, timedelta
from uuid import uuid4

from agent.review import review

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
    key = booking_id + fingerprint(offer)
    terms = inspect_terms(offer)
    if limited_breakfast(offer) or terms["items"]:
        key += "|partial:" + offer["source"]
    p = active(s, booking_id)
    if p and p["status"] in {"APPROVED", "PROPOSED"}:
        selected = p.get("alternative", False)
        same_product = all(
            p["offer"][k] == offer[k]
            for k in ("title", "room", "platform", "start", "end", "guests")
        )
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
        and p["key"] != key
        and key in s["rejected"]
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
    if (p and p["key"] == key) or key in s["rejected"]:
        return record(
            s, "SILENCE", "이미 제안했거나 거절한 동일 특가예요.", old, offer=offer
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
    if partial and terms["items"]:
        terms["hold"] = "조식과 현장 비용의 중복 여부를 확인해 주세요."
    if terms["hold"]:
        outcome.update(decision="HOLD", reason=terms["hold"], gain=None)
    elif terms["items"]:
        outcome["reason"] = (
            f"현장 필수 비용 {offer['extra']:,}원 반영 · " + outcome["reason"]
        )
    needs_review = not terms["hold"] and (
        outcome["decision"] == "PROPOSE_SWITCH" or partial
    )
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
            if outcome["decision"] == "PROPOSE_SWITCH":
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
    if not error or update:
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
        **outcome,
    )
    if decision == "PROPOSE_SWITCH":
        s["proposals"].insert(
            0,
            dict(
                id=entry["id"],
                old=old,
                offer=offer,
                key=key,
                status="PROPOSED",
                reason=reason,
                ceiling=ceiling(old, outcome["fee"], s["profile"]),
                plan=plan,
                at=s["now"],
                **outcome,
            ),
        )
    return entry


def ceiling(old, fee, prefs):
    target = old["total"] - fee - max(1, prefs["minimum"])
    return min(target, prefs.get("payment_limit") or target)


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
        "draft": f"{p['offer']['title']} {p['offer']['start']} 신규 예약 [확정 번호 입력]의 취소 비용과 환불 가능액을 확인 부탁드립니다. 기존 예약은 유지해 주세요.",
    }


def recheck(s, p):
    result = compare(
        p["old"],
        p["offer"],
        s["profile"],
        s["now"],
        alternative=p.get("alternative", False),
    )
    if result["decision"] != "PROPOSE_SWITCH" or result["gain"] != p["gain"]:
        p["status"] = "ON_HOLD" if p["status"] == "CONFIRMED" else "WITHDRAWN"
        record(
            s,
            "HOLD" if p["status"] == "ON_HOLD" else "WITHDRAW_PROPOSAL",
            "예약 조건이 달라졌어요. " + result["reason"],
            p["old"],
            proposalId=p["id"],
        )
        return False
    p["ceiling"] = ceiling(p["old"], result["fee"], s["profile"])
    return True


def change_profile(s, profile):
    if s["profile"] == profile:
        return
    s["profile"] = profile
    for b in s["bookings"]:
        p = active(s, b["id"])
        if p and p["status"] in {"PROPOSED", "APPROVED", "CONFIRMED"}:
            recheck(s, p)
        elif not p and b["id"] in s["offers"]:
            evaluate(s, b["id"], s["offers"][b["id"]])


def check_deadlines(s, now):
    s["now"] = now.isoformat()
    for b in s["bookings"]:
        if not b["until"]:
            continue
        remaining = datetime.fromisoformat(b["until"]) - now
        p = active(s, b["id"])
        if (
            p
            and p["status"] in {"PROPOSED", "APPROVED", "CONFIRMED"}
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
    "request": ("CONFIRMED", "REQUESTED", "취소 요청을 로컬 보관함에 저장했어요."),
    "cancelled": (
        "REQUESTED",
        "CANCELLED",
        "기존 예약 취소가 확인됐어요. 환불을 기다리고 있어요.",
    ),
    "refund": ("CANCELLED", "COMPLETED", "모의 환불이 완료됐어요."),
    "fail": ("APPROVED", "FAILED", "새 예약에 실패해 기존 예약을 유지했어요."),
}


def act(s, pid, action):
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
        return record(
            s,
            "REJECTED",
            "변경을 중단하고 같은 특가의 재알림을 껐어요.",
            old,
            proposalId=pid,
        )
    if action not in STEPS or STEPS[action][0] != p["status"]:
        raise ValueError("현재 단계에서 가능한 작업이 아니에요.")
    if action in {"approve", "confirm", "request"} and not recheck(s, p):
        return
    _, status, message = STEPS[action]
    if action == "request":
        p["draft"] = (
            f"안녕하세요. {old['title']} 예약 {old['id']}의 취소를 요청합니다. 취소 수수료 및 환불 금액을 확인해 회신 부탁드립니다."
        )
    if action == "refund":
        new = dict(p["offer"], id="NEW-" + pid[:8])
        s["bookings"] = [new if b["id"] == old["id"] else b for b in s["bookings"]]
        p["refund"] = old["total"] - p["fee"]
    p["status"] = status
    record(s, status, message, old, proposalId=pid)


def replay(s, key):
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
        "small",
        "unknown",
        "breakfast",
        "increase",
        "better",
        "error",
        "duplicate",
    }:
        raise ValueError("알 수 없는 이벤트예요.")
    target = "TRP-2026-55190" if key == "flight" else "AGD-2026-88412"
    if not any(b["id"] == target for b in s["bookings"]):
        return record(s, "SILENCE", "이미 교체한 예약에 관한 알림이에요.")
    p = active(s, target)
    if key in {"duplicate", "increase"} and not p:
        raise ValueError("먼저 호텔 특가 제안을 생성하세요.")
    offer = p["offer"] if key == "duplicate" else sample_offer(key)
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
        update=key in {"increase", "partial", "onsite", "conflict", "unclear"},
    )


def initial():
    s = seed()
    start = datetime.fromisoformat(s["now"])
    for i, key in enumerate(["flight", "breakfast", "unknown", "small", "deal"]):
        s["now"] = (start - timedelta(minutes=(4 - i) * 13 + 1)).isoformat()
        replay(s, key)
    return s
