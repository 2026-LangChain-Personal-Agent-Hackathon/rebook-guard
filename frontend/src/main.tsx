import { WatchOverview } from "./WatchOverview";
import ReviewLab from "./ReviewLab";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import * as Dialog from "@radix-ui/react-dialog";
import * as Switch from "@radix-ui/react-switch";
import {
  ShieldCheck,
  ChevronRight,
  ArrowRight,
  ArrowDownRight,
  Plane,
  Hotel,
  CalendarDays,
  UsersRound,
  SlidersHorizontal,
  Play,
  Plus,
  X,
  Activity,
  Clock3,
  BellOff,
  Pause,
  CheckCircle2,
  Copy,
  RotateCcw,
} from "lucide-react";
import {
  request,
  won,
  period,
  date,
  featuredScenarios,
  labels,
  active,
  scenarios,
  type State,
  type Send,
  type Booking,
  type Proposal,
  type Profile,
  type Command,
  type Log,
} from "./api";
import "@fontsource-variable/inter";
import "pretendard/dist/web/variable/pretendardvariable.css";
import "./style.css";
import { HotelCompare, ComparisonResult } from "./HotelCompare";
import {
  AgentMemoryAndCostCard,
  announceLearnedRule,
  HitlCancelPanel,
  LogTelemetry,
} from "./AgentInsights";
import {
  CheckReceipt,
  DecisionEvidence,
  DecisionTrail,
  Inquiry,
  ProfileEffect,
} from "./DecisionTools";
import { ProposalHighlights } from "./ProposalHighlights";

const client = new QueryClient();
const tabs = ["대시보드", "내 예약", "변경 제안", "판단 기록"];
const photo = (b: Booking) =>
  b.kind === "hotel" ? "/room.jpg" : "/flight.jpg";
const getMood = (a: string) =>
  a === "SILENCE"
    ? "quiet"
    : a === "HOLD" || a === "DEADLINE" || a === "ON_HOLD"
      ? "amber"
      : a === "PROPOSE_SWITCH" || a === "COMPLETED"
        ? "green"
        : "blue";
const status = (a: string) => (
  <span className={"tag " + getMood(a)}>{labels[a] || a}</span>
);
type Panel = {
  type:
    | "cases"
    | "setup"
    | "compare"
    | "demo"
    | "prefs"
    | "add"
    | "log"
    | "detail"
    | "booking";
  id?: string;
  candidateCode?: string;
  version?: number;
};

