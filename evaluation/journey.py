"""Reproduce decision paths with synthetic data through the application's real functions."""

import argparse
import json
import os
from copy import deepcopy
from datetime import UTC, datetime

from dotenv import load_dotenv

from backend.domain import ROOT, seed
from backend.followup import confirm_receipt, resolve_fee
from backend.main import Receipt
from backend.pipeline import act, active, change_profile, evaluate, replay


def exercise(live):
    state = seed()
    state["engine"] = "live" if live else "local"
    bid = state["bookings"][0]["id"]
    cases = []

    def collect(name, s, expected):
        timeline = list(reversed(s["history"]))
        actual = [entry["action"] for entry in timeline]
        if actual != expected or any(h.get("error") for h in timeline):
            errors = [h.get("error") for h in timeline if h.get("error")]
            raise AssertionError(f"{name}: {actual}, {errors}")
        cases.append({"name": name, "timeline": timeline})
        print(name, " / ".join(actual), flush=True)

    pending = replay(state, "unclear")
    assert pending["inquiry"]["acceptsTotal"]
    priced = resolve_fee(state, pending["id"], 90000)
    assert priced["gain"] == 90000 and not active(state, bid)
    initial = ["HOLD", "SILENCE"]
    collect("회신으로 숨은 비용 확인", deepcopy(state), initial)

    change_profile(state, dict(state["profile"], minimum=50000))
    opened = active(state, bid)
    if not opened:
        raise AssertionError(
            (state["history"][0]["action"], state["history"][0].get("error"))
        )
    assert opened["gain"] == 90000
    pid = opened["id"]
    proposed = [*initial, "PROPOSE_SWITCH"]
    if live:
        assert {
            "read_booking",
            "read_offer",
            "read_history",
            "read_profile",
            "verify_terms",
        } <= {t["tool"] for t in state["history"][0]["trace"]}
    collect("같은 견적에 절약 기준 변경", deepcopy(state), proposed)

    rejected = deepcopy(state)
    act(rejected, pid, "reject")
    evaluate(
        rejected, bid, dict(rejected["offers"][bid], id="resent"), event_id="resent"
    )
    assert not active(rejected, bid) and len(rejected["proposals"]) == 1
    collect("거절 후 재수신", rejected, [*proposed, "REJECTED", "SILENCE"])

    act(state, pid, "approve")
    approved = [*proposed, "APPROVED"]
    revised = deepcopy(state)
    # Same seller, now quoting a new all-in rate.
    replacement = dict(
        opened["offer"],
        total=810000,
        extra=0,
        source="정정 안내 · 2인 3박 세금 포함 810,000원. 추가 비용 없음.",
    )
    evaluate(revised, bid, replacement, event_id="price-revision", update=True)
    assert not active(revised, bid) and revised["proposals"][0]["status"] == "WITHDRAWN"
    collect("승인 후 가격 정정", revised, [*approved, "WITHDRAW_PROPOSAL", "SILENCE"])

    mismatch = deepcopy(state)
    confirm_receipt(
        mismatch, pid, Receipt(number="DEMO-NEW", total=815000, terms_checked=True)
    )
    assert active(mismatch, bid)["status"] == "ON_HOLD" and "draft" not in active(
        mismatch, bid
    )
    collect("확정서 금액 불일치", mismatch, [*approved, "HOLD"])

    confirm_receipt(
        state, pid, Receipt(number="DEMO-NEW", total=750000, terms_checked=True)
    )
    for action in ["request", "cancelled", "refund"]:
        act(state, pid, action, refund_amount=840000 if action == "refund" else None)
    assert (
        state["bookings"][0]["id"] == "DEMO-NEW"
        and bid in opened["draft"]
        and "DEMO-NEW" not in opened["draft"]
    )
    collect(
        "취소 초안과 모의 환불",
        state,
        [*approved, "CONFIRMED", "REQUESTED", "CANCELLED", "COMPLETED"],
    )

    if live:
        meal = seed()
        meal["engine"] = "live"
        event = replay(meal, "partial")
        assert event.get("gain") == 75000 and any(
            t["tool"] == "price_breakfast" for t in event["trace"]
        ), event.get("error")
        collect("부분 조식 추가비 대조", meal, ["SILENCE"])
    return cases


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--live", action="store_true")
    args.add_argument("--export", action="store_true")
    opts = args.parse_args()
    load_dotenv(ROOT / ".env")
    cases = exercise(opts.live)
    if opts.export:
        if not opts.live:
            args.error("--export requires --live")
        path = ROOT / "frontend/public/decisions.json"
        payload = {
            "model": os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            "capturedAt": datetime.now(UTC).isoformat(),
            "cases": cases,
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2)
        assert (
            "@gmail.com" not in data.lower()
            and os.environ["GOOGLE_API_KEY"] not in data
        )
        path.write_text(data + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
