import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs";
import { spawn, execFileSync } from "node:child_process";
const port = 18765;
const url = "http://127.0.0.1:" + port;
const testEnv = {
  ...process.env,
  REBOOK_JUDGE: "1",
  REBOOK_DB: "local/browser-" + Date.now() + ".sqlite",
  REBOOK_WORKSPACE: "local/browser-workspace-" + Date.now(),
};
const pythonBin = fs.existsSync(".venv/Scripts/python.exe")
  ? ".venv/Scripts/python.exe"
  : fs.existsSync(".venv/bin/python")
    ? ".venv/bin/python"
    : "python3";
const server = spawn(
  pythonBin,
  ["-m", "uvicorn", "backend.main:app", "--port", String(port)],
  {
    env: testEnv,
    windowsHide: true,
  },
);
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage({
    viewport: { width: 1360, height: 960 },
  });
  page.setDefaultTimeout(4000);
  page.on("pageerror", (e) => console.log(e));
  page.on("dialog", (d) => d.accept());
  const btn = (name) => page.getByRole("button", { name, exact: true }).click();
  const go = async (name) => page.getByRole("button", { name }).first().click();
  const openExtra = async () => {
    const details = page
      .locator("details")
      .filter({ hasText: "추가 테스트 시나리오" })
      .first();
    if (!(await details.evaluate((el) => el.hasAttribute("open")))) {
      await details.locator("summary").click();
    }
  };
  for (let i = 0; i < 40; i++) {
    if (server.exitCode !== null) throw Error("test server unavailable");
    if (await fetch(url + "/api/dashboard").catch(() => false)) break;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  assert(server.exitCode === null);
  await page.goto(url);
  await page
    .getByText(/심사 재현 · 합성 예약/)
    .first()
    .waitFor();
  await page.getByText("조건 비교하기").waitFor();
  await page.evaluate(() => document.fonts.ready);
  fs.mkdirSync("local", { recursive: true });
  await page.screenshot({ path: "local/desktop.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "local/mobile.png", fullPage: true });
  assert(
    await page.evaluate(() => document.documentElement.scrollWidth <= 390),
  );
  await go("추천 숙소 비교 · 변경하기");
  await page.getByLabel("비교할 예시").selectOption("base");
  await btn("기록으로 비교");
  await page
    .locator(".hotelSummary")
    .getByText("180,000원 절약 예상")
    .waitFor();
  assert.equal(await page.locator(".hotelRow").count(), 4);
  await page.locator(".hotelRow").nth(1).locator("summary").click();
  await page.getByText("추가 비용 15,000원 × 6 = 90,000원").waitFor();
  assert(
    await page
      .locator(".hotelModal")
      .evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
  );
  await btn("높은 평점");
  await btn("기록으로 비교");
  await page.locator(".hotelSummary").getByText("요츠바 스테이").waitFor();
  await page.getByText(/최저가보다 59,000원/).waitFor();
  await btn("선택한 숙소로 변경안 만들기");
  await page
    .getByText("숙소 위치와 객실 변경", { exact: true })
    .first()
    .waitFor();
  await btn("변경 계획 승인");
  await btn("신규 예약 확정");
  await btn("취소 조건 재검증");
  await btn("취소 확인");
  await btn("환불 확인");
  await btn("완료");
  await page.getByText("진행 중인 가격 변경 제안이 없어요.").waitFor();
  await btn("대시보드");
  await btn("데모 재생");
  await btn("첫 화면 복원");
  console.log("multi-hotel replay, ranking, approval and replacement OK");
  await page
    .getByLabel("변경 장단점 요약")
    .getByText("무료 취소 기한 1일 연장")
    .waitFor();
  await btn("조건 비교하기");
  await page.getByText("740,000원", { exact: true }).first().waitFor();
  await page.getByLabel("판매처에서 최종 가격과 재고 확인").check();
  const assessment = page.getByLabel("변경 시 장단점");
  for (const text of [
    "실질 180,000원 절약 (21.4%)",
    "무료 취소 기한 1일 연장",
    "마감 후 취소 수수료 380,000원 증가",
    "일시적인 중복 결제 가능성",
  ]) {
    await assessment.getByText(text, { exact: true }).waitFor();
  }
  await page.screenshot({ path: "local/detail.png" });
  await btn("변경 계획 승인");
  await btn("신규 예약 확정");
  await btn("취소 조건 재검증");
  await btn("취소 확인");
  await btn("환불 확인");
  await btn("완료");
  await page.getByText("지금 확인할 변경 제안이 없어요.").waitFor();
  console.log("approve, confirm, cancellation and refund OK");
  await btn("데모 재생");
  await page.getByText("실제 AI 기록 재생", { exact: true }).click();
  await page.getByLabel("실행 사례").waitFor();
  while (await page.getByRole("button", { name: "다음 도구 보기" }).count())
    await btn("다음 도구 보기");
  await btn("최종 판단 보기");
  await page
    .getByText(/조식 추가비 105,000원/)
    .first()
    .waitFor();
  await page.getByText("실제 AI 기록 재생", { exact: true }).click();
  await btn("첫 화면 복원");
  await btn("여행 선호 설정");
  await page.getByLabel("일시 결제 한도", { exact: true }).fill("500000");
  await btn("선호 저장");
  await page.getByText("지금 확인할 변경 제안이 없어요.").waitFor();
  await btn("데모 재생");
  await btn("첫 화면 복원");
  await btn("조건 비교하기");
  await btn("변경 계획 승인");
  await btn("신규 예약 확정");
  await page
    .getByRole("button", { name: "취소 조건 재검증" })
    .waitFor();
  await btn("닫기");
  await btn("데모 재생");
  await openExtra();
  await go("7시간 경과");
  await btn("진행 상황 보기");
  await btn("신규 취소 확인 · 기존 예약 유지");
  await page.getByText("지금 확인할 변경 제안이 없어요.").waitFor();
  console.log("ceiling, archive, payment limit, recovery OK");
  await btn("데모 재생");
  await btn("첫 화면 복원");
  await btn("데모 재생");
  await openExtra();
  await go("동일한 특가");
  await page
    .getByText("이미 제안한 동일 특가예요.")
    .first()
    .waitFor();
  await btn("데모 재생");
  await openExtra();
  await go("가격 정정");
  await page.getByText("지금 확인할 변경 제안이 없어요.").waitFor();
  console.log("duplicate + withdrawal OK");
  await btn("데모 재생");
  await btn("빈 이력으로 시작");
  await btn("데모 재생");
  await openExtra();
  await go("소폭 가격 하락");
  await btn("여행 선호 설정");
  await btn("3만 원");
  await btn("선호 저장");
  await btn("조건 비교하기");
  await btn("기존 예약 유지 (거절 · 학습)");
  await btn("사유 없이 거절");
  await btn("데모 재생");
  await btn("첫 화면 복원");
  await page.getByText("조건 비교하기").waitFor();
  console.log("profile change, rejection and reset OK");
  await btn("여행 선호 설정");
  await page.getByLabel("일시 결제 한도", { exact: true }).fill("700000");
  await btn("선호 저장");
  await go("추천 숙소 비교 · 변경하기");
  await page.getByLabel("비교할 예시").selectOption("deposit");
  await btn("기록으로 비교");
  await page
    .locator(".hotelSummary")
    .getByText("165,000원 절약 예상")
    .waitFor();
  await page
    .locator(".hotelRow")
    .filter({ hasText: "A ·" })
    .locator("summary")
    .click();
  await page
    .getByText("반환 예정 보증금 180,000원 · 일시 필요 한도 800,000원", {
      exact: true,
    })
    .waitFor();
  await page.getByLabel("비교할 예시").selectOption("exception");
  await btn("기록으로 비교");
  await page
    .locator(".correctionNote")
    .getByText("모델 추천 C → 최종 추천 B")
    .waitFor();
  await page
    .locator(".correctionNote blockquote")
    .filter({ hasText: "일부 차감" })
    .waitFor();
  await page.locator(".correctionNote").scrollIntoViewIfNeeded();
  await page.screenshot({ path: "local/override-mobile.png" });
  await btn("닫기");
  await btn("여행 선호 설정");
  await page.getByLabel("일시 결제 한도", { exact: true }).fill("800000");
  await btn("선호 저장");
  await go("추천 숙소 비교 · 변경하기");
  await page.getByLabel("비교할 예시").selectOption("deposit");
  await btn("기록으로 비교");
  await page
    .locator(".hotelSummary")
    .getByText("220,000원 절약 예상")
    .waitFor();
  await page.locator(".hotelSummary").scrollIntoViewIfNeeded();
  await page.screenshot({ path: "local/deposit-mobile.png" });
  await btn("닫기");
  await btn("데모 재생");
  await btn("첫 화면 복원");
  console.log("deposit limit changes winner OK");
  await go("실행 기록 7건 살펴보기");
  await page.getByText("선호 변경에 따른 재검토").waitFor();
  await page.screenshot({ path: "local/cases-mobile.png" });
  await btn("거절 후 재수신");
  await page
    .locator(".caseView .soft")
    .filter({ hasText: "이미 제안했거나 거절한 동일 특가예요." })
    .waitFor();
  await btn("확정서 금액 불일치");
  await page
    .locator(".caseView .soft")
    .filter({ hasText: "기존 취소를 중단했어요" })
    .waitFor();
  await btn("닫기");
  await btn("데모 재생");
  await openExtra();
  await go("현장 요금 미기재");
  await btn("판매처 문의문 확인");
  await page.getByLabel("회신받은 추가 비용 합계 (원)").fill("90000");
  await page.screenshot({ path: "local/inquiry-mobile.png" });
  await btn("회신 반영 후 재검토");
  await btn("여행 선호 설정");
  await btn("5만 원");
  await page.getByText("저장 전 예상 변화").waitFor();
  await btn("선호 저장");
  await btn("조건 비교하기");
  await btn("변경 계획 승인");
  await page.getByText("실제 신규 예약을 완료했다면 확정서 등록", { exact: true }).click();
  await page.getByLabel("신규 확정 번호").fill("TEST-PREVIEW");
  await page.getByLabel("확정서 최종 결제액 (원)").fill("815000");
  await page.getByLabel(/숙소·일정·객실·인원과/).check();
  await btn("신규 예약 확정 · 다음 단계");
  await page
    .getByRole("button", { name: "신규 취소 확인 · 기존 예약 유지" })
    .waitFor();
  assert.equal(
    await page
      .getByRole("button", { name: "취소 조건 재검증" })
      .count(),
    0,
  );
  await btn("최초 판단과 승인 이력 보기");
  await page.getByText("연결된 판단과 승인").waitFor();
  await btn("닫기");
  await btn("데모 재생");
  await btn("첫 화면 복원");
  console.log(
    "evidence archive, inquiry, profile preview, mismatched receipt, audit trail OK",
  );
  await btn("데모 재생");
  await openExtra();
  await btn("6개 이벤트 자동 재생");
  await page
    .getByText("200,000원", { exact: true })
    .first()
    .waitFor({ timeout: 32000 });
  console.log("auto replay OK");
  await btn("내 예약");
  await btn("예약 등록");
  const form = page.locator("form");
  for (const [name, value] of Object.entries({
    title: "Test Hotel",
    id: "demo-001",
    platform: "Test",
    room: "Double",
    total: "450000",
  })) {
    await form.locator('[name="' + name + '"]').fill(value);
  }
  await form.getByRole("button").click();
  await go("Test Hotel");
  await page.locator("summary", { hasText: "같은 상품의 새 가격 비교" }).click();
  await page.locator('[name="price"]').fill("240000");
  await page.locator('[name="meal"]').check();
  await page.locator('[name="taxes"]').check();
  await page.locator('[name="until"]').fill("2027-01-14T12:00");
  await btn("이 견적 검토하기");
  await btn("대시보드");
  await page.getByText("210,000원", { exact: true }).first().waitFor();
  await page
    .locator("article.offer")
    .filter({ hasText: "Test Hotel" })
    .getByRole("button", { name: "조건 비교하기" })
    .click();
  await page
    .getByLabel("변경 시 장단점")
    .getByText("새 마감 후 취소 수수료 미확인", { exact: true })
    .waitFor();
  console.log("new booking, custom offer and unknown penalty assessment OK");
  await btn("닫기");
  await btn("데모 재생");
  await btn("첫 화면 복원");
  await btn("여행 선호만 수정");
  await page.getByLabel("여행지", { exact: true }).fill("도쿄 가족여행");
  await btn("기존 예약 일정·인원 불러오기");
  await page.getByLabel("희망 숙박 지역").fill("신주쿠");
  await page.getByLabel("우선순위", { exact: true }).selectOption("quality");
  await page.getByLabel("최소 평점", { exact: true }).fill("9");
  await btn("선호 저장");
  await page.locator(".tripPlan").getByText("도쿄 가족여행").waitFor();
  await page.locator(".hotelCandidate").getByText("요츠바 스테이").waitFor();
  assert.equal(await page.locator(".hotelCandidate").count(), 1);
  await go("변경 제안");
  await page.locator(".hotelCandidate").getByText("요츠바 스테이").waitFor();
  await btn("추천 숙소 비교 · 변경하기");
  await page.getByLabel("비교할 예시").selectOption("base");
  await page.getByText("저장한 여행 조건", { exact: true }).waitFor();
  await btn("기록으로 비교");
  await page.locator(".hotelSummary").getByText("요츠바 스테이").waitFor();
  await btn("닫기");
  await btn("추천 숙소 비교 · 변경하기");
  await page.getByLabel("비교할 예시").selectOption("saved");
  await btn("저장한 견적 다시 비교");
  await page.locator(".hotelSummary").getByText("요츠바 스테이").waitFor();
  await btn("닫기");
  await page.reload();
  await page.locator(".tripPlan").getByText("도쿄 가족여행").waitFor();
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  console.log(
    "travel plan, persistent preferences and shared hotel suggestions OK",
  );
  // Exercise the receipt branch with a synthetic notice in the isolated judge DB.
  execFileSync(".venv/Scripts/python.exe", ["-X", "utf8", "-c", `
from backend import main
from backend.pipeline import initial, act
from backend.mail import check_cancellation
from backend.followup import confirm_receipt
from email.utils import formatdate
from types import SimpleNamespace
from agent.workspace import reset_memory
reset_memory()
s = initial()
p = s["proposals"][0]
pid = p["id"]
act(s, pid, "approve")
confirm_receipt(s, pid, SimpleNamespace(number="NEW-TEST", total=660000, terms_checked=True))
act(s, pid, "request")
notice = dict(subject="Booking cancellation confirmed", sender="demo@agoda.com", date=formatdate(usegmt=True), body="Booking " + p["old"]["id"] + " has been cancelled.")
assert check_cancellation(s, pid, messages=[notice])
main.save(s, main.read()["version"])
`], {env: testEnv, windowsHide: true});
  await page.reload();
  await btn("진행 상황 보기");
  const amount = page.getByLabel("최종 환불 입금액 (원)");
  const submitRefund = page.getByRole("button", {name:"입금액 확인 및 정산"});
  await amount.waitFor();
  assert(await submitRefund.isDisabled());
  await amount.fill("840001");
  assert(await submitRefund.isDisabled());
  await amount.fill("800,000");
  await page.getByText(/예상 대비 -40,000원 · 순절약액 140,000원/).waitFor();
  await submitRefund.click();
  await page.getByText(/최종 환불액 800,000원/).waitFor();
  await btn("완료");
  await page.reload();
  await page.getByText(/입금 확인 후 절약 140,000원/).first().waitFor();
  console.log("receipt refund validation, shortfall and persistence OK");
} finally {
  server.kill();
  await browser.close();
}
