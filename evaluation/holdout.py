"""Frozen scenario replay. Model receives original inputs only, never labels."""
import argparse
import hashlib
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from email.utils import formatdate
from pathlib import Path

from dotenv import load_dotenv
from agent.workspace import append_memory_rule, reset_memory
from backend.domain import ROOT, sample_offer, seed
from backend.mail import check_cancellation, extract
from backend.pipeline import act, evaluate

DATA = Path(__file__).with_name("holdout40.json")
DIGEST = "f9b879407a99bb9e00d9f191bb6def523b7dab7b2017ac940e092608091366f6"


def cases():
    raw = DATA.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("평가 입력 또는 정답이 변경되었습니다.")
    return json.loads(raw)


def example(d):
    total = d.get("total", 660000)
    offer = sample_offer("deal")
    source = offer["source"].replace("660,000", f"{total:,}")
    if "vendor" in d:
        source = (f"{d['vendor']} price alert · {offer['title']}\n객실명: {offer['room']}\n"
                  f"체크인 {offer['start']} 체크아웃 {offer['end']} 성인 2명 · 조식 및 세금 포함. "
                  f"숙박 총액 KRW {total:,}. 별도 추가 비용 없음. 무료 취소 종료 2027-01-13 23:59 JST. 이후 취소 수수료 {total:,}원.")
    if "clause" in d:
        source += "\n" + d["clause"]
    offer.update(total=total, penalty=total, source=source)
    field = {"missing_tax":"taxes","missing_fee":"extra","missing_breakfast":"breakfast","missing_deadline":"until"}.get(d.get("fault"))
    if field:
        offer[field] = None
        offer["source"] = {"taxes":"세금 포함 여부 미확인","extra":"추가 요금 미확인","breakfast":"조식 여부 미확인","until":"취소 기한 미확인"}[field] + " · 특가 660,000원"
    return offer


def execute(d, live):
    s = seed()
    bid = s["bookings"][0]["id"]
    offer = example(d)
    op = d.get("op")
    stages = []
    if d.get("rule"):
        append_memory_rule(d["rule"])
    if op or "body" in d:
        evaluate(s, bid, offer)
        p = s["proposals"][0]
        pid = p["id"]
        if op == "rejected":
            act(s, pid, "reject")
        if op == "confirmed" or "body" in d:
            act(s, pid, "approve")
            act(s, pid, "confirm")
        if op in ("confirmed","up","lost_tax"):
            offer.update(total=817000, penalty=817000, source="정정 알림 · 총액 817,000원")
            if op == "lost_tax":
                offer["taxes"] = None
        stages = [h["action"] for h in reversed(s["history"])]
    s["engine"] = "live" if live else "local"
    if "body" in d:
        p["receipt"] = {"number":"TEST-77889","total":660000}
        act(s, pid, "request")
        body = d["body"].format(id=bid)
        note = dict(body=body, sender="fixture@agoda.com", subject="Booking cancellation confirmed", date=formatdate(usegmt=True))
        matched = check_cancellation(s, pid, messages=[note])
        return dict(source=body, actual="CANCELLED" if matched else "HOLD",
                    reason=p.get("cancellationProof",{}).get("evidence") or p.get("cancelCheckMessage"),
                    tools=["Gemini · 전체 취소 교차 검증"] if matched and live else [],
                    stages=stages+["REQUESTED",p["status"]], error="verification" if "Gemini" in p.get("cancelCheckMessage","") else None)
    tools = []
    if d.get("vendor") and live:
        result = extract(offer["source"])
        if not result:
            raise ValueError("판매처 추출 실패")
        offer = result
        tools.append("Gemini · 메일 추출")
    evaluate(s,bid,offer,force_error=d.get("fault")=="timeout",update=op in ("up","lost_tax","confirmed"))
    h = s["history"][0]
    actual = p["status"] if op == "confirmed" else h["action"]
    if op in ("up","lost_tax") and p["status"] != "WITHDRAWN":
        actual = p["status"]
    return dict(source=offer["source"], actual=actual, gain=h.get("gain"),
                reason=h["reason"], error=h.get("error"), stages=[x["action"] for x in reversed(s["history"])],
                tools=tools+[t["tool"] for t in h.get("trace",[])], usage=h.get("usage"),
                evidence=h.get("evidence",[]), terms=h.get("terms",[]))


def run(path,live,group=None):
    rows = []
    report = dict(digest=DIGEST, live=live, date=datetime.now(timezone.utc).isoformat(), rows=rows)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.touch(exist_ok=False)
    for case in cases():
        if group and case["group"] != group:
            continue
        if live and rows and (rows[-1]["tools"] or rows[-1].get("error")):
            time.sleep(35 if rows[-1].get("error") == "GoogleRateLimitError" else 5)
        reset_memory()
        start = time.monotonic()
        try:
            result = execute(case["input"],live)
        except Exception as exc:
            result = dict(actual="ERROR",error=type(exc).__name__,reason=type(exc).__name__,tools=[],stages=[],source=example(case["input"])["source"])
        ok = result["actual"] == case["expected"] and (case["amount"] is None or result.get("gain")==case["amount"])
        if result.get("error") and case["input"].get("fault") != "timeout":
            ok = False
        rows.append(dict(**case, **result, passed=ok, seconds=round(time.monotonic()-start,2)))
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2), encoding="utf8")
        tmp.replace(path)
        print(case["id"],result["actual"],ok,result.get("error"),flush=True)
    print(sum(r["passed"] for r in rows),"/",len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--group",choices=sorted({x["group"] for x in cases()}))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--case")
    group.add_argument("--name",type=str)
    args = parser.parse_args()
    if args.name and not args.name.isidentifier():
        parser.error("실행 이름은 영문과 숫자, 밑줄만 사용하세요.")
    if args.live:
        load_dotenv(ROOT/".env")
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(REBOOK_WORKSPACE=folder, REBOOK_DB=folder+"/holdout.sqlite")
        if args.case:
            target = next(c for c in cases() if c["id"] == args.case)
            print(json.dumps(execute(target["input"], False), ensure_ascii=False))
        else:
            run(ROOT/"local/evaluation"/(args.name+".json"),args.live,args.group)
