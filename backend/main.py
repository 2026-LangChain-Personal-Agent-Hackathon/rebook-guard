import asyncio
import json
import logging
import os
import re
import sqlite3
from contextlib import asynccontextmanager, closing, suppress
from pathlib import Path
from threading import Lock
from time import time

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from agent.executor import (
    discard_hitl_thread,
    get_hitl_thread,
    hitl_pending_threads,
    resume_hitl_cancellation,
    start_hitl_cancellation,
)
from agent.usage import summarize_history_usage
from agent.workspace import (
    append_memory_rule,
    learned_rules,
    read_memory,
    reset_memory,
    write_memory,
)

from .alternatives import (
    Quote,
    Search,
    comparison_preview,
    deposit_example,
    example,
    exception_example,
    rejected_for,
    review_hotels,
    saved_search,
    select_hotel,
)
from .domain import ROOT, Preferences, Reservation, record, seed
from .followup import confirm_receipt, open_inquiry, preview_profile, resolve_fee
from .hotel_feed import (
    discover_hotel_quotes,
    recheck_hotel_quote,
    recheck_proposal,
)
from .onboarding import (
    confirm_bookings,
    import_bookings,
    run_monitor,
    watch_summary,
    setup_state,
    stage_manual,
)
from .pipeline import (
    act,
    ceiling,
    change_profile,
    evaluate,
    initial,
    recheck,
    recovery,
    refresh_clock,
    replay,
)

JUDGE = os.getenv("REBOOK_JUDGE") == "1"
if not JUDGE:
    load_dotenv(ROOT / ".env")
DB = Path(os.getenv("REBOOK_DB", ROOT / "local" / "rebook.sqlite"))
DIST = ROOT / "frontend" / "dist"
monitor_lock = Lock()


def _record_alert_result(proposal_id: str, *, sent: bool, error: str = ""):
    for _ in range(3):
        s = read()
        refresh_clock(s)
        p = next((q for q in s["proposals"] if q["id"] == proposal_id), None)
        if not p:
            return
        p["alertAttempts"] = int(p.get("alertAttempts", 0)) + 1
        if sent:
            p["alertPending"] = False
            p["alertNotifiedAt"] = s["now"]
            p.pop("alertError", None)
            record(
                s,
                "ALERT_SENT",
                "갈아타기 알림 메일을 발송했어요.",
                p["old"],
                proposalId=proposal_id,
            )
        else:
            p["alertPending"] = p["alertAttempts"] < 3
            p["alertError"] = error or "DeliveryFailed"
            record(
                s,
                "ALERT_FAILED",
                "알림 메일 발송에 실패했어요. 다음 확인 주기에 다시 시도합니다."
                if p["alertPending"]
                else "알림 메일 발송에 반복 실패했어요. Gmail 설정을 확인하세요.",
                p["old"],
                proposalId=proposal_id,
                error=p["alertError"],
            )
        try:
            save(s, s["version"])
            return
        except HTTPException as exc:
            if exc.status_code != 409:
                raise


def _dispatch_pending_alerts():
    from services.email_service import is_gmail_configured, send_proactive_alert_email

    if not is_gmail_configured():
        return
    s = read()
    monitor = s.get("monitor") or {}
    if not monitor.get("active") or monitor.get("mode") != "live":
        return
    monitored_ids = set(monitor.get("bookingIds") or [])
    booking_ids = {b["id"] for b in s.get("bookings", [])}
    allowed_ids = monitored_ids & booking_ids
    pending = [
        p
        for p in s.get("proposals", [])
        if p.get("status") == "PROPOSED"
        and p.get("alertPending")
        and p.get("old", {}).get("id") in allowed_ids
        and int(p.get("alertAttempts", 0)) < 3
    ]
    for p in pending:
        try:
            res = send_proactive_alert_email(
                summary=f"{p['old'].get('title', '예약')} 예약 가격이 내려갔어요",
                reasoning=p.get("reason", ""),
                net_gain_krw=int(p.get("gain", 0)),
                booking_url=os.getenv("REBOOK_APP_URL", "http://127.0.0.1:8765"),
            )
            sent = isinstance(res, dict) and res.get("sent") is True
            _record_alert_result(
                p["id"],
                sent=sent,
                error="" if sent else str((res or {}).get("reason") or "NotSent"),
            )
        except Exception as exc:  # noqa: BLE001 - record failure and retry on next monitor cycle
            logging.getLogger(__name__).warning(
                "Proactive alert failed for %s: %s", p["id"], type(exc).__name__
            )
            _record_alert_result(p["id"], sent=False, error=type(exc).__name__)


def scheduled_monitor():
    if JUDGE or not monitor_lock.acquire(blocking=False):
        return
    try:
        s = read()
        monitor = s.get("monitor") or {}
        if (
            monitor.get("active")
            and monitor.get("mode") != "demo"
            and monitor.get("nextAt", 0) <= time()
        ):
            before_ids = {p["id"] for p in s.get("proposals", [])}
            session = manual_session()
            run_monitor(s, session["labels"]["3"] if session else None)
            for p in s.get("proposals", []):
                if p["id"] not in before_ids and p.get("status") == "PROPOSED":
                    p["alertPending"] = True
            try:
                save(s, s["version"])
            except HTTPException as exc:
                if exc.status_code != 409:
                    raise
                return
            if not os.getenv("PYTEST_CURRENT_TEST") and monitor.get("mode") == "live":
                _dispatch_pending_alerts()
    finally:
        monitor_lock.release()


