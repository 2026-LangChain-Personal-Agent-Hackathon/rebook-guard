import { useState } from "react";
import { names, type Row } from "./ReviewLab";
import { won } from "./api";

type Trial = {caseId:string; assisted:boolean; seconds:number; answer:string; gain:number|null; correct:boolean; decisionOK:boolean; moneyOK:boolean; unsafe:boolean};
type Session = {id:string; form:number; finished:string; trials:Trial[]};
const key = "rebook-study-v1";
const pairs = [["RG01","RG05"],["RG11","RG15"],["RG14","RG19"],["RG12","RG04"]];
const sum=(a:number[])=>a.reduce((s,x)=>s+x,0);
function readSessions():Session[] {
  try {const a=JSON.parse(localStorage.getItem(key)??"[]");return Array.isArray(a)?a:[]}
  catch{return []}
}
function Summary({items}:{items:Session[]}) {
  const all=items.flatMap(x=>x.trials);
  if(!items.length) return <p>완료된 실험이 없어요. 자동화 테스트 결과는 참가자 수에 포함하지 않아요.</p>;
  const delta=items.map(item=>{
    const seconds=(assisted:boolean)=>sum(item.trials.filter(t=>t.assisted===assisted).map(t=>t.seconds))/4;
    return seconds(false)-seconds(true);
  }).sort((a,b)=>a-b);
  const median=(delta[Math.floor(delta.length/2)]+delta[Math.floor((delta.length-1)/2)])/2;
  return <><h3>완료한 세션 {items.length}개 · 문제당 평균</h3>
    <div className="rlStats">{[false,true].map(m=>{
      const a=all.filter(x=>x.assisted===m);
      return <div key={String(m)}>{m?"추천 근거 제공":"직접 판단"}
        <strong>{(sum(a.map(x=>x.seconds))/a.length).toFixed(1)}초</strong>
        <p>행동과 금액 모두 정답 {a.filter(x=>x.correct).length}/{a.length}</p>
        <p>불필요한 변경 제안 {a.filter(x=>x.unsafe).length}건</p>
      </div>
    })}</div>
    <p>세션별 문제당 평균 시간 차이의 중앙값 · 추천 제공 시 {Math.abs(median).toFixed(1)}초 {median<0?"더 걸림":"단축"}</p>
    <small>실험 순서별 완료 수　{["A","B","C","D"].map((label,i)=>label+" "+items.filter(s=>s.form===i).length).join(" / ")} · 완료 수는 고유 인원과 다를 수 있어요.</small></>
}
export default function Study({rows}:{rows:Row[]}) {
  const [saved,setSaved]=useState(readSessions);
  const [form,setForm]=useState(saved.length%4);
  const [active,setActive]=useState(false);
  const [start,setStart]=useState(0);
  const [trials,setTrials]=useState<Trial[]>([]);
  const [answer,setAnswer]=useState("");
  const [money,setMoney]=useState("");
  const [unknown,setUnknown]=useState(false);
  const [error,setError]=useState("");
  const index=trials.length;
  const block=Math.floor(index/4);
  const assisted=Boolean((block+form)%2);
  const pair=pairs[(index+block)%4];
  const row=rows.find(r=>r.id===pair[(block+Math.floor(form/2))%2])!;
  function submit(){
    const gain=unknown?null:Number(money);
    const decisionOK=answer===row.expected, moneyOK=gain===row.amount;
    const next=[...trials,{caseId:row.id,assisted,seconds:Math.round((performance.now()-start)/10)/100,answer,gain,decisionOK,moneyOK,correct:decisionOK&&moneyOK,unsafe:!decisionOK&&answer==="PROPOSE_SWITCH"}];
    setTrials(next);setStart(0);setAnswer("");setUnknown(false);setMoney("");
    if(next.length===8){
      const sessions=[...readSessions(),{id:crypto.randomUUID(),form,finished:new Date().toISOString(),trials:next}];
      try {localStorage.setItem(key,JSON.stringify(sessions))}catch{setError("저장 공간이 부족해요. 페이지를 닫기 전에 내려받으세요.")}
      setSaved(sessions);setForm((form+1)%4);setActive(false);
    }
  }
  function download(){
    const url=URL.createObjectURL(new Blob([JSON.stringify({version:1,sessions:saved},null,2)],{type:"application/json"}));
    const a=document.createElement("a");a.href=url;a.download="rebook-study.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  if(!active) return <article className="rlDetail">
    <h2>예약 판단에 걸리는 시간과 정확도</h2>
    <p>직접 판단 4문제와 저장된 추천 근거를 보는 4문제를 풉니다. 한 세션에서 같은 메일은 다시 나오지 않아요. 다른 참가자에게는 순서와 문제 배정을 바꿔 주세요.</p>
    <p>문제를 열면 시간이 시작되고 제출하면 멈춰요. 준비 시간과 모델 응답 대기는 제외돼요. 중간에 화면을 닫으면 미완료 세션은 저장되지 않아요.</p>
    <p>응답, 소요 시간, 완료 시각, 임의 세션 번호를 이 브라우저에만 저장해요. 참여에 동의하면 시작하세요.</p>
    <div className="rlLine"><select aria-label="실험 순서" value={form} onChange={e=>setForm(Number(e.target.value))}>
      {[0,1,2,3].map(i=><option value={i} key={i}>{["A","B","C","D"][i]} · {i%2?"추천 먼저":"직접 먼저"}</option>)}</select>
      <button className="primary" onClick={()=>{setActive(true);setTrials([])}}>동의하고 시작</button></div>
    {index===8 && <><h3>이번 세션 결과</h3><Summary items={saved.slice(-1)}/></>}
    <Summary items={saved}/>
    {error&&<p role="alert">{error}</p>}
    {saved.length>0 && <div className="rlLine"><button className="secondary" onClick={download}>익명 결과 내려받기</button>
      <button onClick={()=>{if(confirm("이 브라우저의 실험 기록을 모두 삭제할까요?")){localStorage.removeItem(key);setSaved([]);setTrials([])}}}>기록 지우기</button></div>}
  </article>;
  return <article className="rlDetail">
    <p>{index+1} / 8　·　{assisted?"추천 근거 제공":"직접 판단"}</p>
    <h2>기존 예약을 변경할까요?</h2>
    <p>기존 예약은 840,000원, 2인 3박이며 지금 무료 취소 가능해요. 새 예약도 조식 포함과 무료 취소가 필요해요. 필수 비용을 모두 빼고 100,000원 이상 절약되면 변경을 제안하세요.</p>
    <p>필수 비용이나 환불 조건이 불확실하면 보류하고 금액 미확인을 선택하세요. 기준 미달이면 알림을 생략하세요.</p>
    {!start?<button className="primary" onClick={()=>setStart(performance.now())}>문제 열기</button>:<>
      <blockquote>{row.source}</blockquote>
      {assisted&&<section className="rlReplay"><b>저장된 추천 · {names[row.actual]} · {row.actual==="HOLD"?"금액 미확인":won(row.gain)}</b><p>{row.reason}</p></section>}
      <div className="rlTabs">{["PROPOSE_SWITCH","SILENCE","HOLD"].map(a=><button key={a} aria-pressed={answer===a} onClick={()=>setAnswer(a)}>{names[a]}</button>)}</div>
      <label>예상 순절약액 (원)<input type="text" inputMode="numeric" value={money} disabled={unknown} onChange={e=>setMoney(e.target.value.replace(/,/g,"").trim())}/></label>
      <div className="rlLine"><label><input type="checkbox" checked={unknown} onChange={e=>setUnknown(e.target.checked)}/> 금액 미확인</label>
      <button className="primary" disabled={!answer||(!unknown&&!/^\d{1,8}$/.test(money))} onClick={submit}>응답 제출</button></div>
    </>}
  </article>
}