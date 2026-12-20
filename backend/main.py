import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from .alternatives import Search, example, review_hotels, select_hotel
from .domain import ROOT, Preferences, Reservation, seed
from .pipeline import (
    act,
    ceiling,
    change_profile,
    evaluate,
    initial,
    recovery,
    refresh_clock,
    replay,
)

load_dotenv(ROOT / ".env")
DB = Path(os.getenv("REBOOK_DB", ROOT / "local" / "rebook.sqlite"))
DIST = ROOT / "frontend" / "dist"
app = FastAPI(title="RebookGuard", version="2.0")


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=10)
    db.execute(
        "CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY, rev INTEGER, payload TEXT)"
    )
    if not db.execute("SELECT 1 FROM sessions").fetchone():
        with db:
            db.execute(
                "INSERT OR IGNORE INTO sessions VALUES (1,0,?)",
                (json.dumps(initial(), ensure_ascii=False),),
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
    key = os.getenv("GOOGLE_API_KEY", "").strip()
    return bool(key) and not key.lower().startswith("your_")


def view(s):
    refresh_clock(s)
    for p in s["proposals"]:
        if p["status"] in {"PROPOSED", "APPROVED", "CONFIRMED"}:
            p["ceiling"] = ceiling(p["old"], p["fee"], s["profile"])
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
    } | {"liveAvailable": configured()}


@app.get("/api/dashboard")
def dashboard():
    return view(read())


@app.get("/api/hotel-example")
def hotel_example():
    return example(seed()["bookings"][0])


class Command(BaseModel):
    search: Search | None = None
    mode: str = ""
    version: int
    action: str
    key: str = ""
    profile: Preferences | None = None
    booking: Reservation | None = None


@app.post("/api/commands")
def command(cmd: Command):
    s = read()
    if cmd.version != s["version"]:
        raise HTTPException(
            409, "예약 정보가 변경됐어요. 최신 상태에서 다시 시도하세요."
        )
    refresh_clock(s)
    try:
        match cmd.action:
            case "compare_hotels":
                review_hotels(s, cmd.key, cmd.search, cmd.mode)
            case "select_hotel":
                select_hotel(s, cmd.key)
            case "reset":
                s = initial()
            case "clear":
                s = seed() | {"engine": s["engine"]}
            case "replay":
                if s.get("clock") == "real":
                    raise ValueError(
                        "실제 메일 동기화 중에는 데모 시계를 사용할 수 없어요."
                    )
                replay(s, cmd.key)
            case "profile" if cmd.profile:
                change_profile(s, cmd.profile.model_dump())
            case "engine" if cmd.key in ("local", "live"):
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
            case _:
                act(s, cmd.key, cmd.action)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return save(s, cmd.version)


class CloudWatchToggle(BaseModel):
    enabled: bool


@app.get("/api/cloud-watch")
def cloud_watch_status():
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
            from .domain import compare

            current = compare(
                proposal["old"],
                proposal["offer"],
                s["profile"],
                s["now"],
                alternative=proposal.get("alternative", False),
            )
            if (
                current["decision"] != "PROPOSE_SWITCH"
                or current["gain"] != proposal["gain"]
            ):
                raise HTTPException(409, "취소 비용 또는 예약 조건이 변경됐어요.")
            if proposal.get("mailAttempted"):
                raise HTTPException(
                    409, "이미 발송을 시도했어요. Gmail 보낸편지함을 확인해 주세요."
                )
            proposal["mailAttempted"] = True
            save(s, s["version"])
            res = send_real_email(
                to_addr=target,
                subject=req.subject or "[RebookGuard] 예약 취소 요청",
                body=req.body,
            )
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
    updates = {
        "GOOGLE_API_KEY": req.google_api_key.strip(),
        "GMAIL_USER": req.gmail_user.strip(),
        "GMAIL_APP_PASSWORD": req.gmail_app_password.strip().replace(" ", ""),
        "GITHUB_TOKEN": req.github_token.strip(),
    }
    _upsert_env_file(updates)
    return get_env_config()


@app.get("/")
def index():
    return FileResponse(DIST / "index.html")


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST), name="web")
