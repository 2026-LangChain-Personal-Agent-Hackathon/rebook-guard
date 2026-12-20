from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from backend import mail, main, pipeline
from backend.domain import sample_offer, seed
from backend.followup import confirm_receipt, open_inquiry, preview_profile, resolve_fee
from evaluation.journey import exercise


def test_all_seller_response_paths():
    paths = exercise(False)
    assert len(paths) == 6
    assert paths[0]["timeline"][0]["inquiry"]["acceptsTotal"]
    assert paths[1]["timeline"][-1]["previousProfile"]["minimum"] == 100000
    assert paths[-1]["timeline"][-1]["refund"] == 840000


def test_clarification_cannot_override_fees_or_conflicts():
    s = seed()
    conflict = pipeline.replay(s, "conflict")
    assert not conflict["inquiry"]["acceptsTotal"]
    with pytest.raises(ValueError):
        resolve_fee(s, conflict["id"], 1000)
    old = pipeline.replay(s, "unclear")
    pipeline.replay(s, "deal")
    with pytest.raises(ValueError):
        resolve_fee(s, old["id"], 1000)
    assert s["proposals"][0]["status"] == "PROPOSED"


def test_retry_after_review_error(monkeypatch):
    s = seed()
    pending = pipeline.replay(s, "unclear")
    s["engine"] = "live"

    def unavailable(*args):
        raise TimeoutError()

    monkeypatch.setattr(pipeline, "review", unavailable)
    result = resolve_fee(s, pending["id"], 20000)
    assert result["error"] == "TimeoutError" and open_inquiry(s) == pending
    assert not s["proposals"]


def test_profile_preview_matches_change_and_is_read_only(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "state.sqlite")
    client = TestClient(main.app)
    s = seed()
    h = pipeline.replay(s, "unclear")
    main.save(s, 0)
    body = {
        "action": "resolve_fee",
        "key": h["id"],
        "version": 1,
        "confirmed_fee": 90000,
    }
    assert client.post("/api/commands", json=body).status_code == 200
    assert client.post("/api/commands", json=body).status_code == 409
    before = main.read()
    profile = dict(s["profile"], minimum=50000)
    row = client.post("/api/profile-preview", json=profile).json()["rows"][0]
    assert (row["before"], row["after"]) == ("SILENCE", "PROPOSE_SWITCH")
    assert main.read() == before
    pipeline.change_profile(before, profile)
    assert row["after"] == before["history"][0]["action"]
    assert before["history"][0]["previousDecisionId"] == before["history"][1]["id"]
    assert not preview_profile(before, profile)


def test_correction_disables_prepared_cancellation_and_withdraws_draft():
    s = pipeline.initial()
    p = s["proposals"][0]
    pipeline.act(s, p["id"], "approve")
    confirm_receipt(
        s, p["id"], main.Receipt(number="NEW-RECEIPT", total=660000, terms_checked=True)
    )
    pipeline.act(s, p["id"], "request")
    assert p["draft"]
    mail.route_offer(
        s, p["old"], dict(p["offer"], total=810000), "correction", 100, True
    )
    assert p["status"] == "ON_HOLD" and "draft" not in p
    assert "NEW-RECEIPT" in pipeline.recovery(s, p)["draft"]
    with pytest.raises(ValueError):
        pipeline.act(s, p["id"], "cancelled")


def test_user_must_confirm_correct_number_and_terms():
    s = pipeline.initial()
    p = s["proposals"][0]
    pipeline.act(s, p["id"], "approve")
    for number, checked in [(p["old"]["id"], True), ("new", False), (" ", True)]:
        with pytest.raises(ValueError):
            confirm_receipt(
                s,
                p["id"],
                main.Receipt(number=number, total=660000, terms_checked=checked),
            )
    assert p["status"] == "APPROVED" and "receipt" not in p