function Dashboard() {
  const {
    data: s,
    error,
    refetch,
  } = useQuery({
    queryKey: ["state"],
    queryFn: () => request(),
    refetchInterval: 12000,
    retry: 1,
  });
  const [tab, setTab] = useState(0),
    [panel, set] = useState<Panel | null>(null),
    [notice, tell] = useState(""),
    [filter, setFilter] = useState("key");
  const [issue, showIssue] = useState("");
  const [queue, setQueue] = useState<string[]>([]);
  const [inbox, setInbox] = useState<string[]>([]);
  useEffect(() => {
    if (notice) {
      const timer = setTimeout(() => tell(""), 4000);
      return () => clearTimeout(timer);
    }
  }, [notice]);
  const mutation = useMutation({
    mutationFn: request,
    onSuccess: (data) => client.setQueryData(["state"], data),
    onError: (e) => {
      showIssue(e.message);
      refetch();
    },
  });
  useEffect(() => {
    if (!s || !queue.length || mutation.isPending || panel) return;
    const timer = setTimeout(
      () =>
        mutation.mutate(
          { action: "replay", key: queue[0], version: s.version },
          {
            onSuccess: (next) => {
              setQueue((remaining) => remaining.slice(1));
              const update = next.history.find(
                (l) =>
                  l.action === "WITHDRAW_PROPOSAL" &&
                  !s.history.some((h) => h.id === l.id),
              );
              if (update) tell(update.reason);
              else if (next.history[0].action === "PROPOSE_SWITCH")
                tell(next.history[0].reason);
            },
            onError: (e) => {
              setQueue([]);
              tell(e.message);
            },
          },
        ),
      3500,
    );
    return () => clearTimeout(timer);
  }, [queue, mutation.isPending, s?.version, panel]);
  const panelStage = panel?.type === "setup" ? s?.setup?.step :
    panel?.type === "detail" ? s?.proposals.find((p) => p.id === panel.id)?.status : undefined;
  useEffect(() => {
    if (panel) document.querySelector(".modal")?.scrollTo({ top: 0, behavior: "instant" });
  }, [panel?.type, panel?.id, panelStage]);
  useEffect(()=>{
    if(panel && issue) document.querySelector(".modal")?.scrollTo({top:0,behavior:"instant"});
  },[issue]);
  if (!s)
    return (
      <div className="center">
        {error ? (
          <button onClick={() => refetch()}>서버 연결 실패 · 다시 시도</button>
        ) : (
          "예약 정보를 불러오는 중…"
        )}
      </div>
    );
  const onRecheck = (version: number) =>
    set((current) => current && current === panel && current.version !== undefined && version === current.version + 1
      ? { ...current, version } : current);
  const open = (type: Panel["type"], id?: string, candidateCode?: string) => {
    setQueue([]);
    tell("");
    showIssue("");
    set({ type, id, candidateCode, version: s.version });
  };
  const send: Send = (cmd, close = true) => {
    if (mutation.isPending) return;
    showIssue("");
    mutation.mutate(
      {
        ...cmd,
        version:
          panel?.type === "setup" ? s.version : (panel?.version ?? s.version),
      },
      {
        onSuccess: (data) => {
          const last = data.history[0];
          const msg =
            cmd.action === "monitor_check"
            ? data.monitor?.status === "retry" ? "확인이 지연됐어요. 연결 상태를 확인하세요."
              : data.monitor?.lastDecisions ? "가격 판단 "+data.monitor.lastDecisions+"건을 기록했어요." : "확인을 마쳤어요. 새 가격 알림이 없어요."
            : cmd.action === "monitor_stop" ? "자동 감시를 중지했어요." :
            cmd.action === "manual_gmail" &&
            cmd.key &&
            !data.manualGmail?.completed.includes(cmd.key)
              ? "일부 메일 처리가 지연됐어요. 같은 단계에서 다시 시도하세요."
              : cmd.action === "manual_reset"
                ? "테스트 장부를 비웠어요. 예약 확인서부터 수신하세요."
                : cmd.action === "profile"
                  ? "여행 선호를 저장했어요."
                  : cmd.action === "setup_plan"
                    ? "여행 계획을 저장했어요."
                    : cmd.action === "setup_import"
                      ? "예약 확인서 검토를 마쳤어요."
                      : cmd.action === "monitor_start"
                        ? "선택한 예약의 가격 감시를 시작했어요."
                        : cmd.action === "add"
                          ? "예약을 등록했어요."
                          : cmd.action === "reset" || cmd.action === "clear"
                            ? "데모를 초기화했어요."
                            : cmd.action === "engine"
                              ? "판단 모드를 변경했어요."
                              : cmd.action === "gmail_demo"
                                ? "실제 Gmail 발송 → IMAP 수신 → Deep Agents 분석 및 알림 발송을 완료했어요."
                                : last?.id !== s.history[0]?.id
                                ? last?.reason
                                : "이벤트가 반영됐어요.";
          tell(msg || "완료했어요.");
          if (cmd.action === "select_hotel" && data.proposals[0]?.status === "PROPOSED") {
            set({ type: "detail", id: data.proposals[0].id, version: data.version });
            nav(2);
          } else if (close) set(null);
          else set((p) => (p ? { ...p, version: data.version } : null));
          if (cmd.action === "reject" && last?.learnedRule) {
            announceLearnedRule(last.learnedRule);
            tell("거절 사유를 저장했어요. 다음 추천에 반영할게요.");
          }
        },
      },
    );
  };
  const selectedIds = s.monitor?.active ? s.monitor.bookingIds : s.setup && s.setup.step >= 3 ? s.setup.selected : [];
  const inTrip = (id: string) =>
    !selectedIds.length || selectedIds.includes(id);
  const tripBookings = s.bookings.filter((b) => inTrip(b.id));
  const urgency = ["ON_HOLD","REQUESTED","CANCELLED","CONFIRMED","APPROVED","PROPOSED"];
  const current = s.proposals.filter((p) => active(p) && inTrip(p.old.id)).sort((a,b)=>
    urgency.indexOf(a.status)-urgency.indexOf(b.status) ||
    (a.old.until??"").localeCompare(b.old.until??"") || b.gain-a.gain),
    completedProposals = s.proposals.filter((p) => p.status === "COMPLETED"),
    saved = completedProposals.filter(p => p.refundMethod === "user_confirmed").reduce((sum, p) => sum + p.gain, 0);
  const simulated = completedProposals.filter(p => p.refundMethod !== "user_confirmed").reduce((n,p) => n+p.gain,0);
  const trip = tripBookings.find((b) => b.kind === "hotel") ?? tripBookings[0];
  const sampleTrip = !!trip && ["AGD-2026-88412","TRP-2026-55190"].includes(trip.id);
  const tripName = s.profile.destination || (sampleTrip ? "도쿄, 일본" : trip?.title || "여행을 등록하세요");
  const hasSettlement = completedProposals.some(p=>p.refundMethod==="user_confirmed");
  const inquiry = s.history.find((h) => h.id === s.openInquiry && (!h.bookingId || inTrip(h.bookingId)));
  const canCorrect = current.some(
    (p) =>
      p.status === "APPROVED" &&
      !p.alternative &&
      p.offer.id.startsWith("mail-"),
  );
  const selected = s.proposals.find((p) => p.id === panel?.id);
  const booking = s.bookings.find((b) => b.id === panel?.id);
  const log = s.history.find((l) => l.id === panel?.id);
  const nav = (i: number) => {
    setTab(i);
    setFilter("all");
    window.scrollTo(0, 0);
  };
  const seeAll = (i: number) => (
    <button className="textbtn" onClick={() => nav(i)}>
      전체 보기 <ChevronRight size={15} />
    </button>
  );
  const offerCard = (p: Proposal) => (
    <article key={p.id} className="card offer">
      <div className="offerTop">
        <img src={photo(p.old)} alt="" />
        <div>
          <div className="tags">
            {status(p.status)}
            <small>
              {p.old.platform} <ArrowRight size={12} /> {p.offer.platform}
            </small>
          </div>
          <h3>{p.old.title}{p.alternative && p.old.title!==p.offer.title && <> → {p.offer.title}</>}</h3>
          <p>
            {period(p.old)} · {p.old.guests}명 · {p.old.room}
          </p>
        </div>
      </div>
      <div className="prices">
        <div>
          <small>기존 예약</small>
          <strong>{won(p.old.total)}</strong>
        </div>
        <ArrowRight size={19} />
        <div>
          <small>추가비 포함</small>
          <strong>
            {won(
              p.offer.total == null
                ? null
                : p.offer.total + (p.offer.extra ?? 0),
            )}
          </strong>
        </div>
        <div className="saving">
          <small>{p.status==="COMPLETED" ? (p.refundMethod==="user_confirmed"?"확인한 순절약액":"모의 정산") : "예상 절약액"}</small>
          <strong>{p.status==="ON_HOLD"?"검증 대기":won(p.gain)}</strong>
        </div>
      </div>
      <ProposalHighlights proposal={p} compact />
      {active(p) && p.status !== "CANCELLED" &&
        p.old.until &&
        Date.parse(p.old.until) > Date.parse(s.now) &&
        Date.parse(p.old.until) - Date.parse(s.now) <= 10800000 && (
          <div className="error mb-3">
            무료 취소 종료까지 3시간 이내예요. 기존 예약을 확인하세요.
          </div>
        )}
      <div className="offerBottom">
        <span>
          <Clock3 size={15} />
          {p.status==="CANCELLED" || p.status==="COMPLETED" ? "기존 예약 취소 확인 완료" : p.old.until && Date.parse(p.old.until) > Date.parse(s.now)
            ? "무료 취소 " +
              date(p.old.until) +
              " " +
              p.old.until.slice(11, 16) +
              "까지"
            : "취소 정책 확인 필요"}
        </span>
        <button className="primary" onClick={() => open("detail", p.id)}>
          {p.status === "PROPOSED" ? "조건 비교하기" : active(p) ? "진행 상황 보기" : "처리 내역 보기"}{" "}
          <ArrowRight size={16} />
        </button>
      </div>
    </article>
  );
  const visibleBookings = tab === 1 ? s.bookings : tripBookings;
  const refreshPanel = async () => {
    const latest = await refetch();
    if (latest.data && !latest.error) {
      set(previous=>previous && {...previous,version:latest.data.version});
      showIssue("");
    }
  };
  const monitorBar = s.monitor && (
    <section
      className="card monitorCard"
      style={{ marginBottom: "12px", padding: "14px 18px" }}
    >
      <div>
        <span className={"tag " + (s.monitor.active ? "green" : "quiet")}>
          {s.monitor.active ? "감시 중" : "감시 중지"}
        </span>
        <b>
          {" "}
          {s.monitor.mode === "demo"
            ? "심사 모의 감시"
            : s.monitor.mode === "test"
              ? "Gmail 테스트 라벨 감시"
              : "Gmail 가격 알림 감시"}
        </b>
        <p>
          예약 {s.monitor.bookingIds.length}건 ·{" "}
          {s.monitor.mode === "demo"
            ? "테스트 이벤트 직접 확인"
            : s.monitor.status === "retry"
              ? "연결 지연 · 5분 후 재시도"
              : s.monitor.lastAt
                ? "최근 확인 " + s.monitor.lastAt.slice(11, 16)
                : "첫 확인 대기 · 이후 5분 간격"}
        </p>
      </div>
      <div className="actions">
        {s.monitor.active ? (
          <>
            <button
              className="secondary"
              onClick={() => send({ action: "monitor_check" }, false)}
              disabled={mutation.isPending}
            >
              지금 확인
            </button>
            <button
              className="textbtn"
              onClick={() => { if(window.confirm("가격 감시와 자동 알림을 중지할까요? 예약과 기존 기록은 유지돼요.")) send({ action: "monitor_stop" }, false) }}
              disabled={mutation.isPending}
            >
              감시 중지
            </button>
          </>
        ) : (
          <button className="primary" onClick={() => open("setup")}>
            감시 다시 시작
          </button>
        )}
      </div>
    </section>
  );
  const bookings = (
    <div className="bookings">
      {!visibleBookings.length && <div className="card empty"><p>등록된 예약이 없어요.</p><button className="secondary" onClick={()=>open("setup")}>첫 예약 등록하기</button></div>}
      {visibleBookings.map((b) => (
        <button
          className="card booking"
          key={b.id}
          onClick={() => open("booking", b.id)}
        >
          <img src={photo(b)} alt="" />
          <div>
            <small>
              {b.kind === "hotel" ? <Hotel /> : <Plane />}
              {b.platform}
            </small>
            <h3>{b.title}</h3>
            <small>예약번호 {b.id}</small>
            <p>
              {period(b)} · {b.guests}명 · {won(b.total)}
            </p>
            {b.kind === "flight" && (b.depart_time || b.return_time) && (
              <small style={{ display: "block", marginTop: "3px", color: "var(--muted)" }}>
                {b.depart_time ? `출국 ${b.depart_time}` : ""}
                {b.depart_time && b.return_time ? " · " : ""}
                {b.return_time ? `귀국 ${b.return_time}` : ""}
              </small>
            )}
          </div>
          <ChevronRight size={18} />
        </button>
      ))}
    </div>
  );
  const NOISE_LOG_ACTIONS = new Set([
    "REGISTERED",
    "APPROVED",
    "CONFIRMED",
    "REQUESTED",
    "CANCELLED",
    "MAIL_ATTEMPT",
    "MAIL_SENT",
    "MAIL_UNKNOWN",
    "ALERT_SENT",
    "PRICE_RECHECK",
    "HITL_INTERRUPT",
  ]);
  const isKeyLog = (h: Log) =>
    !NOISE_LOG_ACTIONS.has(h.action) &&
    !(
      h.action === "HOLD" &&
      (h.reason === "예약 정보가 불충분한 메일이에요." ||
        h.reason === "일치하는 예약을 하나로 특정할 수 없어요." ||
        h.reason === "메일 분석 지연")
    );
  const keyHistory = s.history.filter(isKeyLog);
  const history = (list: Log[]) => (
    <div className="card history">
      {list.length === 0 && <p className="empty">아직 기록이 없어요.</p>}
      {list.map((l) => {
        const Icon =
          l.action === "SILENCE"
            ? BellOff
            : l.action === "HOLD"
              ? Pause
              : l.action === "PROPOSE_SWITCH"
                ? ArrowDownRight
                : Activity;
        return (
          <button key={l.id} onClick={() => open("log", l.id)}>
            <span className={"round " + getMood(l.action)}>
              <Icon size={17} />
            </span>
            <div>
              <b>
                {labels[l.action]} <time>{l.at.slice(11, 16)}</time>
              </b>
              <p>{l.reason}</p>
            </div>
            <ChevronRight size={16} />
          </button>
        );
      })}
    </div>
  );
  return (
    <>
      <header>
        <div className="wrap bar">
          <button className="brand" onClick={() => nav(0)}>
            <ShieldCheck size={33} strokeWidth={2.35} />
            RebookGuard
          </button>
          <nav>
            {tabs.map((name, i) => (
              <button
                key={name}
                aria-current={tab === i ? "page" : undefined}
                onClick={() => nav(i)}
              >
                {name}
                {i === 2 && current.length > 0 && <span>{current.length}</span>}
              </button>
            ))}
          </nav>
          <div className="tools">
            {queue.length ? (
              <button className="demo" onClick={() => setQueue([])}>
                <Pause size={14} />
                재생 중단 ({queue.length})
              </button>
            ) : (
              <button className="demo" onClick={() => open("demo")}>
                <Play size={14} fill="currentColor" />
                데모 재생
              </button>
            )}
            <button
              className="settings"
              aria-label="여행 선호 설정"
              onClick={() => open("prefs")}
            >
              <SlidersHorizontal size={19} />
              <span>여행 선호</span>
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        {error && <div role="alert" className="watchConfirm">서버 연결이 끊겼어요. 마지막으로 확인한 정보를 표시합니다. <button onClick={()=>refetch()}>다시 연결</button></div>}
        {issue && !panel && (!s.manualGmail || tab!==0) && <div className="watchConfirm" role="alert">{issue}<button onClick={()=>showIssue("")}>닫기</button></div>}
        {tab === 0 && (
          <section className={"tripPlan hero tripBanner "+(!/도쿄|신주쿠|Tokyo/i.test(tripName)?"hero-neutral":"")}>
            <div className="tripIntro">
              <div className="heroLabel">
                {s.judge?"심사 재현 · 합성 예약":s.manualGmail?"Gmail 테스트":sampleTrip?"예시 여행":s.engine==="live"?"Gemini 분석":"로컬 분석"}
                <span className="sep"/>{tripBookings.length}건 등록
              </div>
              <h1>{tripName}</h1>
              <div className="tripMeta"><CalendarDays size={15}/>
                {s.profile.trip_start && s.profile.trip_end
                  ? s.profile.trip_start+" – "+s.profile.trip_end
                  : trip ? trip.start+" – "+trip.end : "여행 일정 설정"}
                {(s.profile.travelers || trip?.guests) && <><UsersRound size={15}/>{s.profile.travelers??trip?.guests}명</>}
              </div>
            </div>
            <div className="tripButtons">
              <button onClick={()=>open(s.monitor?.active?"prefs":"setup")}>
                {s.monitor?.active?"여행 계획 수정":s.setup?.step===2?"예약 등록 이어서 하기":s.setup?.step===3?"감시 설정 계속하기":"여행 시작 설정"}
                <ChevronRight size={16}/>
              </button>
              {!s.monitor?.active&&<button onClick={()=>open("prefs")}>여행 선호만 수정</button>}
            </div>
          </section>
        )}
        {s.manualGmail && tab===0 && (
          <section className="card manualGmail">
            <div className="sectionTitle">
              <h2>실제 Gmail · 단계별 테스트</h2>
              <span className="tag blue">
                {s.engine === "live" ? "Gemini 실시간" : "연동 대기"}
              </span>
            </div>
            <p>
              각 버튼은 준비된 Gmail 라벨을 읽고 분석 결과를 현재 장부에
              반영합니다.
            </p>
            <div className="manualSteps">
              {[
                ["1", "예약 확인서 수신", "840,000원 예약 등록"],
                ["2", "복합 약관 분석", "숨겨진 비용 · 환불 충돌 · 금액 미정"],
                ["3", "정상 특가 수신", "660,000원 특가 및 변경 제안"],
                ["4", "가격 정정 수신", "먼저 3단계 제안을 승인하세요."],
              ].map(([key, title, description], i) => {
                const done = s.manualGmail!.completed.includes(key);
                const ready =
                  (i === 0 || s.manualGmail!.completed.includes(String(i))) &&
                  (key !== "4" || canCorrect);
                return (
                  <button
                    key={key}
                    className={done ? "manualStep done" : "manualStep"}
                    disabled={mutation.isPending || !ready || done}
                    onClick={() => send({ action: "manual_gmail", key })}
                  >
                    <span>{done ? "✓ 완료" : `단계 ${key}`}</span>
                    <b>{title}</b>
                    <small>{description}</small>
                  </button>
                );
              })}
            </div>
            {s.manualGmail.completed.includes("3") &&
              !s.manualGmail.completed.includes("4") &&
              (canCorrect ? (
                <p>
                  변경 계획이 승인됐어요. 지금 가격 정정 메일을 받으면 승인
                  철회를 확인할 수 있어요.
                </p>
              ) : (
                <p>
                  정정 테스트는 3단계의 변경 계획을 승인하고 창을 닫은 뒤
                  진행해요. 다른 숙소를 선택하거나 신규 확정까지 진행했다면
                  처음부터 다시 테스트하세요.
                </p>
              ))}
            {mutation.isPending &&
              mutation.variables?.action === "manual_gmail" && (
                <p role="status">
                  Gmail 수신 및 Gemini 분석 중입니다. 잠시 기다려 주세요.
                </p>
              )}
            {issue && !panel && (
              <div role="alert" className="error flow-feedback">
                {issue}
                <button className="secondary" onClick={refreshPanel}>최신 상태 확인</button>
              </div>
            )}
            <div
              style={{
                display: "flex",
                gap: 16,
                flexWrap: "wrap",
                marginTop: 12,
              }}
            >
              <button className="textbtn" onClick={() => nav(3)}>
                판단 기록 확인 <ChevronRight size={15} />
              </button>
              <button
                className="textbtn"
                disabled={mutation.isPending}
                onClick={() => {
                  if (
                    window.confirm(
                      "테스트 장부를 비우고 1단계부터 다시 시작할까요?",
                    )
                  )
                    send({ action: "manual_reset" });
                }}
              >
                처음부터 다시 테스트
              </button>
            </div>
          </section>
        )}
        {tab === 0 ? (
          <>
            <WatchOverview key={s.monitor?.sessionId??"preview"} state={s} current={current}
              busy={mutation.isPending} checking={mutation.isPending&&mutation.variables?.action==="monitor_check"}
              check={()=>send({action:"monitor_check"},false)} stop={()=>send({action:"monitor_stop"},false)}
              setup={()=>open("setup")} openLog={id=>open("log",id)} openPlan={id=>open("detail",id)}/>
            <div className="columns">
              <section>
                {inbox.length > 0 && (
                  <article className="card" style={{ marginBottom: "14px" }}>
                    <div className="pair" style={{ marginBottom: "8px" }}>
                      <b>생성된 이벤트 ({inbox.length}건 · 직접 눌러 실행)</b>
                      <button
                        type="button"
                        className="textbtn"
                        onClick={() => setInbox([])}
                      >
                        목록 닫기
                      </button>
                    </div>
                    <div style={{ display: "grid", gap: "8px" }}>
                      {inbox.map((key) => {
                        const info = scenarios.find(([k]) => k === key);
                        if (!info) return null;
                        return (
                          <div
                            key={key}
                            style={{
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "center",
                              gap: "10px",
                              padding: "8px 10px",
                              borderRadius: "10px",
                              background: "#f4f6fa",
                            }}
                          >
                            <div>
                              <b style={{ fontSize: "13px", display: "block" }}>
                                {info[1]}
                              </b>
                              <small style={{ color: "var(--muted)" }}>
                                {info[2]}
                              </small>
                            </div>
                            <button
                              type="button"
                              className="secondary"
                              disabled={mutation.isPending}
                              onClick={() => {
                                setInbox((prev) =>
                                  prev.filter((item) => item !== key),
                                );
                                send({ action: "replay", key }, false);
                              }}
                            >
                              실행
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </article>
                )}
                <div className="sectionTitle">
                  <h2>
                    {current.some(p=>p.status!=="PROPOSED")?"진행 중인 변경":"예약 변경 기회"} <em>{current.length}</em>
                  </h2>
                  {seeAll(2)}
                </div>
                {inquiry && (
                  <article className="card inquiryCard">
                    <span className="tag amber">확인 필요</span>
                    <h3>{inquiry.title}</h3>
                    <p>{inquiry.reason}</p>
                    <button
                      className="primary"
                      onClick={() => open("log", inquiry.id)}
                    >
                      판매처 문의문 확인 <ChevronRight size={16} />
                    </button>
                  </article>
                )}
                {current.length ? (
                  current.map(offerCard)
                ) : inquiry ? null : (
                  <div className="card empty idleProposals">
                    <ShieldCheck />
                    <span>지금 확인할 변경 제안이 없어요.</span>
                    {!s.monitor?.active && <button className="textbtn" onClick={()=>open("demo")}>새 이벤트 재생</button>}
                  </div>
                )}
                <HotelOpportunities state={s} open={open} />
                <div className="sectionTitle next">
                  <h2>내 예약</h2>
                  {seeAll(1)}
                </div>
                {bookings}
              </section>
              <section>
                <div className="sectionTitle">
                  <h2>최근 판단 기록</h2>
                  {seeAll(3)}
                </div>
                {history(keyHistory.filter(h=>!h.bookingId||inTrip(h.bookingId)).slice(0,5))}
                {!!completedProposals.length && <section className="card settlement">
                  <h3>누적 정산 · {completedProposals.length}건</h3>
                  {hasSettlement && <strong>{saved<0?"추가 지출":"입금 확인 후 절약"} {won(Math.abs(saved))}</strong>}
                  {completedProposals.some(p=>p.refundMethod!=="user_confirmed")&&<p>모의 정산 {won(simulated)}</p>}
                  <details><summary>정산 내역 보기</summary>{completedProposals.map(p=>
                    <button key={p.id} onClick={()=>open("detail",p.id)}>{p.old.title} · {p.refundMethod==="user_confirmed"?"확인":"모의"} {won(p.gain)}<ChevronRight size={14}/></button>)}</details>
                </section>}
                <button className="prefs" onClick={() => open("prefs")}>
                  <SlidersHorizontal size={19} />
                  <div>
                    <b>나의 여행 선호</b>
                    <p>
                      {won(s.profile.minimum)} 이상 절약
                      {s.profile.breakfast ? " · 조식 필수" : ""}
                      {s.profile.payment_limit
                        ? " · 결제 한도 " + won(s.profile.payment_limit)
                        : ""}
                    </p>
                  </div>
                  <ChevronRight size={17} />
                </button>
              </section>
            </div>
            {s.judge && <a className="reviewEntry" href="/review">심사 재현실 · 평가 40건과 사용자 실험 <ArrowRight size={16}/></a>}
            <button className="caseLink" onClick={() => open("cases")}>
              <Activity size={18} />
              <span>실행 기록 7건 살펴보기</span>
              <small>약관 확인부터 정정·거절·환불까지</small>
              <ChevronRight size={16} />
            </button>
          </>
        ) : (
          <section className="sub">
            <div className="sectionTitle">
              <h1>{tabs[tab]}</h1>
              {tab === 1 && (
                <button className="primary" onClick={() => open("add")}>
                  <Plus size={17} />
                  예약 등록
                </button>
              )}
              {tab === 2 && <span>확인한 순절약액 {won(saved)} · 모의 {won(simulated)}</span>}
            </div>
            {tab === 1 ? (
              <>
                {monitorBar}
                {bookings}
              </>
            ) : tab === 2 ? (
              <>
                <h2>기존 예약 가격 변경</h2>
                {current
                  .filter((p) => !p.alternative || p.offer.title === p.old.title)
                  .map(offerCard)}
                {!current.some(
                  (p) => !p.alternative || p.offer.title === p.old.title,
                ) && (
                  <p className="card empty">
                    진행 중인 가격 변경 제안이 없어요.
                  </p>
                )}
                {current.some(
                  (p) => p.alternative && p.offer.title !== p.old.title,
                ) && (
                  <>
                    <h2 className="next">대안 숙소 변경 진행</h2>
                    {current
                      .filter(
                        (p) => p.alternative && p.offer.title !== p.old.title,
                      )
                      .map(offerCard)}
                  </>
                )}
                <HotelOpportunities state={s} open={open} />
                <h2 className="next">지난 제안</h2>
                {s.proposals.filter((p) => !active(p)).map(offerCard)}
              </>
            ) : (
              <>
                <div className="filters">
                  {[
                    ["key", "핵심 판단"],
                    ["PROPOSE_SWITCH", labels.PROPOSE_SWITCH],
                    ["SILENCE", labels.SILENCE],
                    ["HOLD", labels.HOLD],
                    ["WITHDRAW_PROPOSAL", labels.WITHDRAW_PROPOSAL],
                    ["all", "전체 (진행 포함)"],
                  ].map(([v, text]) => (
                    <button
                      className={filter === v ? "on" : ""}
                      onClick={() => setFilter(v)}
                      key={v}
                    >
                      {text}
                    </button>
                  ))}
                </div>
                {history(
                  filter === "key"
                    ? keyHistory
                    : filter === "all"
                      ? s.history
                      : s.history.filter((h) => h.action === filter),
                )}
                <AgentMemoryAndCostCard state={s} />
              </>
            )}
          </section>
        )}
        <footer>
          {s.judge ? "심사용 임시 장부 · 서버 종료 시 초기화" : "판매처의 예약 변경과 취소는 사용자가 직접 진행합니다."}
        </footer>
      </main>
      <Dialog.Root
        open={!!panel}
        onOpenChange={(v) => {
          if (!v && !mutation.isPending) set(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="overlay" />
          <Dialog.Content
            aria-describedby={undefined}
            className={
              panel?.type === "compare"
                ? "modal hotelModal"
                : panel?.type === "detail"
                  ? "modal proposal-modal"
                  : "modal"
            }
          >
            <div className="modalHead">
              <Dialog.Title>
                {panel &&
                  {
                    cases: "저장된 실행 기록",
                    setup: "여행 시작 설정",
                    compare: "숙소 변경 전략",
                    prefs: "여행 선호 설정",
                    demo: "데모 이벤트",
                    detail: "예약 조건 비교",
                    booking: "예약 상세",
                    log: "판단 기록 상세",
                    add: "예약 등록",
                  }[panel.type]}
              </Dialog.Title>
              <Dialog.Close aria-label="닫기" disabled={mutation.isPending}>
                <X />
              </Dialog.Close>
            </div>
            {issue && <div role="alert" className="error flow-feedback">{issue}
              <button type="button" className="secondary" onClick={refreshPanel}>최신 상태 확인</button>
            </div>}
            <fieldset disabled={mutation.isPending}>
              {panel?.type === "setup" && (
                <Onboarding
                  state={s}
                  send={send}
                  trip={trip}
                  refresh={() => refetch()}
                />
              )}
              {panel?.type === "cases" && <DecisionCases />}
              {panel?.type === "compare" && (
                <HotelCompare onRecheck={onRecheck} onPreferences={() => open("prefs")} state={s} send={send} bookingId={panel.id} candidateCode={panel.candidateCode} />
              )}
              {panel?.type === "detail" && selected && (
                <>
                  <Detail
                    key={selected.id}
                    onRecheck={onRecheck}
                    p={selected}
                    send={send}
                    testSession={!!s.manualGmail || !!s.judge}
                    judgeMode={!!s.judge}
                  />
                  {s.history.find((h) => h.id === selected.id) && (
                    <button
                      className="textbtn"
                      onClick={() => open("log", selected.id)}
                    >
                      최초 판단과 승인 이력 보기 <ChevronRight size={14} />
                    </button>
                  )}
                </>
              )}
              {panel?.type === "prefs" && (
                <Settings profile={s.profile} send={send} trip={trip} />
              )}
              {panel?.type === "demo" && (
                <Demo
                  s={s}
                  send={send}
                  pending={mutation.isPending}
                  stageEvents={() => {
                    setInbox([
                      "flight_deal",
                      "flight_layover",
                      "deal",
                      "breakfast",
                      "increase",
                      "better",
                    ]);
                    set(null);
                    nav(0);
                  }}
                  start={() => {
                    if (
                      confirm(
                        "등록한 예약과 이력을 초기화하고 6개 이벤트를 자동 재생할까요?",
                      )
                    )
                      mutation.mutate(
                        { action: "clear", version: s.version },
                        {
                          onSuccess: () => {
                            set(null);
                            nav(0);
                            setQueue([
                              "breakfast",
                              "small",
                              "deal",
                              "duplicate",
                              "increase",
                              "better",
                            ]);
                          },
                        },
                      );
                  }}
                />
              )}
              {panel?.type === "add" && <Add send={send} />}
              {panel?.type === "booking" && booking && (
                <BookingInfo b={booking} send={send} />
              )}
              {panel?.type === "log" && log && (
                <div key={log.id}>
                  <LogInfo
                    log={log}
                    send={s.openInquiry === log.id ? send : undefined}
                  />
                  <DecisionTrail
                    history={s.history}
                    log={log}
                    select={(id) => {
                      open("log", id);
                      document.querySelector(".modal")?.scrollTo(0, 0);
                    }}
                  />
                </div>
              )}
            </fieldset>
            {mutation.isPending && (
              <p role="status" className="busy">
                처리 중…
              </p>
            )}

          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      {notice && !panel && (
        <div role="status" className="toast">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}
    </>
  );
}

function platformManageUrl(platform: string): { label: string; url: string } {
  const key = platform.toLowerCase();
  if (key.includes("agoda") || key.includes("아고다")) {
    return {
      label: "Agoda 내 예약 관리 (취소 페이지)",
      url: "https://www.agoda.com/account/bookings.html",
    };
  }
  if (key.includes("trip") || key.includes("트립")) {
    return {
      label: "Trip.com 내 예약 관리 (취소 페이지)",
      url: "https://kr.trip.com/myaccount/bookings",
    };
  }
  if (key.includes("booking") || key.includes("부킹")) {
    return {
      label: "Booking.com 내 예약 관리 (취소 페이지)",
      url: "https://secure.booking.com/myreservations.html",
    };
  }
  if (key.includes("expedia") || key.includes("익스피디아")) {
    return {
      label: "Expedia 내 여행 (취소 페이지)",
      url: "https://www.expedia.co.kr/trips",
    };
  }
  if (key.includes("hotels") || key.includes("호텔스닷컴")) {
    return {
      label: "Hotels.com 내 여행 (취소 페이지)",
      url: "https://kr.hotels.com/trips",
    };
  }
  if (key.includes("airbnb") || key.includes("에어비앤비")) {
    return {
      label: "Airbnb 여행 관리 (취소 페이지)",
      url: "https://www.airbnb.co.kr/trips/v1",
    };
  }
  return {
    label: `${platform} 예약 관리·취소 검색`,
    url:
      "https://www.google.com/search?q=" +
      encodeURIComponent(`${platform} 예약 관리 취소`),
  };
}

function Detail({
  onRecheck,
  p,
  send,
  testSession,
  judgeMode,
}: {
  p: Proposal;
  send: Send;
  onRecheck: (version: number) => void;
  testSession: boolean;
  judgeMode: boolean;
}) {
  const a = p.old,
    b = p.offer;
  const [copied, setCopied] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [refundText, setRefundText] = useState("");
  const actualRefund = !!p.receipt && p.cancellationProof?.method !== "simulated_notice";
  const validRefund = /^\d+$/.test(refundText) && Number(refundText) <= (a.total ?? 0);
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [rechecking, setRechecking] = useState(false);
  const [recheckInfo, setRecheckInfo] = useState<{
    message: string;
    sourceUrl: string | null;
    checkedAt: string;
    changed: boolean;
  } | null>(null);
  const queryClient = useQueryClient();
  const recheckProposalPrice = async () => {
    setRechecking(true);
    try {
      const res = await fetch("/api/hotels/recheck", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          booking_id: a.id,
          proposal_id: p.id,
        }),
      });
      if (!res.ok) throw Error();
      const data = (await res.json()) as {
        version: number;
        message: string;
        sourceUrl: string | null;
        checkedAt: string;
        changed: boolean;
      };
      onRecheck(data.version);
      setRecheckInfo(data);
      void queryClient.invalidateQueries({ queryKey: ["state"] });
    } catch {
      setRecheckInfo({message: "검토 실패 · 새로고침해 주세요.", sourceUrl: null, checkedAt: "실패", changed: true});
    } finally {
      setRechecking(false);
    }
  };
  const rows: [string, (v: Booking) => string][] = [
    ["숙소·상품", (v) => v.title],
    ["예약처", (v) => v.platform],
    ["일정", period],
    ...(a.kind === "flight"
      ? ([
          [
            "운항 시간",
            (v: Booking) =>
              v.depart_time || v.return_time
                ? [
                    v.depart_time ? `출국 ${v.depart_time}` : "",
                    v.return_time ? `귀국 ${v.return_time}` : "",
                  ]
                    .filter(Boolean)
                    .join(" / ")
                : "미확인",
          ],
        ] as [string, (v: Booking) => string][])
      : []),
    ["인원", (v) => v.guests + "명"],
    ["상품", (v) => v.room],
    a.kind === "hotel"
      ? [
          "조식",
          (v) =>
            v.breakfast === null ? "미확인" : v.breakfast ? "포함" : "미포함",
        ]
      : [
          "경유",
          (v) => (v.direct === null ? "미확인" : v.direct ? "직항" : "경유"),
        ],
    [
      "무료 취소",
      (v) => (v.until ? date(v.until) + " " + v.until.slice(11, 16) : "미확인"),
    ],
    ["마감 후 취소 수수료", (v) => won(v.penalty)],
    ["세금 포함 총액", (v) => won(v.total)],
    ["별도 추가 비용", (v) => won(v.extra)],
  ];
  const stage = [
    "PROPOSED",
    "APPROVED",
    "CONFIRMED",
    "REQUESTED",
    "CANCELLED",
    "COMPLETED",
  ].indexOf(p.status);
  const actions = [
    ["approve", "변경 계획 승인"],
    ["confirm", "신규 예약 확정"],
    ["request", "취소 조건 재검증"],
    [judgeMode || !p.receipt ? "simulate_cancellation" : "check_cancellation", judgeMode || !p.receipt ? "취소 확인" : "Gmail 취소 확인 메일 검증"],
    ["refund", actualRefund ? "입금액 확인 및 정산" : "환불 확인"],
  ];
  const info = [
    "가격과 약관을 비교하고 변경 계획을 승인하세요.",
    "신규 예약을 확정한 뒤 다음 단계로 진행하세요.",
    "새 예약이 확정됐어요. 기존 예약 취소 조건을 다시 검증하세요.",
    judgeMode || !p.receipt ? "관리 링크의 위치를 확인한 뒤 아래에서 취소 확인을 재생하세요. 실제 예약은 취소하지 마세요." : "예약 관리 페이지에서 직접 취소하고 Gmail 취소 확인 메일을 검증하세요.",
    actualRefund ? "입금 내역을 확인하고 최종 환불 금액을 입력하세요." : "취소 확인을 마쳤어요. 다음 단계에서 환불을 재생해요.",
    "예약 변경이 완료됐어요.",
  ];
  function go(action: string) {
    send(
      {
        action,
        key: p.id,
        ...(action === "refund" && actualRefund ? {refund_amount: Number(refundText)} : {}),
        ...(action === "reject" && rejectReason.trim()
          ? { reason: rejectReason.trim() }
          : {}),
      },
      ["reject", "fail", "resolve_new_cancelled"].includes(action),
    );
  }
  return (
    <>
      <div className="pair">
        <h3>{a.title}</h3>
        {status(p.status)}
      </div>
      {stage >= 0 && (
        <>
          <div className="steps">
            {info.map((text, i) => (
              <span key={i} className={i <= stage ? "filled" : ""} />
            ))}
          </div>
          <div className="stage-heading">
            <small>{stage + 1} / 6</small>
            <h3>{["변경 제안 검토", "신규 예약 확정", "취소 조건 확인", "기존 예약 취소", "환불 확인", "변경 완료"][stage]}</h3>
            <p>{info[stage]}</p>
          </div>
        </>
      )}
      <div className="soft">
        <div className="pair">
          <b>{stage === 5 ? (p.refundMethod === "user_confirmed" ? (p.gain < 0 ? "추가 지출" : "확인한 순절약액") : "모의 절약액") : "제안 시 예상 절약액"}</b>
          <strong>{won(stage === 5 ? Math.abs(p.gain) : p.gain)}</strong>
        </div>
        {stage === 5 && p.refundMethod === "user_confirmed"
          ? <p>예상 절약액 {won(p.expectedGain ?? 0)} · 최종 환불액 {won(p.refund ?? 0)} · 신규 결제액 {won(p.receipt?.total ?? 0)}</p>
          : <p>예상 취소 수수료 {won(p.fee)} · 추가 비용 {won(b.extra)}</p>}
      </div>
      {stage === 4 && actualRefund && (
        <div className="guardbox">
          <label>최종 환불 입금액 (원)
            <input inputMode="numeric" placeholder="입금 내역을 확인한 뒤 입력" value={refundText}
              onChange={e => setRefundText(e.target.value.replace(/,/g,"").trim())} />
          </label>
          <p>예상 환불액 {won((a.total ?? 0)-p.fee)} · 신규 결제액 {won(p.receipt?.total ?? 0)}</p>
          {validRefund ? <strong>예상 대비 {won(Number(refundText)-(a.total ?? 0)+p.fee)} · 순절약액 {won(Number(refundText)-(p.receipt?.total ?? 0))}</strong>
            : <small>분할 환불은 모두 입금된 뒤 합계를 입력하세요. 최대 {won(a.total)}까지 가능해요.</small>}
        </div>
      )}
      {!!b.deposit && (
        <div className="guardbox">
          <b>반환 보증금 {won(b.deposit)}</b>
          <p>
            숙박비와 별도로 승인돼요. 일시 필요 한도는{" "}
            {won((b.total ?? 0) + (b.extra ?? 0) + b.deposit)}이에요.
          </p>
        </div>
      )}
      {stage === 1 && <CheckReceipt proposal={p} send={send} />}
      {p.receipt && (
        <p>
          신규 확정서 · {p.receipt.number} · {won(p.receipt.total)}
        </p>
      )}
      <section className="stage-task" aria-label="현재 단계 실행">

      {stage === 3 && (
        <div
          className="guardbox"
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "8px",
          }}
        >
          <div>
            <b>기존 예약 관리 페이지 열기</b>
            <p style={{ margin: "2px 0 0" }}>
              <small>
                {a.platform} · 예약번호 {a.id}
                {judgeMode || !p.receipt ? " · 테스트 진행 중" : " · 예약번호와 실제 환불액을 확인한 뒤 직접 취소하세요."}
              </small>
            </p>
          </div>
          <a
            className="secondary"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "6px",
              textDecoration: "none",
              padding: "8px 12px",
              borderRadius: "10px",
              fontSize: "13px",
              fontWeight: 600,
            }}
            href={platformManageUrl(a.platform).url}
            target="_blank"
            rel="noreferrer"
          >
            {platformManageUrl(a.platform).label} ↗
          </a>
        </div>
      )}
      {p.draft && p.status === "REQUESTED" && (
        <details>
          <summary>고객센터 문의 메일 (선택)</summary>
          <p className="letter">{p.draft}</p>
          <button
            className="textbtn"
            onClick={async () => {
              await navigator.clipboard.writeText(p.draft!);
              setCopied(true);
            }}
          >
            <Copy size={14} />
            {copied ? "복사했어요" : "초안 복사"}
          </button>
          {p.mailAttempted && (
            <small>
              발송을 시도했어요. Gmail 보낸편지함에서 결과를 확인하세요.
            </small>
          )}
          {p.status === "REQUESTED" && (!p.receipt || testSession) && (
            <small>모의 확정 및 테스트 장부에서는 초안 복사만 지원해요.</small>
          )}
          {p.status === "REQUESTED" && <HitlCancelPanel proposal={p} send={send} />}
        </details>
      )}
      {p.cancelCheckMessage && <p className="error">{p.cancelCheckMessage}</p>}
      {p.cancellationProof && (
        <section className="guardbox">
          <b>{p.cancellationProof.method === "simulated_notice" ? "취소 확인 완료 · 테스트 기록" : "Gmail 취소 확인 메일 대조 완료"}</b>
          <p>{p.cancellationProof.subject}</p>
          {p.cancellationProof.evidence && <p>{p.cancellationProof.geminiVerified ? "Gemini 교차 검증" : "원문 대조"} · {p.cancellationProof.evidence}</p>}
          <small>{p.cancellationProof.sender} · 예약번호 {p.cancellationProof.bookingId}</small>

        </section>
      )}
      {p.status === "ON_HOLD" && p.receipt && p.cancelCheckSince && !testSession && (
        <button className="secondary" onClick={() => go("check_cancellation")}>
          이미 취소했다면 Gmail 확인 메일 검증
        </button>
      )}
      {active(p) && stage >= 0 && stage < 2 && showRejectBox && (
        <section
          className="guardbox"
          style={{ display: "grid", gap: "8px", marginTop: "10px", background: "#f8fafc" }}
        >
          <div className="pair" style={{ alignItems: "center" }}>
            <b style={{ fontSize: "14px" }}>거절 이유 남기기 (다음부터 자동 반영)</b>
            <button type="button" className="textbtn" onClick={()=>setShowRejectBox(false)}>검토로 돌아가기</button>
          </div>
          <small style={{ color: "var(--muted)", lineHeight: 1.45 }}>
            구체적인 조건을 남기면 다음 추천에 반영해요. 이유를 남기지 않아도 이번 제안은 다시 알리지 않아요.
          </small>
          <input
            type="text"
            autoFocus
            aria-label="거절 사유"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            placeholder="예: 3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 거절"
            style={{
              width: "100%",
              boxSizing: "border-box",
              border: "1px solid #cbd5e1",
              borderRadius: "10px",
              padding: "10px 12px",
              background: "#ffffff",
              fontSize: "13px",
            }}
          />
          {!rejectReason && (
            <button
              type="button"
              className="textbtn"
              style={{ justifySelf: "start", fontSize: "12px", padding: "2px 0" }}
              onClick={() =>
                setRejectReason(
                  "3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 거절",
                )
              }
            >
              + 예시 사유 자동 입력 (저층 · 엘리베이터 인접 거절)
            </button>
          )}
          <div className="actions">
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setRejectReason("");
                send({ action: "reject", key: p.id }, true);
              }}
            >
              사유 없이 거절
            </button>
            <button
              type="button"
              className="primary"
              disabled={!rejectReason.trim()}
              onClick={() => go("reject")}
            >
              규칙 학습하고 거절
            </button>
          </div>
        </section>
      )}
      </section>
      {p.status === "ON_HOLD" && (
        <p className="error">
          기존 예약 취소를 중단했어요. 두 예약의 현재 상태를 먼저 확인하세요.
        </p>
      )}
      {p.status === "ON_HOLD" && p.recovery && (
        <section className="guardbox">
          <h3>두 예약 정리하기</h3>
          <p>
            예상 취소 수수료 · 기존 {won(p.recovery.oldFee)} / 신규{" "}
            {won(p.recovery.newFee)}
          </p>
          <p>
            {p.recovery.newFee === 0
              ? "신규 예약은 무료 취소 기간입니다. 먼저 예약처에 확인하세요."
              : "취소 전 양쪽 예약처의 실제 환불액을 확인하세요."}
          </p>
          <details>
            <summary>신규 예약 문의 초안</summary>
            <p>{p.recovery.draft}</p>
            <button
              className="textbtn"
              onClick={async () => {
                await navigator.clipboard.writeText(p.recovery!.draft);
                setCopied(true);
              }}
            >
              {copied ? "복사했어요" : "문의 초안 복사"}
            </button>
          </details>
          <button
            className="primary"
            onClick={() => {
              if (
                window.confirm(
                  "신규 예약이 취소되었고 기존 예약이 유효한가요? 로컬 기록만 변경됩니다.",
                )
              )
                go("resolve_new_cancelled");
            }}
          >
            신규 취소 확인 · 기존 예약 유지
          </button>
        </section>
      )}
      {p.status === "RECOVERED" && (
        <p>신규 예약 취소 확인을 기록했어요. 기존 예약을 유지합니다.</p>
      )}
      {p.plan.length > 0 && (
        <details className="guardbox stage-plan">
          <summary>단계별 변경 계획</summary>
          <ol>{p.plan.map((step, i) => <li key={i}>{step}</li>)}</ol>
        </details>
      )}
      {stage >= 0 && stage < 3 && (
        <section className="guardbox">
          <div className="pair">
            <b>변경 전 체크리스트</b>
            <span className="tag blue">직접 확인</span>
          </div>
          <p>
            추가 비용 포함 결제 상한 <strong>{won(p.ceiling)}</strong>
          </p>
          <p>
            예상 지출 {won((b.total ?? 0) + (b.extra ?? 0))} · 기존 예약 예상
            환불 {won((a.total ?? 0) - p.fee)}
          </p>
          {[
            "판매처에서 최종 가격과 재고 확인",
            "날짜 · 객실 · 인원 · 필수 조건 대조",
            "신규 확정서와 기존 무료 취소 시각 확인",
          ].map((item) => (
            <label key={item}>
              <input type="checkbox" /> {item}
            </label>
          ))}
          {stage === 0 && a.kind === "hotel" && (
            <div style={{ marginTop: "8px", display: "grid", gap: "6px" }}>
              <button
                type="button"
                className="secondary"
                disabled={rechecking}
                onClick={() => void recheckProposalPrice()}
              >
                {rechecking ? "저장 조건 검토 중…" : "저장 견적·수수료 재검토 (외부 조회 없음)"}
              </button>
              {recheckInfo && (
                <small>
                  <b>{recheckInfo.message}</b> · 조회 {recheckInfo.checkedAt}
                  {recheckInfo.sourceUrl && (
                    <>
                      {" · "}
                      <a
                        href={recheckInfo.sourceUrl}
                        target="_blank"
                        rel="noreferrer"
                      >
                        구글 호텔 검색
                      </a>
                    </>
                  )}
                </small>
              )}
            </div>
          )}
          <small>
            이 화면에서만 쓰는 메모입니다. 실시간 가격 조회나 결제는 하지
            않아요.
          </small>
        </section>
      )}
      <details className="guardbox stage-evidence" open={stage === 0} key={`compare-${stage}`}>
        <summary>예약 조건과 판단 상세</summary>
      <ProposalHighlights proposal={p} />
      <h3 className="comparison-heading">예약 조건 상세 비교</h3>
      <table>
        <thead>
          <tr>
            <th>조건</th>
            <th>기존 예약</th>
            <th>새 예약</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, get]) => (
            <tr key={name}>
              <td>{name}</td>
              <td>{get(a)}</td>
              <td>{get(b)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </details>
      <details>
        <summary>예약 원문 및 판단 근거</summary>
        <p>{a.source}</p>
        <p>{b.source}</p>
        <p>{p.reason}</p>
      </details>
      {active(p) && stage >= 0 && stage < actions.length && !showRejectBox && (
        <div className="actions flow-actions">
          {stage < 2 && !showRejectBox && (
            <button
              className="secondary"
              onClick={() => setShowRejectBox(true)}
            >
              {stage === 0 ? "기존 예약 유지 (거절 · 학습)" : "변경 중단"}
            </button>
          )}
          {stage === 1 && (
            <button className="secondary" onClick={() => go("fail")}>
              예약 실패
            </button>
          )}
          <button className="primary" disabled={stage === 4 && actualRefund && !validRefund} onClick={() => go(actions[stage][0])}>
            {actions[stage][1]}
          </button>
        </div>
      )}
      {p.status === "COMPLETED" && (
        <div className="actions flow-actions">
          <Dialog.Close className="primary">완료</Dialog.Close>
        </div>
      )}
    </>
  );
}

