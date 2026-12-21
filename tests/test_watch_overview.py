from backend import mail
from backend.domain import seed, record
from backend.pipeline import initial, replay, act
from backend.onboarding import watch_summary, run_monitor


def test_only_offer_decisions_count():
    s=initial()
    summary=watch_summary(s)
    assert summary["total"]==5
    assert {key:len(ids) for key,ids in summary["groups"].items()}=={"HOLD":1,"SILENCE":3,"PROPOSE_SWITCH":1}
    replay(s,"duplicate")
    duplicate=s["history"][0]["id"]
    act(s,s["proposals"][0]["id"],"reject")
    replay(s,"deal")
    repeat=s["history"][0]["id"]
    assert watch_summary(s)["details"]["repeat"]==[repeat,duplicate]
    assert watch_summary(s)["total"]==7
    record(s,"HOLD","취소 확인 대기",s["bookings"][0],proposalId="p")
    record(s,"ALERT_SENT","발송")
    assert watch_summary(s)["total"]==7


def test_monitor_isolates_price_judgments_across_sessions():
    s=initial()
    s["monitor"]=dict(active=True,mode="demo",bookingIds=[s["bookings"][0]["id"]])
    assert watch_summary(s)["total"]==0
    run_monitor(s)
    assert watch_summary(s)["total"]==1
    replay(s,"small")
    assert watch_summary(s)["total"]==1
    assert s["monitor"]["checks"]==1
    s["monitor"]=dict(active=True,mode="demo",bookingIds=[s["bookings"][1]["id"]])
    run_monitor(s)
    assert watch_summary(s)["total"]==0


def test_retry_same_message_and_latest_recovery(monkeypatch):
    s=seed()
    s["monitor"]=dict(active=True,mode="live",bookingIds=[s["bookings"][0]["id"]])
    monkeypatch.setattr(mail,"fetch_gmail_price_alerts",lambda **kw:[{
        "raw_email_subject":"Price alert", "raw_email_body":"Special price"}])
    def fail(_):
        raise TimeoutError()
    monkeypatch.setattr(mail,"extract",fail)
    for _ in range(2):
        run_monitor(s)
        assert s["monitor"]["status"]=="retry"
        assert len(watch_summary(s)["details"]["failure"])==1
    monkeypatch.setattr(mail,"extract",lambda _:None)
    run_monitor(s)
    assert s["monitor"]["status"]=="ok" and s["monitor"]["checks"]==3
    assert watch_summary(s)["total"]==1
    assert not watch_summary(s)["details"]["failure"]
    assert s["monitor"]["lastSuccess"]


def test_personalization_and_fees_are_overlapping_reasons():
    s=seed()
    h=record(s,"SILENCE","조건",s["bookings"][0],offer={"total":1},terms=[{"cost":90000}],memoryRuleTriggered="rule")
    summary=watch_summary(s)
    assert summary["total"]==1
    assert summary["details"]["fees"]==summary["details"]["memory"]==[h["id"]]
    s["setup"]={"selected":[s["bookings"][1]["id"]]}
    assert watch_summary(s)["total"]==0


def test_scheduled_scan_dashboard_round_trip(monkeypatch):
    from backend import main
    from backend.domain import sample_offer
    from fastapi.testclient import TestClient
    monkeypatch.setattr(main, "JUDGE", False)
    monkeypatch.setattr(main, "manual_session", lambda: None)
    state = seed()
    bid = state["bookings"][0]["id"]
    state["monitor"] = dict(active=True, mode="live", bookingIds=[bid], nextAt=0)
    main.save(state, 0)
    def sync(s, **options):
        from backend.pipeline import evaluate
        assert options["booking_ids"] == {bid}
        evaluate(s, bid, sample_offer("onsite"), event_id="mail-test-1")
        evaluate(s, bid, sample_offer("deal"), event_id="mail-test-2")
    monkeypatch.setattr(mail, "sync_mail", sync)
    monkeypatch.setattr(main, "_dispatch_pending_alerts", lambda: None)
    main.scheduled_monitor()
    dashboard = TestClient(main.app).get("/api/dashboard").json()
    assert dashboard["monitor"]["checks"] == 1
    assert dashboard["monitor"]["lastDecisions"] == 2
    assert dashboard["watchSummary"]["total"] == 2
    assert len(dashboard["watchSummary"]["details"]["fees"]) == 1
    ids = {h["id"] for h in dashboard["history"]}
    for group in dashboard["watchSummary"]["groups"].values():
        assert set(group) <= ids
    main.scheduled_monitor()
    assert main.read()["monitor"]["checks"] == 1
