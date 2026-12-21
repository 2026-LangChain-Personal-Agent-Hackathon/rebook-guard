from collections import Counter

import pytest
from fastapi.testclient import TestClient

from agent.workspace import read_memory
from backend import main
from backend.hotel_memory import verified_clear
from evaluation.holdout import cases, execute


def test_frozen_labels_and_first_failures_preserved():
    data = cases()
    assert len(set(c["id"] for c in data)) == len(data) == 40
    assert list(Counter(c["group"] for c in data).values()) == [5]*8
    reports = main.lab()["runs"]
    for name, report in reports.items():
        assert [r["id"] for r in report["rows"]] == [c["id"] for c in data]
        assert all(all(row[k] == value for k, value in c.items())
                   for c,row in zip(data,report["rows"],strict=True))
    assert sum(r["passed"] for r in reports["first"]["rows"]) == 34
    assert sum(r["passed"] for r in reports["local_first"]["rows"]) == 37


@pytest.mark.parametrize("case",cases(),ids=lambda c:c["id"])
def test_current_offline_scenarios(case):
    result = execute(case["input"],False)
    assert result["actual"] == case["expected"]
    if case["amount"] is not None:
        assert result["gain"] == case["amount"]


def test_workspace_and_ledger_not_changed_by_lab():
    client=TestClient(main.app)
    before = main.read()
    rules = read_memory()
    assert client.get("/api/lab").status_code == 200
    assert client.post("/api/lab/replay/unknown").status_code == 404
    replay = client.post("/api/lab/replay/RG28")
    assert replay.json()["actual"] == "SILENCE"
    assert main.read() == before and read_memory() == rules


@pytest.mark.parametrize("rule,source,ok",[
    ("6층 미만 객실은 거절","6층 객실",True),
    ("6층 미만 객실은 거절","5층 객실",False),
    ("6층 미만 객실은 거절","5층 또는 6층",False),
    ("6층 미만 객실은 거절","층 정보 미정",False),
    ("6층 미만 객실은 거절하고 소음도 싫어요","7층 객실 · 공사 중",False),
    ("엘리베이터 옆 객실은 거절","엘리베이터 반대편",True),
    ("엘리베이터 옆 객실은 거절","엘리베이터 옆",False),
    ("체크인 20시 이후 마감 선호","체크인 20시 마감",True),
    ("체크인 20시 이후 마감 선호","체크인 17시 마감",False),
])
def test_boundary_exemption_requires_unambiguous_evidence(rule,source,ok):
    assert verified_clear(rule, source) is ok


@pytest.mark.parametrize("line,decision,gain",[
    ("도착 시 의무 결제 · 1인당 매박 16,000원 별도","SILENCE",84000),
    ("현장 필수 비용 · 단가가 명시되지 않음","HOLD",None),
    ("체크인 시 희망자만 선택하는 식사 40,000원","PROPOSE_SWITCH",180000),
    ("취소 기한 이후 숙박비는 돌려드리지 않습니다.","PROPOSE_SWITCH",180000),
])
def test_terms_variants(line,decision,gain):
    result=execute({"clause":line},False)
    assert result["actual"]==decision
    assert result["gain"]==gain
