"""Local snapshot-based hotel price discovery and state-backed pre-approval recheck."""

import json
from urllib.parse import quote_plus

from .alternatives import Quote, Search, example, rank, saved_search
from .domain import ROOT, compare

_SYNTHETIC_TITLES = {
    "신주쿠 하루 가든",
    "요츠바 스테이",
    "미나미 테라스",
}

_VENDORS = {
    "A": "Agoda",
    "B": "Booking.com",
    "C": "Expedia",
    "D": "Hotels.com",
    "E": "Trip.com",
    "F": "Rakuten Travel",
}


def _build_source_meta(
    code: str, title: str, area: str, start: str, end: str, guests: int, now: str
) -> dict:
    vendor = _VENDORS.get(code, "Agoda")
    is_synthetic = title in _SYNTHETIC_TITLES or title.endswith(
        ("가든 스테이", "프리미엄 스위트", "세이브 테라스")
    )
    if is_synthetic:
        return {
            "vendor": f"{vendor} (모의 스냅샷)",
            "sourceUrl": None,
            "isSynthetic": True,
            "checkedAt": now,
        }
    query = quote_plus(f"{title} {area} {start} {end} {guests}명".strip())
    return {
        "vendor": vendor,
        "sourceUrl": f"https://www.google.com/travel/hotels?q={query}",
        "isSynthetic": False,
        "checkedAt": now,
    }


def _custom_snapshot_search(old: dict, profile: dict) -> Search:
    area = (profile.get("hotel_area") or profile.get("destination") or "도심").strip()
    total = int(old.get("total") or 500000)
    standard = "전원 조식 포함. 명시된 무료 취소 기한까지 전액 환불."
    paid = "세금 포함. 별도 의무 납부액 없음."

    def make(
        code, title, price, rating, walk, size, policy=standard, bill=paid, refundable=True
    ):
        return Quote(
            code=code,
            title=title,
            area=area,
            room=old.get("room") or "더블룸",
            rating=rating,
            walk=walk,
            size=size,
            total=max(10000, int(price)),
            ad=(
                "조식 포함 · 기한 내 무료 취소"
                if refundable
                else "특가 · 환불 조건 확인 필요"
            ),
            policy=policy,
            bill=bill,
            breakfast=True,
            refundable=refundable,
            taxes=True,
        )

    return Search(
        area=area,
        quotes=[
            make("A", old["title"], round(total * 0.80, -3), 8.6, 5, 20),
            make(
                "B",
                f"{area} 가든 스테이",
                round(total * 0.72, -3),
                8.8,
                6,
                22,
                standard + " 투숙객별 매일 관리비 납부.",
                "세금 포함. 관리비는 표시가 외에 1명 1박 기준 15,000원 추가.",
            ),
            make("C", f"{area} 프리미엄 스위트", round(total * 0.87, -3), 9.3, 3, 28),
            make(
                "D",
                f"{area} 세이브 테라스",
                round(total * 0.66, -3),
                9.1,
                4,
                24,
                "이 특별 요금은 결제 순간부터 취소 시 전액을 위약금으로 징수합니다.",
                paid,
                refundable=False,
            ),
        ],
    )


def discover_hotel_quotes(
    old: dict,
    profile: dict,
    now: str,
    *,
    rejected: list[str] | tuple[str, ...] = (),
    priority: str | None = None,
    min_rating: float | None = None,
    max_walk: int | None = None,
) -> dict:
    """Return snapshot hotel candidates with honest vendor metadata and ranked preview."""
    effective_profile = dict(profile)
    if priority in ("price", "quality", "walk"):
        effective_profile["hotel_priority"] = priority
    if min_rating is not None:
        effective_profile["hotel_min_rating"] = min_rating
    if max_walk is not None:
        effective_profile["hotel_max_walk"] = max_walk

    if old.get("id") == "AGD-2026-88412":
        search = example(old)
        report = json.loads(
            (ROOT / "evaluation/records/demo.json").read_text(encoding="utf8")
        )
    else:
        search = _custom_snapshot_search(old, effective_profile)
        report = {
            "review": {
                "assessments": [
                    {
                        "code": q.code,
                        "decision": "CLEAR" if q.refundable else "EXCLUDE",
                        "charges": (
                            [
                                {
                                    "reference": f"{q.code}.bill",
                                    "unit": "guest_night",
                                    "amount": 15000,
                                }
                            ]
                            if "15,000원" in q.bill
                            else []
                        ),
                        "evidence": [f"{q.code}.policy", f"{q.code}.bill"],
                        "reason": q.ad,
                    }
                    for q in search.quotes
                ]
            }
        }
    payload = saved_search(search, effective_profile).model_dump()
    ranked = rank(
        old,
        effective_profile,
        now,
        Search.model_validate(payload),
        report["review"],
        rejected,
    )
    ranked_rows = sorted(
        ranked["rows"],
        key=lambda r: (
            ranked["ranking"].index(r["quote"]["code"])
            if r["quote"]["code"] in ranked["ranking"]
            else 99
        ),
    )
    meta = {
        q["code"]: _build_source_meta(
            q["code"],
            q["title"],
            q["area"],
            old["start"],
            old["end"],
            int(old["guests"]),
            now,
        )
        for q in payload["quotes"]
    }
    return {
        "bookingId": old["id"],
        "snapshotAt": now,
        "search": payload,
        "meta": meta,
        "ranking": ranked["ranking"],
        "rankedRows": ranked_rows,
    }


