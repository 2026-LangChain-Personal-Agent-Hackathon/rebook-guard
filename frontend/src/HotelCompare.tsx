import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronRight,
  CheckCircle2,
  ExternalLink,
  RefreshCw,
  Search as SearchIcon,
} from "lucide-react";
import { active, labels, won, type State, type Send, type Log, type Booking } from "./api";
import "./hotels.css";
import { ProposalHighlights } from "./ProposalHighlights";

type Quote = {
  code: string;
  title: string;
  room: string;
  area: string;
  total: number;
  walk: number;
  size: number;
  rating: number;
  ad: string;
  policy: string;
  bill: string;
  refundable: boolean;
  breakfast: boolean;
  taxes: boolean;
};
type Search = {
  area: string;
  max_walk: number;
  min_rating: number;
  priority: string;
  quotes: Quote[];
};
type Row = {
  quote: Quote;
  reason: string;
  decision: string;
  gain: number | null;
  manualSelectable?: boolean;
  rejected?: boolean;
  beforeMemoryRank?: number;
  memoryRuleTriggered?: string;
  memoryEvidence?: string;
  offer?: Booking;
  fee?: number;
  required?: number;
  deposit?: number;
  adjustment?: string;
  fees: { charge: { amount: number }; count: number; cost: number }[];
};
type QuoteMeta = {
  vendor: string;
  sourceUrl: string | null;
  isSynthetic?: boolean;
  checkedAt: string;
  recheckedAt?: string;
  recheckStatus?: string;
  changed?: boolean;
};
type Review = Log & {
  ranking: string[];
  reviewedLimit?: number | null;
  appliedLimit?: number | null;
  limitChanges?: {
    required: number;
    below: string | null;
    at: string | null;
  }[];
  search: Search;
  rows: Row[];
  review?: {
    recommendation: string;
    rationale: string;
    assessments: { code: string; reason: string }[];
  };
};
const priorities: Record<string, string> = {
  price: "순절약액",
  quality: "높은 평점",
  walk: "짧은 도보",
};
const numeric = {
  total: "표시가 (원)",
  rating: "평점 / 10",
  walk: "역 도보 (분)",
  size: "넓이 (㎡)",
};
const textFields = {
  title: "숙소명",
  room: "객실",
  area: "지역",
  ad: "광고",
  policy: "예약 약관",
  bill: "결제 명세",
};

