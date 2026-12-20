import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
  useMutation,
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
  CircleAlert,
  Copy,
  RotateCcw,
} from "lucide-react";
import {
  request,
  won,
  period,
  date,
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
import { assessProposal } from "./proposalAssessment";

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
  type: "compare" | "demo" | "prefs" | "add" | "log" | "detail" | "booking";
  id?: string;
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
    [filter, setFilter] = useState("all");
  const [issue, showIssue] = useState("");
  const [queue, setQueue] = useState<string[]>([]);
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
  const open = (type: Panel["type"], id?: string) => {
    setQueue([]);
    showIssue("");
    set({ type, id, version: s.version });
  };
  const send: Send = (cmd, close = true) => {
    if (mutation.isPending) return;
    showIssue("");
    mutation.mutate(
      { ...cmd, version: panel?.version ?? s.version },
      {
        onSuccess: (data) => {
          const last = data.history[0];
          const msg =
            cmd.action === "profile"
              ? "여행 선호를 저장했어요."
              : cmd.action === "add"
                ? "예약을 등록했어요."
                : cmd.action === "reset" || cmd.action === "clear"
                  ? "데모를 초기화했어요."
                  : cmd.action === "engine"
                    ? "판단 모드를 변경했어요."
                    : last?.id !== s.history[0]?.id
                      ? last?.reason
                      : "이벤트가 반영됐어요.";
          tell(msg || "완료했어요.");
          if (close) set(null);
          else set((p) => (p ? { ...p, version: data.version } : null));
        },
      },
    );
  };
  const current = s.proposals.filter(active),
    saved = s.proposals
      .filter((p) => p.status === "COMPLETED")
      .reduce((sum, p) => sum + p.gain, 0);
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
          <h3>{p.old.title}</h3>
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
          <small>새 예약</small>
          <strong>{won(p.offer.total)}</strong>
        </div>
        <div className="saving">
          <small>예상 절약액</small>
          <strong>{won(p.gain)}</strong>
        </div>
      </div>
      <ProposalHighlights proposal={p} compact />
      {active(p) &&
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
          {p.old.until && Date.parse(p.old.until) > Date.parse(s.now)
            ? "무료 취소 " +
              date(p.old.until) +
              " " +
              p.old.until.slice(11, 16) +
              "까지"
            : "취소 정책 확인 필요"}
        </span>
        <button className="primary" onClick={() => open("detail", p.id)}>
          {p.status === "PROPOSED" ? "조건 비교하기" : "진행 상황 보기"}{" "}
          <ArrowRight size={16} />
        </button>
      </div>
    </article>
  );
  const bookings = (
    <div className="bookings">
      {s.bookings.map((b) => (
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
            <p>
              {period(b)} · {b.guests}명
            </p>
          </div>
          <ChevronRight size={18} />
        </button>
      ))}
    </div>
  );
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
        {tab === 0 ? (
          <>
            <section className="hero">
              <div className="intro">
                <div className="heroLabel">
                  <span className="dot" />{" "}
                  {s.engine === "live" ? "Deep Agents" : "로컬 데모"}
                  <span className="sep" />{" "}
                  {s.now.slice(5, 10).replace("-", ".")} {s.now.slice(11, 16)}{" "}
                  기준
                </div>
                <h1>도쿄, 일본</h1>
                <div className="dates">
                  <CalendarDays />
                  2027. 1. 15 – 1. 18
                  <span />
                  3박 4일 <UsersRound />
                  2명
                </div>
              </div>
              <div className="summary">
                <div>
                  <small>관리 중인 예약</small>
                  <strong>{s.bookings.length}건</strong>
                </div>
                <div>
                  <small>예상 절약액</small>
                  <strong>
                    {won(current.reduce((x, p) => x + p.gain, 0))}
                  </strong>
                </div>
              </div>
            </section>
            {s.bookings.some((b) => b.kind === "hotel") && (
              <button className="hotelLaunch" onClick={() => open("compare")}>
                <Hotel size={22} />
                <span>
                  <b>비슷한 숙소 비교</b>
                  <small>추가 요금과 환불 약관까지 확인해요</small>
                </span>
                <ChevronRight />
              </button>
            )}
            <div className="columns">
              <section>
                <div className="sectionTitle">
                  <h2>
                    예약 변경 기회 <em>{current.length}</em>
                  </h2>
                  {seeAll(2)}
                </div>
                {current.length ? (
                  current.map(offerCard)
                ) : (
                  <div className="card empty">
                    <ShieldCheck />
                    지금 확인할 변경 제안이 없어요.
                    <button className="textbtn" onClick={() => open("demo")}>
                      새 이벤트 재생
                    </button>
                  </div>
                )}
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
                {history(s.history.slice(0, 5))}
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
              {tab === 2 && <span>모의 절약 확정 {won(saved)}</span>}
            </div>
            {tab === 1 ? (
              bookings
            ) : tab === 2 ? (
              <>
                {current.map(offerCard)}
                {!current.length && (
                  <p className="card empty">진행 중인 변경이 없어요.</p>
                )}
                <h2 className="next">지난 제안</h2>
                {s.proposals.filter((p) => !active(p)).map(offerCard)}
              </>
            ) : (
              <>
                <div className="filters">
                  {[
                    "all",
                    "PROPOSE_SWITCH",
                    "SILENCE",
                    "HOLD",
                    "WITHDRAW_PROPOSAL",
                  ].map((v) => (
                    <button
                      className={filter === v ? "on" : ""}
                      onClick={() => setFilter(v)}
                      key={v}
                    >
                      {labels[v] || "전체"}
                    </button>
                  ))}
                </div>
                {history(
                  s.history.filter(
                    (h) => filter === "all" || h.action === filter,
                  ),
                )}
              </>
            )}
          </section>
        )}
        <footer>
          RebookGuard · 모의 예약 환경 · 실제 메일 발송은 별도 확인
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
            <fieldset disabled={mutation.isPending}>
              {panel?.type === "compare" && (
                <HotelCompare state={s} send={send} />
              )}
              {panel?.type === "detail" && selected && (
                <Detail p={selected} send={send} />
              )}
              {panel?.type === "prefs" && (
                <Settings profile={s.profile} send={send} />
              )}
              {panel?.type === "demo" && (
                <Demo
                  s={s}
                  send={send}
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
              {panel?.type === "log" && log && <LogInfo log={log} />}
            </fieldset>
            {mutation.isPending && (
              <p role="status" className="busy">
                처리 중…
              </p>
            )}
            {issue && (
              <p role="alert" className="error">
                {issue}
              </p>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      {notice && (
        <div role="status" className="toast">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}
    </>
  );
}

function ProposalHighlights({
  proposal,
  compact = false,
}: {
  proposal: Proposal;
  compact?: boolean;
}) {
  const { benefits, tradeoffs } = assessProposal(proposal);

  if (compact) {
    const advantage =
      benefits.find((item) => item.title.startsWith("무료 취소 기한")) ??
      benefits[1] ??
      benefits[0];
    return (
      <div className="assessment-preview" aria-label="변경 장단점 요약">
        {advantage && (
          <div className="assessment-preview-item advantage">
            <CheckCircle2 size={16} />
            <b>장점</b>
            <span>{advantage.title}</span>
          </div>
        )}
        {tradeoffs[0] && (
          <div className="assessment-preview-item caution">
            <CircleAlert size={16} />
            <b>주의</b>
            <span>{tradeoffs[0].title}</span>
          </div>
        )}
      </div>
    );
  }

  return (
    <section className="assessment" aria-label="변경 시 장단점">
      <h3>변경 시 장단점</h3>
      <div className="assessment-grid">
        {[
          {
            title: "장점",
            items: benefits,
            tone: "advantage",
            Icon: CheckCircle2,
          },
          {
            title: "단점 및 주의사항",
            items: tradeoffs,
            tone: "caution",
            Icon: CircleAlert,
          },
        ].map(({ title, items, tone, Icon }) => (
          <div key={title} className={"assessment-box " + tone}>
            <h4>
              <Icon size={18} />
              {title}
            </h4>
            <ul>
              {items.map((item) => (
                <li key={item.title}>
                  <strong>{item.title}</strong>
                  <p>{item.detail}</p>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}

function Detail({ p, send }: { p: Proposal; send: Send }) {
  const a = p.old,
    b = p.offer;
  const [copied, setCopied] = useState(false);
  const rows: [string, (v: Booking) => string][] = [
    ["숙소·상품", (v) => v.title],
    ["예약처", (v) => v.platform],
    ["일정", period],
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
    ["confirm", "신규 예약 확정 재생"],
    ["request", "기존 예약 취소 요청 승인"],
    ["cancelled", "취소 확인 재생"],
    ["refund", "환불 확인 재생"],
  ];
  const info = [
    "최종 결제 가격을 확인한 뒤 새 예약을 진행하세요.",
    "새 예약 확정 전까지 기존 예약은 유지돼요.",
    "새 예약이 확정됐어요. 이 단계에서는 취소 초안만 저장돼요.",
    "기존 예약의 취소 확인을 기다리고 있어요.",
    "취소가 확인됐어요. 환불 확인 후 절약액에 반영돼요.",
    "모의 환불과 예약 변경이 완료됐어요.",
  ];
  function go(action: string) {
    send(
      { action, key: p.id },
      ["reject", "refund", "fail", "resolve_new_cancelled"].includes(action),
    );
  }
  return (
    <>
      <div className="pair">
        <h3>{a.title}</h3>
        {status(p.status)}
      </div>
      <div className="soft">
        <div className="pair">
          <b>{stage === 5 ? "모의 절약액" : "제안 시 예상 절약액"}</b>
          <strong>{won(p.gain)}</strong>
        </div>
        <p>
          기존 취소 수수료 {won(p.fee)} · 추가 비용 {won(b.extra)}
        </p>
      </div>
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
          <small>
            이 화면에서만 쓰는 메모입니다. 실시간 가격 조회나 결제는 하지
            않아요.
          </small>
        </section>
      )}
      <details>
        <summary>예약 원문 및 판단 근거</summary>
        <p>{a.source}</p>
        <p>{b.source}</p>
        <p>{p.reason}</p>
        {p.plan.map((step, i) => (
          <p key={i}>
            {i + 1}. {step}
          </p>
        ))}
      </details>
      {stage >= 0 && (
        <>
          <div className="steps">
            {info.map((text, i) => (
              <span key={i} className={i <= stage ? "filled" : ""} />
            ))}
          </div>
          <b>
            {stage + 1} / 6 · {info[stage]}
          </b>
        </>
      )}
      {p.draft && (
        <details>
          <summary>취소 요청 초안</summary>
          <p>{p.draft}</p>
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
          {p.mailAttempted && <small>발송을 시도했어요. Gmail 보낸편지함에서 결과를 확인하세요.</small>}
          {p.status==="REQUESTED" && !p.mailAttempted && <SendDraftEmailButton proposalId={p.id}
            subject={`[예약 취소 요청] ${p.old.title} (${p.old.id})`}
            body={p.draft!}
          />}
        </details>
      )}
      {active(p) && stage >= 0 && (
        <div className="actions">
          {stage < 2 && (
            <button className="secondary" onClick={() => go("reject")}>
              {stage === 0 ? "기존 예약 유지" : "변경 중단"}
            </button>
          )}
          {stage === 1 && (
            <button className="secondary" onClick={() => go("fail")}>
              실패 재생
            </button>
          )}
          <button className="primary" onClick={() => go(actions[stage][0])}>
            {actions[stage][1]}
          </button>
        </div>
      )}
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
    </>
  );
}

function Settings({ profile, send }: { profile: Profile; send: Send }) {
  const [p, update] = useState(profile);
  return (
    <>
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
          기존 예약이 환불되기 전 새로 쓸 수 있는 금액이에요. 추가 비용 포함
          한도를 넘으면 보류합니다.
        </small>
      </section>
      <p>
        동일한 숙소와 객실을 비교해요. 저장하면 최근 특가와 진행 중인 제안을
        다시 확인합니다.
      </p>
      <div className="actions">
        <button
          className="primary"
          onClick={() => send({ action: "profile", profile: p })}
        >
          선호 저장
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
            <details key={i}>
              <summary>
                {i + 1} · {toolNames[t.tool] ?? t.tool}
              </summary>
              <code>{t.tool}</code>
              <pre>{JSON.stringify(t.result, null, 2)}</pre>
            </details>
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

function Demo({ s, send, start }: { s: State; send: Send; start: () => void }) {
  return (
    <>
      <div className="pair">
        <b>{s.now.slice(0, 16).replace("T", " ")} · 도쿄</b>
        <span className="tag blue">
          {s.engine === "live" ? "Deep Agents" : "로컬 규칙"}
        </span>
      </div>
      <p>
        합성 예약을 사용하며 실제 결제나 메일 발송은 없어요. 재생 결과는 판단
        기록에서 확인하세요.
      </p>
      <Archive />
      <button className="primary w-full mb-4" onClick={start}>
        <Play size={15} /> 6개 이벤트 자동 재생
      </button>
      <div className="demoGrid">
        {scenarios.map(([key, title, sub]) => (
          <button key={key} onClick={() => send({ action: "replay", key })}>
            <b>{title}</b>
            <p>{sub}</p>
          </button>
        ))}
      </div>
      <button
        className="textbtn"
        disabled={!s.liveAvailable}
        onClick={() =>
          send(
            { action: "engine", key: s.engine === "live" ? "local" : "live" },
            false,
          )
        }
      >
        {s.liveAvailable
          ? s.engine === "live"
            ? "로컬 규칙으로 전환"
            : "Gemini 검토 활성화 (이후 입력 전송)"
          : "Gemini 연결에 GOOGLE_API_KEY가 필요해요"}
      </button>
      <CloudWatchButton />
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
    </>
  );
}

function BookingInfo({ b, send }: { b: Booking; send: Send }) {
  return (
    <>
      <h3>{b.title}</h3>
      <p>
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
      <b>예약 확인 내용</b>
      <p>{b.source}</p>
      <p>
        무료 취소 종료 · {b.until?.slice(0, 16).replace("T", " ") || "미확인"}
        <br />
        종료 후 취소 수수료 · {won(b.penalty)}
      </p>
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
function LogInfo({ log: l }: { log: Log }) {
  return (
    <>
      {status(l.action)}
      <h3>{l.title}</h3>
      <p>
        {l.at.slice(0, 16).replace("T", " ")} ·{" "}
        {l.engine === "live"
          ? "Deep Agents"
          : l.engine === "archive"
            ? "저장한 Gemini 검토"
            : l.engine === "local"
              ? "로컬 규칙"
              : "상태 처리"}
      </p>
      <div className="soft">{l.reason}</div>
      {l.terms?.map((item, i) => (
        <div key={i} className="guardbox">
          <b>약관 확인 근거</b>
          <p>{item.source}</p>
          {item.cost && item.count && (
            <p>
              {won(item.cost / item.count)} × {item.count} = {won(item.cost)}
            </p>
          )}
        </div>
      ))}
      {l.action === "HOTEL_REVIEW" && <ComparisonResult log={l} />}
      {l.original && (
        <>
          <b>기존 예약</b>
          <p>{l.original.source}</p>
        </>
      )}
      {l.offer && (
        <>
          <b>특가 원문</b>
          <p>{l.offer.source}</p>
          <p>
            취소 수수료 {won(l.fee)} · 예상 절약액 {won(l.gain)}
          </p>
        </>
      )}
      <details>
        <summary>실행 기록 보기</summary>
        <a
          className="text-blue-700 underline"
          download={"rebook-" + l.id + ".json"}
          href={
            "data:application/json;charset=utf-8," +
            encodeURIComponent(JSON.stringify(l, null, 2))
          }
        >
          JSON 내려받기
        </a>
        <pre>{JSON.stringify(l, null, 2)}</pre>
      </details>
    </>
  );
}

function Add({ send }: { send: Send }) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        const get = (k: string) => String(data.get(k) || "").trim();
        send({
          action: "add",
          booking: {
            id: get("id"),
            title: get("title"),
            kind: "hotel",
            platform: get("platform"),
            room: get("room"),
            start: get("start"),
            end: get("end"),
            guests: +get("guests"),
            total: +get("total"),
            until: get("until") + ":00+09:00",
            penalty: +get("fee"),
            taxes: true,
            breakfast: data.has("meal"),
            direct: null,
            extra: 0,
            source:
              "직접 입력 · " +
              get("title") +
              " · " +
              get("room") +
              " · " +
              get("total") +
              "원",
          },
        });
      }}
    >
      <p>도쿄 여행에 추가할 숙소를 입력하세요. 데모 초기화 시 삭제돼요.</p>
      <div className="fields">
        {[
          ["title", "숙소명"],
          ["id", "예약 번호"],
          ["platform", "예약처"],
          ["room", "객실명"],
          ["start", "체크인", "date", "2027-01-15"],
          ["end", "체크아웃", "date", "2027-01-18"],
          ["guests", "인원", "number", "2"],
          ["total", "세금 포함 총액 (원)", "number"],
          [
            "until",
            "무료 취소 종료 (도쿄)",
            "datetime-local",
            "2027-01-12T23:59",
          ],
          ["fee", "종료 후 취소 수수료 (원)", "number", "0"],
        ].map(([k, l, t, d]) => (
          <label key={k}>
            {l}
            <input
              name={k}
              type={t || "text"}
              defaultValue={d}
              required
              min={t === "number" ? (k === "fee" ? 0 : 1) : undefined}
            />
          </label>
        ))}
      </div>
      <label>
        <input name="meal" type="checkbox" /> 조식 포함
      </label>
      <div className="actions">
        <button className="primary">예약 등록</button>
      </div>
    </form>
  );
}
function CloudWatchButton() {
  const [cloudError, setCloudError] = useState(false);
  const [cw, setCw] = useState<{ configured: boolean; active: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/cloud-watch")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d ? setCw(d) : setCloudError(true))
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
        {cloudError ? "클라우드 상태 확인 실패 · 새로고침 후 다시 시도" : !cw
          ? "☁️ 24시간 클라우드 감시 상태 확인 중..."
          : !cw.configured
            ? "☁️ 24시간 클라우드 감시 (GITHUB_TOKEN 필요)"
            : cw.active
              ? "☁️ 24시간 클라우드 감시: 켜짐 (클릭하여 끄기)"
              : "☁️ 24시간 클라우드 감시: 꺼짐 (클릭하여 켜기)"}
      </button>
      <small>매시간 실행 · 원격 저장소에 인증 정보와 REBOOK_STATE_KEY가 필요합니다. 로컬 장부와 별도로 동작합니다.</small>
      <EmailRegisterPanel />
    </>
  );
}

function EmailRegisterPanel() {
  const [addr, setAddr] = useState(() => localStorage.getItem("rg_notify_email") || "");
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
          subject: "도쿄 신주쿠 호텔 갈아타기 테스트 알림",
          body: "등록하신 이메일로 RebookGuard 갈아타기 알림이 정상 발송됩니다.",
          net_gain_krw: 180000,
          booking_url: "http://127.0.0.1:8765",
        }),
      });
      const data = await res.json();
      setStatus(res.ok ? `✅ 발송 완료 (${data.to || addr})` : `❌ ${data.detail || "발송 실패"}`);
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
    <div style={{ marginTop: 10, padding: 10, border: "1px solid #e5e7eb", borderRadius: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
        <span style={{ fontSize: 12, fontWeight: 600 }}>✉️ 테스트 알림 수신 주소</span>
        <button className="textbtn" type="button" style={{ fontSize: 12 }} onClick={() => setShowKeys(!showKeys)}>
          🔑 {showKeys ? "키 설정 닫기" : "API · Gmail · GitHub 키 설정"}
        </button>
      </div>
      <div style={{ display: "flex", gap: 6 }}>
        <input
          type="email"
          value={addr}
          onChange={(e) => saveAddr(e.target.value)}
          placeholder="your@gmail.com"
          style={{ flex: 1, padding: "6px 8px", borderRadius: 6, border: "1px solid #d1d5db", fontSize: 13 }}
        />
        <button className="secondary" type="button" disabled={sending} onClick={sendTest}>
          {sending ? "발송 중..." : "테스트 발송"}
        </button>
      </div>
      {showKeys && (
        <div style={{ marginTop: 10, display: "grid", gap: 6, paddingTop: 8, borderTop: "1px dashed #e5e7eb" }}>
          <input
            type="password"
            value={gKey}
            onChange={(e) => setGKey(e.target.value)}
            placeholder="GOOGLE_API_KEY (Gemini API 키)"
            style={{ padding: "6px 8px", borderRadius: 6, border: "1px solid #d1d5db", fontSize: 12 }}
          />
          <input
            type="email"
            value={gMail}
            onChange={(e) => setGMail(e.target.value)}
            placeholder="GMAIL_USER (비워두면 기존 계정 유지)"
            style={{ padding: "6px 8px", borderRadius: 6, border: "1px solid #d1d5db", fontSize: 12 }}
          />
          <input
            type="password"
            value={gPass}
            onChange={(e) => setGPass(e.target.value)}
            placeholder="GMAIL_APP_PASSWORD (구글 16자리 앱 비밀번호)"
            style={{ padding: "6px 8px", borderRadius: 6, border: "1px solid #d1d5db", fontSize: 12 }}
          />
          <input
            type="password"
            value={ghTok}
            onChange={(e) => setGhTok(e.target.value)}
            placeholder="GITHUB_TOKEN (24시간 클라우드 감시 제어용)"
            style={{ padding: "6px 8px", borderRadius: 6, border: "1px solid #d1d5db", fontSize: 12 }}
          />
          <button className="primary" type="button" disabled={savingKeys} onClick={saveKeys}>
            {savingKeys ? "저장 중..." : "💾 .env에 키 저장 및 즉시 적용"}
          </button>
        </div>
      )}
      {status && <div style={{ fontSize: 12, marginTop: 6 }}>{status}</div>}
    </div>
  );
}

function SendDraftEmailButton({ proposalId, subject, body }: { proposalId:string;subject: string; body: string }) {
  const [msg, setMsg] = useState("");
  const [sending, setSending] = useState(false);

  const sendMail = async () => {
    setSending(true);
    setMsg("");
    try {
      const to = window.prompt("취소 요청을 보낼 실제 수신 주소를 입력하세요.")?.trim();
      if(!to || !window.confirm(to+" 주소로 취소 요청 메일을 실제 발송할까요?"))return;
      const res = await fetch("/api/send-email", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ to, subject, body, kind: "cancel",proposal_id:proposalId }),
      });
      const data = await res.json();
      setMsg(res.ok ? `발송 완료 (${data.to})` : data.detail || "발송 실패");
    } catch {
      setMsg("발송 오류");
    } finally {
      void client.invalidateQueries({queryKey:["state"]});
      setSending(false);
    }
  };

  return (
    <button className="textbtn" type="button" disabled={sending} onClick={sendMail}>
      ✉️ {sending ? "발송 중..." : msg || "실제 메일 발송"}
    </button>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <Dashboard />
  </QueryClientProvider>,
);
