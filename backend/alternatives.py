"""Rank verified candidates while preserving the original booking identity."""

import json
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from agent.alternatives import investigate, pop_last_meta
from agent.workspace import learned_rules

from .domain import ROOT, compare, fingerprint, record, seed
from .hotel_memory import hotel_memory_conflict
from .terms import refund_conflict, refundable_deposit


class Quote(BaseModel):
    code: str = Field(pattern="^[A-Z]$")
    title: str = Field(min_length=1, max_length=100)
    area: str = Field(min_length=1, max_length=60)
    room: str = Field(min_length=1, max_length=100)
    rating: float = Field(ge=0, le=10)
    walk: int = Field(ge=0, le=180)
    size: int = Field(ge=1, le=500)
    total: int = Field(gt=0)
    ad: str = Field(min_length=1, max_length=800)
    policy: str = Field(min_length=1, max_length=1500)
    bill: str = Field(min_length=1, max_length=1500)
    breakfast: bool
    refundable: bool
    taxes: bool


class Search(BaseModel):
    area: str = Field(min_length=1, max_length=60)
    priority: Literal["price", "quality", "walk"] = "price"
    max_walk: int = Field(12, ge=0, le=180)
    min_rating: float = Field(8, ge=0, le=10)
    quotes: list[Quote] = Field(min_length=2, max_length=6)

    @model_validator(mode="after")
    def unique(self):
        if len({q.code for q in self.quotes}) != len(self.quotes):
            raise ValueError("중복 후보")
        return self


def example(old):
    standard = "전원 조식 포함. 명시된 무료 취소 기한까지 전액 환불."
    paid = "세금 포함. 별도 의무 납부액 없음."

    def quote(code, title, total, rating, walk, size, policy=standard, bill=paid):
        return Quote(
            code=code,
            title=title,
            area="신주쿠",
            total=total,
            rating=rating,
            walk=walk,
            size=size,
            room=old["room"] if title == old["title"] else "더블룸",
            ad="조식 포함 · 기한 내 무료 취소",
            policy=policy,
            bill=bill,
            breakfast=True,
            refundable=True,
            taxes=True,
        )

    return Search(
        area="신주쿠",
        quotes=[
            quote("A", old["title"], 660000, 8.5, 5, 18),
            quote(
                "B",
                "신주쿠 하루 가든",
                595000,
                8.7,
                7,
                20,
                standard + " 투숙객별 매일 관리비 납부.",
                "세금 포함. 관리비는 표시가 외에 1명 1박 기준 15,000원 추가.",
            ),
            quote("C", "요츠바 스테이", 719000, 9.3, 3, 27),
            quote(
                "D",
                "미나미 테라스",
                540000,
                9.5,
                2,
                28,
                "이 특별 요금은 결제 순간부터 취소 시 전액을 위약금으로 징수합니다.",
                paid,
            ),
        ],
    )


def deposit_example(old):
    search = example(old)
    a, b, c, d = search.quotes
    a.total = 620000
    a.policy += " 예약당 보증금은 퇴실 시 전액 반환합니다."
    a.bill = "세금 포함. 표시가 외 보증금 180,000원을 별도 가승인합니다."
    b.total = 675000
    b.policy = "조식 전원 제공. 명시된 기한 내 무료 취소."
    b.bill = "세금 포함. 별도 비용 없음."
    c.total = 580000
    c.policy += " 보증금은 객실 점검 후 일부 차감될 수 있습니다."
    c.bill = "세금 포함. 예약당 보증금 50,000원 별도."
    d.total = 620000
    d.policy = (
        "조식 전원 제공. 기한 내 전액 환불. 객실 관리비는 객실당 매일 청구합니다."
    )
    d.bill = "세금 포함. 관리비는 객실 1박당 30,000원 별도입니다."
    return search


