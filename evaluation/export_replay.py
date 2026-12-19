"""Bundle synthetic benchmark traces only. Never export Gmail or the user's database."""

import json

from backend.domain import ROOT
from evaluation.run import CASES


def export(directory):
    runs = []
    for number, label in [
        (14, "1인 조식 약관"),
        (1, "18만 원 절약"),
        (4, "세금 정보 누락"),
        (15, "일시 결제 한도"),
        (7, "최소 절약액 변경"),
        (2, "항공 취소 비용"),
    ]:
        source = directory
        if directory == "curated":
            source = {
                14: "meal-structured",
                7: "upgrade-focused",
                15: "upgrade-focused",
            }.get(number, "upgrade-final")
        path = ROOT / "local/evaluation" / source / f"{number:02}.json"
        report = json.loads(path.read_text(encoding="utf8"))
        assert report["sequence"] == CASES[number - 1][0] and report["passed"]
        entry = report["history"][0]
        assert (
            entry["engine"] == "live"
            and entry["trace"]
            and entry["bookingId"] in {"AGD-2026-88412", "TRP-2026-55190"}
        )
        runs.append(
            dict(entry, scenario=label, captureFile=path.relative_to(ROOT).as_posix())
        )
    target = ROOT / "frontend/public/captures.json"
    target.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    import sys

    export(sys.argv[1])