function Onboarding({
  state,
  send,
  trip,
  refresh,
}: {
  state: State;
  send: Send;
  trip?: Booking;
  refresh: () => void;
}) {
  const setup = state.setup ?? {
    step: 1,
    candidates: [],
    selected: [],
    errors: [],
  };
  const [chosen, setChosen] = useState<string[]>(setup.selected);
  const [manual, setManual] = useState(false);
  const [editing, setEditing] = useState<Booking>();
  const [connectError, setConnectError] = useState("");
  const [connecting, setConnecting] = useState(false);
  const candidateSignature = JSON.stringify(setup.candidates);
  useEffect(() => {
    setManual(false);
    setEditing(undefined);
  }, [candidateSignature]);
  const currentStep = Math.min(4, setup.step);
  const selected = state.bookings.filter((b) => setup.selected.includes(b.id));
  const isSample = (b: Booking) =>
    ["AGD-2026-88412", "TRP-2026-55190"].includes(b.id);
  const rows = [...state.bookings, ...setup.candidates].filter(
    (b) => state.judge || !isSample(b),
  );
  const toggle = (id: string) =>
    setChosen((previous) =>
      previous.includes(id)
        ? previous.filter((x) => x !== id)
        : [...previous, id],
    );
  return (
    <section className="onboarding">
      <ol className="setupSteps">
        {["여행 계획", "예약 가져오기", "감시 설정", "완료"].map((name, i) => (
          <li
            key={name}
            className={
              currentStep === i + 1
                ? "current"
                : currentStep > i + 1
                  ? "done"
                  : ""
            }
          >
            <span>{currentStep > i + 1 ? "✓" : i + 1}</span>
            {name}
          </li>
        ))}
      </ol>
      {currentStep === 1 && (
        <Settings profile={state.profile} trip={trip} send={send} onboarding />
      )}
      {currentStep === 2 && (
        <>
          <h2>이미 예매한 예약을 가져오세요</h2>
          <p>
            Gmail에서 최근 예약 확인서를 읽고 Gemini가 숙소명, 일정, 인원,
            금액과 취소 조건을 추출합니다. 확인한 예약만 장부에 등록돼요.
          </p>
          <div className="setupOptions">
            <button
              className="primary"
              disabled={state.judge || !state.gmailAvailable}
              onClick={() => {
                setManual(false);
                send({ action: "setup_import" }, false);
              }}
            >
              <Copy size={17} /> Gmail 예약 가져오기
            </button>
            <button
              className="secondary"
              onClick={() => {
                setEditing(undefined);
                setManual(!manual);
              }}
            >
              <Plus size={17} /> 직접 등록
            </button>
          </div>
          {state.judge ? (
            <p className="soft">
              심사 모드에서는 외부 Gmail을 호출하지 않아요. 준비된 예시 예약을
              선택하거나 직접 입력하세요.
            </p>
          ) : (
            !state.gmailAvailable && (
              <details className="guardbox">
                <summary>Gmail · Gemini 연결 설정</summary>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    setConnecting(true);
                    setConnectError("");
                    const fd = new FormData(e.currentTarget);
                    try {
                      const response = await fetch("/api/env-config", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify(Object.fromEntries(fd)),
                      });
                      if (!response.ok) throw Error();
                      refresh();
                    } catch {
                      setConnectError("연결 정보를 저장하지 못했어요.");
                    } finally {
                      setConnecting(false);
                    }
                  }}
                >
                  <label>
                    Gmail 주소
                    <input name="gmail_user" type="email" autoComplete="off" />
                  </label>
                  <label>
                    Gmail 앱 비밀번호
                    <input
                      name="gmail_app_password"
                      type="password"
                      autoComplete="off"
                    />
                  </label>
                  <label>
                    Gemini API 키
                    <input
                      name="google_api_key"
                      type="password"
                      autoComplete="off"
                    />
                  </label>
                  <button className="secondary" disabled={connecting}>
                    연결 정보 저장
                  </button>
                  {connectError && <p role="alert">{connectError}</p>}
                </form>
              </details>
            )
          )}
          {setup.scanned !== undefined && (
            <p role="status">
              최근 확인서 {setup.scanned}통 확인 · {setup.candidates.length}건
              확인 대기
              {setup.failed
                ? " · " + setup.failed + "통 정보 부족 또는 분석 지연"
                : ""}
            </p>
          )}
          {manual && (
            <div className="guardbox">
              <Add
                key={editing?.id ?? "new"}
                send={(cmd) => {
                  send(cmd, false);
                }}
                profile={state.profile}
                initial={editing}
                staged
              />
            </div>
          )}
          {setup.errors?.includes("GoogleRateLimitError") && (
            <p role="alert">
              Gemini 호출 한도에 도달했어요. 잠시 후 다시 가져오거나 직접 등록할
              수 있어요.
            </p>
          )}
          <h3>등록할 예약 확인</h3>
          {!rows.length && (
            <p className="empty">
              가져온 예약이 없습니다. Gmail에서 불러오거나 직접 등록하세요.
            </p>
          )}
          {rows.map((b) => {
            const pending = setup.candidates.some((q) => q.id === b.id);
            return (
              <article className="setupBooking" key={b.id}>
                <label className="setupCheck">
                  <input
                    type="checkbox"
                    aria-label={b.title + " 선택"}
                    checked={chosen.includes(b.id)}
                    onChange={() => toggle(b.id)}
                  />
                  <span>
                    {b.kind === "hotel" ? (
                      <Hotel size={18} />
                    ) : (
                      <Plane size={18} />
                    )}
                  </span>
                  <div>
                    <b>{b.title}</b>
                    <small>
                      {b.platform} · {b.id} · {period(b)} · {b.guests}명
                    </small>
                    <small>
                      {isSample(b)
                        ? "합성 예시"
                        : pending
                          ? "확인 대기"
                          : "기존 등록"}
                    </small>
                  </div>
                  <strong>{won(b.total)}</strong>
                </label>
                <details>
                  <summary>예약 조건과 원문 확인</summary>
                  <p>
                    {b.room} · 세금{" "}
                    {b.taxes === true
                      ? "포함"
                      : b.taxes === false
                        ? "미포함"
                        : "미확인"}{" "}
                    · 추가 비용 {won(b.extra)}
                  </p>
                  <p>
                    무료 취소 기한 {b.until ?? "미확인"} · 이후 수수료{" "}
                    {won(b.penalty)}
                  </p>
                  <p className="letter">{b.source}</p>
                </details>
                {pending && (
                  <button
                    className="textbtn"
                    onClick={() => {
                      setEditing(b);
                      setManual(true);
                    }}
                  >
                    추출 정보 수정
                  </button>
                )}
              </article>
            );
          })}
          <div className="actions flow-actions">
            <button
              className="secondary"
              onClick={() => send({ action: "setup_back" }, false)}
            >
              이전
            </button>
            <button
              className="primary"
              disabled={!chosen.some((id) => rows.some((b) => b.id === id))}
              onClick={() =>
                send(
                  {
                    action: "setup_confirm",
                    selected: chosen.filter((id) =>
                      rows.some((b) => b.id === id),
                    ),
                  },
                  false,
                )
              }
            >
              선택한 예약 확인 · 다음
            </button>
          </div>
        </>
      )}
      {currentStep === 3 && (
        <>
          <h2>가격 감시를 시작하세요</h2>
          <p>
            {state.judge
              ? "심사용 모의 모드에서 예시 가격 변동을 재현합니다."
              : state.manualGmail
                ? "테스트 전용 Gmail 라벨에서 가격 알림을 읽고 Gemini로 확인합니다."
                : "서버가 실행되는 동안 5분마다 Gmail 가격 알림을 읽고, 선택한 예약에 적용 가능한 특가인지 검토합니다."}
          </p>
          {selected.map((b) => (
            <div className="setupBooking pair" key={b.id}>
              <b>{b.title}</b>
              <span>{won(b.total)}</span>
            </div>
          ))}
          <div className="guardbox">
            <b>감시 조건</b>
            <p>
              최소 {won(state.profile.minimum)} 절약 ·{" "}
              {state.profile.breakfast ? "조식 필수" : "조식 자유"} ·{" "}
              {state.profile.payment_limit
                ? won(state.profile.payment_limit) + " 결제 한도"
                : "결제 한도 미설정"}
            </p>
            <small>
              기존 무료 취소 조건을 확인하고 사용자 승인 이후에만 변경 절차를
              진행합니다. OTA 실시간 가격 검색은 제공하지 않아요.
            </small>
          </div>
          {!state.judge && !state.gmailAvailable && (
            <p role="alert">
              Gmail과 Gemini 연결을 완료하려면 이전 단계에서 연결 정보를
              저장하세요.
            </p>
          )}
          <div className="actions flow-actions">
            <button
              className="secondary"
              onClick={() => send({ action: "setup_back" }, false)}
            >
              이전
            </button>
            <button
              className="primary"
              disabled={
                !selected.length || (!state.judge && !state.gmailAvailable)
              }
              onClick={() => send({ action: "monitor_start" }, false)}
            >
              <Activity size={17} />{" "}
              {state.judge ? "모의 감시 시작" : "가격 감시 시작"}
            </button>
          </div>
        </>
      )}
      {currentStep === 4 && (
        <div className="setupComplete">
          <CheckCircle2 size={44} />
          <h2>여행 예약 감시 준비 완료</h2>
          <p>
            {selected.length}건의 예약을{" "}
            {state.monitor?.mode === "demo" ? "모의 감시" : state.monitor?.mode === "test" ? "Gmail 테스트 라벨에서 감시" : "실제 Gmail 감시"}
            합니다.
          </p>
          {state.monitor?.lastAt && <p role="status">{state.monitor.status==="retry"?"연결 지연 · 5분 후 재시도": "확인 완료 · 새 판단 "+(state.monitor.lastDecisions??0)+"건"}</p>}
          <div className="actions flow-actions">
            <button className="secondary" onClick={() => send({ action: "monitor_check" }, false)}>
              지금 가격 확인
            </button>
            <Dialog.Close className="primary">대시보드로 이동</Dialog.Close>
          </div>
        </div>
      )}
    </section>
  );
}
type SnapshotCandidateRow = {
  quote: {
    code: string;
    title: string;
    rating: number;
    walk: number;
    size: number;
    total: number;
  };
  decision: string;
  manualSelectable?: boolean;
  beforeMemoryRank?: number;
  memoryRuleTriggered?: string;
  memoryEvidence?: string;
  gain: number | null;
  reason: string;
};

