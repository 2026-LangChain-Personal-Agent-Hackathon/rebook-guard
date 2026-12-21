import { chromium } from "playwright";
import { spawn } from "node:child_process";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const workspace=mkdtempSync(join(tmpdir(),"rebook-lab-"));
const url="http://127.0.0.1:18769";
const server=spawn(".venv/Scripts/python.exe",["-m","uvicorn","backend.main:app","--port","18769"],{
 env:{...process.env,REBOOK_JUDGE:"1",REBOOK_DB:join(workspace,"test.sqlite"),REBOOK_WORKSPACE:workspace},windowsHide:true,
});
const browser=await chromium.launch({channel:"chrome",headless:true});
try {
  for(let i=0;i<60;i++){
    if(server.exitCode!==null)throw Error("lab server unavailable");
    if(await fetch(url+"/api/lab").catch(()=>false))break;
    await new Promise(r=>setTimeout(r,250));
  }
  const page=await browser.newPage({viewport:{width:1300,height:930}});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(12000);
  const btn=name=>page.getByRole("button",{name,exact:true}).click();
  const state=async()=>await (await fetch(url+"/api/dashboard")).json();
  const start=await state();
  await page.goto(url);
  await page.getByText(/심사 재현실/).first().click();
  await page.getByLabel("실행 기록").selectOption("first");
  assert.equal(await page.locator(".rlList button").count(),40);
  await btn("핵심 8장면 따라보기");
  await btn("다음 →");
  await page.getByText("RG06 · 중복·정정",{exact:true}).waitFor();
  await btn("전체 목록");
  await page.getByLabel("불일치만 보기").check();
  assert.equal(await page.locator(".rlList button").count(),6);
  await page.locator(".rlList button").filter({hasText:"RG15"}).click();
  await btn("이 사례 로컬 재실행");
  await page.getByText(/재실행 결과 · 알림 생략/).waitFor();
  await page.getByLabel("실행 기록").selectOption("local_after");
  await page.getByLabel("유형").selectOption("취소 범위");
  assert.equal(await page.locator(".rlList button").count(),5);
  await page.getByText("40 / 40").waitFor();
  await page.screenshot({path:"local/lab.png"});
  await page.setViewportSize({width:390,height:844});
  const widthOK=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await widthOK();
  await page.screenshot({path:"local/lab-mobile.png"});
  await btn("Gmail 연동 기록");
  await page.getByText(/예약부터 정산 · 11\/11/).waitFor();
  await btn("사용자 효과 측정");
  await btn("동의하고 시작");
  for(let i=0;i<8;i++){
    await btn("문제 열기");
    await widthOK();
    await btn("알림 생략");
    await page.getByLabel("예상 순절약액 (원)").fill("75000");
    await btn("응답 제출");
  }
  await page.reload();
  await page.getByText(/완료한 세션 1개/).waitFor();
  const dl=page.waitForEvent("download");
  await btn("익명 결과 내려받기");
  const results=JSON.parse(readFileSync(await (await dl).path(),"utf8")).sessions[0].trials;
  assert.equal(new Set(results.map(r=>r.caseId)).size,8);
  assert.equal(results.filter(r=>r.assisted).length,4);
  assert.equal(results.filter(r=>r.correct).length,1);
  page.once("dialog",d=>d.accept());
  await btn("기록 지우기");
  await page.getByText(/완료된 실험이 없어요/).waitFor();
  const end=await state();
  for (const key of ["version","proposals","bookings","agentMemory"])assert.deepEqual(start[key],end[key]);
  assert.deepEqual(errors,[]);
  console.log("lab filters, replay isolation, mobile width, 8 paired tasks, local persistence, export and deletion OK");
}finally{
 server.kill();await browser.close();
}