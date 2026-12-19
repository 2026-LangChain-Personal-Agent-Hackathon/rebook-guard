"""Compare complete synthetic runs without editing or merging any source reports."""

import argparse
import json
from statistics import median

from backend.domain import ROOT
from evaluation.run import CASES


def audit(local, live):
    def load(directory, number):
        filename = ROOT / "local/evaluation" / directory / f"{number:02}.json"
        return json.loads(filename.read_text(encoding="utf8"))

    rows = []
    duration = []
    errors = []
    differences = []
    retries = 0
    passed = 0
    cases = (
        CASES[:16] if (local, live) == ("upgrade-local", "verify-release") else CASES
    )
    for i, (sequence, _) in enumerate(cases, 1):
        baseline = load(local, i)
        run = load(live, i)
        assert baseline["sequence"] == run["sequence"] == sequence
        history = run["history"]
        calls = [t for entry in history for t in entry.get("trace", [])]
        retry_count = sum(t["tool"] == "retry" for t in calls)
        retries += retry_count
        passed += int(run["passed"])
        if sequence != "error":
            duration.append(run["seconds"])
        if not run["passed"]:
            errors.append(i)
        if [h["action"] for h in baseline["history"]] != [h["action"] for h in history]:
            differences.append(i)
        error = next((h["error"] for h in history if h.get("error")), run.get("error"))
        rows.append(
            f"| {i} | {sequence} | {baseline['actual']} | {run['actual']} | {'통과' if run['passed'] else '실패'} | {retry_count} | {error or '–'} | {run['seconds']:.1f} |"
        )
    return "\n".join(
        [
            f"실시간 평가 **{passed}/{len(cases)}**. 모델 검토 재시도 {retries}회. 의도적 장애를 제외한 시나리오 소요 시간 중앙값 {median(duration):.1f}초, 최대 {max(duration):.1f}초. 시나리오 사이 대기는 제외했다.",
            "",
            f"실패 번호 {errors or '없음'}. 로컬과 행동 이력이 달랐던 번호 {differences or '없음'}. 차이 자체가 개선을 뜻하지 않는다.",
            "",
            "| 번호 | 입력 순서 | 로컬 | 실시간 | 판정 | 재시도 | 예외 | 초 |",
            "|---:|---|---|---|---|---:|---|---:|",
            *rows,
            "",
            "13번은 의도적으로 TimeoutError를 발생시킨 보호 동작이다. 14번은 로컬에서 보류, 실시간에서 추가 비용을 포함한 75,000원 절약과 알림 생략을 기대한다. 다른 사례는 대부분 최종 상태 위주이며 도구 호출 수 자체를 정답률로 환산하지 않는다.",
        ]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("local")
    parser.add_argument("live")
    args = parser.parse_args()
    print(audit(args.local, args.live))