type SnapshotDiscoverResponse = {
  snapshotAt: string;
  ranking: string[];
  rankedRows: SnapshotCandidateRow[];
  memoryExcluded?: SnapshotCandidateRow[];
  meta: Record<
    string,
    {
      vendor: string;
      sourceUrl: string | null;
      isSynthetic?: boolean;
      checkedAt: string;
    }
  >;
};

function HotelOpportunityCard({
  booking,
  profile,
  rejectedTitles,
  version,
  open,
}: {
  booking: Booking;
  profile: Profile;
  rejectedTitles: string[];
  version: number;
  open: (type: Panel["type"], id?: string, candidateCode?: string) => void;
}) {
  const isVisible = (title: string) => title !== booking.title && !rejectedTitles.includes(title.trim().toLowerCase());
  const [failed, setFailed] = useState(false);
  const [reload, setReload] = useState(0);
  const [snapshot, setSnapshot] = useState<SnapshotDiscoverResponse | null>(
    null,
  );

  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    setSnapshot(null);
    setFailed(false);
    void (async () => {
      try {
        const res = await fetch("/api/hotels/discover", {
          method: "POST",
          signal: controller.signal,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            booking_id: booking.id,
            priority: profile.hotel_priority ?? "price",
            min_rating: profile.hotel_min_rating ?? 8.0,
            max_walk: profile.hotel_max_walk ?? 12,
          }),
        });
        if (cancelled) return;
        if (!res.ok) throw Error();
        const data = (await res.json()) as SnapshotDiscoverResponse;
        if (!cancelled) setSnapshot(data);
      } catch {
        if (!cancelled) setFailed(true);
      }
    })();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [
    booking.id,
    version,
    reload,
    profile.hotel_priority,
    profile.hotel_min_rating,
    profile.hotel_max_walk,
  ]);

  const displayRows =
    snapshot?.rankedRows
      .filter((row) => isVisible(row.quote.title))
      .slice(0, 4) ?? [];

  return (
    <article className="card hotelOpportunity">
      <div className="pair">
        <b>{booking.title} · {booking.id}</b>
        <small>
          {snapshot
            ? `모의 견적 · 저장한 여행 조건 기준 · ${snapshot.snapshotAt.slice(5, 10).replace("-", ".")} ${snapshot.snapshotAt.slice(11, 16)}`
            : failed ? "조회 지연" : "숙소 후보를 불러오는 중…"}
        </small>
      </div>
      {failed && <div className="watchConfirm" role="alert">추천을 불러오지 못했어요. <button onClick={()=>setReload(n=>n+1)}>다시 시도</button></div>}
      {snapshot?.memoryExcluded?.length ? (
        <details className="guardbox"><summary>개인 선호를 반영해 {snapshot.memoryExcluded.length}개 후보 제외</summary>
          {displayRows.map(row => row.beforeMemoryRank && snapshot.ranking.includes(row.quote.code) && <p key={row.quote.code}>{row.quote.title} · {row.beforeMemoryRank}순위 → {snapshot.ranking.indexOf(row.quote.code)+1}순위</p>)}
          {snapshot.memoryExcluded.map(row => <p key={row.quote.code}><b>{row.quote.title}</b> · {row.beforeMemoryRank ? row.beforeMemoryRank+"순위" : "직접 선택"} → 제외 · {row.memoryEvidence}<br />{row.memoryRuleTriggered}</p>)}
        </details>
      ) : null}
      {snapshot
        ? displayRows.map((row, idx) => {
            const meta = snapshot?.meta[row.quote.code];
            const isAltRecommended = row.decision === "PROPOSE_SWITCH";
            const badge = isAltRecommended
              ? idx === 0
                ? "우선 추천"
                : `대안 ${idx + 1}`
              : row.decision === "EXCLUDE"
                ? "조건 미충족"
                : row.decision === "SILENCE" ? "변경 기준 미달" : "확인 보류";
            return (
              <div
                className={
                  isAltRecommended ? "hotelCandidate" : "snapshotCandidate"
                }
                key={row.quote.code}
              >
                <span className="candidateIcon">
                  <Hotel size={23} />
                </span>
                <div>
                  <small>
                    {badge} · 평점 {row.quote.rating} · 역 도보 {row.quote.walk}
                    분{meta && !meta.isSynthetic ? ` · ${meta.vendor}` : ""}
                    {meta?.sourceUrl && (
                      <>
                        {" · "}
                        <a
                          href={meta.sourceUrl}
                          target="_blank"
                          rel="noreferrer"
                        >
                          구글 호텔 검색
                        </a>
                      </>
                    )}
                  </small>
                  <b>{row.quote.title}</b>
                  {!isAltRecommended && <small className="muted">{row.reason}</small>}
                  {(isAltRecommended || row.manualSelectable) && (
                    <button className="textbtn candidateAction" onClick={() => open("compare", booking.id, row.quote.code)}>이 숙소 선택 <ChevronRight size={14} /></button>
                  )}
                </div>
                <strong className={isAltRecommended || row.manualSelectable ? "" : "neutralAmount"}>
                  {(isAltRecommended || row.manualSelectable) && row.gain != null
                    ? won(row.gain)+" 절약" : "표시가 "+won(row.quote.total)}
                </strong>
              </div>
            );
          })
        : null}
      {snapshot && !displayRows.length && (
        <p>현재 여행 조건에 맞는 대안이 없어요.</p>
      )}
      <button
        className="secondary"
        onClick={() => open("compare", booking.id)}
      >
        추천 숙소 비교 · 변경하기 <ChevronRight size={16} />
      </button>
    </article>
  );
}

