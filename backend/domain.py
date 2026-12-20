from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
START = "2027-01-12T17:59:00+09:00"


class Preferences(BaseModel):
    destination: str = Field("", max_length=60)
    trip_start: date | None = None
    trip_end: date | None = None
    travelers: int | None = Field(None, ge=1, le=30)
    hotel_area: str = Field("", max_length=60)
    hotel_priority: Literal["price", "quality", "walk"] | None = None
    hotel_min_rating: float | None = Field(None, ge=0, le=10)
    hotel_max_walk: int | None = Field(None, ge=0, le=180)
    payment_limit: int | None = Field(None, gt=0, le=100000000)
    minimum: int = Field(100000, ge=0, le=1000000)
    breakfast: bool = True
    refundable: bool = True
    direct: bool = True

    @model_validator(mode="after")
    def check_trip(self):
        if self.trip_start and self.trip_end and self.trip_end <= self.trip_start:
            raise ValueError("여행 종료일은 출발일 이후여야 합니다.")
        return self


class Reservation(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    kind: Literal["hotel", "flight"]
    title: str = Field(min_length=1, max_length=150)
    platform: str = Field(min_length=1, max_length=80)
    room: str = Field(min_length=1, max_length=120)
    start: date
    end: date
    guests: int = Field(ge=1, le=30)
    total: int | None = Field(None, gt=0)
    taxes: bool | None = None
    breakfast: bool | None = None
    direct: bool | None = None
    until: AwareDatetime | None = None
    penalty: int | None = Field(None, ge=0)
    extra: int | None = Field(None, ge=0)
    depart_time: str | None = Field(None, max_length=60)
    return_time: str | None = Field(None, max_length=60)
    source: str = Field(max_length=10000)

    @model_validator(mode="after")
    def valid_dates(self):
        if self.end < self.start or (self.kind == "hotel" and self.end == self.start):
            raise ValueError("종료일은 시작일 이후여야 합니다.")
        return self


class Verdict(BaseModel):
    decision: Literal["PROPOSE_SWITCH", "SILENCE", "HOLD"]
    reason: str = Field(min_length=1, max_length=500)
    evidence: list[str]
    plan: list[str]


def sample(name):
    path = next((ROOT / "data/events").glob(name + "_*.json"))
    return json.loads(path.read_text(encoding="utf-8-sig"))


def seed():
    hotel = sample("01")["offer"]
    flight = sample("02")["offer"]
    bookings = [
        Reservation(
            id="AGD-2026-88412",
            kind="hotel",
            title=hotel["title"].split(" (")[0],
            platform="Agoda",
            room="스탠다드 더블룸",
            start=hotel["check_in"],
            end=hotel["check_out"],
            guests=2,
            total=840000,
            breakfast=True,
            taxes=True,
            until="2027-01-12T23:59:00+09:00",
            penalty=280000,
            extra=0,
            source="Agoda 예약 확인서 · 신주쿠 1월 15~18일, 성인 2명, 조식 포함. 세금 포함 840,000원. 1월 12일 23:59(JST)부터 취소 수수료 280,000원.",
        ),
        Reservation(
            id="TRP-2026-55190",
            kind="flight",
            title="인천 ↔ 도쿄 나리타",
            platform="Trip.com",
            room="일반석 · 왕복",
            start=flight["departure_date"],
            end=flight["return_date"],
            guests=2,
            total=620000,
            direct=True,
            taxes=True,
            until="2026-12-01T23:59:00+09:00",
            penalty=100000,
            extra=0,
            depart_time="09:55 → 12:25",
            return_time="13:55 → 16:40",
            source="대한항공 KE703(09:55→12:25) / KE704(13:55→16:40) · 왕복 직항, 2인 총액 620,000원. 취소 수수료 1인 50,000원.",
        ),
    ]
    return {
        "version": 0,
        "now": START,
        "profile": Preferences().model_dump(),
        "bookings": [b.model_dump(mode="json") for b in bookings],
        "history": [],
        "proposals": [],
        "offers": {},
        "rejected": [],
        "processed": [],
        "engine": "local",
    }


def sample_offer(key):
    is_flight = key in {"flight", "flight_deal", "flight_layover"}
    base = seed()["bookings"][int(is_flight)]
    prices = {
        "onsite": 660000,
        "conflict": 660000,
        "unclear": 660000,
        "partial": 660000,
        "deal": 660000,
        "small": 785000,
        "breakfast": 600000,
        "unknown": 590000,
        "increase": 810000,
        "better": 640000,
        "flight": 550000,
        "flight_deal": 400000,
        "flight_layover": 380000,
        "error": 650000,
        "en_jpy_tax": 610000,
        "memory_deal": 670000,
        "memory_deal_retry": 660000,
    }
    price = prices[key]
    base.update(
        id=uuid4().hex,
        total=price,
        platform="Skyscanner" if is_flight else "Trip.com",
        taxes=None if key == "unknown" else True,
        penalty=price,
    )
    if key == "flight":
        base["source"] = sample("02")["raw_email_body"] + " 세금 포함."
    elif key == "flight_deal":
        base.update(
            direct=True,
            depart_time="09:55 → 12:25",
            return_time="13:55 → 16:40",
        )
        base["source"] = (
            "대한항공 KE703(09:55→12:25) / KE704(13:55→16:40) · 왕복 직항, 2인 세금 포함 총액 400,000원."
        )
    elif key == "flight_layover":
        base.update(
            direct=False,
            depart_time="14:20 → 20:50 (1회 경유)",
            return_time="18:10 → 23:40 (1회 경유)",
        )
        base["source"] = (
            "인천 ↔ 도쿄 나리타 1회 경유 특가(출국 14:20→20:50 / 귀국 18:10→23:40) · 2인 세금 포함 총액 380,000원."
        )
    else:
        base.update(breakfast=key != "breakfast", until="2027-01-13T23:59:00+09:00")
        meal = "조식 포함" if base["breakfast"] else "조식 미포함"
        tax = "세금 포함 여부 미기재" if key == "unknown" else "세금 포함"
        base["source"] = (
            f"호텔 그레이서리 신주쿠 · 1월 15~18일 3박, 2인 스탠다드 더블룸. {meal}, {price:,}원, {tax}. 1월 13일 23:59(JST)까지 무료 취소."
        )
    if key == "partial":
        base["source"] += (
            "\n조식은 성인 1인만 포함. 나머지 인원은 1인 1박당 35,000원 별도입니다."
        )
    elif key == "en_jpy_tax":
        base["platform"] = "Booking.com"
        base["source"] = (
            "Booking.com Rate Drop Alert · Hotel Gracery Shinjuku (Jan 15–18, 3 nights, 2 adults, Standard Double, Breakfast included).\n"
            "Prepaid total: 610,000 KRW (taxes incl.). Free cancellation until Jan 13, 2027 23:59 JST.\n"
            "Mandatory onsite fees payable at property: Tokyo Accommodation Tax JPY 200 per person per night + Facility Fee JPY 1,500 per room per night."
        )
    elif key == "memory_deal":
        base["platform"] = "Agoda"
        base["source"] = (
            "호텔 그레이서리 신주쿠 · 1월 15~18일 3박, 2인 스탠다드 더블룸. 조식 포함, 670,000원, 세금 포함. 1월 13일 23:59(JST)까지 무료 취소.\n"
            "객실 안내: 2층 저층 배정 · 엘리베이터 인접 객실."
        )
    elif key == "memory_deal_retry":
        base["platform"] = "Booking.com"
        base["source"] = (
            "호텔 그레이서리 신주쿠 · 1월 15~18일 3박, 2인 스탠다드 더블룸. 조식 포함, 660,000원, 세금 포함. 1월 13일 23:59(JST)까지 무료 취소.\n"
            "객실 안내: 2층 저층 배정 · 엘리베이터 인접 객실."
        )
    clauses = {
        "onsite": "현장 필수 결제 · 시설 이용료 1인 1박당 15,000원 별도",
        "conflict": "특가 약관 · 결제 즉시 전액 환불 불가",
        "unclear": "현장 필수 결제 · 시설 이용료 별도",
    }
    if key in clauses:
        base["source"] += "\n" + clauses[key]
    return Reservation.model_validate(base).model_dump(mode="json")


def fingerprint(offer):
    keys = (
        "platform",
        "kind",
        "title",
        "room",
        "start",
        "end",
        "guests",
        "total",
        "breakfast",
        "direct",
        "taxes",
        "extra",
        "until",
        "penalty",
    )
    values = [offer[k] for k in keys]
    if offer.get("deposit"):
        values.append(offer["deposit"])
    return json.dumps(values, ensure_ascii=False)


def compare(old, offer, prefs, now, *, alternative=False):
    at = datetime.fromisoformat(now)
    fee = None
    if old["until"]:
        fee = 0 if at < datetime.fromisoformat(old["until"]) else old["penalty"]
    gain = None
    if (
        old["taxes"]
        and offer["taxes"]
        and None not in (old["total"], offer["total"], offer["extra"], fee)
    ):
        gain = old["total"] - offer["total"] - offer["extra"] - fee

    def result(decision, reason):
        return {"decision": decision, "reason": reason, "gain": gain, "fee": fee}

    if old["kind"] == "hotel" and (
        (prefs.get("trip_start") and old["start"] < prefs["trip_start"])
        or (prefs.get("trip_end") and old["end"] > prefs["trip_end"])
        or (prefs.get("travelers") and old["guests"] != prefs["travelers"])
    ):
        return result("SILENCE", "저장한 여행 일정 또는 인원과 달라요.")
    fields = ("kind", "start", "end", "guests")
    if not alternative or old["kind"] != "hotel":
        fields += ("title", "room")
    if any(old[k] != offer[k] for k in fields):
        return result("SILENCE", "상품, 일정, 인원 또는 객실 조건이 달라요.")
    if at.date() >= date.fromisoformat(old["start"]):
        return result("HOLD", "여행 시작일이 되어 예약 상태를 다시 확인해야 해요.")
    if gain is None:
        return result("HOLD", "세금 포함 총액 또는 취소 비용을 확인할 수 없어요.")
    if gain <= 0:
        return result(
            "SILENCE", f"취소 수수료와 추가 비용 반영 후 절약액이 {gain:,}원이에요."
        )
    if old["kind"] == "hotel":
        if prefs["breakfast"] and offer["breakfast"] is not True:
            return result(
                "HOLD" if offer["breakfast"] is None else "SILENCE",
                "필수 조식 조건을 충족하는지 확인되지 않았어요."
                if offer["breakfast"] is None
                else "필수 조건인 조식이 제외된 요금이에요.",
            )
        if prefs["refundable"]:
            if not offer["until"]:
                return result("HOLD", "신규 예약의 무료 취소 기한을 확인할 수 없어요.")
            if at >= datetime.fromisoformat(offer["until"]):
                return result("SILENCE", "새 상품의 무료 취소 기간이 지났어요.")
    elif prefs["direct"] and offer["direct"] is not True:
        return result(
            "HOLD" if offer["direct"] is None else "SILENCE",
            "직항 조건을 충족하는지 확인이 필요해요.",
        )
    limit = prefs.get("payment_limit")
    deposit = offer.get("deposit", 0)
    required = offer["total"] + offer["extra"] + deposit
    if limit and required > limit:
        if deposit:
            return result(
                "HOLD",
                f"반환 예정 보증금 {deposit:,}원 포함 {required:,}원이 필요해 결제 한도를 {required - limit:,}원 초과해요.",
            )
        return result(
            "HOLD",
            f"추가 비용 포함 예상 결제액이 일시 결제 한도 {limit:,}원을 초과해요.",
        )
    if gain < prefs["minimum"]:
        return result(
            "SILENCE", f"예상 절약액 {gain:,}원이 설정한 최소 금액에 미달해요."
        )
    return result(
        "PROPOSE_SWITCH", f"일정과 필수 조건이 일치하고 {gain:,}원을 절약할 수 있어요."
    )


def record(state, action, reason, booking=None, *, at=None, **details):
    entry = dict(
        id=uuid4().hex,
        at=at or state["now"],
        action=action,
        reason=reason,
        title=booking["title"] if booking else "예약 관리",
        bookingId=booking["id"] if booking else None,
        profile=state["profile"],
        **details,
    )
    state["history"].insert(0, entry)
    return entry


def limited_breakfast(offer):
    return offer["kind"] == "hotel" and bool(
        re.search(
            r"조식[^.\n]{0,45}(?:[0-9]+\s*인(?:만|에 한|까지)|일부|추가 인원|한 명)",
            offer["source"],
        )
    )
