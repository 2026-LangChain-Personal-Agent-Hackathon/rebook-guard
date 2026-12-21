import { useEffect, useState } from "react";
import { Copy, ArrowRight, ShieldCheck } from "lucide-react";
import {
  labels,
  won,
  type Log,
  type Proposal,
  type Send,
  type Profile,
} from "./api";

export function Inquiry({ log, send }: { log: Log; send?: Send }) {
  const [amount, setAmount] = useState("");
  const [copy, setCopy] = useState("문의문 복사");
  const item = log.inquiry;
  if (!item) return null;
  const total = log.offer?.total,
    old = log.original?.total;
  const canQuote =
    !!old &&
    !!total &&
    log.fee != null &&
    !!log.original?.taxes &&
    !!log.offer?.taxes;
  const margin = canQuote ? old! - total! - log.fee! : 0;
  return (
    <section className="guardbox">
      <b>판매처에 확인할 내용</b>
      <p className="letter">{item.draft}</p>
      <button
        className="textbtn"
        type="button"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(item.draft);
            setCopy("복사했어요");
          } catch {
            setCopy("위 내용을 선택해 복사하세요");
          }
        }}
      >
        <Copy size={15} />
        {copy}
      </button>
      {log.resolvedBy && <p>회신을 반영한 판단이 저장됐어요.</p>}
      {send && item.acceptsTotal && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send({
              action: "resolve_fee",
              key: log.id,
              confirmed_fee: Number(amount),
            });
          }}
        >
          <label>
            회신받은 추가 비용 합계 (원)
            <input
              type="number"
              required
              min={1}
              max={100000000}
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="전 일정 · 전체 인원 합계"
            />
          </label>
          <small>
            판매처가 확인한 전체 금액을 입력하세요. 단가를 넣으면 예상 절약액이
            달라져요.
          </small>
          {canQuote && amount && (
            <p role="status">
              입력 기준 예상 절약액 <b>{won(margin - Number(amount))}</b>
            </p>
          )}
          <div className="actions">
            <button className="primary" disabled={!amount}>
              회신 반영 후 재검토
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

export function CheckReceipt({
  proposal: p,
  send,
}: {
  proposal: Proposal;
  send: Send;
}) {
  const [total, setTotal] = useState("");
  const expected = (p.offer.total ?? 0) + (p.offer.extra ?? 0);
  return (
    <details className="guardbox receipt">
      <summary>실제 신규 예약을 완료했다면 확정서 등록</summary>
      <p>판매처 확정서에 적힌 번호와 추가 비용을 포함한 금액을 기록합니다.</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const fields = new FormData(e.currentTarget);
          send(
            {
              action: "confirm_receipt",
              key: p.id,
              receipt: {
                number: String(fields.get("number")).trim(),
                total: Number(total),
                terms_checked: fields.has("checked"),
              },
            },
            false,
          );
        }}
      >
        <label>
          신규 확정 번호
          <input
            name="number"
            type="text"
            maxLength={80}
            required
            autoComplete="off"
          />
        </label>
        <label>
          확정서 최종 결제액 (원)
          {p.offer.deposit ? " · 전액 반환 보증금 제외" : ""}
          <input
            type="number"
            value={total}
            onChange={(e) => setTotal(e.target.value)}
            min={1}
            max={1000000000}
            required
          />
        </label>
        <label>
          <input name="checked" type="checkbox" required />
          숙소·일정·객실·인원과 조식·환불 조건을 대조했어요.
        </label>
        {total && Number(total) !== expected && (
          <p className="error">
            승인 금액 {won(expected)}과 달라요. 기록하면 기존 예약 취소가
            중단됩니다.
          </p>
        )}
        <button className="primary">신규 예약 확정 · 다음 단계</button>
      </form>
    </details>
  );
}

type Preview = {
  title: string;
  before: string;
  after: string;
  reason: string;
  gain?: number;
};
export function ProfileEffect({
  profile,
  original,
}: {
  profile: Profile;
  original: Profile;
}) {
  const [rows, setRows] = useState<Preview[]>([]);
  const [error, setError] = useState(false);
  const changed = JSON.stringify(profile) !== JSON.stringify(original);
  useEffect(() => {
    setRows([]);
    setError(false);
    if (!changed) return;
    const ctrl = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await fetch("/api/profile-preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal: ctrl.signal,
          body: JSON.stringify(profile),
        });
        if (!response.ok) throw Error();
        const data = await response.json();
        if (!ctrl.signal.aborted) setRows(data.rows);
      } catch {
        if (!ctrl.signal.aborted) setError(true);
      }
    }, 200);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [profile, changed]);
  if (error) return <small>선호 값과 연결 상태를 확인하세요.</small>;
  if (!rows.length) return null;
  return (
    <section className="guardbox" aria-live="polite">
      <b>저장 전 예상 변화</b>
      {rows.map((r, i) => (
        <div key={i}>
          <p>{r.title}</p>
          <div className="tags">
            <span className="tag quiet">{labels[r.before]}</span>
            <ArrowRight size={14} />
            <span className="tag blue">{labels[r.after]}</span>
          </div>
          <p>{r.reason}</p>
        </div>
      ))}
      <small>
        현재 약관과 금액으로 미리 계산했어요. 저장 시 활성화된 검토 방식으로
        다시 판단합니다.
      </small>
    </section>
  );
}

