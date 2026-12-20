"""Hourly watcher with an encrypted, per-account checkpoint for ephemeral runners."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet

from backend import main
from backend.domain import seed
from watcher import run_once


def run(checkpoint: Path, *, notify=False):
    cipher = Fernet(os.environ["REBOOK_STATE_KEY"].encode())
    account = os.environ["GMAIL_USER"].strip().casefold()
    if checkpoint.exists():
        snapshot = json.loads(cipher.decrypt(checkpoint.read_bytes()))
        if snapshot["account"] != account:
            raise RuntimeError("Cloud state belongs to another account")
        state = snapshot["state"]
    else:
        state = seed()
        state.update(bookings=[], engine="live", clock="real")
    previous = main.DB
    try:
        with TemporaryDirectory() as folder:
            main.DB = Path(folder) / "watch.sqlite"
            main.save(state, 0)
            run_once(notify=notify)
            snapshot = {"account": account, "state": main.read()}
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            temp = checkpoint.with_suffix(".tmp")
            temp.write_bytes(cipher.encrypt(json.dumps(snapshot).encode()))
            temp.replace(checkpoint)
    finally:
        main.DB = previous


if __name__ == "__main__":
    run(Path("local/cloud/state.enc"), notify=os.getenv("REBOOK_NOTIFY") == "true")