function HotelOpportunities({
  state,
  open,
}: {
  state: State;
  open: (type: Panel["type"], id?: string, candidateCode?: string) => void;
}) {
  const selectedIds =
    state.monitor?.active ? state.monitor.bookingIds : state.setup && state.setup.step >= 3 ? state.setup.selected : [];
  const rawHotels = state.bookings.filter(
    (b) =>
      b.kind === "hotel" && (!selectedIds.length || selectedIds.includes(b.id)),
  );
  const hotels = rawHotels;
  if (!hotels.length) return null;
  return (
    <section className="hotelOpportunities">
      <div className="sectionTitle">
        <h2>비슷한 숙소 추천</h2>
        <span className="tag blue">저장한 여행 조건 적용</span>
      </div>
      {hotels.map((booking) => (
        <HotelOpportunityCard
          key={booking.id}
          booking={booking}
          profile={state.profile}
          version={state.version}
          rejectedTitles={state.proposals.filter((p) => p.alternative && p.status === "REJECTED" && p.old.id === booking.id).map((p) => p.offer.title.trim().toLowerCase())}

          open={open}
        />
      ))}
    </section>
  );
}
function Settings({
  profile,
  send,
  trip,
  onboarding = false,
}: {
  profile: Profile;
  send: Send;
  trip?: Booking;
  onboarding?: boolean;
}) {
  const [p, update] = useState(profile);
  return (
    <>
      <section className="tripInputs guardbox">
        <h3>여행 기본 정보</h3>
        <p>등록한 여행에 맞는 예약과 숙소를 검토할 때 계속 사용해요.</p>
        <label>
          여행지
          <input
            value={p.destination ?? ""}
            placeholder="예: 일본 도쿄"
            onChange={(e) => update({ ...p, destination: e.target.value })}
          />
        </label>
        {trip && !p.trip_start && !p.trip_end && (
          <button
            id="tripDateHint"
            type="button"
            className="textbtn"
            onClick={() =>
              update({
                ...p,
                trip_start: trip.start,
                trip_end: trip.end,
                travelers: trip.guests,
              })
            }
          >
            기존 예약 일정·인원 불러오기
          </button>
        )}
        <div className="tripGrid">
          <label>
            출발일
            <input
              type="date"
              value={p.trip_start ?? ""}
              aria-describedby="tripDateHint"
              onChange={(e) =>
                update({ ...p, trip_start: e.target.value || null })
              }
            />
          </label>
          <label>
            종료일
            <input
              type="date"
              value={p.trip_end ?? ""}
              onChange={(e) =>
                update({ ...p, trip_end: e.target.value || null })
              }
            />
          </label>
        </div>
        <label>
          여행 인원
          <input
            type="number"
            min={1}
            max={30}
            value={p.travelers ?? ""}
            placeholder={String(trip?.guests ?? 2)}
            onChange={(e) =>
              update({
                ...p,
                travelers: e.target.value ? Number(e.target.value) : null,
              })
            }
          />
        </label>
        <h3>숙소 선택 조건</h3>
        <label>
          희망 숙박 지역
          <input
            value={p.hotel_area ?? ""}
            placeholder="예: 신주쿠"
            onChange={(e) => update({ ...p, hotel_area: e.target.value })}
          />
        </label>
        <label>
          우선순위
          <select
            aria-label="우선순위"
            value={p.hotel_priority ?? "price"}
            onChange={(e) =>
              update({
                ...p,
                hotel_priority: e.target.value as Profile["hotel_priority"],
              })
            }
          >
            <option value="price">절약 금액</option>
            <option value="quality">높은 평점</option>
            <option value="walk">역 접근성</option>
          </select>
        </label>
        <div className="tripGrid">
          <label>
            최소 평점
            <input
              type="number"
              step=".1"
              min={0}
              max={10}
              value={p.hotel_min_rating ?? 8}
              onChange={(e) =>
                update({ ...p, hotel_min_rating: Number(e.target.value) })
              }
            />
          </label>
          <label>
            역 최대 도보(분)
            <input
              type="number"
              min={0}
              max={180}
              value={p.hotel_max_walk ?? 12}
              onChange={(e) =>
                update({ ...p, hotel_max_walk: Number(e.target.value) })
              }
            />
          </label>
        </div>
      </section>
      <div className="pair">
        <b>최소 절약 금액</b>
        <strong>{won(p.minimum)}</strong>
      </div>
      <input
        aria-label="최소 절약 금액"
        type="range"
        min={0}
        max={Math.max(300000, p.minimum)}
        step={5000}
        value={p.minimum}
        onChange={(e) => update({ ...p, minimum: +e.target.value })}
      />
      <div className="filters">
        {[30000, 50000, 100000, 150000].map((n) => (
          <button
            key={n}
            className={n === p.minimum ? "on" : ""}
            onClick={() => update({ ...p, minimum: n })}
          >
            {n / 10000}만 원
          </button>
        ))}
      </div>
      {(
        [
          ["breakfast", "숙소 조식 필수"],
          ["refundable", "무료 취소 가능 숙소만 제안"],
          ["direct", "직항 항공편만 제안"],
        ] as const
      ).map(([k, name]) => (
        <div className="pair setting" key={k}>
          <b>{name}</b>
          <Switch.Root
            className="switch"
            aria-label={name}
            checked={p[k]}
            onCheckedChange={(v) => update({ ...p, [k]: v })}
          >
            <Switch.Thumb />
          </Switch.Root>
        </div>
      ))}
      <section className="guardbox">
        <label>
          일시 결제 한도 (원)
          <input
            type="number"
            min={1}
            max={100000000}
            aria-label="일시 결제 한도"
            placeholder="제한 없음"
            value={p.payment_limit ?? ""}
            onChange={(e) =>
              update({
                ...p,
                payment_limit:
                  e.target.value === "" ? null : Number(e.target.value),
              })
            }
          />
        </label>
        <small>
          기존 예약이 환불되기 전 새로 쓸 수 있는 금액이에요. 추가 비용과 반환
          보증금 포함 한도를 넘으면 보류합니다.
        </small>
      </section>
      <ProfileEffect profile={p} original={profile} />
      <p>
        동일한 숙소와 객실을 비교해요. 저장하면 최근 특가와 진행 중인 제안을
        다시 확인합니다.
      </p>
      <div className="actions flow-actions">
        <button
          className="primary"
          onClick={() =>
            send(
              {
                action: onboarding ? "setup_plan" : "profile",
                profile: {
                  ...p,
                  hotel_priority: p.hotel_priority ?? "price",
                  hotel_min_rating: p.hotel_min_rating ?? 8,
                  hotel_max_walk: p.hotel_max_walk ?? 12,
                },
              },
              !onboarding,
            )
          }
        >
          {onboarding ? "다음 · 예약 가져오기" : "선호 저장"}
        </button>
      </div>
    </>
  );
}

