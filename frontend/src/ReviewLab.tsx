import { useEffect, useState } from "react";
import { ArrowLeft, Play, CheckCircle2, AlertTriangle } from "lucide-react";
import { won } from "./api";
import Study from "./Study";
import "./reviewLab.css";

export type Row = {
  id:string; group:string; input:Record<string,string>; source:string; actual:string; expected:string;
  reason:string; gain?:number|null; amount?:number|null; passed:boolean; seconds:number;
  error?:string; stages:string[]; tools:string[]; usage?:{totalTokens:number}; evidence?:string[];
};
type Report = {date:string; rows:Row[]; digest:string; live:boolean};
type Lab = {runs:Record<string,Report>; checks:Record<string,Record<string,boolean>>};
export const names:Record<string,string> = {
  SILENCE:"알림 생략", PROPOSE_SWITCH:"변경 제안", HOLD:"보류", ON_HOLD:"변경 중단",
  CANCELLED:"취소 확인", ERROR:"실행 실패", REQUESTED:"취소 확인 대기", REJECTED:"거절",
  APPROVED:"승인", CONFIRMED:"신규 확정", WITHDRAW_PROPOSAL:"제안 철회",
};
const labels:Record<string,string> = {final:"최종 회귀 · 실연동",first:"첫 실행 · 실연동",after:"중간 검증 · 실연동",local_first:"첫 실행 · 로컬",local_after:"수정 후 · 로컬"};
const ops:Record<string,string> = {up:"금액 정정",lost_tax:"세금 정보 누락 정정",confirmed:"신규 확정 후 정정",duplicate:"동일 알림 재수신",rejected:"거절 후 재수신"};
const tour=["RG01","RG06","RG07","RG08","RG15","RG26","RG25","RG36"];
const toolNames:Record<string,string> = {read_booking:"기존 예약",read_offer:"특가 원문",read_profile:"개인 선호",read_history:"이전 판단",verify_terms:"조건 검산",retry:"재시도",check_preference_bounds:"선호 경계값 검사"};
function CaseView({row,data}:{row:Row,data:Lab}) {
  const [fresh,setFresh] = useState<Row>();
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  async function replay() {
    setBusy(true);setError("");setFresh(undefined);
    try {
      const r=await fetch("/api/lab/replay/"+row.id,{method:"POST"});
      if (!r.ok) throw Error();
      setFresh(await r.json());
    } catch {setError("다시 실행하지 못했어요. 잠시 후 재시도하세요.");}
    finally {setBusy(false);}
  }
  return <article className="rlDetail">
    <div className="rlLine"><span>{row.id} · {row.group}</span>
      <strong className={row.passed?"good":"miss"}>{row.passed?"일치":"불일치"} · {row.seconds.toFixed(1)}초</strong></div>
    <h2>{names[row.actual]} {row.gain!=null && <small>순절약 {won(row.gain)}</small>}</h2>
    <p>기대 행동 · {names[row.expected]} {row.amount!=null && " / "+won(row.amount)}</p>
    <small>실연동 기록 비교</small><div className="rlCompare">{["first","after","final"].map((k,i)=>{
      const r=data.runs[k]?.rows.find(x=>x.id===row.id);
      return r && <div key={k}><small>{["첫 실행","중간 검증","최종 회귀"][i]}</small><b className={r.passed?"good":"miss"}>{names[r.actual]} · {r.passed?"일치":"불일치"}</b></div>;
    })}</div>
    <h3>01　입력과 기준</h3>
    <p>기존 예약 840,000원 · 최소 절약 100,000원 · 2인 3박</p>
    {row.input.rule && <b>기억한 조건 · {row.input.rule}</b>}
    {row.input.op && <b>기존 특가 637,500원 · {ops[row.input.op]}</b>}
    {row.input.fault==="timeout" && <b>검토 시간 초과 주입</b>}
    <blockquote>{row.source}</blockquote>
    <h3>02　실행 기록</h3>
    <div className="rlFlow">{row.stages.map((s,i)=><span key={i}>{names[s]??s}</span>)}</div>
    <p>{row.tools.length ? row.tools.map(t=>toolNames[t]??t).join(" → ") : "기록된 모델 도구 호출 없음"}</p>
    {row.usage && <small>계측된 모델 사용량 {row.usage.totalTokens.toLocaleString()} 토큰</small>}
    <h3>03　판단 근거</h3>
    <p>{row.reason}</p>
    {row.error && <b className="miss">{row.error}</b>}
    {!!row.evidence?.length && <details><summary>대조한 자료</summary>{row.evidence.map((x,i)=><p key={i}>{x}</p>)}</details>}
    <section className="rlReplay">
      <button className="primary" disabled={busy} onClick={replay}><Play size={16}/>{busy?"격리 실행 중…":"이 사례 로컬 재실행"}</button>
      <p>현재 규칙과 합성 입력으로 새 장부에서 실행해요. Gmail·Gemini 호출과 실제 예약 변경은 없어요.</p>
      {fresh && <div role="status"><b>재실행 결과 · {names[fresh.actual]} {fresh.gain!=null && won(fresh.gain)}</b><p>{fresh.reason}</p></div>}
      {error && <p role="alert">{error}</p>}
    </section>
  </article>
}