def exception_example(old):
    search = deposit_example(old)
    c = search.quotes[2]
    c.policy = "조식 전원 제공. 기한 내 무료 취소. 예약당 보증금은 퇴실 시 전액 반환합니다. 단, 비품 파손 시 일부 차감합니다."
    c.bill = "세금 포함. 표시가 외 보증금 50,000원 별도 가승인."
    return search


def quote_key(old, offer):
    return old["id"] + fingerprint(dict(offer, platform="비교 견적"))


def rejected_hotel_key(old, title):
    return "hotel-choice:" + old["id"] + ":" + " ".join(title.casefold().split())


def rejected_for(state, old):
    """Include earlier explicit hotel rejections, even when a price changes."""
    return list(state["rejected"]) + [
        rejected_hotel_key(old, p["offer"]["title"])
        for p in state["proposals"]
        if p.get("alternative") and p["status"] == "REJECTED" and p["old"]["id"] == old["id"]
    ]


def rejected_quote(old, offer, rejected):
    if rejected_hotel_key(old, offer["title"]) in rejected or quote_key(old, offer) in rejected:
        return True
    # Earlier records used the screen letter as part of the vendor name.
    return (
        any(
            old["id"] + fingerprint(dict(offer, platform="비교 견적 " + letter))
            in rejected
            for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        )
        if rejected
        else False
    )


def verify_unit(q, charge, source):
    def infer(line):
        guest = bool(
            re.search(
                r"(?<!\d)1\s*(?:명|인)|인당|한 명|투숙객별|사람마다|인원별|한 분마다",
                line,
            )
        )
        night = bool(
            re.search(r"(?<!\d)1\s*박|박당|하루|매일|밤 수|밤마다|숙박일당", line)
        )
        if guest and night:
            return "guest_night"
        if guest:
            return "guest"
        if night:
            return "night"
        if re.search(r"건별|숙박 전체|예약당|체류당|객실당 1회", line):
            return "stay"
        return None

    policy = infer(q.policy)
    bill = infer(q.bill)
    expected = infer(source) or policy or bill
    if (
        expected != charge["unit"]
        or (policy and bill and policy != bill)
        or len(re.findall(r"\d+\s*원", source)) != 1
    ):
        raise ValueError("약관과 명세의 부과 단위를 확인해 주세요.")


def costs(q, assessment, old, deposit=0):
    refs = {q.code + ".policy": q.policy, q.code + ".bill": q.bill}
    if set(assessment["evidence"]) != set(refs):
        raise ValueError("후보 문서 근거 누락")
    nights = (date.fromisoformat(old["end"]) - date.fromisoformat(old["start"])).days
    counts = {
        "stay": 1,
        "night": nights,
        "guest": old["guests"],
        "guest_night": nights * old["guests"],
    }
    fees = []
    for ref, document in refs.items():
        for clause in re.split(r"[.\n;]", document.replace(",", "")):
            if not re.search(r"표시가 외|별도|분리 수납|더해|별개|의무|필수", clause):
                continue
            if re.search(r"선택|희망자|이용자만|신청자만|없음|없습니다", clause):
                continue
            if re.search(r"보증금|예치금|가승인", clause):
                continue
            amounts = re.findall(r"(\d+)\s*원", clause)
            if any(
                not any(
                    c["reference"] == ref and c["amount"] == int(amount)
                    for c in assessment["charges"]
                )
                for amount in amounts
            ):
                raise ValueError("별도 비용이 누락되어 확인이 필요해요.")
            if (
                not amounts
                and not assessment["charges"]
                and re.search(r"의무|필수", clause)
                and re.search(r"납부|부과|청구|결제", clause)
            ):
                raise ValueError("필수 비용의 금액을 확인해 주세요.")
    for charge in assessment["charges"]:
        amount = charge["amount"]
        source = refs.get(charge["reference"], "").replace(",", "")
        if (
            not re.search(rf"(?<![0-9]){amount}\s*원", source)
            or amount <= 0
            or any(
                f["charge"]["amount"] == amount
                and f["charge"]["unit"] == charge["unit"]
                for f in fees
            )
        ):
            raise ValueError("추가 요금 원문 불일치 또는 중복")
        if (
            deposit
            and amount == deposit
            and charge["unit"] == "stay"
            and any(
                re.search(r"보증금|예치금|가승인", clause)
                and re.search(rf"(?<![0-9]){amount}\s*원", clause)
                for clause in re.split(r"[.\n;]", source)
            )
        ):
            # The source establishes that this amount is returned. Count it only for liquidity.
            continue
        verify_unit(q, charge, source)
        count = counts[charge["unit"]]
        fees.append({"charge": charge, "count": count, "cost": amount * count})
    return fees