type Capture = Omit<Log, "trace"> & {
  trace: { tool: string; result: unknown }[];
  scenario: string;
};
const toolNames: Record<string, string> = {
  read_booking: "기존 예약 확인",
  read_offer: "특가 원문 대조",
  read_profile: "여행 선호 확인",
  read_history: "이전 판단 확인",
  verify_terms: "기본 조건 계산",
  price_breakfast: "조식 추가비 계산",
  retry: "검토 재시도",
};
function Archive() {
  const [runs, setRuns] = useState<Capture[]>([]);
  const [idx, setIdx] = useState(0);
  const [step, setStep] = useState(0);
  const [error, setError] = useState(false);
  const run = runs[idx];
  async function load() {
    try {
      const response = await fetch("/captures.json");
      if (!response.ok) throw Error();
      setRuns(await response.json());
      setError(false);
    } catch {
      setError(true);
    }
  }
  return (
    <details
      className="guardbox"
      onToggle={(e) => {
        if (e.currentTarget.open && !runs.length) void load();
      }}
    >
      <summary>실제 AI 기록 재생</summary>
      <p>
        합성 입력으로 실행한 Gemini 기록입니다. 재생 중에는 API 호출이나 예약
        변경이 없습니다.
      </p>
      {error && <p>실행 기록을 불러오지 못했어요.</p>}
      {run && (
        <>
          <select
            aria-label="실행 사례"
            value={idx}
            onChange={(e) => {
              setIdx(+e.target.value);
              setStep(0);
            }}
          >
            {runs.map((r, i) => (
              <option key={r.id} value={i}>
                {r.scenario}
              </option>
            ))}
          </select>
          <p>{run.offer?.source}</p>
          {run.trace.slice(0, step).map((t, i) => (
            <div key={i} className="soft" style={{ marginBottom: "8px" }}>
              <b>
                {i + 1} · {toolNames[t.tool] ?? t.tool}
              </b>
              <p style={{ margin: "4px 0 0", fontSize: "13px" }}>
                {t.tool === "price_breakfast"
                  ? "조식 미포함 인원과 숙박일수를 곱해 실제 추가 비용을 검증했어요."
                  : "예약 조건과 약관 정보를 확인했어요."}
              </p>
            </div>
          ))}
          {step > run.trace.length ? (
            <>
              {run.trace.some((t) => t.tool === "price_breakfast") &&
                run.original?.total &&
                run.offer?.total && (
                  <div className="soft">
                    <b>약관 검토 전후</b>
                    <p>
                      표시 가격 차이 {won(run.original.total - run.offer.total)}{" "}
                      → 실제 조건 반영 {won(run.gain)}
                    </p>
                    <small>
                      로컬 규칙은 부분 조식 문구에서 보류합니다. AI는 원문에서
                      적용 인원과 단가를 추출해 계산 도구로 검증했어요.
                    </small>
                  </div>
                )}
              <LogInfo log={run} />
            </>
          ) : (
            <button className="primary" onClick={() => setStep(step + 1)}>
              {step === run.trace.length ? "최종 판단 보기" : "다음 도구 보기"}
            </button>
          )}
          <button className="textbtn" onClick={() => setStep(0)}>
            처음부터
          </button>
        </>
      )}
    </details>
  );
}