@asynccontextmanager
async def lifespan(_app):
    async def loop():
        while True:
            try:
                await asyncio.to_thread(scheduled_monitor)
            except Exception as exc:  # noqa: BLE001 - keep serving and retry next tick
                logging.getLogger(__name__).warning(
                    "Monitor tick delayed: %s", type(exc).__name__
                )
            await asyncio.sleep(5)

    task = asyncio.create_task(loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="RebookGuard", version="2.0", lifespan=lifespan)


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=10)
    db.execute(
        "CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY, rev INTEGER, payload TEXT)"
    )
    if not db.execute("SELECT 1 FROM sessions").fetchone():
        seed_state = initial()
        if not JUDGE and configured() and not os.getenv("PYTEST_CURRENT_TEST"):
            seed_state["engine"] = "live"
        with db:
            db.execute(
                "INSERT OR IGNORE INTO sessions VALUES (1,0,?)",
                (json.dumps(seed_state, ensure_ascii=False),),
            )
    return db


def read():
    with closing(connect()) as db:
        return json.loads(
            db.execute("SELECT payload FROM sessions WHERE id=1").fetchone()[0]
        )


def save(state, rev):
    state["version"] = rev + 1
    with closing(connect()) as db, db:
        result = db.execute(
            "UPDATE sessions SET rev=?,payload=? WHERE id=1 AND rev=?",
            (rev + 1, json.dumps(state, ensure_ascii=False), rev),
        )
        if result.rowcount != 1:
            raise HTTPException(
                409, "화면이 오래됐어요. 최신 조건을 확인하고 다시 시도하세요."
            )
    return view(state)


def configured():
    if JUDGE:
        return False
    key = os.getenv("GOOGLE_API_KEY", "").strip()
    return bool(key) and not key.lower().startswith("your_")


def gmail_ready():
    from services.email_service import is_gmail_configured

    return configured() and is_gmail_configured()


def manual_session():
    if JUDGE:
        return None
    path = ROOT / "local" / "manual-gmail-session.json"
    if (
        DB.resolve() != (ROOT / "local" / "manual-gmail.sqlite").resolve()
        or not path.is_file()
    ):
        return None
    return json.loads(path.read_text(encoding="utf8"))


def sync_manual_stage(s, key):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from .mail import sync_mail
    from .pipeline import check_deadlines

    session = manual_session()
    if session is None or key not in session["labels"]:
        raise ValueError("테스트 전용 Gmail 서버에서 실행하세요.")
    if s["engine"] != "live" or not configured():
        raise ValueError("Gemini 실시간 모드를 활성화하세요.")
    completed = s.setdefault("manualStages", [])
    if key in completed:
        raise ValueError("이미 처리한 단계예요.")
    if key == "4" and not any(
        p["old"]["id"] == session["booking_id"]
        and p["status"] == "APPROVED"
        and not p.get("alternative")
        and p["offer"]["id"].startswith("mail-")
        for p in s["proposals"]
    ):
        raise ValueError(
            "3단계 특가의 변경 계획을 승인한 뒤 신규 확정 전에 정정을 받으세요."
        )
    if key != "1" and str(int(key) - 1) not in completed:
        raise ValueError("이전 단계부터 실행하세요.")
    s["clock"] = "real"
    check_deadlines(s, datetime.now(ZoneInfo("Asia/Seoul")))
    before = len(s["processed"])
    try:
        sync_mail(s, mailbox=session["labels"][key])
    except Exception as exc:
        raise HTTPException(
            502,
            "Gmail 수신에 실패했어요. 연결 상태와 테스트 라벨을 확인하고 다시 시도하세요.",
        ) from exc
    expected = 3 if key == "2" else 1
    counts = s.setdefault("manualStageCounts", {})
    counts[key] = counts.get(key, 0) + len(s["processed"]) - before
    if key == "1":
        if not any(b["id"] == session["booking_id"] for b in s["bookings"]):
            raise ValueError(
                "예약 번호를 확인하지 못했어요. 확인서 수신을 다시 시도하세요."
            )
        counts[key] = 1
    if counts[key] >= expected and key not in completed:
        completed.append(key)


def view(s):
    refresh_clock(s)
    session = manual_session()
    inquiry = open_inquiry(s)
    for b in s["bookings"]:
        if b.get("id") == "TRP-2026-55190" and not b.get("depart_time"):
            b["depart_time"] = "09:55 → 12:25"
            b["return_time"] = "13:55 → 16:40"
    for p in s["proposals"]:
        if p["status"] in {"PROPOSED", "APPROVED", "CONFIRMED"}:
            effective = (
                dict(s["profile"], minimum=0) if p.get("manualChoice") else s["profile"]
            )
            p["ceiling"] = ceiling(p["old"], p["fee"], effective, p["offer"])
        if p["status"] == "ON_HOLD":
            p["recovery"] = recovery(s, p)
    return {
        k: s[k]
        for k in (
            "version",
            "now",
            "profile",
            "bookings",
            "proposals",
            "history",
            "engine",
        )
    } | {
        "liveAvailable": configured(),
        "gmailAvailable": not JUDGE and gmail_ready(),
        "setup": setup_state(s),
        "monitor": s.get("monitor"),
        "watchSummary": watch_summary(s),
        "hotelRecommendations": comparison_preview(s),
        "judge": JUDGE,
        "openInquiry": inquiry["id"] if inquiry else None,
        "agentMemory": read_memory(),
        "learnedRules": learned_rules(),
        "tokenSummary": summarize_history_usage(s.get("history", [])),
        "hitlPending": hitl_pending_threads(),
        "manualGmail": (
            {
                "completed": s.get("manualStages", [])
                or (
                    ["1"]
                    if any(b["id"] == session["booking_id"] for b in s["bookings"])
                    else []
                ),
                "counts": s.get("manualStageCounts", {}),
            }
            if session
            else None
        ),
    }