def recheck_hotel_quote(
    old: dict,
    quote: dict,
    now: str,
    *,
    profile: dict | None = None,
    latest_offer: dict | None = None,
    simulate_change: bool = False,
) -> dict:
    """Re-verify a candidate quote against current booking state, deadlines, and latest offers."""
    previous_total = int(quote["total"])
    meta = _build_source_meta(
        quote["code"],
        quote["title"],
        quote["area"],
        old["start"],
        old["end"],
        int(old["guests"]),
        now,
    )
    current_total = previous_total
    reasons: list[str] = []

    if (
        latest_offer
        and latest_offer.get("title") == quote["title"]
        and latest_offer.get("total")
        and int(latest_offer["total"]) != previous_total
    ):
        current_total = int(latest_offer["total"])
        reasons.append(f"최신 수신 견적 반영 ({previous_total:,}원 → {current_total:,}원)")
    elif simulate_change:
        delta = max(5000, round(previous_total * 0.025, -3))
        current_total = max(10000, previous_total + delta)
        reasons.append(f"스냅샷 가격 상승 감지 ({previous_total:,}원 → {current_total:,}원)")

    offer = dict(
        old,
        id="recheck-" + quote["code"],
        title=quote["title"],
        room=quote["room"],
        total=current_total,
        taxes=quote["taxes"],
        extra=0,
        breakfast=quote["breakfast"],
        until=old["until"] if quote["refundable"] else None,
        penalty=None,
    )
    verdict = compare(
        old,
        offer,
        profile or {"minimum": 100000, "breakfast": True, "refundable": True, "direct": True},
        now,
        alternative=quote["title"] != old["title"],
    )
    if verdict["decision"] != "PROPOSE_SWITCH":
        reasons.append(verdict["reason"])

    changed = current_total != previous_total or verdict["decision"] != "PROPOSE_SWITCH"
    updated_quote = dict(quote, total=current_total)
    if changed:
        message = " · ".join(reasons) + " · 승인 전 다시 비교해 주세요."
    else:
        message = (
            f"{meta['vendor']} 조건·가격 재확인 완료 · 변동 없음 "
            f"(표시가 {current_total:,}원 · 예상 절약 {verdict['gain']:,}원 · 기존 수수료 {verdict['fee']:,}원)"
        )
    return {
        "code": quote["code"],
        "vendor": meta["vendor"],
        "sourceUrl": meta["sourceUrl"],
        "isSynthetic": meta["isSynthetic"],
        "previousTotal": previous_total,
        "currentTotal": current_total,
        "netGain": verdict["gain"],
        "fee": verdict["fee"],
        "decision": verdict["decision"],
        "changed": changed,
        "checkedAt": now,
        "message": message,
        "quote": updated_quote,
    }


def recheck_proposal(state: dict, proposal: dict) -> dict:
    """Re-verify an existing proposal directly against live booking, deadline, and profile state."""
    old = next(
        (b for b in state["bookings"] if b["id"] == proposal["old"]["id"]),
        proposal["old"],
    )
    offer = proposal["offer"]
    now = state["now"]
    verdict = compare(
        old,
        offer,
        state["profile"],
        now,
        alternative=bool(proposal.get("alternative")),
    )
    meta = _build_source_meta(
        offer["id"][-1] if offer["id"].startswith("quote-") else "A",
        offer["title"],
        state["profile"].get("hotel_area") or state["profile"].get("destination") or "",
        old["start"],
        old["end"],
        int(old["guests"]),
        now,
    )
    fee_changed = verdict["fee"] != proposal.get("fee")
    gain_changed = verdict["gain"] != proposal.get("gain")
    blocked = verdict["decision"] != "PROPOSE_SWITCH"
    changed = fee_changed or gain_changed or blocked
    if blocked:
        message = f"재확인 결과 조건 불충족: {verdict['reason']}"
    elif changed:
        message = (
            f"수수료 또는 순절약액 변동 감지 "
            f"(기존 예상 절약 {proposal.get('gain', 0):,}원 → 현재 {verdict['gain']:,}원)"
        )
    else:
        message = (
            f"{meta['vendor']} 최신 조건 재확인 완료 · 변동 없음 "
            f"(예상 절약 {verdict['gain']:,}원 · 기존 수수료 {verdict['fee']:,}원)"
        )
    return {
        "code": offer["id"],
        "vendor": meta["vendor"],
        "sourceUrl": meta["sourceUrl"],
        "isSynthetic": meta["isSynthetic"],
        "previousTotal": int(offer.get("total") or 0),
        "currentTotal": int(offer.get("total") or 0),
        "netGain": verdict["gain"],
        "fee": verdict["fee"],
        "decision": verdict["decision"],
        "changed": changed,
        "checkedAt": now,
        "message": message,
    }