def rank(old, profile, now, search, review, rejected=()):
    findings = {a["code"]: a for a in review["assessments"]}
    if len(findings) != len(review["assessments"]) or set(findings) != {
        q.code for q in search.quotes
    }:
        raise ValueError("후보 누락 또는 중복")
    rows = []
    memory_rules = learned_rules()
    for q in search.quotes:
        assessment = findings[q.code]
        row = {
            "quote": q.model_dump(),
            "reason": assessment["reason"],
            "decision": "HOLD",
            "gain": None,
            "fees": [],
        }
        rows.append(row)
        if rejected_hotel_key(old, q.title) in rejected:
            row.update(decision="EXCLUDE", reason="이미 거절한 숙소", rejected=True)
            continue
        if refund_conflict(q.ad + "\n" + q.policy + "\n" + q.bill, q.refundable):
            row["reason"] = (
                "무료 취소 안내와 환불 제한이 충돌해요. 판매처 확인이 필요합니다."
            )
            continue
        if assessment["decision"] != "CLEAR":
            row["decision"] = assessment["decision"]
            continue
        try:
            deposit = refundable_deposit(f"{q.ad}\n{q.policy}\n{q.bill}")
            fees = costs(q, assessment, old, deposit)
            if len(fees) != len(assessment["charges"]):
                row["adjustment"] = (
                    "원문에 전액 반환이 명시돼 모델이 비용으로 분류한 보증금을 일시 결제액에만 반영했어요."
                )
        except ValueError as exc:
            row["reason"] = str(exc)
            continue
        extra = sum(f["cost"] for f in fees)
        offer = dict(
            old,
            id="quote-" + q.code,
            title=q.title,
            room=q.room,
            platform="비교 견적 " + q.code,
            total=q.total,
            taxes=q.taxes,
            extra=extra,
            breakfast=q.breakfast,
            until=old["until"] if q.refundable else None,
            penalty=None,
            source=f"{q.ad}\n{q.policy}\n{q.bill}",
        )
        offer.pop("deposit", None)
        if deposit:
            offer["deposit"] = deposit
            row.update(deposit=deposit, required=q.total + extra + deposit)
        verdict = compare(old, offer, profile, now, alternative=True)
        row.update(fees=fees, offer=offer, **verdict)
        if (
            q.area != search.area
            or q.rating < search.min_rating
            or q.walk > search.max_walk
        ):
            row.update(decision="EXCLUDE", reason="지역, 평점 또는 도보 조건 미달")
        if rejected_quote(old, offer, rejected):
            row.update(decision="EXCLUDE", reason="이미 거절한 견적", rejected=True)
        # Manual selection may relax only the automatic minimum-saving rule.
        if row["decision"] == "SILENCE" and q.title != old["title"] and row["gain"] is not None and 0 < row["gain"] < profile["minimum"]:
            manual = compare(old, offer, dict(profile, minimum=0), now, alternative=True)
            if manual["decision"] == "PROPOSE_SWITCH":
                row["manualSelectable"] = True

    def score(row):
        q = row["quote"]
        first = {"price": row["gain"], "quality": q["rating"], "walk": -q["walk"]}[
            search.priority
        ]
        return (first, row["gain"], q["size"], -q["walk"])

    baseline = sorted((r for r in rows if r["decision"] == "PROPOSE_SWITCH"), key=score, reverse=True)
    for position, row in enumerate(baseline, 1):
        row["beforeMemoryRank"] = position
    for row in rows:
        if row["decision"] != "PROPOSE_SWITCH" and not row.get("manualSelectable"):
            continue
        memory = hotel_memory_conflict(row["quote"], memory_rules, findings[row["quote"]["code"]])
        if memory:
            row.pop("manualSelectable", None)
            row.update(decision="EXCLUDE", reason="기억한 거절 조건에 해당해요.",
                       memoryRuleTriggered=memory["rule"], memoryEvidence=memory["evidence"])

    eligible = sorted(
        (r for r in rows if r["decision"] == "PROPOSE_SWITCH"), key=score, reverse=True
    )
    return {"rows": rows, "ranking": [r["quote"]["code"] for r in eligible]}


