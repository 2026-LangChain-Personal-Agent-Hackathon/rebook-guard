"""Score replay sequences. Expected labels are never sent to the agent."""

import argparse
import json
from time import perf_counter

from backend.domain import ROOT, seed
from backend.pipeline import act, change_profile, replay

CASES = [
    ("deal", "PROPOSE_SWITCH"),
    ("flight", "SILENCE"),
    ("breakfast", "SILENCE"),
    ("unknown", "HOLD"),
    ("deal duplicate", "SILENCE"),
    ("deal reject deal", "SILENCE"),
    ("small lower", "PROPOSE_SWITCH"),
    ("deal approve deadline", "DEADLINE"),
    ("deal approve expiry", "WITHDRAW_PROPOSAL"),
    ("deal increase", "SILENCE"),
    ("deal approve fail", "FAILED"),
    ("deal approve confirm request cancelled refund", "COMPLETED"),
    ("error", "HOLD"),
]


def run(mode):
    directory = ROOT / "local" / "evaluation" / mode
    directory.mkdir(parents=True, exist_ok=True)
    total = 0
    for i, (sequence, expected) in enumerate(CASES, 1):
        s = seed()
        s["engine"] = mode
        start = perf_counter()
        error = None
        try:
            for key in sequence.split():
                if key == "lower":
                    change_profile(s, dict(s["profile"], minimum=30000))
                elif key in {
                    "approve",
                    "reject",
                    "confirm",
                    "request",
                    "cancelled",
                    "refund",
                    "fail",
                }:
                    if not s["proposals"]:
                        raise ValueError("Required proposal was not created")
                    act(s, s["proposals"][0]["id"], key)
                else:
                    replay(s, key)
        except (ValueError, IndexError) as exc:
            error = type(exc).__name__
        actual = s["history"][0]["action"] if s["history"] else "NO_RESULT"
        passed = (
            error is None
            and actual == expected
            and (sequence == "error" or not any(h.get("error") for h in s["history"]))
        )
        if sequence == "deal increase":
            passed = (
                passed
                and bool(s["proposals"])
                and s["proposals"][0]["status"] == "WITHDRAWN"
            )
        total += passed
        print(sequence, actual, passed)
        report = {
            "sequence": sequence,
            "expected": expected,
            "actual": actual,
            "passed": passed,
            "error": error,
            "seconds": perf_counter() - start,
            "history": s["history"],
        }
        (directory / f"{i:02}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(f"{mode}: {total}/{len(CASES)}")
    return total == len(CASES)


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    raise SystemExit(0 if run("live" if parser.parse_args().live else "local") else 1)
