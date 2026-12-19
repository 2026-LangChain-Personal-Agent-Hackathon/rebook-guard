"""Score replay sequences. Expected labels are never sent to the agent."""

import argparse
import json
from time import perf_counter, sleep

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
    ("partial", "SILENCE"),
    ("limit deal", "HOLD"),
    ("deal approve confirm expiry resolve_new_cancelled", "RECOVERED"),
    ("onsite", "SILENCE"),
    ("conflict", "HOLD"),
    ("unclear", "HOLD"),
]


def run(mode, selected=None, pause=0, directory=None):
    directory = directory or ROOT / "local" / "evaluation" / mode
    directory.mkdir(parents=True, exist_ok=True)
    total = 0
    executed = 0
    for i, (sequence, expected) in enumerate(CASES, 1):
        if selected and i not in selected:
            continue
        if executed and pause:
            sleep(pause)
        executed += 1
        s = seed()
        s["engine"] = mode
        start = perf_counter()
        error = None
        try:
            for key in sequence.split():
                if key == "limit":
                    change_profile(s, dict(s["profile"], payment_limit=500000))
                elif key == "lower":
                    change_profile(s, dict(s["profile"], minimum=30000))
                elif key in {
                    "resolve_new_cancelled",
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
        if sequence == "partial" and mode == "local":
            expected = "HOLD"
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
        if sequence == "partial" and mode == "live":
            event = s["history"][0]
            passed = (
                passed
                and event.get("gain") == 75000
                and any(t["tool"] == "price_breakfast" for t in event.get("trace", []))
            )
        if sequence in {"onsite", "conflict", "unclear"}:
            h = s["history"][0]
            passed = (
                passed
                and bool(h.get("terms"))
                and not s["proposals"]
                and h.get("gain") == (90000 if sequence == "onsite" else None)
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
    print(f"{mode}: {total}/{executed}")
    return total == executed


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument(
        "--cases", nargs="+", type=int, choices=range(1, len(CASES) + 1)
    )
    parser.add_argument("--pause", type=float, default=0)
    parser.add_argument("--output", type=type(ROOT))
    args = parser.parse_args()
    raise SystemExit(
        0
        if run("live" if args.live else "local", args.cases, args.pause, args.output)
        else 1
    )
