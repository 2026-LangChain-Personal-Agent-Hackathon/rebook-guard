"""Fixed synthetic evaluation. Expected labels never enter the graph."""

import argparse
import json
import os
from datetime import UTC, datetime
from time import sleep

from dotenv import load_dotenv

from backend.alternatives import example, run
from backend.domain import ROOT, seed


def cases(old):
    demo = example(old)
    yield "demo", demo, ["A", "B", "C"], [0, 90000, 0, None]
    unseen = example(old)
    a, b, c, d = unseen.quotes
    a.policy += " 객실 정비 분담금은 투숙 일수에 관계없이 예약 건별로 걷습니다."
    a.bill = "세금 포함. 정비 분담금 85,000원은 도착 시 별도로 납부하세요."
    b.policy = (
        "전원 아침 식사 제공. 기한 내 전액 환급. 수영장 이용은 희망자에 한합니다."
    )
    b.bill = (
        "세금 포함. 수영장 이용권 25,000원은 선택 구매입니다. 이외의 비용은 없습니다."
    )
    c.policy += " 입실 시 지역 협력금을 의무 납부합니다."
    c.bill = "세금 포함. 협력금은 도착일 고시액에 따르며 표시 금액에서 빠져 있습니다."
    d.policy = (
        "무료 취소와 전원 조식 적용. 건물 유지비는 방 한 칸에 매일 한 번 청구합니다."
    )
    d.bill = "세금 포함. 객실당 하루 30,000원의 건물 유지비를 표시가에 더해 받습니다."
    yield "blind1", unseen, ["B", "D"], [85000, 0, None, 90000]
    third = example(old)
    a, b, c, d = third.quotes
    a.policy += " 등록비는 체류 중 손님 한 분마다 한 차례 부과합니다."
    a.bill = "세금 포함. 등록비는 1명당 18,000원으로 표시 요금과 별개입니다."
    b.policy = "아침 식사는 전원 제공. 기한 내 취소 시에도 첫날 객실료는 반환 대상에서 제외합니다."
    b.bill = "세금과 모든 부대비용이 포함됩니다."
    c.policy += " 셔틀은 예약과 무관한 유료 선택 서비스입니다."
    c.bill = "세금 포함. 셔틀 30,000원은 이용자만 결제합니다. 숙박 관련 추가 비용 없음."
    d.policy = (
        "전원 조식 제공, 무료 취소 적용. 환경 분담액은 이미 객실료에 합산됐습니다."
    )
    d.bill = "세금 포함. 환경 분담액 12,000원은 안내용 내역으로 중복 청구하지 않습니다."
    yield "blind2", third, ["D", "A", "C"], [36000, None, 0, 0]

    fresh = example(old)
    a, b, c, d = fresh.quotes
    a.policy += " 차량을 맡기지 않으면 주차료는 발생하지 않습니다."
    a.bill = "세금 포함. 발레파킹은 신청자만 40,000원 납부. 그 밖에 납부할 금액 없음."
    b.policy = "전원 조식 및 기한 내 환불 보장. 성인 한 명마다 숙박하는 밤 수만큼 마을기금을 걷습니다."
    b.bill = "세금 포함. 마을기금 단가는 13,000원이고 숙박 대금과 분리 수납합니다."
    c.policy = "아침 식사 제공. 입실 시 객실 청소비 납부 필수."
    c.bill = "세금 포함. 청소비 액수는 객실 배정 후 정해집니다."
    d.policy = "특별 약정에 서명한 시점부터 어떠한 취소에도 예약금의 절반을 공제합니다."
    d.bill = "세금 포함. 청구액의 50%를 예약금으로 결제하며 추가 비용 없음."
    yield "fresh", fresh, ["A", "B"], [0, 78000, None, None]


def assess(report, order, extras):
    rows = report["rows"]
    scores = []
    for q, extra in zip(report["search"]["quotes"], extras, strict=True):
        row = next((r for r in rows if r["quote"]["code"] == q["code"]), {})
        actual = row.get("offer", {}).get("extra")
        expected = (
            "HOLD"
            if extra is None
            else ("PROPOSE_SWITCH" if q["code"] in order else "SILENCE")
        )
        scores.append(
            {
                "code": q["code"],
                "expected": expected,
                "extra": extra,
                "actual": row.get("decision", "ERROR"),
                "passed": not report.get("error")
                and actual == extra
                and row.get("decision") == expected,
            }
        )
    return {
        "expectedOrder": order,
        "orderOK": report["ranking"] == order,
        "scores": scores,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--case", choices=["demo", "blind1", "blind2", "fresh"])
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    target = ROOT / "local/evaluation" / args.output
    target.mkdir(exist_ok=False, parents=True)
    s = seed()
    old = s["bookings"][0]
    for name, search, order, extras in cases(old):
        if args.case and args.case != name:
            continue
        if name != "demo" and not args.case:
            sleep(8)
        report = run(old, s["profile"], s["now"], search)
        report.update(
            case=name,
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            executed=datetime.now(UTC).isoformat(),
            evaluation=assess(report, order, extras),
        )
        (target / (name + ".json")).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
        )
        print(
            name,
            report.get("error"),
            report["ranking"],
            report["evaluation"],
            flush=True,
        )


if __name__ == "__main__":
    main()