export function ComparisonResult({
  log,
  quoteMeta,
  recheckingCode,
  onRecheck,
}: {
  log: Log;
  quoteMeta?: Record<string, QuoteMeta>;
  recheckingCode?: string | null;
  onRecheck?: (quote: Quote, simulateChange?: boolean) => void;
}) {
  const r = log as Review;
  if (r.error)
    return (
      <p className="error">
        검토를 마치지 못해 기존 예약을 유지합니다. {r.error}
      </p>
    );
  const list = r.rows.filter((row) => !row.rejected).sort(
    (a, b) =>
      (r.ranking.indexOf(a.quote.code) + 1 || 99) -
      (r.ranking.indexOf(b.quote.code) + 1 || 99),
  );
  const winner = r.ranking.length ? list[0] : null;
  const suggested = list.find(
    (row) => row.quote.code === r.review?.recommendation,
  );
  const blocked =
    suggested && suggested.decision !== "PROPOSE_SWITCH" ? suggested : null;
  const mostSaved = Math.max(
    0,
    ...list
      .filter((row) => row.decision === "PROPOSE_SWITCH")
      .map((row) => row.gain ?? 0),
  );
  return (
    <section className="hotelResults">
      <small>
        {r.engine === "archive"
          ? "저장한 Gemini 판단 · 현재 조건으로 재계산"
          : r.engine === "snapshot" ? "저장 견적 분석" : "Gemini 실시간 검토"}{" "}
        · {priorities[r.search.priority]} 우선
      </small>
      {list.some(row => row.memoryRuleTriggered) && (
        <details className="guardbox" open>
          <summary>개인 선호 적용 전후 · 같은 견적 기준</summary>
          {list.filter(row => row.beforeMemoryRank || row.memoryRuleTriggered).map(row =>
            <p key={row.quote.code}><b>{row.quote.title}</b> · {row.beforeMemoryRank ? row.beforeMemoryRank+"순위" : "직접 선택"} → {row.memoryRuleTriggered ? "제외" : (r.ranking.indexOf(row.quote.code)+1)+"순위"}
              {row.memoryRuleTriggered && <><br/>{row.memoryRuleTriggered} · {row.memoryEvidence}</>}</p>)}
        </details>
      )}
      <div className="hotelSummary">
        <strong>{winner ? winner.quote.title : list.some((row) => row.manualSelectable) ? "직접 선택 가능한 숙소" : "기존 예약 유지"}</strong>
        {winner && (
          <>
            <b>{won(winner.gain)} 절약 예상</b>
            <p>
              {winner.quote.title === r.original?.title
                ? "같은 숙소의 새 견적입니다."
                : "주소와 이동 경로를 확인하세요."}{" "}
              최종가{" "}
              {won(
                winner.quote.total +
                  winner.fees.reduce((s, f) => s + f.cost, 0),
              )}{" "}
              확인 → 신규 확정 → 기존 취소 승인
            </p>
            {winner.deposit && (
              <p>
                반환 예정 보증금 {won(winner.deposit)}까지 합쳐 일시 한도{" "}
                {won(winner.required)}이 필요합니다.
              </p>
            )}
            {winner.gain !== null && mostSaved > winner.gain && (
              <p>
                최저가보다 {won(mostSaved - winner.gain)} 더 드는 선택입니다.
                평점 {winner.quote.rating} · 역 도보 {winner.quote.walk}분 ·
                객실 {winner.quote.size}㎡
              </p>
            )}
            {r.ranking.length > 1 && (
              <small>
                매진 시 다음 후보 · {list[1].quote.title} ({won(list[1].gain)}{" "}
                절약)
              </small>
            )}
          </>
        )}
      </div>
      {blocked && (
        <section className="correctionNote">
          <b>
            모델 추천 {blocked.quote.code} →{" "}
            {winner ? "최종 추천 " + winner.quote.code : "기존 예약 유지"}
          </b>
          <p>
            {blocked.quote.code} 후보를 추천에서 뺐어요. {blocked.reason}
          </p>
          <blockquote>{blocked.quote.policy}</blockquote>
          {r.engine === "archive" && r.reviewedLimit !== r.appliedLimit && (
            <small>
              기록 당시 한도{" "}
              {r.reviewedLimit ? won(r.reviewedLimit) : "제한 없음"} · 현재 한도{" "}
              {r.appliedLimit ? won(r.appliedLimit) : "제한 없음"}
            </small>
          )}
        </section>
      )}
      {r.limitChanges?.map((change) => (
        <section key={change.required} className="guardbox">
          <b>같은 견적에서 카드 한도만 바꾸면</b>
          <p>
            {won(change.required - 1)}일 때{" "}
            {change.below ? change.below + " 추천" : "기존 예약 유지"} →{" "}
            {won(change.required)}일 때{" "}
            {change.at ? change.at + " 추천" : "기존 예약 유지"}
          </p>
          <small>
            기존 선호를 유지한 채 보증금 포함 필요 한도의 경계에서 순위를 다시
            계산했어요.
          </small>
        </section>
      ))}
      {list.map((row) => {
        const q = row.quote,
          rank = r.ranking.indexOf(q.code),
          extra = row.fees.reduce((a, f) => a + f.cost, 0);
        return (
          <details className="hotelRow" key={q.code}>
            <summary>
              <div>
                <b>
                  {q.code} · {q.title}
                </b>
                <small>
                  평점 {q.rating} · 역 도보 {q.walk}분 · {q.size}㎡
                </small>
              </div>
              <div>
                <b>
                  {rank >= 0 ? won(row.gain) + " 절약" : row.manualSelectable ? "직접 선택 가능" : labels[row.decision]}
                </b>
                <small>
                  {rank >= 0 ? rank + 1 + "순위 · " : ""}표시가 {won(q.total)}
                </small>
              </div>
              <ChevronRight size={16} />
            </summary>
            <p>{row.reason}</p>
            {row.memoryRuleTriggered && <div className="guardbox"><b>학습한 거절 사유 반영</b><p>{row.memoryRuleTriggered}</p><small>후보 근거 · {row.memoryEvidence}</small></div>}
            {row.deposit && (
              <p>
                반환 예정 보증금 {won(row.deposit)} · 일시 필요 한도{" "}
                {won(row.required)}
              </p>
            )}
            {row.adjustment && <p>{row.adjustment}</p>}
            {row.fees.map((f, i) => (
              <p key={i}>
                추가 비용 {won(f.charge.amount)} × {f.count} = {won(f.cost)}
              </p>
            ))}
            {row.gain !== null && (
              <p>
                총 지출 {won(q.total + extra)} · 기존 취소 비용{" "}
                {won(r.original!.total! - q.total - extra - row.gain)}
              </p>
            )}
            <dl>
              <dt>광고</dt>
              <dd>{q.ad}</dd>
              <dt>약관</dt>
              <dd>{q.policy}</dd>
              <dt>결제</dt>
              <dd>{q.bill}</dd>
            </dl>
            {(quoteMeta?.[q.code] || onRecheck) && (
              <div className="quoteSnapshotMeta">
                {quoteMeta?.[q.code] && (
                  <p>
                    <small>
                      판매처 {quoteMeta[q.code].vendor} · 조회{" "}
                      {quoteMeta[q.code].recheckedAt ??
                        quoteMeta[q.code].checkedAt}
                      {quoteMeta[q.code].sourceUrl && (
                        <>
                          {" · "}
                          <a
                            href={quoteMeta[q.code].sourceUrl!}
                            target="_blank"
                            rel="noreferrer"
                          >
                            구글 호텔 검색 <ExternalLink size={12} />
                          </a>
                        </>
                      )}
                    </small>
                  </p>
                )}
                {quoteMeta?.[q.code]?.recheckStatus && (
                  <p>
                    <b>{quoteMeta[q.code].recheckStatus}</b>
                  </p>
                )}
                {onRecheck && (
                  <div className="actions">
                    <button
                      type="button"
                      className="secondary"
                      disabled={recheckingCode === q.code}
                      onClick={() => onRecheck(q, false)}
                    >
                      <RefreshCw size={14} />{" "}
                      {recheckingCode === q.code
                        ? "가격 확인 중…"
                        : "저장 견적 재검토"}
                    </button>
                    <button
                      type="button"
                      className="textbtn"
                      disabled={recheckingCode === q.code}
                      onClick={() => onRecheck(q, true)}
                    >
                      가격 변동 시뮬레이션
                    </button>
                  </div>
                )}
              </div>
            )}
            <p>
              <b>모델의 최초 해석</b>{" "}
              {r.review?.assessments.find((a) => a.code === q.code)?.reason}
            </p>
          </details>
        );
      })}
      <div className="guardbox">
        <b>판단 과정</b>
        <p>견적 {r.rows.length}건 → 보류 {r.rows.filter(x => x.decision === "HOLD").length}건 · 선호로 제외 {r.rows.filter(x => x.memoryRuleTriggered).length}건 → 자동 추천 {r.ranking.length}건</p>
        <small>{winner ? winner.quote.title + " 우선 추천" : "자동 변경 제안 없음"}</small>
      </div>
      <details>
        <summary>AI 검토 요약 ({log.trace?.length ?? 0}단계 확인)</summary>
        <p>
          최초 추천 {r.review?.recommendation} · 선택한 우선순위와 실제 추가
          비용·약관을 반영해 최종 순위를 계산했어요.
        </p>
        {r.review?.rationale && <p>{r.review.rationale}</p>}
        {!!log.trace?.length && (
          <ul>
            {log.trace.map((entry, i) => {
              const name = (entry as { tool: string }).tool;
              const toolLabels: Record<string, string> = {
                read_personal_preferences: "기억한 거절 사유 조회",
                read_trip: "여행 일정·인원·선호 조건 확인",
                read_quotes: "후보 숙소 표시가·평점·위치 확인",
                read_policies: "예약 약관 및 환불 규정 대조",
                read_billing: "결제 명세 및 별도 현장 비용 확인",
                check_deposits: "반환 보증금 및 카드 일시 한도 검증",
                retry: "일시적 응답 지연으로 재시도",
              };
              return (
                <li key={i}>{toolLabels[name] ?? `${name} 확인 완료`}</li>
              );
            })}
          </ul>
        )}
      </details>
    </section>
  );
}

