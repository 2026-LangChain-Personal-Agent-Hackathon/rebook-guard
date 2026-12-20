"""Keep seller clarification and the approved reservation tied to the exact offer."""

from datetime import date

from .domain import compare, record
from .pipeline import active, evaluate, pause_cancellation, recheck
from .terms import inspect_terms


def inquiry_for(old, offer, terms):
    nights = (date.fromisoformat(old["end"]) - date.fromisoformat(old["start"])).days
    refund = "환불" in terms["hold"] or "취소" in terms["hold"]
    item = terms["items"][0]["source"] if len(terms["items"]) == 1 else ""
    # Only a single, unpriced mandatory fee can be resolved by entering a total.
    accepts_total = bool(
        item
        and not refund
        and "현장" in item
        and "별도" in item
        and "포함" not in item
        and not any(c.isdigit() for c in item)
        and offer.get("extra") in (0, None)
        and "조식" not in item
        and "취소" not in item
        and "환불" not in item
    )
    question = (
        "무료 취소 기한 안에 취소할 때도 공제액이 있나요? 전액 환불 가능 시각과 적용 시간대, 실제 위약금을 알려 주세요."
        if refund
        else "표시가 외에 의무적으로 내는 요금이 있나요? 부과 단위와 전체 인원·전 일정에 대한 추가 비용 합계, 세금 포함 최종 총액을 원화로 알려 주세요."
    )
    amount = f"{offer['total']:,}원" if offer.get("total") else "미확인"
    if "보증금" in terms["hold"]:
        question = "숙박비 외에 보증금이 필요한가요? 전체 가승인 금액과 전액 반환 조건, 해제 예정일을 알려 주세요."
        accepts_total = False
    draft = (
        f"안녕하세요. {offer['title']} {offer['room']} 요금 조건을 확인하고 싶습니다.\n"
        f"{old['start']} ~ {old['end']} ({nights}박, {old['guests']}명), 표시가 {amount} 기준입니다.\n"
        + question
        + " 예약 변경 전 확인 문의입니다."
    )
    return {"draft": draft, "acceptsTotal": accepts_total}


def open_inquiry(state):
    for item in state["history"]:
        if not item.get("inquiry") or item.get("resolvedBy"):
            continue
        bid = item["bookingId"]
        if active(state, bid) or item.get("original") not in state["bookings"]:
            continue
        if state["offers"].get(bid) == item["offer"]:
            return item
    return None


def resolve_fee(state, entry_id, amount):
    inquiry = open_inquiry(state)
    if (
        not inquiry
        or inquiry["id"] != entry_id
        or not inquiry["inquiry"]["acceptsTotal"]
    ):
        raise ValueError("기한이 지났거나 새 견적이 있어요. 최신 약관을 확인하세요.")
    old = inquiry["original"]
    offer = inquiry["offer"]
    line = inquiry["terms"][0]["source"]
    if amount is None or amount <= 0 or offer["source"].count(line) != 1:
        raise ValueError("판매처가 확인한 전 일정의 추가 비용을 입력하세요.")
    replacement = (
        f"사용자가 확인한 판매처 회신 · 현장 필수 결제 숙박 전체 {amount:,}원 별도"
    )
    clarified = dict(
        offer, source=offer["source"].replace(line, replacement), extra=amount
    )
    terms = inspect_terms(clarified)
    if (
        terms["hold"]
        or len(terms["items"]) != 1
        or terms["items"][0].get("cost") != amount
    ):
        raise ValueError("추가 비용과 나머지 약관을 다시 확인해 주세요.")
    result = evaluate(state, old["id"], clarified)
    result.update(replyTo=entry_id, confirmedExtra=amount)
    if not result.get("error"):
        inquiry["resolvedBy"] = result["id"]
    return result


def preview_profile(state, profile):
    rows = []
    for old in state["bookings"]:
        p = active(state, old["id"])
        if p and p["status"] not in {"PROPOSED", "APPROVED", "CONFIRMED", "REQUESTED"}:
            continue
        offer = p["offer"] if p else state["offers"].get(old["id"])
        if not offer:
            continue
        alternative = bool(p and p.get("alternative"))
        last = next(
            (
                h
                for h in state["history"]
                if h.get("bookingId") == old["id"]
                and h.get("offer", {}).get("id") == offer["id"]
            ),
            None,
        )
        if not p and (
            not last
            or last["action"] not in {"SILENCE", "HOLD"}
            or last.get("error")
            or last.get("inquiry")
        ):
            continue
        if not p and any(
            q["offer"] == offer and q["status"] in {"REJECTED", "RECOVERED"}
            for q in state["proposals"]
        ):
            continue
        if not p and last and not last.get("error"):
            offer = last["offer"]
        before = compare(
            old, offer, state["profile"], state["now"], alternative=alternative
        )
        after = compare(old, offer, profile, state["now"], alternative=alternative)
        if not p and before["decision"] != last["action"]:
            continue
        if (
            before["decision"] == after["decision"]
            and before["reason"] == after["reason"]
        ):
            continue
        rows.append(
            {
                "title": offer["title"],
                "before": before["decision"],
                "after": after["decision"],
                "reason": after["reason"],
                "gain": after["gain"],
            }
        )
    return rows


def confirm_receipt(state, pid, receipt):
    p = next(
        (q for q in state["proposals"] if q["id"] == pid and q["status"] == "APPROVED"),
        None,
    )
    if not p or receipt is None:
        raise ValueError("승인한 변경 계획과 신규 확정서를 확인하세요.")
    number = receipt.number.strip()
    if (
        not number
        or any(b["id"].casefold() == number.casefold() for b in state["bookings"])
        or any(
            q.get("receipt", {}).get("number", "").casefold() == number.casefold()
            for q in state["proposals"]
        )
    ):
        raise ValueError("다른 예약에 사용하지 않은 신규 확정 번호를 입력하세요.")
    if not receipt.terms_checked:
        raise ValueError("확정서의 날짜, 객실, 인원과 무료 취소 조건을 대조하세요.")
    expected = p["offer"]["total"] + p["offer"]["extra"]
    p["receipt"] = {
        "number": number,
        "total": receipt.total,
        "at": state["now"],
        "termsChecked": True,
    }
    if receipt.total != expected:
        pause_cancellation(
            state,
            p,
            f"확정서 총액 {receipt.total:,}원이 승인 금액 {expected:,}원과 달라 기존 취소를 중단했어요.",
        )
        state["history"][0]["receipt"] = p["receipt"]
        return
    # A real receipt means a second reservation exists, including when the deadline has elapsed.
    p["status"] = "CONFIRMED"

    if recheck(state, p):
        record(
            state,
            "CONFIRMED",
            "사용자가 대조한 신규 확정 번호와 최종 금액을 기록했어요.",
            p["old"],
            proposalId=pid,
        )
    state["history"][0]["receipt"] = p["receipt"]