@app.get("/api/dashboard")
def dashboard():
    return view(read())


@app.get("/api/hotel-example")
def hotel_example(
    deposit: bool = False,
    exception: bool = False,
    saved: bool = False,
    snapshot: bool = False,
    booking_id: str = "",
):
    state = read()
    if snapshot:
        old = next((b for b in state["bookings"] if b["id"] == booking_id and b["kind"] == "hotel"), None)
        if not old:
            raise HTTPException(404, "숙소 예약을 찾을 수 없어요.")
        return discover_hotel_quotes(old, state["profile"], state["now"], rejected=rejected_for(state, old))["search"]
    if saved:
        previous = next(
            (
                h
                for h in state["history"]
                if h.get("bookingId") == booking_id
                and h["action"] == "HOTEL_REVIEW"
                and h.get("review")
                and not h.get("error")
            ),
            None,
        )
        if not previous:
            raise HTTPException(404, "저장된 견적이 없어요.")
        return saved_search(Search.model_validate(previous["search"]), state["profile"])
    factory = (
        exception_example if exception else deposit_example if deposit else example
    )
    session = manual_session()
    if session:
        old = next(
            (b for b in read()["bookings"] if b["id"] == session["booking_id"]), None
        )
        if old:
            search = factory(old)
            for quote in search.quotes[1:]:
                quote.title = "테스트 " + quote.title
            return saved_search(search, read()["profile"])
    return saved_search(factory(seed()["bookings"][0]), read()["profile"])


class Receipt(BaseModel):
    number: str = Field(min_length=1, max_length=80, pattern=r"^[^\r\n]+$")
    total: int = Field(gt=0, le=1000000000, strict=True)
    terms_checked: bool


@app.post("/api/profile-preview")
def profile_preview(profile: Preferences):
    s = read()
    refresh_clock(s)
    return {
        "version": s["version"],
        "rows": preview_profile(s, profile.model_dump(mode="json")),
    }


class Command(BaseModel):
    refund_amount: int | None = Field(default=None, strict=True, ge=0)
    receipt: Receipt | None = None
    confirmed_fee: int | None = Field(default=None, gt=0, le=100000000, strict=True)
    search: Search | None = None
    mode: str = ""
    candidate_code: str = Field(default="", max_length=8)
    version: int
    action: str
    key: str = ""
    reason: str = Field(default="", max_length=300)
    recipient: str = Field(default="", max_length=150)
    decision: str = ""
    send_mail: bool = False
    profile: Preferences | None = None
    booking: Reservation | None = None
    selected: list[str] = Field(default_factory=list, max_length=50)


