import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs";
import { spawn, execFileSync } from "node:child_process";
const port = 18768;
const url = "http://127.0.0.1:" + port;
const testEnv = {
  ...process.env,
  REBOOK_JUDGE: "1",
  REBOOK_DB: "local/browser-" + Date.now() + ".sqlite",
  REBOOK_WORKSPACE: "local/browser-workspace-" + Date.now(),
};
const server = spawn(
  ".venv/Scripts/python.exe",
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
  page.setDefaultTimeout(7500);
  const errors=[];page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  const btn = (name) => page.getByRole("button", { name, exact: true }).click();
  const go = async (name) => page.getByRole("button", { name }).first().click();
  const openExtra = () => page.getByText(/추가 테스트 시나리오/).click();
  for (let i = 0; i < 40; i++) {
    if (server.exitCode !== null) throw Error("test server unavailable");
    if (await fetch(url + "/api/dashboard").catch(() => false)) break;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  assert(server.exitCode === null);
  const watch = page.getByRole("region",{name:"가격 감시 결과"});
  const report = async()=>await (await fetch(url+"/api/dashboard")).json();
  await page.route("**/api/hotels/discover",r=>r.fulfill({status:503,body:"offline"}),{times:1});
  await page.goto(url);
  await page.getByText("추천을 불러오지 못했어요.",{exact:false}).waitFor();
  await btn("다시 시도");
  await page.locator(".hotelCandidate").first().waitFor();
  await watch.getByText("누적 가격 판단 5건").waitFor();
  await watch.getByRole("button",{name:/알림 생략/}).click();
  assert.equal(await watch.locator(".watchRows>button").count(),3);
  await watch.locator(".watchRows>button").first().click();
  await page.getByText("판단 기록 상세").waitFor();
  await btn("닫기");
  await watch.getByRole("button",{name:/알림 생략/}).click();
  for(const width of [1360,768,390,360]){
    await page.setViewportSize({width,height:844});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"overflow at "+width);
    const cta=await watch.locator(".watchLink").boundingBox();
    assert(cta && cta.y+cta.height<844);
  }
  await watch.locator(".watchLink").click();
  await btn("기존 예약 유지 (거절 · 학습)");
  assert.equal(await page.getByRole("button",{name:"변경 계획 승인"}).count(),0);
  await btn("검토로 돌아가기");
  await btn("닫기");
  await btn("여행 시작 설정");
  await page.getByLabel("여행지",{exact:true}).fill("도쿄 주말 여행");
  await btn("기존 예약 일정·인원 불러오기");
  await btn("다음 · 예약 가져오기");
  const selected=page.locator(".setupBooking input[type=checkbox]").first();
  await selected.check();
  await btn("선택한 예약 확인 · 다음");
  await btn("모의 감시 시작");
  await btn("지금 가격 확인");
  await page.getByText("확인 완료 · 새 판단 1건").waitFor();
  await btn("대시보드로 이동");
  await watch.getByText("이번 감시 1건").waitFor();
  await watch.getByText("기존 제안이 검토를 기다리고 있어요").waitFor();
  await btn("지금 확인");
  await watch.getByText("이번 감시 2건").waitFor();
  await page.reload();
  await watch.getByText("이번 감시 2건").waitFor();
  await watch.getByRole("button",{name:/중복·거절 이력/}).click();
  assert.equal(await watch.locator(".watchRows>button").count(),2);
  await page.screenshot({path:"local/watch-360.png"});
  await btn("감시 중지");
  await btn("계속 감시");
  assert((await report()).monitor.active);
  await btn("감시 중지");
  await btn("중지하기");
  await watch.getByText("지난 감시 2건").waitFor();
  assert(!(await report()).monitor.active);
  await btn("감시 다시 시작");
  await btn("모의 감시 시작");
  await btn("대시보드로 이동");
  await watch.getByText("이번 감시 0건").waitFor();
  await page.locator(".hotelCandidate .candidateAction").first().click();
  await page.getByText("선택한 숙소와 기존 예약 비교").waitFor();
  await btn("선택한 숙소로 변경안 만들기");
  await btn("기존 예약 유지 (거절 · 학습)");
  await page.getByLabel("거절 사유").fill("22㎡ 미만은 거절");
  await btn("규칙 학습하고 거절");
  await page.getByText(/개인 선호를 반영해/).first().waitFor();
  assert.equal(await page.locator(".hotelCandidate").filter({hasText:"신주쿠 하루 가든"}).count(),0);
  assert.deepEqual(errors,[]);
  console.log("360/390/768/1360 widths, first-screen CTA, disclosure, error retry, setup, monitor checks, reload, stop/resume, alternative rejection OK");
} catch(error) {
  await pageError(browser);
  throw error;
} finally {
  server.kill();
  await browser.close();
}
async function pageError(browser) {
  const p=browser.contexts()[0]?.pages()[0];
  if(p)await p.screenshot({path:"local/watch-failure.png"});
}