function Demo({
  s,
  send,
  start,
  stageEvents,
  pending,
}: {
  s: State;
  send: Send;
  start: () => void;
  stageEvents: () => void;
  pending: boolean;
}) {
  const featuredKeys = new Set(featuredScenarios.map(([k]) => k));
  const extraScenarios = scenarios.filter(([k]) => !featuredKeys.has(k));
  const [mirrorGmail, setMirrorGmail] = useState(false);
  return (
    <>
      <div className="pair">
        <b>{s.now.slice(0, 16).replace("T", " ")} · 도쿄</b>
        <span className="tag blue">
          {s.engine === "live" ? "Deep Agents" : "로컬 규칙"}
        </span>
      </div>
      <a className="reviewEntry" href="/review">심사 재현실 · 평가 40건과 사용자 실험 <ArrowRight size={16}/></a>
      {!s.judge && (
        <div
          className="guardbox"
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "10px",
            marginTop: "6px",
          }}
        >
          <div style={{ fontSize: "13px" }}>
            <b>{s.engine === "live" ? "Deep Agents (Gemini) 켜짐" : "로컬 규칙 모드"}</b>
            <div style={{ color: "var(--muted)", fontSize: "12px" }}>
              {s.engine === "live"
                ? "영문·외화 환산, AGENTS.md 학습, 토큰 계측 활성화"
                : "영문·외화/라이브 시연은 Gemini를 켜세요"}
            </div>
          </div>
          <button
            type="button"
            className={s.engine === "live" ? "secondary" : "primary"}
            disabled={!s.liveAvailable || pending || (s.engine==="live" && !!s.monitor?.active)}
            onClick={() =>
              send(
                { action: "engine", key: s.engine === "live" ? "local" : "live" },
                false,
              )
            }
          >
            {s.liveAvailable
              ? s.engine === "live"
                ? s.monitor?.active ? "감시 중 · Gemini 사용" : "로컬로 전환"
                : "Gemini 켜기"
              : "API 키 필요"}
          </button>
        </div>
      )}
      {pending && (
        <div className="soft" style={{ fontSize: "13px", fontWeight: 600 }}>
          {s.engine === "live"
            ? "Deep Agents(Gemini)가 원문과 메모리를 분석 중입니다…"
            : "이벤트를 처리하고 있습니다…"}
        </div>
      )}
      {s.manualGmail ? (
        <p>
          이 장부는 Gmail 테스트 전용입니다. 단계별 수신은 대시보드에서
          진행하세요.
        </p>
      ) : (
        <>
          <div className="pair" style={{ alignItems: "center", marginTop: "6px" }}>
            <b style={{ fontSize: "13px" }}>핵심 시연 시나리오</b>
            {!s.judge && s.gmailAvailable && (
              <label
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "5px",
                  fontSize: "12px",
                  color: "var(--muted)",
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={mirrorGmail}
                  onChange={(e) => setMirrorGmail(e.target.checked)}
                />
                Gmail로도 메일 받기
              </label>
            )}
          </div>
          <div className="demoGrid">
            {featuredScenarios.map(([key, title, sub]) => (
              <button
                key={key}
                disabled={pending}
                onClick={() =>
                  send({ action: "replay", key, send_mail: mirrorGmail })
                }
              >
                <b>{title}</b>
                <p>{sub}</p>
              </button>
            ))}
          </div>
          <details style={{ marginTop: "10px" }}>
            <summary style={{ cursor: "pointer", fontSize: "13px", fontWeight: 600 }}>
              추가 테스트 시나리오 ({extraScenarios.length}개) · 자동 재생
            </summary>
            <div style={{ display: "grid", gap: "8px", margin: "10px 0 12px" }}>
              <button className="secondary w-full" onClick={stageEvents}>
                <Play size={15} /> 이벤트 목록 생성 (직접 눌러 실행)
              </button>
              <button className="secondary w-full" onClick={start}>
                <Play size={15} /> 6개 이벤트 자동 재생
              </button>
            </div>
            <div className="demoGrid">
              {extraScenarios.map(([key, title, sub]) => (
                <button
                  key={key}
                  disabled={pending}
                  onClick={() =>
                    send({ action: "replay", key, send_mail: mirrorGmail })
                  }
                >
                  <b>{title}</b>
                  <p>{sub}</p>
                </button>
              ))}
            </div>
          </details>
        </>
      )}
      <Archive />
      {!s.judge && <CloudWatchButton />}
      {!s.manualGmail && (
        <div className="actions">
          {[
            ["clear", "빈 이력으로 시작"],
            ["reset", "첫 화면 복원"],
          ].map(([action, text]) => (
            <button
              className="secondary"
              key={action}
              onClick={() => {
                if (confirm("등록한 예약과 진행 상태를 초기화할까요?"))
                  send({ action });
              }}
            >
              <RotateCcw size={15} />
              {text}
            </button>
          ))}
        </div>
      )}
    </>
  );
}

function FormattedSource({ text }: { text: string }) {
  const lines = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  return (
    <div
      style={{
        background: "#f8fafc",
        border: "1px solid #e6ecf3",
        borderRadius: "10px",
        padding: "12px 14px",
        display: "grid",
        gap: "6px",
        fontSize: "13px",
        lineHeight: 1.55,
      }}
    >
      {lines.map((line, i) => {
        const match = line.match(/^([^:：]{1,18})[:：]\s*(.+)$/);
        if (match) {
          return (
            <div
              key={i}
              style={{
                display: "grid",
                gridTemplateColumns: "92px 1fr",
                gap: "8px",
                alignItems: "start",
              }}
            >
              <span style={{ color: "var(--muted)", fontWeight: 600 }}>
                {match[1].trim()}
              </span>
              <span style={{ color: "var(--ink)", wordBreak: "keep-all" }}>
                {match[2].trim()}
              </span>
            </div>
          );
        }
        return (
          <div
            key={i}
            style={{
              color: i === 0 ? "var(--ink)" : "var(--muted)",
              fontWeight: i === 0 ? 600 : 400,
            }}
          >
            {line}
          </div>
        );
      })}
    </div>
  );
}

function BookingInfo({ b, send }: { b: Booking; send: Send }) {
  const infoRows: [string, string][] = [
    ["예약처", `${b.platform} (${b.id})`],
    ["일정 · 인원", `${b.start} ~ ${b.end} · ${b.guests}명`],
    ...(b.kind === "flight" && (b.depart_time || b.return_time)
      ? ([
          [
            "운항 시간",
            [
              b.depart_time ? `출국 ${b.depart_time}` : "",
              b.return_time ? `귀국 ${b.return_time}` : "",
            ]
              .filter(Boolean)
              .join(" · "),
          ],
        ] as [string, string][])
      : []),
    [
      "포함 조건",
      [
        b.kind === "hotel"
          ? b.breakfast === null
            ? "조식 미확인"
            : b.breakfast
              ? "조식 포함"
              : "조식 미포함"
          : b.direct === null
            ? "경유 미확인"
            : b.direct
              ? "직항"
              : "경유",
        b.taxes === null ? "세금 미확인" : b.taxes ? "세금 포함" : "세금 별도",
      ].join(" · "),
    ],
    [
      "무료 취소",
      b.until ? `${b.until.slice(0, 16).replace("T", " ")}까지` : "미확인",
    ],
    ["마감 후 수수료", won(b.penalty)],
  ];
  return (
    <>
      <h3>{b.title}</h3>
      <p style={{ color: "var(--muted)", fontSize: "13px" }}>
        {b.platform} · {b.id}
      </p>
      <div className="soft">
        <div className="pair">
          <b>
            {b.room} · {b.guests}명
          </b>
          <strong>{won(b.total)}</strong>
        </div>
        <p>
          {b.start} – {b.end}
        </p>
      </div>
      <div
        style={{
          background: "#f8fafc",
          border: "1px solid #e6ecf3",
          borderRadius: "12px",
          padding: "12px 14px",
          display: "grid",
          gap: "8px",
          fontSize: "13px",
        }}
      >
        {infoRows.map(([label, value]) => (
          <div
            key={label}
            style={{
              display: "flex",
              justifyContent: "space-between",
              gap: "12px",
              alignItems: "baseline",
            }}
          >
            <span style={{ color: "var(--muted)", flexShrink: 0 }}>{label}</span>
            <b style={{ color: "var(--ink)", textAlign: "right" }}>{value}</b>
          </div>
        ))}
      </div>
      <details className="guardbox">
        <summary>예약 확인서 원문 보기</summary>
        <div style={{ marginTop: "8px" }}>
          <FormattedSource text={b.source} />
        </div>
      </details>
      <OfferForm b={b} send={send} />
    </>
  );
}
function OfferForm({ b, send }: { b: Booking; send: Send }) {
  return (
    <details>
      <summary>같은 상품의 새 가격 비교</summary>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          const total = Number(data.get("price")),
            extra = Number(data.get("extra"));
          const meal = data.has("meal"),
            taxes = data.has("taxes");
          const until = String(data.get("until"));
          const offer = {
            ...b,
            id: crypto.randomUUID(),
            platform: "직접 입력",
            total,
            extra,
            breakfast: meal,
            taxes,
            until: until ? until + ":00+09:00" : null,
            penalty: null,
            source: [
              b.title,
              period(b),
              b.room,
              won(total),
              "추가비 " + won(extra),
              taxes ? "세금 포함" : "세금 미확인",
              meal ? "조식 포함" : "조식 제외",
              until,
            ].join(" · "),
          };
          send({ action: "offer", key: b.id, booking: offer });
        }}
      >
        <p>날짜, 인원, 객실 또는 항공편이 같은 상품의 견적을 입력하세요.</p>
        <div className="fields">
          <label>
            새 가격 (원)
            <input name="price" type="number" required min={1} />
          </label>
          <label>
            추가 비용 (원)
            <input
              name="extra"
              type="number"
              required
              min={0}
              defaultValue={0}
            />
          </label>
          <label className="col-span-2">
            무료 취소 종료 (도쿄)
            <input type="datetime-local" name="until" />
          </label>
        </div>
        <label>
          <input type="checkbox" name="taxes" /> 세금 포함 확인
        </label>
        {b.kind === "hotel" && (
          <label className="ml-4">
            <input type="checkbox" name="meal" /> 조식 포함
          </label>
        )}
        <div className="actions">
          <button className="primary">이 견적 검토하기</button>
        </div>
      </form>
    </details>
  );
}
function LogInfo({ log: l, send }: { log: Log; send?: Send }) {
  const modeLabel =
    l.engine === "live"
      ? "AI 검토"
      : l.engine === "archive"
        ? "저장된 AI 기록"
        : l.engine === "local"
          ? "기본 필터 (0원)"
          : "진행 기록";
  const costLabel = l.usage ? ` · 약 ${l.usage.estimatedKrw}원` : "";
  const hasDetails = Boolean(
    l.original || l.offer || l.terms?.length || l.usage || l.briefingPath,
  );
  return (
    <>
      {status(l.action)}
      <h3>{l.title}</h3>
      <p style={{ color: "var(--muted)", fontSize: "13px" }}>
        {l.at.slice(5, 16).replace("T", " ").replace("-", ".")} · {modeLabel}
        {costLabel}
      </p>
      <div className="soft">{l.reason}</div>
      <LogTelemetry log={l} />
      <Inquiry log={l} send={send} />
      <DecisionEvidence log={l} />
      {l.action === "HOTEL_REVIEW" && <ComparisonResult log={l} />}
      {hasDetails && (
        <details className="guardbox">
          <summary>원문 및 세부 내역 보기</summary>
          {l.usage && (
            <p style={{ fontSize: "12.5px", color: "var(--muted)" }}>
              모델 {l.usage.model} · {l.usage.llmCalls}회 확인 · 총{" "}
              {l.usage.totalTokens.toLocaleString("ko-KR")} 토큰 (예상 약{" "}
              {l.usage.estimatedKrw}원)
            </p>
          )}
          {l.terms?.map((item, i) => (
            <div key={i} style={{ marginTop: "6px" }}>
              <b>약관 확인 근거</b>
              <p>{item.source}</p>
              {item.cost && item.count && (
                <p>
                  {won(item.cost / item.count)} × {item.count} = {won(item.cost)}
                </p>
              )}
            </div>
          ))}
          {l.original && (
            <div style={{ marginTop: "8px" }}>
              <b>기존 예약 원문</b>
              <div style={{ marginTop: "4px" }}>
                <FormattedSource text={l.original.source} />
              </div>
            </div>
          )}
          {l.offer && (
            <div style={{ marginTop: "8px" }}>
              <b>특가 원문</b>
              <div style={{ marginTop: "4px" }}>
                <FormattedSource text={l.offer.source} />
              </div>
              <p style={{ marginTop: "6px" }}>
                취소 수수료 {won(l.fee)} · 예상 절약액 {won(l.gain)}
              </p>
            </div>
          )}
        </details>
      )}
    </>
  );
}