@app.post("/api/commands")
def command(cmd: Command):
    expected_version = cmd.version
    s = read()
    if cmd.version != s["version"]:
        raise HTTPException(
            409, "예약 정보가 변경됐어요. 최신 상태에서 다시 시도하세요."
        )
    refresh_clock(s)
    try:
        match cmd.action:
            case "setup_plan" if cmd.profile:
                profile = cmd.profile.model_dump(mode="json")
                if not profile["destination"].strip() or not all(
                    profile[k] for k in ("trip_start", "trip_end", "travelers")
                ):
                    raise ValueError("여행지, 여행 기간과 인원을 입력하세요.")
                change_profile(s, profile)
                setup_state(s)["step"] = 2
            case "setup_back":
                setup_state(s)["step"] = max(1, setup_state(s)["step"] - 1)
            case "setup_import":
                if JUDGE or not gmail_ready():
                    raise ValueError("실제 Gmail과 Gemini API 설정이 필요해요.")
                session = manual_session()
                try:
                    import_bookings(s, session["labels"]["1"] if session else None)
                except Exception as exc:
                    raise ValueError(
                        "Gmail 수신에 실패했어요. 연결 설정을 확인하고 다시 시도하세요."
                    ) from exc
            case "setup_manual" if cmd.booking:
                stage_manual(s, cmd.booking, cmd.key or None)
            case "setup_confirm":
                confirm_bookings(s, cmd.selected)
            case "monitor_start":
                setup = setup_state(s)
                ids = setup["selected"]
                if (
                    setup["step"] < 3
                    or not ids
                    or not set(ids) <= {b["id"] for b in s["bookings"]}
                ):
                    raise ValueError("먼저 확인한 예약을 선택하세요.")
                if not JUDGE and not gmail_ready():
                    raise ValueError("Gmail과 Gemini 연결을 확인해 주세요.")
                if not JUDGE and set(ids) & {b["id"] for b in seed()["bookings"]}:
                    raise ValueError(
                        "실제 감시에서는 합성 예시를 제외하고 실제 예약만 선택하세요."
                    )
                s["monitor"] = {
                    "active": True,
                    "bookingIds": ids,
                    "mode": "demo" if JUDGE else "test" if manual_session() else "live",
                    "status": "waiting",
                    "nextAt": 0,
                }
                for p in s.get("proposals", []):
                    if p.get("alertPending") and p.get("old", {}).get("id") not in ids:
                        p["alertPending"] = False
                if not JUDGE:
                    s.update(engine="live", clock="real")
                setup["step"] = 4
            case "monitor_stop":
                if s.get("monitor"):
                    s["monitor"]["active"] = False
                setup_state(s)["step"] = 3
            case "monitor_check":
                if not monitor_lock.acquire(blocking=False):
                    raise ValueError("메일 확인 중이에요. 잠시 후 다시 시도하세요.")
                try:
                    session = manual_session()
                    run_monitor(s, session["labels"]["3"] if session else None)
                finally:
                    monitor_lock.release()
            case "resolve_fee":
                resolve_fee(s, cmd.key, cmd.confirmed_fee)
            case "confirm_receipt":
                confirm_receipt(s, cmd.key, cmd.receipt)
            case "manual_reset":
                if manual_session() is None:
                    raise ValueError("테스트 전용 Gmail 서버에서 실행하세요.")
                s = seed()
                s.update(bookings=[], engine="live", clock="real")
            case "manual_gmail":
                session = manual_session()
                if (
                    session
                    and not s.get("manualStages")
                    and any(b["id"] == session["booking_id"] for b in s["bookings"])
                ):
                    s["manualStages"] = ["1"]
                sync_manual_stage(s, cmd.key)
            case "compare_hotels":
                review_hotels(s, cmd.key, cmd.search, cmd.mode)
            case "select_hotel":
                select_hotel(s, cmd.key, cmd.candidate_code)
            case "reset":
                s = initial()
                if not JUDGE and configured() and not os.getenv("PYTEST_CURRENT_TEST"):
                    s["engine"] = "live"
            case "clear":
                s = seed() | {"engine": s["engine"]}
            case "replay":
                if s.get("clock") == "real" and cmd.key in {"deadline", "expiry"}:
                    raise ValueError(
                        "실제 메일 동기화 중에는 데모 시계(마감 임박·경과)를 사용할 수 없어요."
                    )
                before_ids = {p["id"] for p in s.get("proposals", [])}
                entry = replay(s, cmd.key)
                if cmd.send_mail and not JUDGE and gmail_ready() and entry:
                    from .mail import dispatch_demo_emails_async

                    new_prop = next(
                        (
                            p
                            for p in s.get("proposals", [])
                            if p["id"] not in before_ids
                        ),
                        None,
                    )
                    dispatch_demo_emails_async(
                        entry.get("original"),
                        entry.get("offer"),
                        entry,
                        new_prop,
                    )
            case "gmail_demo":
                if JUDGE or not gmail_ready():
                    raise ValueError("실제 Gmail과 Gemini API 설정이 필요해요.")
                from .mail import trigger_live_gmail_demo

                trigger_live_gmail_demo(s)
            case "profile" if cmd.profile:
                change_profile(s, cmd.profile.model_dump(mode="json"))
            case "engine" if cmd.key in ("local", "live"):
                if (
                    cmd.key == "local"
                    and (s.get("monitor") or {}).get("active")
                    and not JUDGE
                ):
                    raise ValueError("가격 감시를 먼저 중지하세요.")
                if cmd.key == "live" and not configured():
                    raise ValueError("GOOGLE_API_KEY가 필요해요.")
                s["engine"] = cmd.key
            case "add" if cmd.booking:
                b = cmd.booking
                if b.total is None or any(r["id"] == b.id for r in s["bookings"]):
                    raise ValueError("예약 번호가 중복되었거나 금액이 비어 있어요.")
                s["bookings"].append(b.model_dump(mode="json"))
            case "offer" if cmd.booking:
                evaluate(s, cmd.key, cmd.booking.model_dump(mode="json"), update=True)
            case "simulate_cancellation":
                from email.utils import formatdate

                from .mail import check_cancellation

                p = next((q for q in s["proposals"] if q["id"] == cmd.key), None)
                if not p:
                    raise ValueError("제안을 찾을 수 없어요.")
                if p.get("receipt") and not JUDGE and not manual_session():
                    raise ValueError("실제 확정서를 등록한 예약은 Gmail에서 검증하세요.")
                platform = p["old"]["platform"].lower()
                domain = next((d for d in ("trip.com", "booking.com", "expedia.com", "hotels.com", "airbnb.com") if d.split(".")[0] in platform), "agoda.com")
                check_cancellation(s, cmd.key, simulation=True, messages=[{
                    "subject": "Booking cancellation confirmed",
                    "sender": f"confirmation@{domain}",
                    "date": formatdate(time(), usegmt=True),
                    "body": f"Booking {p['old']['id']}\nYour booking has been cancelled.",
                }])
            case "check_cancellation":
                if JUDGE:
                    raise ValueError("심사 모드에서는 취소 확인 재생을 사용하세요.")
                from .mail import check_cancellation

                session = manual_session()
                check_cancellation(s, cmd.key, mailbox=session["labels"]["3"] if session else None)
            case "cancelled" if not JUDGE and not manual_session():
                p = next((q for q in s["proposals"] if q["id"] == cmd.key), None)
                if p and p.get("receipt"):
                    raise ValueError("실제 예약은 Gmail 취소 확인 메일로 검증하세요.")
                act(s, cmd.key, cmd.action)
            case "hitl_start":
                p = next((item for item in s["proposals"] if item["id"] == cmd.key), None)
                if not p or p["status"] not in {"CONFIRMED", "REQUESTED"}:
                    raise ValueError("신규 예약 확정 또는 취소 요청 단계에서 HITL 실행을 시작할 수 있어요.")
                if p.get("mailAttempted"):
                    raise ValueError("이미 발송을 시도했어요. 보낸편지함을 확인하세요.")
                if not recheck(s, p):
                    return save(s, cmd.version)
                allow_smtp = not JUDGE and bool(p.get("receipt")) and not manual_session()
                if allow_smtp:
                    addr = (cmd.recipient or "").strip().lower()
                    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[a-z]+", addr) or addr.endswith(".example"):
                        raise ValueError("실제 취소 요청을 받을 이메일 주소를 입력하세요.")
                prev_tid = (p.get("hitl") or {}).get("threadId")
                prev_pending = [
                    item["threadId"]
                    for item in hitl_pending_threads()
                    if item.get("proposalId") == p["id"]
                ]
                res = start_hitl_cancellation(
                    p,
                    cmd.recipient,
                    live=(s.get("engine") == "live" and configured()),
                    allow_smtp=allow_smtp,
                )
                for old_tid in {
                    tid
                    for tid in [prev_tid, *prev_pending]
                    if tid and tid != res["threadId"]
                }:
                    discard_hitl_thread(old_tid)
                p["hitl"] = res
                record(
                    s,
                    "HITL_INTERRUPT",
                    f"문의 메일 발송 직전에 AI가 멈추고 최종 승인을 기다리고 있어요. ({res['recipient']})",
                    p["old"],
                    proposalId=p["id"],
                    threadId=res["threadId"],
                    hitlMode=res["mode"],
                    usage=res.get("usage"),
                )
            case "hitl_resume":
                decision = cmd.decision or "reject"
                block_reason = None
                pending = get_hitl_thread(cmd.key)
                target_p = (
                    next((item for item in s["proposals"] if item["id"] == pending["proposalId"]), None)
                    if pending
                    else next((x for x in s["proposals"] if (x.get("hitl") or {}).get("threadId") == cmd.key), None)
                )
                active_tid = (target_p.get("hitl") or {}).get("threadId") if target_p else None
                superseded = bool(target_p and active_tid != cmd.key)
                if decision == "approve" and pending:
                    if not target_p or target_p["status"] not in {"CONFIRMED", "REQUESTED"}:
                        block_reason = (
                            "승인 대기 중 제안 상태가 변경(철회·취소·완료)되어 외부 발송을 차단했어요."
                        )
                    elif superseded:
                        block_reason = (
                            "새 승인 요청으로 대체된 이전 요청이라 외부 발송을 차단했어요."
                        )
                    elif target_p.get("mailAttempted"):
                        block_reason = (
                            "이미 취소 메일 발송을 시도한 제안이라 중복 발송을 차단했어요."
                        )
                    elif (target_p.get("hitl") or {}).get("allowSmtp") and (
                        JUDGE or manual_session() or not target_p.get("receipt")
                    ):
                        block_reason = "실제 발송 조건이 바뀌어 외부 발송을 차단했어요."
                    elif not recheck(s, target_p):
                        return save(s, expected_version)
                elif superseded and pending:
                    discard_hitl_thread(cmd.key)
                    raise ValueError("새 승인 요청으로 대체된 이전 요청이에요.")
                if block_reason:
                    discard_hitl_thread(cmd.key)
                    res = {
                        "threadId": cmd.key,
                        "proposalId": pending["proposalId"] if pending else "",
                        "decision": "reject",
                        "status": "BLOCKED",
                        "blocked": True,
                        "blockReason": block_reason,
                        "recipient": pending["recipient"] if pending else "",
                        "subject": pending["subject"] if pending else "",
                        "mode": pending["mode"] if pending else "unknown",
                        "executed": False,
                        "dispatch": None,
                        "reply": block_reason,
                        "usage": None,
                    }
                    if target_p and not superseded:
                        target_p["hitl"] = res
                    record(
                        s,
                        "HITL_BLOCKED",
                        block_reason,
                        target_p["old"] if target_p else None,
                        proposalId=res["proposalId"],
                        threadId=res["threadId"],
                        hitlMode=res["mode"],
                        executed=False,
                        usage=None,
                    )
                else:
                    if decision == "approve" and target_p and (target_p.get("hitl") or {}).get("allowSmtp"):
                        target_p["mailAttempted"] = True
                        record(
                            s,
                            "MAIL_ATTEMPT",
                            "HITL 승인 후 외부 발송 시도를 선기록했어요.",
                            target_p["old"],
                            proposalId=target_p["id"],
                            threadId=cmd.key,
                        )
                        save(s, expected_version)
                        expected_version = s["version"]
                    try:
                        res = resume_hitl_cancellation(
                            cmd.key,
                            decision,
                            note=cmd.reason,
                        )
                    except ValueError:
                        raise
                    except Exception:  # noqa: BLE001 - treat mid-flight SMTP/runtime failure as unknown delivery
                        discard_hitl_thread(cmd.key)
                        res = {
                            "threadId": cmd.key,
                            "proposalId": pending["proposalId"] if pending else "",
                            "decision": decision,
                            "status": "DELIVERY_UNKNOWN",
                            "recipient": pending["recipient"] if pending else "",
                            "subject": pending["subject"] if pending else "",
                            "mode": pending["mode"] if pending else "unknown",
                            "executed": False,
                            "dispatch": {"mode": "gmail_smtp_unknown"},
                            "reply": "",
                            "usage": None,
                        }
                    if decision == "approve" and (res.get("dispatch") or {}).get("mode") == "gmail_smtp_unknown":
                        unknown_msg = (
                            "발송 중 연결이 끊겼거나 결과를 확인할 수 없어요. "
                            "중복 방지를 위해 재발송을 차단했으니 Gmail 보낸편지함을 확인해 주세요."
                        )
                        res["status"] = "DELIVERY_UNKNOWN"
                        res["executed"] = False
                        res["reply"] = unknown_msg
                        p = next((item for item in s["proposals"] if item["id"] == res["proposalId"]), None) or target_p
                        if p:
                            p["hitl"] = res
                        record(
                            s,
                            "HITL_DELIVERY_UNKNOWN",
                            unknown_msg,
                            p["old"] if p else None,
                            proposalId=res["proposalId"],
                            threadId=cmd.key,
                            hitlMode=res["mode"],
                            executed=False,
                            dispatchMode="gmail_smtp_unknown",
                        )
                    else:
                        p = next((item for item in s["proposals"] if item["id"] == res["proposalId"]), None)
                        if p:
                            p["hitl"] = res
                            if res["executed"] and p["status"] == "CONFIRMED":
                                act(s, p["id"], "request")
                        is_sim = (res.get("dispatch") or {}).get("mode") == "simulated_outbox"
                        default_approve_msg = (
                            "사용자 승인 후 취소 초안을 모의 보관함에 저장했어요."
                            if is_sim
                            else "HITL 승인 후 취소 메일 발송을 완료했어요."
                        )
                        record(
                            s,
                            "HITL_APPROVED" if res["decision"] == "approve" else "HITL_REJECTED",
                            res["reply"] or (default_approve_msg if res["decision"] == "approve" else "HITL 거절로 외부 발송을 중단했어요."),
                            p["old"] if p else None,
                            proposalId=res["proposalId"],
                            threadId=res["threadId"],
                            hitlMode=res["mode"],
                            executed=res["executed"],
                            dispatch=res["dispatch"],
                            dispatchMode=(res.get("dispatch") or {}).get("mode"),
                            usage=res.get("usage"),
                        )
            case _:
                act(s, cmd.key, cmd.action, reason=cmd.reason, refund_amount=cmd.refund_amount)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return save(s, expected_version)