def run(old, profile, now, search, rejected=()):
    context = {
        "booking": old,
        "preferences": profile,
        "now": now,
        "filters": search.model_dump(exclude={"quotes"}),
        "scope": "모든 견적의 일정·인원·무료 취소 기한은 기존 예약과 동일. 환불 제한은 개별 약관 우선 검토.",
    }
    trace = []
    report = {"context": context, "search": search.model_dump(), "trace": trace}
    try:
        review = investigate(context, [q.model_dump() for q in search.quotes], trace)
        meta_out = pop_last_meta()
        if meta_out.get("usage"):
            report["usage"] = meta_out["usage"]
        report.update(
            review=review, **rank(old, profile, now, search, review, rejected)
        )
    except Exception as exc:  # noqa: BLE001 - fail closed if the model or its tools fail
        report.update(error=type(exc).__name__, rows=[], ranking=[])
    return report


def saved_search(search, profile):
    return search.model_copy(
        update={
            key: profile[field]
            for key, field in (
                ("area", "hotel_area"),
                ("priority", "hotel_priority"),
                ("min_rating", "hotel_min_rating"),
                ("max_walk", "hotel_max_walk"),
            )
            if profile.get(field) is not None and profile[field] != ""
        }
    )


def trip_matches(old, profile):
    return (
        (not profile.get("trip_start") or old["start"] >= profile["trip_start"])
        and (not profile.get("trip_end") or old["end"] <= profile["trip_end"])
        and (not profile.get("travelers") or old["guests"] == profile["travelers"])
    )


def comparison_preview(state):
    """Read-only shortlist, limited to known documents and saved model results."""
    profile = state["profile"]
    result = []
    for old in state["bookings"]:
        if old["kind"] != "hotel" or not trip_matches(old, profile):
            continue
        latest = next(
            (
                h
                for h in state["history"]
                if h["action"] == "HOTEL_REVIEW"
                and h.get("original") == old
                and h.get("review")
                and not h.get("error")
            ),
            None,
        )
        if latest:
            search = Search.model_validate(latest["search"])
            report = latest
            source = "최근 검토 견적 · 현재 선호 적용"
        elif old == seed()["bookings"][0] and state.get("clock") != "real":
            search = example(old)
            report = json.loads(
                (ROOT / "evaluation/records/demo.json").read_text(encoding="utf8")
            )
            source = "합성 예시 · 저장된 Gemini 기록"
        else:
            continue
        search = saved_search(search, profile)
        ranked = rank(
            old, profile, state["now"], search, report["review"], rejected_for(state, old)
        )
        rows = sorted(
            (r for r in ranked["rows"] if r["decision"] == "PROPOSE_SWITCH"),
            key=lambda r: ranked["ranking"].index(r["quote"]["code"]),
        )
        result.append(
            {
                "bookingId": old["id"],
                "source": source,
                "rows": rows,
                "total": len(ranked["rows"]),
                "reviewId": latest["id"] if latest else None,
            }
        )
    return result