export function DecisionEvidence({ log: l }: { log: Log }) {
  const before = l.previousProfile,
    after = l.profile;
  return (
    <>
      {before && after && (
        <section className="guardbox">
          <b>선호 변경에 따른 재검토</b>
          {before.minimum !== after.minimum && (
            <p>
              최소 절약액 {won(before.minimum)} → {won(after.minimum)}
            </p>
          )}
          {before.payment_limit !== after.payment_limit && (
            <p>
              결제 한도{" "}
              {before.payment_limit ? won(before.payment_limit) : "제한 없음"} →{" "}
              {after.payment_limit ? won(after.payment_limit) : "제한 없음"}
            </p>
          )}
          {(["breakfast", "direct", "refundable"] as const).map(
            (k, i) =>
              before[k] !== after[k] && (
                <p key={k}>
                  {["조식", "직항", "무료 취소"][i]}{" "}
                  {after[k] ? "필수" : "선택"}
                </p>
              ),
          )}
        </section>
      )}
      {l.confirmedExtra != null && (
        <p>사용자가 확인한 추가 비용 {won(l.confirmedExtra)}</p>
      )}
      {l.draft && (
        <section className="guardbox">
          <b>당시 생성한 취소 초안</b>
          <p className="letter">{l.draft}</p>
        </section>
      )}
      {l.receipt && (
        <p>
          신규 확정서 대조 · {l.receipt.number} · {won(l.receipt.total)}
        </p>
      )}
      {l.simulation && <p>모의 확정으로 진행했어요.</p>}
      {l.refund != null && (
        <p>
          모의 환불 {won(l.refund)} · 순절약 {won(l.gain)}
        </p>
      )}
      {l.original?.total &&
        l.offer?.total &&
        l.gain != null &&
        l.fee != null && (
          <div className="costProof">
            <b>순절약액 계산</b>
            <p>
              기존 {won(l.original.total)} − 새 요금 {won(l.offer.total)} − 추가
              비용 {won(l.offer.extra)} − 취소 수수료 {won(l.fee)}
            </p>
            <strong>{won(l.gain)}</strong>
            {after && <small>최소 절약 기준 {won(after.minimum)}</small>}
          </div>
        )}
      {!!l.offer?.deposit && (
        <p>
          환급 보증금 {won(l.offer.deposit)} · 일시 필요 한도{" "}
          {won((l.offer.total ?? 0) + (l.offer.extra ?? 0) + l.offer.deposit)}
        </p>
      )}
      {!!l.trace?.length && l.action !== "HOTEL_REVIEW" && (
        <details className="guardbox">
          <summary>AI가 확인한 순서 보기 ({l.trace.length}단계)</summary>
          <ul style={{ margin: "8px 0", paddingLeft: "18px", display: "grid", gap: "5px", fontSize: "13px" }}>
            {l.trace.map((call, i) => {
              const toolLabels: Record<string, string> = {
                read_booking: "내 기존 예약 조건과 무료 취소 기한 확인",
                read_offer: "새 특가 금액과 숨은 약관 원문 확인",
                read_profile: "내가 정한 여행 기준(절약 목표·선호·기억 규칙) 확인",
                read_history: "예전에 거절하거나 이미 본 특가인지 중복 확인",
                verify_terms: "일정·인원·조식·수수료 조건 자동 대조",
                convert_currency: "외화(엔화·달러 등) 현장 필수 비용을 원화로 환산",
                price_breakfast: "일부 인원만 포함된 조식의 추가 비용 계산",
                check_deposits: "보증금 반환 조건과 내 결제 한도 확인",
                calculate_net_gain: "취소 수수료를 뺀 실제 절약 금액 계산",
                retry: "잠시 지연된 AI 응답을 다시 요청해 정상 확인",
              };
              const r = call.result as Record<string, unknown> | null;
              const fxDetail =
                call.tool === "convert_currency" && r && typeof r.krw === "number"
                  ? ` (${String(r.currency ?? "")} ${Number(r.totalForeign ?? 0).toLocaleString("ko-KR")} → ${Number(r.krw).toLocaleString("ko-KR")}원)`
                  : "";
              return (
                <li key={i}>
                  {toolLabels[call.tool] ?? "세부 예약 조건 확인"}
                  {fxDetail}
                  {call.invokedBy ? " · 서버 재검증 완료" : ""}
                </li>
              );
            })}
          </ul>
          {l.evidence?.map((text, i) => (
            <p key={i} style={{ fontSize: "12.5px", color: "var(--muted)", margin: "4px 0" }}>
              • 참고 원문: {text}
            </p>
          ))}
        </details>
      )}
    </>
  );
}

export function DecisionTrail({
  history,
  log,
  select,
}: {
  history: Log[];
  log: Log;
  select: (id: string) => void;
}) {
  const related = new Map<string, Set<string>>();
  for (const entry of history) {
    for (const ref of [
      entry.proposalId,
      entry.previousDecisionId,
      entry.replyTo,
      entry.resolvedBy,
      entry.reviewId,
    ]) {
      if (!ref) continue;
      if (!related.has(entry.id)) related.set(entry.id, new Set());
      if (!related.has(ref)) related.set(ref, new Set());
      related.get(entry.id)!.add(ref);
      related.get(ref)!.add(entry.id);
    }
  }
  const ids = new Set([log.id]);
  for (const id of ids) for (const next of related.get(id) ?? []) ids.add(next);
  const chain = history.filter((h) => ids.has(h.id)).reverse();
  if (chain.length < 2) return null;
  return (
    <section className="decisionTrail">
      <h3>
        <ShieldCheck size={18} />
        연결된 판단과 승인
      </h3>
      {chain.map((h) => (
        <button
          key={h.id}
          disabled={h.id === log.id}
          onClick={() => select(h.id)}
        >
          <span>{h.at.slice(11, 16)}</span>
          <b>{labels[h.action] ?? h.action}</b>
          <span>{h.reason}</span>
        </button>
      ))}
    </section>
  );
}
