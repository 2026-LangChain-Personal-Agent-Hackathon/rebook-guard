import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs";
import { spawn } from "node:child_process";
const port = 18765;
const url = "http://127.0.0.1:" + port;
const server = spawn(
  ".venv/Scripts/python.exe",
  ["-m", "uvicorn", "backend.main:app", "--port", String(port)],
  {
    env: {
      ...process.env,
      REBOOK_DB: "local/browser-" + Date.now() + ".sqlite",
    },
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
  for (let i = 0; i < 40; i++) {
    if (server.exitCode !== null) throw Error("test server unavailable");
    if (await fetch(url + "/api/dashboard").catch(() => false)) break;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  assert(server.exitCode === null);
  await page.goto(url);
  await page.getByText("조건 비교하기").waitFor();
  await page.evaluate(() => document.fonts.ready);
  fs.mkdirSync("local", { recursive: true });
  await page.screenshot({ path: "local/desktop.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "local/mobile.png", fullPage: true });
  assert(
    await page.evaluate(() => document.documentElement.scrollWidth <= 390),
  );
  await go("비슷한 숙소 비교");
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
  await btn("추천 숙소로 변경안 만들기");
  await btn("조건 비교하기");
  await page
    .getByText("숙소 위치와 객실 변경", { exact: true })
    .first()
    .waitFor();
  await btn("변경 계획 승인");
  await btn("신규 예약 확정 재생");
  await btn("기존 예약 취소 요청 승인");
  await btn("취소 확인 재생");
  await btn("환불 확인 재생");
  await page.getByText("지금 확인할 변경 제안이 없어요.").waitFor();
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
  await btn("신규 예약 확정 재생");
  await btn("기존 예약 취소 요청 승인");
  await btn("취소 확인 재생");
  await btn("환불 확인 재생");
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
  await btn("신규 예약 확정 재생");
  await page
    .getByRole("button", { name: "기존 예약 취소 요청 승인" })
    .waitFor();
  await btn("닫기");
  await btn("데모 재생");
  await go("7시간 경과");
  await btn("진행 상황 보기");
  await btn("신규 취소 확인 · 기존 예약 유지");
  await page.getByText("지금 확인할 변경 제안이 없어요.").waitFor();
  console.log("ceiling, archive, payment limit, recovery OK");
  await btn("데모 재생");
  await btn("첫 화면 복원");
  await btn("데모 재생");
  await go("동일한 특가");
  await page
    .getByText("이미 제안했거나 거절한 동일 특가예요.")
    .first()
    .waitFor();
  await btn("데모 재생");
  await go("가격 정정");
  await page.getByText("지금 확인할 변경 제안이 없어요.").waitFor();
  console.log("duplicate + withdrawal OK");
  await btn("데모 재생");
  await btn("빈 이력으로 시작");
  await btn("데모 재생");
  await go("소폭 가격 하락");
  await btn("여행 선호 설정");
  await btn("3만 원");
  await btn("선호 저장");
  await btn("조건 비교하기");
  await btn("기존 예약 유지");
  await btn("데모 재생");
  await btn("첫 화면 복원");
  await page.getByText("조건 비교하기").waitFor();
  console.log("profile change, rejection and reset OK");
  await btn("데모 재생");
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
  await page.locator("summary").click();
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
} finally {
  server.kill();
  await browser.close();
}
