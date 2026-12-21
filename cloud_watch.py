"""Hourly watcher with an encrypted, per-account checkpoint for ephemeral runners."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet

from agent.workspace import read_memory, write_memory
from backend import main
from backend.domain import Preferences, seed
from watcher import run_once


def _load_env_profile() -> dict | None:
    raw = os.getenv("REBOOK_PROFILE_JSON", "").strip()
    if not raw:
        return None
    return Preferences.model_validate(json.loads(raw)).model_dump(mode="json")


def local_preferences():
    from backend.alternatives import rejected_for
    local = main.read()
    monitor = local.get("monitor") or {}
    ids = set(monitor.get("bookingIds", [])) if monitor.get("active") and monitor.get("mode") == "live" else set()
    bookings = [{k: v for k, v in b.items() if k not in ("raw_email", "manageUrl")} for b in local["bookings"] if b["id"] in ids]
    return {"account": os.environ["GMAIL_USER"].strip().casefold(),
            "profile": local["profile"], "memory": read_memory(),
            "bookings": bookings, "rejected": sorted({key for b in bookings for key in rejected_for(local, b)})}


def apply_preferences(state, prefs, account):
    if prefs["account"] != account:
        raise RuntimeError("Cloud preferences belong to another account")
    state["profile"] = Preferences.model_validate(prefs["profile"]).model_dump(mode="json")
    state["bookings"] = prefs["bookings"]
    state["rejected"] = prefs["rejected"]
    state["watchIds"] = [b["id"] for b in prefs["bookings"]]
    state["proposals"] = [p for p in state.get("proposals", [])
                          if p["old"] in state["bookings"] and p.get("key") not in state["rejected"]]


def publish_preferences(prefs):
    """Explicit opt-in CLI only. Publish encrypted scope, never the full checkpoint."""
    import requests
    from services.github_actions import REPO, _headers, is_github_token_configured
    if not is_github_token_configured():
        raise RuntimeError("GITHUB_TOKEN is required")
    encrypted = Fernet(os.environ["REBOOK_STATE_KEY"].encode()).encrypt(json.dumps(prefs, ensure_ascii=False).encode()).decode()
    if len(encrypted) > 48000:
        raise ValueError("Encrypted preferences exceed Actions variable size")
    url = f"https://api.github.com/repos/{REPO}/actions/variables"
    data = {"name": "REBOOK_SCOPE_ENC", "value": encrypted}
    response = requests.patch(url + "/REBOOK_SCOPE_ENC", headers=_headers(), json=data, timeout=15)
    if response.status_code == 404:
        response = requests.post(url, headers=_headers(), json=data, timeout=15)
    response.raise_for_status()


def sync_loop():
    from time import sleep
    previous = None
    while True:
        current = local_preferences()
        if current != previous:
            publish_preferences(current)
            previous = current
        sleep(60)


def sync_local_to_checkpoint(checkpoint: Path) -> Path:
    """Encrypt local profile and AGENTS.md into the cloud checkpoint without committing plaintext."""
    cipher = Fernet(os.environ["REBOOK_STATE_KEY"].encode())
    account = os.environ["GMAIL_USER"].strip().casefold()
    prefs = local_preferences()
    local_memory = prefs["memory"]
    if checkpoint.exists():
        snapshot = json.loads(cipher.decrypt(checkpoint.read_bytes()))
        if snapshot["account"] != account:
            raise RuntimeError("Cloud state belongs to another account")
        state = snapshot["state"]
    else:
        state = seed()
        state.update(bookings=[], engine="live", clock="real")
    apply_preferences(state, prefs, account)
    snapshot = {"account": account, "state": state, "memory": local_memory}
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    temp = checkpoint.with_suffix(".tmp")
    temp.write_bytes(cipher.encrypt(json.dumps(snapshot, ensure_ascii=False).encode()))
    temp.replace(checkpoint)
    return checkpoint


def run(checkpoint: Path, *, notify=False):
    cipher = Fernet(os.environ["REBOOK_STATE_KEY"].encode())
    account = os.environ["GMAIL_USER"].strip().casefold()
    memory_text = os.getenv("REBOOK_MEMORY_MD", "").strip() or None
    env_profile = _load_env_profile()
    if checkpoint.exists():
        snapshot = json.loads(cipher.decrypt(checkpoint.read_bytes()))
        if snapshot["account"] != account:
            raise RuntimeError("Cloud state belongs to another account")
        state = snapshot["state"]
        if memory_text is None:
            memory_text = snapshot.get("memory")
    else:
        state = seed()
        state.update(bookings=[], engine="live", clock="real")
    if env_profile is not None:
        state["profile"] = env_profile
    encrypted = os.getenv("REBOOK_SCOPE_ENC", "").strip()
    if encrypted:
        prefs = json.loads(cipher.decrypt(encrypted.encode()))
        apply_preferences(state, prefs, account)
        memory_text = prefs["memory"]
    elif os.getenv("REBOOK_REQUIRE_SCOPE") == "1":
        raise RuntimeError("Missing encrypted booking scope")
    previous = main.DB
    previous_workspace = os.environ.get("REBOOK_WORKSPACE")
    try:
        with TemporaryDirectory() as folder:
            main.DB = Path(folder) / "watch.sqlite"
            os.environ["REBOOK_WORKSPACE"] = str(Path(folder) / "workspace")
            if memory_text:
                write_memory(memory_text)
            main.save(state, 0)
            run_once(notify=notify)
            snapshot = {
                "account": account,
                "state": main.read(),
                "memory": read_memory(),
            }
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            temp = checkpoint.with_suffix(".tmp")
            temp.write_bytes(
                cipher.encrypt(json.dumps(snapshot, ensure_ascii=False).encode())
            )
            temp.replace(checkpoint)
    finally:
        main.DB = previous
        if previous_workspace is None:
            os.environ.pop("REBOOK_WORKSPACE", None)
        else:
            os.environ["REBOOK_WORKSPACE"] = previous_workspace


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sync-local",
        action="store_true",
        help="Export local profile and AGENTS.md into encrypted cloud checkpoint",
    )
    parser.add_argument("--publish-changes", action="store_true", help="Continuously publish encrypted local preferences to GitHub Actions")
    args = parser.parse_args()
    target = Path("local/cloud/state.enc")
    if args.publish_changes:
        sync_loop()
    elif args.sync_local:
        sync_local_to_checkpoint(target)
    else:
        run(target, notify=os.getenv("REBOOK_NOTIFY") == "true")