function DecisionCases() {
  type Bundle = {
    model: string;
    capturedAt: string;
    cases: { name: string; timeline: Log[] }[];
  };
  const { data, error } = useQuery<Bundle>({
    queryKey: ["decisions"],
    queryFn: async () => {
      const response = await fetch("/decisions.json");
      if (!response.ok) throw Error();
      return response.json();
    },
  });
  const [index, choose] = useState(1);
  const [step, jump] = useState<number | null>(null);
  if (!data)
    return (
      <p>{error ? "실행 기록을 읽지 못했어요." : "실행 기록을 불러오는 중…"}</p>
    );
  const run = data.cases[index];
  const pos = step ?? run.timeline.length - 1;
  const item = run.timeline[pos];
  return (
    <div className="caseView">
      <p>
        합성 예약으로 실행한 {data.model}와 서버의 판단 기록입니다. 앞의 여섯
        경로는 같은 견적에서 시작해요. 결제와 환불은 모의 처리했어요.
      </p>
      <div className="caseList">
        {data.cases.map((scenario, i) => (
          <button
            key={scenario.name}
            aria-pressed={index === i}
            onClick={() => {
              choose(i);
              jump(null);
            }}
          >
            {scenario.name}
          </button>
        ))}
      </div>
      <div className="casePath" aria-label="사례 처리 순서">
        {run.timeline.map((event, i) => (
          <button
            key={event.id}
            aria-pressed={pos === i}
            onClick={() => jump(i)}
          >
            <span>{i + 1}</span>
            {labels[event.action] ?? event.action}
          </button>
        ))}
      </div>
      <LogInfo key={item.id} log={item} />
      <a
        className="textbtn"
        download="rebook-decisions.json"
        href="/decisions.json"
      >
        전체 실행 기록 내려받기
      </a>
    </div>
  );
}

function Add({
  send,
  profile,
  initial,
  staged = false,
}: {
  send: Send;
  profile?: Profile;
  initial?: Booking;
  staged?: boolean;
}) {
  const [kind, setKind] = useState<Booking["kind"]>(initial?.kind ?? "hotel");
  const fallbackStart = staged ? (profile?.trip_start ?? "") : "2027-01-15";
  const fallbackEnd = staged ? (profile?.trip_end ?? "") : "2027-01-18";
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        const get = (k: string) => String(data.get(k) || "").trim();
        const amount = (k: string) => (get(k) === "" ? null : Number(get(k)));
        const flag = (k: string) => (get(k) === "" ? null : get(k) === "yes");
        send(
          {
            action: staged ? "setup_manual" : "add",
            key: initial?.id,
            booking: {
              id: get("id"),
              kind,
              title: get("title"),
              platform: get("platform"),
              room: get("room"),
              start: get("start"),
              end: get("end"),
              guests: Number(get("guests")),
              total: Number(get("total")),
              until: get("until") ? get("until") + ":00+09:00" : null,
              penalty: amount("fee"),
              taxes: staged ? flag("taxes") : true,
              breakfast:
                kind === "hotel"
                  ? staged
                    ? flag("breakfast")
                    : data.has("meal")
                  : null,
              direct: kind === "flight" ? flag("direct") : null,
              extra: staged ? amount("extra") : 0,
              source: initial?.source
                ? initial.source + "\\n사용자가 예약 정보를 직접 검토했습니다."
                : "직접 입력 · " +
                  get("title") +
                  " · " +
                  get("room") +
                  " · " +
                  get("total") +
                  "원",
            },
          },
          !staged,
        );
      }}
    >
      <p>
        예약 확인서나 항공권에 적힌 정보를 입력하세요. 금액은 전체 인원
        기준입니다.
      </p>
      <label>
        예약 유형
        <select
          aria-label="예약 유형"
          value={kind}
          onChange={(e) => setKind(e.target.value as Booking["kind"])}
        >
          <option value="hotel">숙소</option>
          <option value="flight">항공권</option>
        </select>
      </label>
      <div className="fields">
        {[
          [
            "title",
            kind === "hotel" ? "숙소명" : "출발지 ↔ 도착지",
            "text",
            initial?.title,
          ],
          ["id", "예약 번호", "text", initial?.id],
          ["platform", "예약처", "text", initial?.platform],
          [
            "room",
            kind === "hotel" ? "객실명" : "좌석 등급 · 편도/왕복",
            "text",
            initial?.room,
          ],
          [
            "start",
            kind === "hotel" ? "체크인" : "출발일",
            "date",
            initial?.start ?? fallbackStart,
          ],
          [
            "end",
            kind === "hotel" ? "체크아웃" : "귀국일 또는 편도 출발일",
            "date",
            initial?.end ?? fallbackEnd,
          ],
          [
            "guests",
            "인원",
            "number",
            initial?.guests ?? profile?.travelers ?? 2,
          ],
          ["total", "예약 총액 (원)", "number", initial?.total ?? ""],
          [
            "until",
            "무료 취소 종료 (한국 시간)",
            "datetime-local",
            (initial?.until
              ? new Date(Date.parse(initial.until) + 9 * 3600000)
                  .toISOString()
                  .slice(0, 16)
              : undefined) ?? (staged ? "" : "2027-01-12T23:59"),
          ],
          [
            "fee",
            "종료 후 취소 수수료 (원)",
            "number",
            initial?.penalty ?? (staged ? "" : 0),
          ],
        ].map(([key, label, type, value]) => (
          <label key={key}>
            {label}
            <input
              name={String(key)}
              type={String(type)}
              defaultValue={value ?? ""}
              required={!["until", "fee"].includes(String(key))}
              min={type === "number" ? (key === "fee" ? 0 : 1) : undefined}
            />
          </label>
        ))}
        {staged && (
          <>
            <label>
              세금 포함 여부
              <select
                name="taxes"
                defaultValue={
                  initial?.taxes == null ? "" : initial.taxes ? "yes" : "no"
                }
              >
                <option value="">미확인</option>
                <option value="yes">포함</option>
                <option value="no">미포함</option>
              </select>
            </label>
            <label>
              필수 추가 비용 (원)
              <input
                name="extra"
                type="number"
                min={0}
                defaultValue={initial?.extra ?? ""}
              />
            </label>
          </>
        )}
        {kind === "hotel" ? (
          staged ? (
            <label>
              조식 포함
              <select
                name="breakfast"
                defaultValue={
                  initial?.breakfast == null
                    ? ""
                    : initial.breakfast
                      ? "yes"
                      : "no"
                }
              >
                <option value="">미확인</option>
                <option value="yes">포함</option>
                <option value="no">미포함</option>
              </select>
            </label>
          ) : (
            <label>
              <input name="meal" type="checkbox" /> 조식 포함
            </label>
          )
        ) : (
          <label>
            직항 여부
            <select
              name="direct"
              defaultValue={
                initial?.direct == null ? "" : initial.direct ? "yes" : "no"
              }
            >
              <option value="">미확인</option>
              <option value="yes">직항</option>
              <option value="no">경유</option>
            </select>
          </label>
        )}
      </div>
      <div className="actions">
        <button className="primary">
          {staged ? "예약 확인 목록에 추가" : "예약 등록"}
        </button>
      </div>
    </form>
  );
}
function CloudWatchButton() {
  const [cloudError, setCloudError] = useState(false);
  const [cw, setCw] = useState<{ configured: boolean; active: boolean } | null>(
    null,
  );
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/cloud-watch")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => (d ? setCw(d) : setCloudError(true)))
      .catch(() => setCloudError(true));
  }, []);

  const toggle = async () => {
    if (!cw?.configured || busy) return;
    setBusy(true);
    try {
      const res = await fetch("/api/cloud-watch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: !cw.active }),
      });
      if (!res.ok) throw new Error();
      setCw(await res.json());
      setCloudError(false);
    } catch {
      setCloudError(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button
        className="textbtn"
        disabled={cloudError || !cw?.configured || busy}
        onClick={toggle}
      >
        {cloudError
          ? "클라우드 상태 확인 실패 · 새로고침 후 다시 시도"
          : !cw
            ? "☁️ 24시간 클라우드 감시 상태 확인 중..."
            : !cw.configured
              ? "☁️ 24시간 클라우드 감시 (GITHUB_TOKEN 필요)"
              : cw.active
                ? "☁️ 24시간 클라우드 감시: 켜짐 (클릭하여 끄기)"
                : "☁️ 24시간 클라우드 감시: 꺼짐 (클릭하여 켜기)"}
      </button>
      <small>
        매시간 실행 · 원격 저장소에 인증 정보와 REBOOK_STATE_KEY가 필요합니다.
        로컬 장부와 별도로 동작합니다.
      </small>
      <EmailRegisterPanel />
    </>
  );
}

function EmailRegisterPanel() {
  const [addr, setAddr] = useState(
    () => localStorage.getItem("rg_notify_email") || "",
  );
  const [status, setStatus] = useState("");
  const [sending, setSending] = useState(false);

  const saveAddr = (v: string) => {
    setAddr(v);
    localStorage.setItem("rg_notify_email", v.trim());
  };

  const sendTest = async () => {
    setSending(true);
    setStatus("");
    try {
      const res = await fetch("/api/send-email", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          to: addr.trim(),
          kind: "alert",
          subject: "호텔 그레이서리 신주쿠 예약 가격이 내려갔어요",
          body: "등록하신 이메일로 예약 가격 변동 알림이 정상적으로 도착하는지 확인하는 테스트 메일입니다.",
          net_gain_krw: 180000,
          booking_url: window.location.origin,
        }),
      });
      const data = await res.json();
      setStatus(
        res.ok
          ? `✅ 발송 완료 (${data.to || addr})`
          : `❌ ${data.detail || "발송 실패"}`,
      );
    } catch {
      setStatus("❌ 메일 발송 요청 실패");
    } finally {
      setSending(false);
    }
  };

  const [showKeys, setShowKeys] = useState(false);
  const [gKey, setGKey] = useState("");
  const [gMail, setGMail] = useState("");
  const [gPass, setGPass] = useState("");
  const [ghTok, setGhTok] = useState("");
  const [savingKeys, setSavingKeys] = useState(false);

  const saveKeys = async () => {
    setSavingKeys(true);
    setStatus("");
    try {
      const res = await fetch("/api/env-config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          google_api_key: gKey,
          gmail_user: gMail,
          gmail_app_password: gPass,
          github_token: ghTok,
        }),
      });
      if (res.ok) {
        setStatus("✅ 연동 키 저장 완료! 페이지를 새로고침합니다...");
        setTimeout(() => window.location.reload(), 600);
      } else {
        setStatus("❌ 키 저장 실패");
      }
    } catch {
      setStatus("설정 저장 요청에 실패했어요.");
    } finally {
      setSavingKeys(false);
    }
  };

  return (
    <div
      style={{
        marginTop: 10,
        padding: 10,
        border: "1px solid #e5e7eb",
        borderRadius: 10,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 6,
        }}
      >
        <span style={{ fontSize: 12, fontWeight: 600 }}>
          ✉️ 테스트 알림 수신 주소
        </span>
        <button
          className="textbtn"
          type="button"
          style={{ fontSize: 12 }}
          onClick={() => setShowKeys(!showKeys)}
        >
          🔑 {showKeys ? "키 설정 닫기" : "API · Gmail · GitHub 키 설정"}
        </button>
      </div>
      <div style={{ display: "flex", gap: 6 }}>
        <input
          type="email"
          value={addr}
          onChange={(e) => saveAddr(e.target.value)}
          placeholder="your@gmail.com"
          style={{
            flex: 1,
            padding: "6px 8px",
            borderRadius: 6,
            border: "1px solid #d1d5db",
            fontSize: 13,
          }}
        />
        <button
          className="secondary"
          type="button"
          disabled={sending}
          onClick={sendTest}
        >
          {sending ? "발송 중..." : "테스트 발송"}
        </button>
      </div>
      {showKeys && (
        <div
          style={{
            marginTop: 10,
            display: "grid",
            gap: 6,
            paddingTop: 8,
            borderTop: "1px dashed #e5e7eb",
          }}
        >
          <input
            type="password"
            value={gKey}
            onChange={(e) => setGKey(e.target.value)}
            placeholder="GOOGLE_API_KEY (Gemini API 키)"
            style={{
              padding: "6px 8px",
              borderRadius: 6,
              border: "1px solid #d1d5db",
              fontSize: 12,
            }}
          />
          <input
            type="email"
            value={gMail}
            onChange={(e) => setGMail(e.target.value)}
            placeholder="GMAIL_USER (비워두면 기존 계정 유지)"
            style={{
              padding: "6px 8px",
              borderRadius: 6,
              border: "1px solid #d1d5db",
              fontSize: 12,
            }}
          />
          <input
            type="password"
            value={gPass}
            onChange={(e) => setGPass(e.target.value)}
            placeholder="GMAIL_APP_PASSWORD (구글 16자리 앱 비밀번호)"
            style={{
              padding: "6px 8px",
              borderRadius: 6,
              border: "1px solid #d1d5db",
              fontSize: 12,
            }}
          />
          <input
            type="password"
            value={ghTok}
            onChange={(e) => setGhTok(e.target.value)}
            placeholder="GITHUB_TOKEN (24시간 클라우드 감시 제어용)"
            style={{
              padding: "6px 8px",
              borderRadius: 6,
              border: "1px solid #d1d5db",
              fontSize: 12,
            }}
          />
          <button
            className="primary"
            type="button"
            disabled={savingKeys}
            onClick={saveKeys}
          >
            {savingKeys ? "저장 중..." : "💾 .env에 키 저장 및 즉시 적용"}
          </button>
        </div>
      )}
      {status && <div style={{ fontSize: 12, marginTop: 6 }}>{status}</div>}
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    {location.pathname === "/review" ? <ReviewLab /> : <Dashboard />}
  </QueryClientProvider>,
);
