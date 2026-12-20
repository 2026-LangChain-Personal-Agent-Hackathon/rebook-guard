"""Recompute the shortlist from saved Gemini findings without network or DB access."""

import json
from html import escape
from pathlib import Path

from backend.alternatives import Search, rank
from backend.domain import ROOT
from evaluation.compare_hotels import assess, cases

RECORDS = ROOT / "evaluation/records"


def verify(name, order, extras):
    data = json.loads((RECORDS / f"{name}.json").read_text(encoding="utf8"))
    ctx = data["context"]
    search = Search.model_validate(data["search"])
    tools = {call["tool"]: call["result"] for call in data["trace"]}
    if tools["read_trip"] != ctx:
        raise ValueError("예약 입력 불일치")
    for q in search.quotes:
        for source in ("bill", "policy"):
            if tools[{"bill": "read_billing", "policy": "read_policies"}[source]][
                q.code + "." + source
            ] != getattr(q, source):
                raise ValueError("문서 입력 불일치")
        if tools["read_quotes"][q.code] != q.model_dump(exclude={"bill", "policy"}):
            raise ValueError("견적 입력 불일치")
    recalculated = rank(
        ctx["booking"], ctx["preferences"], ctx["now"], search, data["review"]
    )
    if assess(data, order, extras) != data["evaluation"]:
        raise ValueError("채점 결과 불일치")
    data["recordedEvaluation"] = data["evaluation"]
    data["recordedRows"] = data["rows"]
    data["recordedRanking"] = data["ranking"]
    data.update(recalculated)
    data["evaluation"] = assess(data, order, extras)
    return data


def section(data, label):
    evaluation = data["evaluation"]
    cards = []
    for row, score in zip(data["rows"], evaluation["scores"], strict=True):
        q = row["quote"]
        a = next(a for a in data["review"]["assessments"] if a["code"] == q["code"])
        gain = (
            f"{row['gain']:,}원 절약"
            if row["gain"] is not None
            else "추천 보류 또는 제외"
        )
        badge = "ok" if score["passed"] else "miss"
        fees = " · ".join(
            f"{f['charge']['amount']:,} × {f['count']} = {f['cost']:,}원 추가"
            for f in row["fees"]
        )
        cards.append(f"""<details class="{badge}"><summary>{q["code"]} · {escape(q["title"])}  /  {gain} <span>{score["actual"]} · 기대 {score["expected"]}</span></summary>
        <p>표시 {q["total"]:,}원 · 평점 {q["rating"]} · 도보 {q["walk"]}분 · {q["size"]}㎡</p>
        <dl><dt>광고</dt><dd>{escape(q["ad"])}</dd><dt>약관</dt><dd>{escape(q["policy"])}</dd><dt>결제</dt><dd>{escape(q["bill"])}</dd></dl>
        <p><b>Gemini</b> {escape(a["reason"])}</p><b>{fees}</b><p>{escape(row["reason"])}</p></details>""")
    original = sum(x["passed"] for x in data["recordedEvaluation"]["scores"])
    scores = sum(s["passed"] for s in evaluation["scores"])
    return f"""<section><h2>{label} · 저장 당시 {original}/4 · 현재 규칙 {scores}/4</h2><p>모델 추천 {escape(data["review"]["recommendation"])} / 서버 순위 {" → ".join(data["ranking"])}</p>
    {"".join(cards)}<details><summary>도구 호출과 원본 응답 및 재계산 결과</summary><pre>{escape(json.dumps(data, ensure_ascii=False, indent=2))}</pre></details></section>"""


def main():
    from backend.domain import seed

    labels = [
        "시연 견적",
        "여행자별 부과와 선택 비용",
        "기납부 비용과 일부 환급",
        "수정 후 새 약관",
    ]
    blocks = []
    for (name, search, order, extras), label in zip(
        cases(seed()["bookings"][0]), labels, strict=True
    ):
        data = verify(name, order, extras)
        if search.model_dump() != data["search"]:
            raise ValueError("평가 입력이 변경됐습니다.")
        print(
            name,
            sum(s["passed"] for s in data["evaluation"]["scores"]),
            "/ 4",
            data["ranking"],
        )
        blocks.append(section(data, label))
    html = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>RebookGuard · 숙소 비교 검증</title>
<style>body{margin:40px auto;padding:0 18px;max-width:880px;background:#f3f6fa;font:16px/1.65 system-ui;color:#192c4b}section{margin:20px 0;background:white;border-radius:20px;padding:22px}h1,h2{line-height:1.3}h2{font-size:21px}details{padding:12px 0;border-top:1px solid #dae2ed}summary{cursor:pointer;font-weight:650}span{display:block;color:#057a60;font-size:14px}.miss span{color:#b23917}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;max-height:460px;overflow:auto}dt{font-weight:650}dd{margin:0 0 6px}dl{background:#f0f5fc;padding:16px;border-radius:12px}</style>
<h1>RebookGuard · 숙소 비교 검증</h1><p>실제 Gemini 실행 기록 · 합성 견적 · 오프라인 열람</p><p>신주쿠 2인 3박, 기존 840,000원, 절약 목표 100,000원. 각 후보를 열면 원문 세 건과 판정 근거가 표시됩니다. 붉은 글자는 기대 결과와 다른 판정입니다. 처음 세 묶음은 개발·재검증용이고 마지막 네 후보는 프롬프트 수정 뒤 처음 평가했습니다.</p>"""
    Path(ROOT / "docs/HOTEL_REPLAY.html").write_text(
        html + "".join(blocks) + "</html>", encoding="utf8"
    )


if __name__ == "__main__":
    main()