def test_different_mail_subject_is_not_a_new_deal():
    s = seed()
    s["profile"]["minimum"] = 50000
    pipeline.replay(s, "onsite")
    p = s["proposals"][0]
    pipeline.act(s, p["id"], "reject")
    again = sample_offer("onsite")
    again["source"] = "새 제목입니다.\\n" + again["source"]
    result = pipeline.evaluate(s, p["old"]["id"], again)
    assert result["action"] == "SILENCE" and result["proposalId"] == p["id"]
    assert len(s["proposals"]) == 1


def test_completed_booking_not_resurrected_by_forwarded_confirmation(monkeypatch):
    s = pipeline.initial()
    p = s["proposals"][0]
    for action in ("approve", "confirm", "request", "cancelled", "refund"):
        pipeline.act(s, p["id"], action)
    before = deepcopy(s["bookings"])
    monkeypatch.setattr(
        mail,
        "fetch_gmail_booking_confirmations",
        lambda: [{"subject": "forward", "body": "confirmation"}],
    )
    monkeypatch.setattr(mail, "fetch_gmail_price_alerts", list)
    monkeypatch.setattr(mail, "extract", lambda _: dict(p["old"]))
    mail.sync_mail(s)
    assert s["bookings"] == before
    assert s["history"][0]["action"] == "SILENCE"


def test_unrelated_mail_does_not_replace_personalization_input():
    s = pipeline.initial()
    p = s["proposals"][0]
    pipeline.replay(s, "unknown")
    pipeline.change_profile(s, dict(s["profile"], payment_limit=500000))
    pipeline.change_profile(s, dict(s["profile"], payment_limit=700000))
    assert pipeline.active(s, p["old"]["id"])["gain"] == 180000


def test_reject_manual_stage_out_of_order(monkeypatch):
    s = seed()
    s["engine"] = "live"
    monkeypatch.setattr(
        main,
        "manual_session",
        lambda: {"booking_id": s["bookings"][0]["id"], "labels": {"4": "test"}},
    )
    monkeypatch.setattr(main, "configured", lambda: True)
    monkeypatch.setattr(
        mail,
        "sync_mail",
        lambda *args, **kwargs: pytest.fail("Should not access Gmail"),
    )
    s["manualStages"] = ["1", "2", "3"]
    with pytest.raises(ValueError):
        main.sync_manual_stage(s, "4")


@pytest.mark.parametrize(
    ("limit", "winner"), [(700000, "B"), (799999, "B"), (800000, "A"), (None, "A")]
)
def test_deposit_changes_cash_needed_but_not_gain(limit, winner):
    from backend.alternatives import deposit_example, review_hotels, select_hotel

    state = seed()
    state["profile"]["payment_limit"] = limit
    old = state["bookings"][0]
    review_hotels(state, old["id"], deposit_example(old), "archive")
    report = state["history"][0]
    a, b, c, d = report["rows"]
    assert report["ranking"][0] == winner
    assert report["limitChanges"] == [{"required": 800000, "below": "B", "at": "A"}]
    assert a["required"] == 800000 and a["gain"] == 220000 and a["offer"]["extra"] == 0
    assert b["gain"] == 165000 and c["decision"] == "HOLD"
    assert d["gain"] == 130000
    assert "check_deposits" in {t["tool"] for t in report["trace"]}
    select_hotel(state, state["comparison"])
    p = state["proposals"][0]
    assert p["offer"]["id"] == "quote-" + winner
    if limit == 800000:
        assert p["ceiling"] == 620000
        pipeline.change_profile(state, dict(state["profile"], payment_limit=799999))
        assert p["status"] == "WITHDRAWN"