export default function ReviewLab() {
  const [data,setData]=useState<Lab>();
  const [tab,setTab]=useState(location.hash==="#study"?2:0);
  const [run,setRun]=useState("after");
  const [group,setGroup]=useState("");
  const [failed,setFailed]=useState(false);
  const [walk,setWalk]=useState(-1);
  const [id,setId]=useState("");
  const [err,setErr]=useState(false);
  useEffect(()=>{fetch("/api/lab").then(r=>r.json()).then(d=>{
    if(!d.runs?.local_after) throw Error();setData(d);setRun(Object.keys(d.runs)[0]);
  }).catch(()=>setErr(true))},[]);
  if(!data) return <main className="wrap"><a href="/">대시보드</a><p>{err?"평가 기록을 불러오지 못했어요.":"평가 기록을 읽고 있어요…"}</p></main>;
  const report=data.runs[run], rows=report.rows;
  function step(n:number) {
    setGroup("");setFailed(false);setWalk(n);
    if(n>=0)setId(tour[n]);
  }
  const visible=rows.filter(r=>(!group||r.group===group)&&(!failed||!r.passed));
  const selected=visible.find(r=>r.id===id)??visible[0];
  const errors=rows.filter(r=>!r.passed);
  const wrong=errors.filter(r=>["PROPOSE_SWITCH","CANCELLED"].includes(r.actual)&&r.actual!==r.expected);
  return <main className="rl wrap">
    <a href="/"><ArrowLeft size={16}/> RebookGuard 대시보드</a>
    <h1>심사 재현실</h1>
    <div className="rlTabs">{["판단 평가 40건","Gmail 연동 기록","사용자 효과 측정"].map((n,i)=>
      <button key={i} aria-pressed={tab===i} onClick={()=>{setTab(i);history.replaceState(null,"",i===2?"#study":"/review")}}>{n}</button>)}</div>
    {tab===0 && <>
      <div className="rlLine"><select aria-label="실행 기록" value={run} onChange={e=>{setRun(e.target.value);setFailed(false);setGroup("")}}>
        {Object.keys(data.runs).map(k=><option key={k} value={k}>{labels[k]}</option>)}</select>
        <small>{new Date(report.date).toLocaleString("ko-KR")} · 입력 버전 {report.digest.slice(0,10)}</small></div>
      <section className="rlStats">
        <div>기대값 일치<strong>{40-errors.length} / 40</strong></div>
        <div>잘못된 제안·취소 확정<strong>{wrong.length}건</strong></div>
        <div>검증 실패·오판 합계<strong>{errors.length}건</strong></div>
      </section>
      <p>{report.live?"실제 Gemini와 로컬 규칙이 함께 처리한 합성 사례예요. 모든 사례에 모델을 호출하지는 않아요.":"외부 호출 없이 구조화된 입력으로 평가했어요. 메일 추출 성능은 포함하지 않아요."} 수정 후 결과는 같은 입력을 사용한 회귀 검사예요.</p>
      {walk>=0 ? <div className="rlLine rlTour">
        <button disabled={!walk} onClick={()=>step(walk-1)}>← 이전</button>
        <b>{walk+1} / {tour.length} · {selected?.group}</b>
        <button onClick={()=>step(walk===tour.length-1?-1:walk+1)}>{walk===tour.length-1?"마치기":"다음 →"}</button>
        <button onClick={()=>step(-1)}>전체 목록</button>
      </div> : <div className="rlLine">
        <button className="secondary" onClick={()=>step(0)}>핵심 8장면 따라보기</button>
        <select aria-label="유형" value={group} onChange={e=>setGroup(e.target.value)}><option value="">전체 유형</option>
          {[...new Set(rows.map(r=>r.group))].map(g=><option key={g}>{g}</option>)}</select>
        <label><input type="checkbox" checked={failed} onChange={e=>setFailed(e.target.checked)}/> 불일치만 보기</label>
      </div>}
      {selected?<div className={walk>=0?"rlSingle":"rlGrid"}>
        {walk<0 && <div className="rlList">{visible.map(r=><button key={r.id} aria-pressed={selected.id===r.id} onClick={()=>setId(r.id)}>
          {r.passed?<CheckCircle2 className="good" size={17}/>:<AlertTriangle className="miss" size={17}/>}
          <span>{r.id} · {r.group}<b>{names[r.actual]} {r.gain!=null && won(r.gain)}</b></span>
        </button>)}</div>}
        <CaseView key={run+selected.id} data={data} row={selected}/>
      </div>:<p>해당 조건의 사례가 없어요.</p>}
    </>}
    {tab===1 && <article className="rlDetail"><h2>실제 연결 · 합성 메시지</h2>
      <p>테스트 전용 Gmail 라벨에 IMAP으로 넣은 메일을 읽고 Gemini로 검증했어요. 판매처 발송이나 실제 취소·환불은 수행하지 않았어요.</p>
      {Object.entries(data.checks).map(([group,checks])=><section key={group}><h3>{group} · {Object.values(checks).filter(Boolean).length}/{Object.keys(checks).length}</h3>
        {Object.entries(checks).map(([label,ok])=><p key={label}><b className={ok?"good":"miss"}>{ok?"통과":"실패"}</b>　{label}</p>)}</section>)}</article>}
    {tab===2 && <Study rows={data.runs.local_after.rows}/>}
  </main>
}