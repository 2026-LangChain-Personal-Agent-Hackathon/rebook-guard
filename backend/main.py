import json
import os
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


@app.get("/")
def index():
    return FileResponse(DIST / "index.html")


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST), name="web")
