"""Cross-check real Gmail, watcher persistence, and the dashboard approval API."""

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend import main
from backend.domain import ROOT, seed
from watcher import run_once


def run(report_path):
    previous = json.loads(report_path.read_text(encoding="utf-8"))
    mailbox = previous["mailbox"]
    booking_id = next(
        entry["bookingId"]
        for entry in previous["history"]
        if entry["action"] == "REGISTERED"
    )
    os.environ["GMAIL_MAILBOX"] = mailbox
    directory = ROOT / "local" / "evaluation" / "gmail"
    main.DB = directory / (mailbox + "-api-" + uuid4().hex[:8] + ".sqlite")
    state = seed()
    state["bookings"] = []
    state["engine"] = "live"
    main.save(state, 0)

    checks = {}
    try:
        run_once()
        with TestClient(main.app) as client:
            response = client.get("/api/dashboard")
            response.raise_for_status()
            snapshot = response.json()
            checks["watcher_persisted_booking"] = any(
                item["id"] == booking_id for item in snapshot["bookings"]
            )
            checks["dashboard_proposal"] = len(snapshot["proposals"]) == 1
            assert all(checks.values()), "Watcher did not persist the expected proposal"
            proposal = snapshot["proposals"][0]
            checks["actual_id_and_amount"] = (
                proposal["old"]["id"] == booking_id
                and proposal["offer"]["total"] == 660000
                and proposal["gain"] == 180000
            )
            for action in ("approve", "confirm", "request", "cancelled", "refund"):
                response = client.post(
                    "/api/commands",
                    json={
                        "action": action,
                        "key": proposal["id"],
                        "version": snapshot["version"],
                    },
                )
                response.raise_for_status()
                snapshot = response.json()
            checks["api_completion"] = snapshot["proposals"][0]["status"] == "COMPLETED"
            checks["cancel_draft_target"] = (
                booking_id in snapshot["proposals"][0]["draft"]
            )
            checks["final_booking_price"] = snapshot["bookings"][0]["total"] == 660000
            run_once()
            latest = client.get("/api/dashboard").json()
            checks["repeat_mail_no_new_proposal"] = len(latest["proposals"]) == 1
            assert all(checks.values()), "One or more API checks failed"
    finally:
        target = main.DB.with_suffix(".json")
        target.write_text(
            json.dumps(
                {"mailbox": mailbox, "checks": checks, "state": main.read()},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(json.dumps(checks, ensure_ascii=False))
        print("Report:", target.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    run(parser.parse_args().report)