def require_integration_mode():
    if JUDGE:
        raise HTTPException(403, "심사용 장부는 외부 연동을 사용하지 않습니다.")


class CloudWatchToggle(BaseModel):
    enabled: bool


@app.get("/api/cloud-watch")
def cloud_watch_status():
    require_integration_mode()
    from services.github_actions import (
        get_cloud_watch_state,
        is_github_token_configured,
    )

    if not is_github_token_configured():
        return {"configured": False, "active": False, "state": "unconfigured"}
    try:
        active, state = get_cloud_watch_state()
        return {"configured": True, "active": active, "state": state}
    except Exception as exc:
        raise HTTPException(502, f"GitHub Actions 상태 조회 실패: {exc}") from exc


@app.post("/api/cloud-watch")
def cloud_watch_toggle(body: CloudWatchToggle):
    require_integration_mode()
    from services.github_actions import (
        is_github_token_configured,
        set_cloud_watch_enabled,
    )

    if not is_github_token_configured():
        raise HTTPException(400, "GITHUB_TOKEN이 .env에 설정되어 있지 않습니다.")
    try:
        set_cloud_watch_enabled(body.enabled)
        return {
            "configured": True,
            "active": body.enabled,
            "state": "active" if body.enabled else "disabled_manually",
        }
    except Exception as exc:
        raise HTTPException(502, f"GitHub Actions 변경 실패: {exc}") from exc


