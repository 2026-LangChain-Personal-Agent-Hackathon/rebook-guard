"""Local React + FastAPI entry point."""

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--judge",
        action="store_true",
        help="Start a fresh offline review session on port 8767",
    )
    args = parser.parse_args()
    if args.judge:
        with TemporaryDirectory(prefix="rebook-judge-") as folder:
            os.environ["REBOOK_DB"] = str(Path(folder) / "judge.sqlite")
            os.environ["REBOOK_WORKSPACE"] = str(Path(folder) / "workspace")
            os.environ["REBOOK_JUDGE"] = "1"
            uvicorn.run("backend.main:app", host="127.0.0.1", port=8767)
    else:
        uvicorn.run("backend.main:app", host="127.0.0.1", port=8765)