export function HotelCompare({
  onRecheck,
  onPreferences,
  state,
  send,
  bookingId,
  candidateCode,
}: {
  state: State;
  send: Send;
  onRecheck: (version: number) => void;
  onPreferences: () => void;
  bookingId?: string;
  candidateCode?: string;
}) {
  const hotels = state.bookings.filter((b) => b.kind === "hotel");
  const [id, setId] = useState(bookingId ?? hotels[0].id);
  const [form, setForm] = useState<Search>();
  const savedReview = state.hotelRecommendations?.find(
    (r) => r.bookingId === id,
  )?.reviewId;
  const [sample, setSample] = useState(
    bookingId ? "snapshot" : savedReview ? "saved" : "base",
  );
  const [dirty, setDirty] = useState(false);
  const [chosenCode, setChosenCode] = useState(candidateCode ?? "");
  const autoReviewed = useRef(false);
  const [submitted, setSubmitted] = useState("");
  const [quoteMeta, setQuoteMeta] = useState<Record<string, QuoteMeta>>({});
  const [discovering, setDiscovering] = useState(false);
  const [discoverNotice, setDiscoverNotice] = useState("");
  const [recheckingCode, setRecheckingCode] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const { data: example, error } = useQuery<Search>({
    queryKey: ["hotel-example", id, !!state.manualGmail, sample, state.profile],
    queryFn: async () => {
      const res = await fetch(
        "/api/hotel-example?" +
          sample +
          "=true&booking_id=" +
          encodeURIComponent(id),
      );
      if (!res.ok) throw Error();
      return res.json();
    },
  });
  const data = form ?? example;
  const old = hotels.find((h) => h.id === id);
  useEffect(() => {
    if (!candidateCode || autoReviewed.current || !data || !old || sample !== "snapshot") return;
    autoReviewed.current = true;
    setSubmitted(state.history.find((h) => h.action === "HOTEL_REVIEW")?.id ?? "initial");
    send({ action: "compare_hotels", key: id, mode: "snapshot", search: data }, false);
  }, [candidateCode, data, old, sample, state.history, id, send]);
  if (!data || !old)
    return <p>{error ? "견적을 불러올 수 없어요." : "예약 확인 중…"}</p>;
  const change = (patch: Partial<Search>) => {
    setForm({ ...data, ...patch });
    setSubmitted("");
  };
  const patchQuote = (code: string, patch: Partial<Quote>) => {
    setDirty(true);
    change({
      quotes: data.quotes.map((q) =>
        q.code === code ? { ...q, ...patch } : q,
      ),
    });
  };
  const replaceQuotes = (quotes: Quote[]) => {
    setDirty(true);
    change({ quotes });
  };
  const addQuote = () => {
    const code = [..."ABCDEF"].find(
      (c) => !data.quotes.some((q) => q.code === c),
    );
    if (code)
      replaceQuotes([
        ...data.quotes,
        {
          code,
          title: "",
          room: "",
          area: data.area,
          total: 0,
          rating: 0,
          size: 0,
          walk: 0,
          ad: "",
          bill: "",
          policy: "",
          taxes: false,
          refundable: false,
          breakfast: false,
        },
      ]);
  };
  const latest = state.history.find(
    (h) => h.action === "HOTEL_REVIEW",
  ) as Review | undefined;
  const result =
    submitted &&
    submitted !== latest?.id &&
    latest?.original?.id === old.id
      ? latest
      : null;
  const eligible = [...(result?.ranking ?? []), ...(result?.rows.filter((r) => r.manualSelectable && !result.ranking.includes(r.quote.code)).map((r) => r.quote.code) ?? [])];
  const alternativeCodes = eligible.filter((code) => result?.rows.find((row) => row.quote.code === code)?.quote.title !== old.title);
  const selectedCode = eligible.includes(chosenCode) ? chosenCode : alternativeCodes[0] ?? eligible[0] ?? "";
  const selectedRow = result?.rows.find((row) => row.quote.code === selectedCode);
  const baselineQuote = result?.rows.find((row) => row.quote.title === old.title && row.quote.room === old.room)?.quote;
  const compare = (mode: string) => {
    setSubmitted(latest?.id ?? "initial");
    send({ action: "compare_hotels", key: id, mode, search: data }, false);
  };
  const discoverSnapshot = async () => {
    setDiscovering(true);
    setDiscoverNotice("");
    try {
      const res = await fetch("/api/hotels/discover", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ booking_id: id }),
      });
      if (!res.ok) throw Error();
      const payload = (await res.json()) as {
        snapshotAt: string;
        search: Search;
        meta: Record<string, QuoteMeta>;
      };
      setSample("snapshot");
      setForm(payload.search);
      setQuoteMeta(payload.meta);
      setDirty(false);
      setSubmitted("");
      setDiscoverNotice(
        `모의 견적에서 ${payload.search.quotes.length}개 숙소 후보를 불러왔어요 (${payload.snapshotAt}).`,
      );
    } catch {
      setDiscoverNotice("모의 견적 생성에 실패했어요.");
    } finally {
      setDiscovering(false);
    }
  };
  const recheckQuote = async (quote: Quote, simulateChange = false) => {
    setRecheckingCode(quote.code);
    try {
      const res = await fetch("/api/hotels/recheck", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          booking_id: id,
          quote,
          simulate_change: simulateChange,
        }),
      });
      if (!res.ok) throw Error();
      const payload = (await res.json()) as {
        code: string;
        vendor: string;
        sourceUrl: string | null;
        isSynthetic?: boolean;
        version: number;
        currentTotal: number;
        changed: boolean;
        checkedAt: string;
        message: string;
      };
      onRecheck(payload.version);
      setQuoteMeta((prev) => ({
        ...prev,
        [payload.code]: {
          vendor: payload.vendor,
          sourceUrl: payload.sourceUrl,
          isSynthetic: payload.isSynthetic,
          checkedAt: prev[payload.code]?.checkedAt ?? payload.checkedAt,
          recheckedAt: payload.checkedAt,
          recheckStatus: payload.message,
          changed: payload.changed,
        },
      }));
      if (payload.changed) {
        setDiscoverNotice(payload.message);
      }
      void queryClient.invalidateQueries({ queryKey: ["state"] });
    } catch {
      setDiscoverNotice("견적 검토 실패 · 다시 시도해 주세요.");
    } finally {
      setRecheckingCode(null);
    }
  };
  const pending = state.proposals.find((p) => active(p) && p.old.id === id);
  return (
    <section className="hotelSearch">
      <label>
        기존 예약
        <select
          value={id}
          onChange={(e) => {
            setId(e.target.value);
            setSample(
              state.hotelRecommendations?.find(
                (r) => r.bookingId === e.target.value,
              )?.reviewId
                ? "saved"
                : "snapshot",
            );
            setForm(undefined);
            setDirty(false);
            setSubmitted("");
          }}
        >
          {hotels.map((h) => (
            <option value={h.id} key={h.id}>
              {h.title} · {won(h.total)}
            </option>
          ))}
        </select>
      </label>
      <p>
        {old.start} – {old.end} · {old.guests}명 · 최소{" "}
        {won(state.profile.minimum)} 절약
      </p>
      {result && (
        <section className="selected-hotel-controls">
          {!alternativeCodes.length && (
            <div className="guardbox"><b>직접 선택할 수 있는 다른 숙소가 없어요.</b><p>후보별 필수 조건 미충족 사유를 확인하세요.</p><button className="secondary" onClick={onPreferences}>여행 선호 수정</button></div>
          )}
          {!!eligible.length && (
            <>
              <p>
                {pending
                  ? "기존 검토 대기 제안이 새 제안으로 교체됩니다. "
                  : ""}
                승인 전까지 현재 예약을 유지합니다.
              </p>
              <label>
                변경할 숙소 선택
                <select value={selectedCode} onChange={(e) => setChosenCode(e.target.value)}>
                  {eligible.map((code) => {
                    const row = result.rows.find((r) => r.quote.code === code)!;
                    return <option key={code} value={code}>{row.quote.title} · {won(row.gain)} 절약{row.manualSelectable ? " · 직접 선택" : ""}</option>;
                  })}
                </select>
              </label>
              {selectedRow?.manualSelectable && <p className="guardbox">최소 절약액에는 미달하지만 필수 조건을 충족해 직접 선택할 수 있어요. 현재 여행 선호는 그대로 유지돼요.</p>}
              {selectedRow?.offer && selectedRow.gain != null && (
                <section className="selected-hotel-review">
                  <div className="pair"><h3>선택한 숙소와 기존 예약 비교</h3><strong>{won(selectedRow.gain)} 절약 예상</strong></div>
                  <table>
                    <thead><tr><th>항목</th><th>기존 예약</th><th>선택한 숙소</th></tr></thead>
                    <tbody>
                      <tr><td>숙소</td><td>{old.title}</td><td>{selectedRow.quote.title}</td></tr>
                      <tr><td>표시 금액</td><td>{won(old.total)}</td><td>{won(selectedRow.quote.total)}</td></tr>
                      <tr><td>추가 비용</td><td>{won(old.extra)}</td><td>{won(selectedRow.offer.extra)}</td></tr>
                      <tr><td>기존 취소 수수료</td><td>—</td><td>{won(selectedRow.fee)}</td></tr>
                      <tr><td>평점</td><td>{baselineQuote ? `${baselineQuote.rating} (비교 견적)` : "미확인"}</td><td>{selectedRow.quote.rating}</td></tr>
                      <tr><td>역 도보</td><td>{baselineQuote ? `${baselineQuote.walk}분 (비교 견적)` : "미확인"}</td><td>{selectedRow.quote.walk}분</td></tr>
                      <tr><td>객실 크기</td><td>{baselineQuote ? `${baselineQuote.size}㎡ (비교 견적)` : "미확인"}</td><td>{selectedRow.quote.size}㎡</td></tr>
                      <tr><td>조식 · 취소</td><td>{old.breakfast ? "조식 포함" : "조식 미확인/제외"} · {old.until ? "무료 취소 기한 확인" : "취소 기한 미확인"}</td><td>{selectedRow.quote.breakfast ? "조식 포함" : "조식 제외"} · {selectedRow.quote.refundable ? "무료 취소" : "환불 조건 확인"}</td></tr>
                    </tbody>
                  </table>
                  {result.engine === "snapshot" && <small>추천 견적의 평점과 거리는 예시 데이터이며 실제 판매처 확인이 필요해요.</small>}
                  <ProposalHighlights proposal={{ old, offer: selectedRow.offer, gain: selectedRow.gain, fee: selectedRow.fee ?? 0, quote: selectedRow.quote, baselineQuote, manualChoice: selectedRow.manualSelectable, minimum: state.profile.minimum }} />
                </section>
              )}
              <button
                className="primary"
                onClick={() => send({ action: "select_hotel", key: result.id, candidate_code: selectedCode })}
              >
                <CheckCircle2 size={16} />
                선택한 숙소로 변경안 만들기
              </button>
            </>
          )}
        </section>
      )}
      {(id === "AGD-2026-88412" || state.manualGmail || savedReview) && (
        <div className="sampleChoice">
          <label>
            비교할 예시
            <select
              value={sample}
              onChange={(e) => {
                if (
                  dirty &&
                  !window.confirm("편집한 견적을 새 예시로 교체할까요?")
                )
                  return;
                setSample(e.target.value);
                setForm(undefined);
                setDirty(false);
                setSubmitted("");
              }}
            >
              {savedReview && <option value="saved">최근 검토 견적</option>}
              <option value="snapshot">현재 여행 추천 견적</option>
              <option value="base">관리비와 환불 조건</option>
              <option value="deposit">환급 보증금과 카드 한도</option>
              <option value="exception">전액 반환 문구 뒤의 차감 예외</option>
            </select>
          </label>
          {sample !== "base" && (
            <p>
              일시 결제 한도{" "}
              {state.profile.payment_limit
                ? won(state.profile.payment_limit)
                : "제한 없음"}{" "}
              · 예약 시 묶이는 보증금은 한도에만 반영해요. 여행 선호에서 한도를
              바꿀 수 있어요.
            </p>
          )}
        </div>
      )}
      {state.profile.hotel_priority != null ? (
        <section className="guardbox">
          <b>저장한 여행 조건</b>
          <p>
            {data.area} · {priorities[data.priority]} 우선 · 평점{" "}
            {data.min_rating} 이상 · 역 도보 {data.max_walk}분 이내
          </p>
          <small>조건 변경은 상단 여행 선호에서 할 수 있어요.</small>
        </section>
      ) : (
        <>
          <div className="hotelOptions">
            {Object.entries(priorities).map(([k, v]) => (
              <button
                key={k}
                aria-pressed={data.priority === k}
                onClick={() => change({ priority: k })}
              >
                {v}
              </button>
            ))}
          </div>
          <div className="hotelInputs">
            <label>
              지역
              <input
                value={data.area}
                onChange={(e) => change({ area: e.target.value })}
              />
            </label>
            <label>
              최소 평점
              <input
                type="number"
                step=".1"
                min={0}
                max={10}
                value={data.min_rating}
                onChange={(e) => change({ min_rating: +e.target.value })}
              />
            </label>
            <label>
              최대 도보 (분)
              <input
                type="number"
                value={data.max_walk}
                onChange={(e) => change({ max_walk: +e.target.value })}
              />
            </label>
          </div>
        </>
      )}
      <details>
        <summary>
          비교 견적 {data.quotes.length}개{" "}
          {state.judge ? "확인" : "확인 및 수정"}
        </summary>
        <p>
          {state.judge
            ? "저장된 모델 입력입니다. 평점, 도보 시간과 우선순위는 위에서 바꿀 수 있어요."
            : "추천 견적은 현재 예약을 기준으로 생성한 예시입니다. 직접 입력 시 위 예약과 일정·인원·무료 취소 기한이 같은 견적을 사용하세요."}
        </p>
        {data.quotes.map((q) => (
          <details key={q.code}>
            <summary>
              {q.code} · {q.title} · {won(q.total)}
            </summary>
            {state.judge ? (
              <dl>
                <dt>광고</dt>
                <dd>{q.ad}</dd>
                <dt>예약 약관</dt>
                <dd>{q.policy}</dd>
                <dt>결제 명세</dt>
                <dd>{q.bill}</dd>
              </dl>
            ) : (
              <>
                <div className="hotelInputs">
                  {(Object.keys(numeric) as (keyof typeof numeric)[]).map(
                    (k) => (
                      <label key={k}>
                        {numeric[k]}
                        <input
                          type="number"
                          value={q[k]}
                          onChange={(e) =>
                            patchQuote(q.code, { [k]: +e.target.value })
                          }
                        />
                      </label>
                    ),
                  )}
                </div>
                {(Object.keys(textFields) as (keyof typeof textFields)[]).map(
                  (k) => (
                    <label key={k}>
                      {textFields[k]}
                      <textarea
                        rows={k === "policy" ? 3 : 1}
                        value={q[k]}
                        onChange={(e) =>
                          patchQuote(q.code, { [k]: e.target.value })
                        }
                      />
                    </label>
                  ),
                )}
                {(["breakfast", "taxes", "refundable"] as const).map((k, i) => (
                  <label key={k}>
                    <input
                      type="checkbox"
                      checked={q[k]}
                      onChange={(e) =>
                        patchQuote(q.code, { [k]: e.target.checked })
                      }
                    />{" "}
                    {["조식 포함", "세금 포함", "무료 취소"][i]}
                  </label>
                ))}
                {data.quotes.length > 2 && (
                  <button
                    className="textbtn"
                    onClick={() =>
                      replaceQuotes(
                        data.quotes.filter((item) => item.code !== q.code),
                      )
                    }
                  >
                    이 견적 삭제
                  </button>
                )}
              </>
            )}
          </details>
        ))}
        {!state.judge && data.quotes.length < 6 && (
          <button className="secondary" onClick={addQuote}>
            견적 추가
          </button>
        )}
        {!state.judge && (
          <button
            className="textbtn"
            onClick={() => {
              setForm(example);
              setDirty(false);
              setSubmitted("");
            }}
          >
            예시로 복원
          </button>
        )}
      </details>
      {state.judge ? (
        <p>
          {id === "AGD-2026-88412"
            ? "합성 견적에 대한 Gemini 기록과 현재 여행 선호를 사용합니다. 외부로 전송하지 않아요."
            : "저장된 비교는 첫 화면의 도쿄 예약에서만 열 수 있어요. 데모 재생에서 첫 화면을 복원해 주세요."}
        </p>
      ) : (
        <p>
          {dirty ? "수정한 견적" : "합성 숙소 예시"} · 실시간 검토 시 예약과
          견적을 Gemini에 전송합니다.
        </p>
      )}
      <div className="actions">
        <button
          type="button"
          className="secondary"
          disabled={discovering}
          onClick={discoverSnapshot}
        >
          <SearchIcon size={15} />{" "}
          {discovering ? "생성 중…" : "여행 조건으로 모의 견적 생성"}
        </button>
        {sample === "snapshot" && !dirty && (
          <button className="primary" onClick={() => compare("snapshot")}>추천 견적 비교</button>
        )}
        {sample === "saved" && !dirty && (
          <button className="secondary" onClick={() => compare("saved")}>
            저장한 견적 다시 비교
          </button>
        )}
        {id === "AGD-2026-88412" && !dirty && sample !== "saved" && sample !== "snapshot" && (
          <button className="secondary" onClick={() => compare("archive")}>
            기록으로 비교
          </button>
        )}
        {state.engine === "live" ? (
          <button className="primary" onClick={() => compare("live")}>
            Gemini로 비교
          </button>
        ) : (
          !state.judge && (
            <small>Gemini를 켜면 약관을 추가로 분석할 수 있어요.</small>
          )
        )}
      </div>
      {discoverNotice && (
        <p>
          <small>{discoverNotice}</small>
        </p>
      )}
      {result && (
        <>
          <ComparisonResult
            log={result}
            quoteMeta={quoteMeta}
            recheckingCode={recheckingCode}
            onRecheck={recheckQuote}
          />
        </>
      )}
    </section>
  );
}