def log_delivery(proposal, sent):
    # Never resend SMTP when another dashboard update wins a version race.
    for _ in range(3):
        s = read()
        refresh_clock(s)
        if not any(p["id"] == proposal["id"] for p in s["proposals"]):
            return
        record(
            s,
            "MAIL_SENT" if sent else "MAIL_UNKNOWN",
            "Gmail이 발송 요청을 접수했어요. 판매처의 취소 확인을 기다리세요."
            if sent
            else "발송 결과 확인이 필요해요. 보낸편지함을 확인하세요.",
            proposal["old"],
            proposalId=proposal["id"],
        )
        try:
            save(s, s["version"])
            return
        except HTTPException as exc:
            if exc.status_code != 409:
                raise


class SendEmailRequest(BaseModel):
    to: str = ""
    subject: str = ""
    body: str = ""
    proposal_id: str = ""
    kind: str = "cancel"  # "cancel" | "alert"
    net_gain_krw: int = 0
    booking_url: str = "https://www.agoda.com/"


@app.post("/api/send-email")
def send_email_endpoint(req: SendEmailRequest):
    require_integration_mode()
    from services.email_service import (
        is_gmail_configured,
        send_proactive_alert_email,
        send_real_email,
    )

    if not is_gmail_configured():
        raise HTTPException(
            400, ".env에 GMAIL_USER와 GMAIL_APP_PASSWORD를 먼저 설정해 주세요."
        )
    try:
        target = (
            req.to.strip()
            or os.getenv("CANCEL_RECIPIENT_EMAIL", "").strip()
            or os.getenv("GMAIL_USER", "").strip()
        )
        if not re.fullmatch(r"[^@,;<>\s]+@[^@,;<>\s]+\.[^@,;<>\s]+", target) or any(
            c in req.subject for c in "\r\n"
        ):
            raise HTTPException(422, "수신 주소 한 개와 제목을 확인하세요.")
        if req.kind == "alert":
            res = send_proactive_alert_email(
                summary=req.subject or "RebookGuard 갈아타기 기회 포착",
                reasoning=req.body or "대시보드에서 조건을 확인하고 승인해 주세요.",
                net_gain_krw=req.net_gain_krw,
                booking_url=req.booking_url,
                recipient=target,
            )
        else:
            s = read()
            refresh_clock(s)
            proposal = next(
                (p for p in s["proposals"] if p["id"] == req.proposal_id), None
            )
            if (
                not proposal
                or proposal["status"] != "REQUESTED"
                or proposal.get("draft") != req.body
                or not req.to.strip()
                or req.kind != "cancel"
            ):
                raise HTTPException(409, "승인된 취소 초안과 수신 주소를 확인하세요.")
            if not proposal.get("receipt") or manual_session():
                raise HTTPException(
                    409,
                    "실제 발송은 신규 확정서를 직접 대조한 일반 장부에서만 가능해요.",
                )
            if not recheck(s, proposal):
                save(s, s["version"])
                raise HTTPException(409, "취소 비용 또는 예약 조건이 변경됐어요.")
            if proposal.get("mailAttempted"):
                raise HTTPException(
                    409, "이미 발송을 시도했어요. Gmail 보낸편지함을 확인해 주세요."
                )
            proposal["mailAttempted"] = True
            record(
                s,
                "MAIL_ATTEMPT",
                "승인한 취소 초안의 발송을 시도했어요.",
                proposal["old"],
                proposalId=proposal["id"],
            )
            save(s, s["version"])
            try:
                res = send_real_email(
                    to_addr=target,
                    subject=req.subject or "[RebookGuard] 예약 취소 요청",
                    body=req.body,
                )
            except Exception:
                log_delivery(proposal, False)
                raise
            log_delivery(proposal, bool(res.get("sent")))
        return {"ok": True, **res}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            502, "발송 결과를 확인할 수 없어요. Gmail 보낸편지함을 확인하세요."
        ) from exc