def review_hotels(state, booking_id, search, mode):
    from .pipeline import active

    old = next(
        (
            b
            for b in state["bookings"]
            if b["id"] == booking_id and b["kind"] == "hotel"
        ),
        None,
    )
    if not old or not search:
        raise ValueError("비교할 숙소와 견적을 선택하세요.")
    if not trip_matches(old, state["profile"]):
        raise ValueError("이 예약은 저장한 여행 일정 또는 인원과 달라요.")
    search = saved_search(search, state["profile"])
    pending = active(state, booking_id)
    if pending and pending["status"] != "PROPOSED":
        raise ValueError("진행 중인 변경을 먼저 확인하세요.")
    if mode == "snapshot":
        from .hotel_feed import discover_hotel_quotes

        snapshot = discover_hotel_quotes(old, state["profile"], state["now"], rejected=rejected_for(state, old))
        if search.model_dump()["quotes"] != snapshot["search"]["quotes"]:
            raise ValueError("추천 견적이 변경됐어요. 새 추천 견적을 불러와 주세요.")
        report = {
            "review": snapshot["review"],
            "trace": snapshot["trace"],
            **rank(old, state["profile"], state["now"], search, snapshot["review"], rejected_for(state, old)),
        }
    elif mode == "saved":
        saved = next(
            (
                h
                for h in state["history"]
                if h["action"] == "HOTEL_REVIEW"
                and h.get("original") == old
                and h.get("review")
                and not h.get("error")
                and h.get("search", {}).get("quotes") == search.model_dump()["quotes"]
            ),
            None,
        )
        if not saved:
            raise ValueError("저장된 견적을 찾지 못했어요.")
        report = dict(saved)
        report.update(
            **rank(
                old,
                state["profile"],
                state["now"],
                search,
                report["review"],
                rejected_for(state, old),
            )
        )
    elif mode == "archive":
        if old != seed()["bookings"][0] or state.get("clock") == "real":
            raise ValueError("기록 재생은 도쿄 기본 예시로만 진행할 수 있어요.")
        samples = {
            "demo.json": example,
            "deposit.json": deposit_example,
            "exception.json": exception_example,
        }
        filename = next(
            (
                name
                for name, factory in samples.items()
                if search.quotes == factory(old).quotes
            ),
            None,
        )
        if not filename:
            raise ValueError("기록 재생은 도쿄 기본 예시로만 진행할 수 있어요.")
        report = json.loads(
            (ROOT / "evaluation/records" / filename).read_text(encoding="utf8")
        )
        if report["search"]["quotes"] != search.model_dump()["quotes"]:
            raise ValueError("저장된 견적과 현재 입력이 달라요.")
        report.update(
            **rank(
                old,
                state["profile"],
                state["now"],
                search,
                report["review"],
                rejected_for(state, old),
            )
        )
    elif mode == "live" and state["engine"] == "live":
        if old != seed()["bookings"][0] and any(
            q in example(seed()["bookings"][0]).quotes for q in search.quotes
        ):
            raise ValueError(
                "기본 예시 견적을 모두 지우거나 선택한 예약에 맞게 수정하세요."
            )
        report = run(old, state["profile"], state["now"], search, rejected_for(state, old))
    else:
        raise ValueError("데모 재생에서 Gemini 검토를 활성화하세요.")
    result = report["ranking"]
    reason = (
        "검토 실패로 기존 예약을 유지합니다."
        if report.get("error")
        else "조건에 맞는 대안이 없어 기존 예약을 유지합니다."
    )
    if result:
        best = next(r for r in report["rows"] if r["quote"]["code"] == result[0])
        reason = f"{best['quote']['title']} 추천 · 예상 절약 {best['gain']:,}원"
    boundaries = []
    for required in sorted(
        {row["required"] for row in report["rows"] if row.get("required")}
    ):
        choices = []
        for limit in (required - 1, required):
            ranking = rank(
                old,
                dict(state["profile"], payment_limit=limit),
                state["now"],
                search,
                report["review"],
                rejected_for(state, old),
            )["ranking"]
            choices.append(ranking[0] if ranking else None)
        if choices[0] != choices[1]:
            boundaries.append(
                {"required": required, "below": choices[0], "at": choices[1]}
            )
    entry = record(
        state,
        "HOTEL_REVIEW",
        reason,
        old,
        engine="archive" if mode == "saved" else mode,
        limitChanges=boundaries,
        memoryRules=learned_rules(),
        reviewedLimit=report.get("context", {})
        .get("preferences", {})
        .get("payment_limit"),
        appliedLimit=state["profile"].get("payment_limit"),
        trace=report["trace"],
        error=report.get("error"),
        review=report.get("review"),
        rows=report["rows"],
        search=search.model_dump(),
        ranking=result,
        original=old,
        usage=report.get("usage"),
    )
    state["comparison"] = entry["id"]