@pytest.mark.parametrize(
    "clause",
    [
        "숙박 전체 보증금 100,000원 별도. 보증금은 일부 반환합니다.",
        "숙박 전체 보증금 100,000원 별도. 보증금은 전액 반환되지 않습니다.",
        "숙박 전체 보증금 100,000원 별도. 보증금은 전액 반환되지 않을 수 있습니다.",
        "보증금 100,000원 별도, 전액 반환.",
        "숙박 전체 보증금 별도. 보증금은 전액 반환합니다.",
        "예약당 보증금 100,000원 별도, 추가 보증금 10,000원 전액 반환.",
    ],
)
def test_ambiguous_or_conditional_deposit_blocks_proposals(clause):
    s = seed()
    offer = sample_offer("deal")
    offer["source"] += "\\n" + clause
    assert pipeline.evaluate(s, s["bookings"][0]["id"], offer)["action"] == "HOLD"
    assert not s["proposals"]


def test_mail_hold_over_limit_and_reconsider():
    s = seed()
    s["profile"]["payment_limit"] = 700000
    offer = sample_offer("deal")
    offer["source"] += "\\n예약당 보증금 100,000원 별도 가승인, 퇴실 시 전액 반환."
    event = pipeline.evaluate(s, s["bookings"][0]["id"], offer)
    assert event["action"] == "HOLD" and event["gain"] == 180000
    pipeline.change_profile(s, dict(s["profile"], payment_limit=760000))
    assert (
        s["proposals"][0]["gain"] == 180000 and s["proposals"][0]["ceiling"] == 660000
    )


@pytest.mark.parametrize(
    ("note", "decision"),
    [
        ("단, 객실 파손 시 일부 차감합니다.", "HOLD"),
        ("다만 객실 점검 결과에 따라 반환되지 않을 수 있습니다.", "HOLD"),
        ("퇴실 시 청소비를 공제할 수 있습니다.", "HOLD"),
        ("반환 예정일은 영업일 3일 이내입니다.", "PROPOSE_SWITCH"),
    ],
)
def test_deposit_exception_in_separate_clause(note, decision):
    s = seed()
    offer = sample_offer("deal")
    offer["source"] += (
        "\n예약당 보증금 100,000원 별도 가승인, 퇴실 시 전액 반환. " + note
    )
    result = pipeline.evaluate(s, s["bookings"][0]["id"], offer)
    assert result["action"] == decision
    if decision == "HOLD":
        assert not result["inquiry"]["acceptsTotal"] and not s["proposals"]


def test_judge_session_cannot_access_external_integrations(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "judge.sqlite")
    monkeypatch.setattr(main, "JUDGE", True)
    monkeypatch.setenv("GOOGLE_API_KEY", "ignored-in-review")
    client = TestClient(main.app)
    data = client.get("/api/dashboard").json()
    assert data["judge"] and data["engine"] == "local"
    assert not data["liveAvailable"] and not data["manualGmail"]
    for path in ("env-config", "cloud-watch"):
        assert client.get("/api/" + path).status_code == 403
    for path, body in [
        ("env-config", {"google_api_key": "must-not-be-saved"}),
        ("cloud-watch", {"enabled": True}),
        ("send-email", {"kind": "alert"}),
    ]:
        assert client.post("/api/" + path, json=body).status_code == 403
    for action, key in [
        ("engine", "live"),
        ("manual_gmail", "1"),
        ("manual_reset", ""),
    ]:
        resp = client.post(
            "/api/commands",
            json={"version": data["version"], "action": action, "key": key},
        )
        assert resp.status_code == 422
    assert client.get("/api/dashboard").json()["version"] == data["version"]


def test_disputed_recommendation_cannot_be_selected():
    from backend.alternatives import exception_example, review_hotels, select_hotel

    s = seed()
    old = s["bookings"][0]
    s["profile"]["payment_limit"] = 700000
    review_hotels(s, old["id"], exception_example(old), "archive")
    report = s["history"][0]
    assert report["review"]["recommendation"] == "C"
    assert report["reviewedLimit"] == report["appliedLimit"] == 700000
    assert report["ranking"] == ["B"] and report["rows"][2]["decision"] == "HOLD"
    select_hotel(s, s["comparison"])
    assert s["proposals"][0]["offer"]["id"] == "quote-B"