class EnvConfigRequest(BaseModel):
    google_api_key: str = ""
    gmail_user: str = ""
    gmail_app_password: str = ""
    github_token: str = ""


def _upsert_env_file(updates: dict[str, str]) -> None:
    if any(any(c in value for c in "\r\n\0") for value in updates.values()):
        raise HTTPException(422, "설정 값은 한 줄로 입력하세요.")
    env_path = ROOT / ".env"
    lines = (
        env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    )
    existing: dict[str, int] = {}
    for idx, line in enumerate(lines):
        if "=" in line and not line.strip().startswith("#"):
            k = line.split("=", 1)[0].strip()
            existing[k] = idx
    for k, v in updates.items():
        if not v:
            continue
        os.environ[k] = v
        entry = f"{k}={v}"
        if k in existing:
            lines[existing[k]] = entry
        else:
            lines.append(entry)
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@app.get("/api/env-config")
def get_env_config():
    require_integration_mode()
    from services.email_service import is_gmail_configured
    from services.github_actions import is_github_token_configured

    return {
        "google": configured(),
        "gmail": is_gmail_configured(),
        "github": is_github_token_configured(),
        "gmail_user": os.getenv("GMAIL_USER", ""),
    }


@app.post("/api/env-config")
def save_env_config(req: EnvConfigRequest):
    require_integration_mode()
    updates = {
        "GOOGLE_API_KEY": req.google_api_key.strip(),
        "GMAIL_USER": req.gmail_user.strip(),
        "GMAIL_APP_PASSWORD": req.gmail_app_password.strip().replace(" ", ""),
        "GITHUB_TOKEN": req.github_token.strip(),
    }
    _upsert_env_file(updates)
    if (
        updates["GOOGLE_API_KEY"]
        and configured()
        and not JUDGE
        and not os.getenv("PYTEST_CURRENT_TEST")
    ):
        s = read()
        if s.get("engine") != "live":
            s["engine"] = "live"
            save(s, s["version"])
    return get_env_config()


class HotelDiscoverRequest(BaseModel):
    booking_id: str = Field(min_length=1, max_length=100)
    priority: str | None = None
    min_rating: float | None = Field(default=None, ge=0, le=10)
    max_walk: int | None = Field(default=None, ge=0, le=180)


class HotelRecheckRequest(BaseModel):
    booking_id: str = Field(min_length=1, max_length=100)
    quote: Quote | None = None
    proposal_id: str | None = None
    simulate_change: bool = False


@app.post("/api/hotels/discover")
def discover_hotels(req: HotelDiscoverRequest):
    s = read()
    refresh_clock(s)
    old = next(
        (b for b in s["bookings"] if b["id"] == req.booking_id and b["kind"] == "hotel"),
        None,
    )
    if not old:
        raise HTTPException(404, "숙소 예약을 찾을 수 없어요.")
    return discover_hotel_quotes(
        old,
        s["profile"],
        s["now"],
        rejected=rejected_for(s, old),
        priority=req.priority,
        min_rating=req.min_rating,
        max_walk=req.max_walk,
    )