def select_hotel(state, review_id, candidate_code=""):
    from .pipeline import active, ceiling

    if state.get("comparison") != review_id:
        raise ValueError("새로운 정보가 있어요. 다시 비교해 주세요.")
    entry = None
    for item in state["history"]:
        if item["id"] == review_id:
            entry = item
            break
        if item.get("action") == "PRICE_RECHECK":
            if item.get("changed"):
                raise ValueError("가격이 변동됐어요. 최신 가격으로 다시 비교해 주세요.")
            continue
        break
    if not entry:
        raise ValueError("새로운 정보가 있어요. 다시 비교해 주세요.")
    old = entry["original"]
    if (
        not entry.get("review")
        or entry.get("error")
        or entry["profile"] != state["profile"]
        or old not in state["bookings"]
    ):
        raise ValueError("예약이나 선호가 변경됐어요. 다시 비교해 주세요.")
    search = Search.model_validate(entry["search"])
    current = rank(
        old, state["profile"], state["now"], search, entry["review"], rejected_for(state, old)
    )
    if current != {"rows": entry["rows"], "ranking": entry["ranking"]}:
        raise ValueError("시간 경과로 조건이 바뀌었어요. 다시 비교해 주세요.")
    chosen_code = candidate_code or next(iter(current["ranking"]), None)
    best = next((r for r in current["rows"] if r["quote"]["code"] == chosen_code), None)
    if not best or (chosen_code not in current["ranking"] and not best.get("manualSelectable")):
        raise ValueError("필수 예약 조건을 충족하는 숙소만 선택할 수 있어요.")
    manual_choice = chosen_code not in current["ranking"]
    effective_profile = dict(state["profile"], minimum=0) if manual_choice else state["profile"]
    pending = active(state, old["id"])
    if pending:
        if pending["status"] != "PROPOSED":
            raise ValueError("이미 변경이 진행 중이에요.")
        pending["status"] = "WITHDRAWN"
        record(
            state,
            "WITHDRAW_PROPOSAL",
            "사용자가 비교 결과를 선택했어요.",
            old,
            proposalId=pending["id"],
        )
    offer = best["offer"]
    reason = f"{best['quote']['title']} 선택 · 예상 절약 {best['gain']:,}원"
    if manual_choice:
        reason += " · 최소 절약액 미달로 사용자 직접 선택"
    event = record(
        state,
        "PROPOSE_SWITCH",
        reason,
        old,
        original=old,
        offer=offer,
        gain=best["gain"],
        fee=best["fee"],
        reviewId=review_id,
        manualChoice=manual_choice,
    )
    state["proposals"].insert(
        0,
        {
            "id": event["id"],
            "old": dict(old),
            "offer": dict(offer),
            "alternative": True,
            "manualChoice": manual_choice,
            "key": quote_key(old, offer),
            "status": "PROPOSED",
            "at": state["now"],
            "gain": best["gain"],
            "fee": best["fee"],
            "reason": reason,
            "ceiling": ceiling(old, best["fee"], effective_profile, offer),
            "reviewId": review_id,
            "quote": best["quote"],
            "plan": [
                f"{offer['title']}의 위치, 객실과 모든 비용을 확인하세요.",
                "새 예약 확정서를 받은 뒤 기존 예약의 취소 비용을 다시 확인하세요.",
            ],
        },
    )
    state["offers"].pop(old["id"], None)
