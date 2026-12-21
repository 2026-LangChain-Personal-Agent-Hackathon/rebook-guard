import { useState } from "react";
import { Activity, ArrowRight, ChevronDown, RefreshCw, AlertCircle, BellOff, CheckCircle2 } from "lucide-react";
import { labels, won, type State, type Proposal } from "./api";
import "./watch.css";

type Props = {
 state:State; current:Proposal[]; checking:boolean; busy:boolean;
 check:()=>void; stop:()=>void; setup:()=>void;
 openLog:(id:string)=>void; openPlan:(id:string)=>void;
};
const next:Record<string,string>={
  PROPOSED:"조건과 장단점 확인", APPROVED:"새 예약 확정하기", CONFIRMED:"취소 조건 확인",
  REQUESTED:"기존 예약 취소 확인", CANCELLED:"환불 확인하기", ON_HOLD:"보류 사유 확인"
};
const clock=(date:string)=>date.slice(5,10).replace("-",".")+" "+date.slice(11,16);
export function WatchOverview({state:s,current,checking,busy,check,stop,setup,openLog,openPlan}:Props){
  const [filter,setFilter]=useState("");
  const [more,setMore]=useState(false);
  const [confirm,setConfirm]=useState(false);
  const m=s.monitor, report=s.watchSummary;
  const groups=report.groups;
  const entries=[
    {key:"PROPOSE_SWITCH",label:m?"새 제안":"제안 이력",icon:CheckCircle2},
    {key:"SILENCE",label:"알림 생략",icon:BellOff},
    {key:"HOLD",label:"판단 보류",icon:AlertCircle},
  ];
  const reasons:Record<string,string>={repeat:"중복·거절 이력",fees:"필수 비용 반영",memory:"개인 선호 반영",failure:"분석 지연"};
  const ids=groups[filter]??report.details[filter]??[];
  const selected=new Set(ids);
  const logs=s.history.filter(h=>selected.has(h.id));
  const lead=current[0];
  const prior=s.proposals.find(p=>groups.PROPOSE_SWITCH.includes(p.id) && !current.some(c=>c.id===p.id));
  const outsideSession=!!m && lead?.status==="PROPOSED" && !groups.PROPOSE_SWITCH.includes(lead.id);
  const delivery = current.filter(p=>p.alertError);
  const lastIncident = delivery[0];
  const scopeLabel=m?.active ? "이번 감시" : m ? "지난 감시" : "누적 가격 판단";
  const show=(key:string)=>{setMore(false);setFilter(filter===key?"":key)};
  const title=m?.mode==="demo"?"모의 가격 감시":m?.mode==="test"?"Gmail 테스트 감시":"Gmail 가격 감시";
  const waiting=m?.active&&m.mode!=="demo"&&m.status==="retry";
  return <section className="watch card" aria-label="가격 감시 결과">
    <div className="watchHead">
      <div>
        <h2><Activity size={19}/>{m?title:"가격 판단 요약"}
          {m && <span className={"tag "+(waiting?"amber":m.active?"green":"quiet")}>{waiting?"연결 지연":m.active?(m.mode==="demo"?"직접 실행":"감시 중"):"중지됨"}</span>}
        </h2>
        <p>{m?<>예약 {m.bookingIds.length}건 · {m.checks??0}회 확인
          {m.lastAt ? m.mode==="demo" ? " · 예시 시각 "+clock(s.now) : " · 최근 시도 "+clock(m.lastAt) : m.active?" · 첫 확인 대기":""}
          {m.active && m.mode!=="demo" && " · 5분 간격"}{m.lastAt && m.status==="ok" && " · 최근 판단 "+(m.lastDecisions??0)+"건"}</>
          :<>자동 감시 전 · {s.judge?"예제와 재생":"장부에 저장된"} 기록 기준</>}</p>
      </div>
      {m?.active?<div className="watchControls">
        <button disabled={busy} className="secondary" onClick={check}><RefreshCw size={15} className={checking?"spinning":""}/>{checking?"확인 중…":"지금 확인"}</button>
        <button disabled={busy} onClick={()=>setConfirm(!confirm)} aria-expanded={confirm}>감시 중지</button>
      </div>:m?<button className="secondary" onClick={setup}>감시 다시 시작</button>:null}
    </div>
    {m?.active&&confirm&&<div className="watchConfirm"><p>새 가격 확인과 자동 알림을 중지할까요? 예약과 판단 기록은 유지돼요.</p>
      <button onClick={()=>setConfirm(false)}>계속 감시</button><button disabled={busy} onClick={()=>{stop();setConfirm(false)}}>중지하기</button></div>}
    {lastIncident&&<p className="watchWarn" role="status">알림 메일 {delivery.length}건 발송 실패 · {lastIncident.alertPending && m?.active?"다음 자동 확인 때 재시도해요.":"Gmail 설정을 확인하세요."} 제안은 여기서 확인할 수 있어요.</p>}
    {waiting&&<p role="status" className="watchWarn">일부 메일을 확인하지 못했어요. 5분 뒤 다시 시도해요.{m?.lastSuccess?" 마지막 정상 확인 "+clock(m.lastSuccess):""}</p>}
    <div className="watchBody">
      <div className="watchLead" aria-live="polite">
        <strong>{lead?(lead.status==="ON_HOLD"?"변경을 진행하기 전에 확인하세요":lead.status==="PROPOSED"? (outsideSession?"기존 제안이 검토를 기다리고 있어요":"검토할 변경 제안이 있어요"):labels[lead.status]+" · 다음 단계가 남았어요")
          :waiting?"확인이 끝나지 않았어요":m?.active&&!m.lastAt?"첫 가격 확인을 기다리고 있어요":prior?"검토할 제안이 남아 있지 않아요":groups.HOLD.length?"보류된 판단이 있어요":"지금 변경할 예약이 없어요"}</strong>
        {lead?<button className="watchLink" onClick={()=>openPlan(lead.id)}>
          {current.length>1 && lead.old.title+" · "}{lead.status==="PROPOSED"&&won(lead.gain)+" 절약 예상 · "}{next[lead.status]}<ArrowRight size={16}/>
        </button>:prior?<button className="watchLink" onClick={()=>openPlan(prior.id)}>
          최근 제안 · {labels[prior.status]??prior.status} 내역 보기 <ArrowRight size={16}/>
        </button>:<p>{m?.active&&m.mode==="demo"?"지금 확인을 누르면 예시 예약을 점검해요.":m?.active?"선택한 예약의 Gmail 가격 알림을 검토해요.":"여행 설정에서 감시할 예약을 선택하세요."}</p>}
      </div>
      <div className="watchStats">
        <div className="watchCaption"><b>{scopeLabel} {report.total}건</b><span>{report.total ? "항목별 근거 보기" : "아직 기록이 없어요"}</span></div>
        <div className="watchCounts">
          {entries.map(({key,label,icon:Icon})=><button key={key} className={"watch"+key} disabled={!groups[key].length}
            aria-expanded={filter===key} onClick={()=>show(key)}><span><Icon size={14}/>{label}</span><b>{groups[key].length}건</b></button>)}
        </div>
      </div>
    </div>
    {!!Object.values(report.details).some(i=>i.length>0)&&<div className="watchReasons">
      {Object.entries(report.details).map(([k,items])=>items.length>0&&<button key={k} onClick={()=>show(k)} aria-expanded={filter===k}>{reasons[k]} {items.length}건 <ChevronDown size={13}/></button>)}
    </div>}
    {filter && logs.length>0 && <div className="watchRows">
      <div className="watchCaption"><b>{reasons[filter]??labels[filter]} {logs.length}건</b><button onClick={()=>show(filter)}>닫기</button></div>
      <p>같은 메일을 재시도하면 마지막 판단만 세요. 승인되거나 철회된 제안도 포함하며, 한 판단에 여러 사유가 있을 수 있어요.</p>
      {logs.slice(0,more?logs.length:4).map(h=><button key={h.id} onClick={()=>openLog(h.id)}>
        <time>{clock(h.at)}</time><span><b>{h.title}{h.action==="PROPOSE_SWITCH" && " · "+(labels[s.proposals.find(p=>p.id===h.id)?.status??""]??"제안")}</b>{h.reason}</span><ArrowRight size={15}/></button>)}
      {logs.length>4&&<button onClick={()=>setMore(!more)}>{more?"접기":"나머지 "+(logs.length-4)+"건 보기"}</button>}
    </div>}
  </section>
}