@app.post("/api/hotels/recheck")
def recheck_hotel(req: HotelRecheckRequest):
    s = read()
    refresh_clock(s)
    old = next(
        (b for b in s["bookings"] if b["id"] == req.booking_id and b["kind"] == "hotel"),
        None,
    )
    if not old:
        raise HTTPException(404, "숙소 예약을 찾을 수 없어요.")
    if req.proposal_id:
        proposal = next(
            (p for p in s["proposals"] if p["id"] == req.proposal_id), None
        )
        if not proposal or proposal["old"]["id"] != old["id"]:
            raise HTTPException(404, "변경 제안을 찾을 수 없어요.")
        result = recheck_proposal(s, proposal)
    elif req.quote:
        quote = req.quote.model_dump()
        reviewed = next((row for event in s["history"] if (event.get("original") or {}).get("id") == old["id"]
                         for row in event.get("rows", []) if row.get("quote") == quote), None)
        result = recheck_hotel_quote(
            old,
            quote,
            s["now"],
            reviewed_row=reviewed,
            profile=s["profile"],
            latest_offer=s.get("offers", {}).get(old["id"]),
            simulate_change=req.simulate_change,
        )
    else:
        raise HTTPException(422, "재확인할 견적 또는 제안 정보가 필요해요.")
    record(
        s,
        "PRICE_RECHECK",
        result["message"],
        old,
        vendor=result["vendor"],
        sourceUrl=result["sourceUrl"],
        previousTotal=result["previousTotal"],
        currentTotal=result["currentTotal"],
        netGain=result["netGain"],
        fee=result["fee"],
        decision=result["decision"],
        changed=result["changed"],
        checkedAt=result["checkedAt"],
    )
    save(s, s["version"])
    result["version"] = s["version"]
    return result


class MemoryUpdateRequest(BaseModel):
    action: str = "append"  # "append" | "replace" | "reset"
    rule: str = Field(default="", max_length=300)
    content: str = Field(default="", max_length=10000)


@app.get("/api/memory")
def get_memory():
    return {
        "memory": read_memory(),
        "rules": learned_rules(),
        "path": "/memory/AGENTS.md",
    }


@app.post("/api/memory")
def update_memory(req: MemoryUpdateRequest):
    if req.action == "reset":
        content = reset_memory()
    elif req.action == "replace":
        if not req.content.strip():
            raise HTTPException(422, "메모리 내용이 비어 있어요.")
        content = write_memory(req.content)
    else:
        if not req.rule.strip():
            raise HTTPException(422, "추가할 선호·금기 규칙을 입력하세요.")
        content = append_memory_rule(req.rule, source="사용자 직접 입력")
    return {
        "memory": content,
        "rules": learned_rules(),
        "path": "/memory/AGENTS.md",
    }


@app.get("/api/lab")
def lab():
    from evaluation.holdout import DIGEST
    records = ROOT / "evaluation" / "published"
    runs = {}
    for name in ("final", "first", "after", "local_after", "local_first"):
        path = records / (name + ".json")
        if path.exists():
            report = json.loads(path.read_text(encoding="utf8"))
            if report["digest"] != DIGEST or len(report["rows"]) != 40:
                raise HTTPException(409, "평가 기록의 버전을 확인하세요.")
            runs[name] = report
    checks = records / "integration.json"
    return {"runs": runs, "checks": json.loads(checks.read_text(encoding="utf8")) if checks.exists() else {}}


@app.post("/api/lab/replay/{case_id}")
def lab_replay(case_id: str):
    # The runner resets memory for every case. Never share the dashboard's workspace.
    import subprocess
    import sys
    from evaluation.holdout import cases
    if case_id not in {c["id"] for c in cases()}:
        raise HTTPException(404, "알 수 없는 시나리오")
    if not lab_lock.acquire(blocking=False):
        raise HTTPException(409, "앞선 재현이 끝난 후 다시 실행하세요.")
    try:
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "evaluation.holdout", "--case", case_id],
            check=False, cwd=ROOT, capture_output=True, timeout=35, encoding="utf8",
            env={**os.environ, "REBOOK_JUDGE": "1"},
        )
        if result.returncode:
            raise HTTPException(500, "격리 실행 실패")
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "재현 시간이 초과됐어요.")
    finally:
        lab_lock.release()


lab_lock = Lock()


@app.get("/review")
@app.get("/")
def index():
    page = DIST / "index.html"
    if not page.is_file():
        return HTMLResponse(
            "<!doctype html><meta charset='utf-8'><title>RebookGuard</title>"
            "<body style='font-family:system-ui;padding:32px;max-width:640px;margin:auto'>"
            "<h2>프론트엔드 빌드가 필요합니다</h2>"
            "<p>프로젝트 루트에서 아래 명령을 실행한 뒤 서버를 다시 시작해 주세요.</p>"
            "<pre style='background:#f3f6fa;padding:12px;border-radius:8px'>"
            "npm.cmd ci --prefix frontend\nnpm.cmd run build --prefix frontend\n"
            ".\\.venv\\Scripts\\python.exe app.py</pre></body>",
            status_code=503,
        )
    return FileResponse(page)


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST), name="web")
