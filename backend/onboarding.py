"""Stage reservations for explicit confirmation and run scoped Gmail monitoring."""

from datetime import datetime
from time import time
from zoneinfo import ZoneInfo

from .domain import Reservation, record, seed
from .pipeline import check_deadlines, replay


def setup_state(s):
    return s.setdefault("setup", {"step": 1, "candidates": [], "selected": []})


def import_bookings(s, mailbox=None):
    from services.email_service import fetch_gmail_booking_confirmations

    from .mail import extract

    setup = setup_state(s)
    args = {"mailbox": mailbox} if mailbox else {}
    messages = fetch_gmail_booking_confirmations(**args)
    candidates = {b["id"]: b for b in setup["candidates"]}
    failed = 0
    errors = set()
    for mail in messages:
        try:
            data = extract(mail["subject"] + "\n" + mail["body"])
            if not data or not data.get("total") or data["id"].casefold() == "offer":
                failed += 1
                continue
            booking = Reservation.model_validate(data).model_dump(mode="json")
            if booking["id"] not in {b["id"] for b in s["bookings"]}:
                candidates[booking["id"]] = booking
        except Exception as exc:  # noqa: BLE001 - A failed extraction must not register a reservation.
            failed += 1
            errors.add(type(exc).__name__)
    setup.update(
        candidates=list(candidates.values()),
        scanned=len(messages),
        failed=failed,
        errors=sorted(errors),
    )
    setup["step"] = 2


def stage_manual(s, booking, replace_id=None):
    setup = setup_state(s)
    data = booking.model_dump(mode="json")
    if not data["total"]:
        raise ValueError("예약 총액을 입력하세요.")
    if any(b["id"] == data["id"] for b in s["bookings"]):
        raise ValueError("이미 등록된 예약 번호입니다.")
    if any(
        b["id"] == data["id"] and b["id"] != replace_id for b in setup["candidates"]
    ):
        raise ValueError("이미 가져온 예약 번호입니다.")
    setup["candidates"] = [b for b in setup["candidates"] if b["id"] != replace_id]
    setup["candidates"].append(data)
    setup["step"] = 2


def confirm_bookings(s, selected):
    setup = setup_state(s)
    candidates = {b["id"]: b for b in s["bookings"] + setup["candidates"]}
    if not selected or not set(selected) <= candidates.keys():
        raise ValueError("확인한 예약을 한 건 이상 선택하세요.")
    if any(
        p["old"]["id"] in selected and p["status"] in {"CANCELLED", "COMPLETED"}
        for p in s["proposals"]
    ):
        raise ValueError("이미 취소된 예약은 감시할 수 없어요.")
    seed_ids = {"AGD-2026-88412", "TRP-2026-55190"}
    for bid in dict.fromkeys(selected):
        if not any(b["id"] == bid for b in s["bookings"]):
            booking = candidates[bid]
            if bid not in seed_ids:
                s["bookings"] = [
                    b
                    for b in s["bookings"]
                    if not (
                        b["id"] in seed_ids
                        and b["id"] not in selected
                        and all(
                            b[k] == booking[k]
                            for k in ("kind", "title", "start", "end", "guests")
                        )
                    )
                ]
            s["bookings"].append(booking)
            record(
                s,
                "REGISTERED",
                "사용자가 예약 정보를 확인하고 등록했어요.",
                booking,
                at=datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="seconds"),
            )
    setup.update(
        selected=list(dict.fromkeys(selected)),
        step=3,
        candidates=[b for b in setup["candidates"] if b["id"] not in selected],
    )


def run_monitor(s, mailbox=None):
    """Only attach judgments created inside this scan, never concurrent demo actions."""
    from uuid import uuid4

    monitor = s.get("monitor") or {}
    if not monitor.get("active"):
        raise ValueError("먼저 가격 감시를 시작하세요.")
    session = monitor.setdefault("sessionId", uuid4().hex)
    before = {entry["id"] for entry in s["history"]}
    _check(s, mailbox)
    added = []
    for entry in s["history"]:
        if entry["id"] in before:
            break
        entry["monitorSession"] = session
        if is_decision(entry):
            added.append(entry)
    monitor["checks"] = monitor.get("checks", 0) + 1
    monitor["lastDecisions"] = len(added)
    if monitor["status"] == "ok":
        monitor["lastSuccess"] = monitor["lastAt"]


def is_decision(entry):
    return entry["action"] in {"SILENCE", "HOLD", "PROPOSE_SWITCH"} and bool(
        entry.get("eventId") or entry.get("offer")
    )


def watch_summary(s):
    """Newest judgment per input. Lifecycle actions and notification attempts are not new offers."""
    monitor = s.get("monitor")
    selected = set((s.get("setup") or {}).get("selected", []))
    groups = {"PROPOSE_SWITCH": [], "HOLD": [], "SILENCE": []}
    details = {"repeat": [], "fees": [], "memory": [], "failure": []}
    seen = set()
    for h in s["history"]:
        if not is_decision(h):
            continue
        if monitor:
            if not monitor.get("sessionId") or h.get("monitorSession") != monitor["sessionId"]:
                continue
        elif selected and h.get("bookingId") not in selected:
            continue
        event = h.get("eventId") or h["id"]
        if event in seen:
            continue
        seen.add(event)
        groups[h["action"]].append(h["id"])
        if h.get("suppression") in ("duplicate", "rejected"):
            details["repeat"].append(h["id"])
        if any(item.get("cost", 0) for item in h.get("terms") or []):
            details["fees"].append(h["id"])
        if h.get("memoryRuleTriggered"):
            details["memory"].append(h["id"])
        if h.get("error"):
            details["failure"].append(h["id"])
    return {"total": len(seen), "groups": groups, "details": details}


def _check(s, mailbox=None):
    from .mail import sync_mail

    monitor = s.get("monitor") or {}
    if not monitor.get("active"):
        raise ValueError("먼저 가격 감시를 시작하세요.")
    ids = set(monitor["bookingIds"])
    if monitor["mode"] == "demo":
        baseline = seed()["bookings"][0]["id"]
        if baseline in ids and any(b["id"] == baseline for b in s["bookings"]):
            replay(s, "deal")
        else:
            check_deadlines(s, datetime.fromisoformat(s["now"]), booking_ids=ids)
        monitor.update(
            lastAt=datetime.now(ZoneInfo("Asia/Seoul")).isoformat(), status="ok"
        )
        return
    s["clock"] = "real"
    check_deadlines(s, datetime.now(ZoneInfo("Asia/Seoul")), booking_ids=ids)
    start = {h["id"] for h in s["history"]}
    try:
        delayed = sync_mail(s, mailbox=mailbox, booking_ids=ids, include_confirmations=False)
        status = (
            "retry"
            if delayed or any(h.get("error") for h in s["history"] if h["id"] not in start)
            else "ok"
        )
    except Exception:  # noqa: BLE001 - Authentication and service failures are retryable.
        status = "retry"
    monitor.update(
        lastAt=datetime.now(ZoneInfo("Asia/Seoul")).isoformat(),
        status=status,
        nextAt=time() + 300,
    )
