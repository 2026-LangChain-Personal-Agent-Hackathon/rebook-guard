import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Brain, Coins, PauseCircle } from "lucide-react";
import type { Log, Proposal, Send, State } from "./api";

// Buffer so a rule learned on another tab is still highlighted once this card mounts.
let pendingLearnedRule = "";

export function announceLearnedRule(rule: string) {
  pendingLearnedRule = rule;
  window.dispatchEvent(new CustomEvent("rebook:memory-learned", { detail: rule }));
}

export function AgentMemoryAndCostCard({ state }: { state: State }) {
  const queryClient = useQueryClient();
  const cardRef = useRef<HTMLElement | null>(null);
  const [rule, setRule] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [justLearned, setJustLearned] = useState("");
  const rules = state.learnedRules ?? [];
  const tok = state.tokenSummary;

  useEffect(() => {
    let timer: number | undefined;
    const highlight = (detail: string) => {
      pendingLearnedRule = "";
      setJustLearned(detail || "새 개인 규칙이 AGENTS.md에 저장됐어요.");
      window.setTimeout(() => {
        cardRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 120);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setJustLearned(""), 8000);
    };
    const onLearned = (ev: Event) => highlight((ev as CustomEvent<string>).detail || "");
    if (pendingLearnedRule) highlight(pendingLearnedRule);
    window.addEventListener("rebook:memory-learned", onLearned);
    return () => {
      window.removeEventListener("rebook:memory-learned", onLearned);
      window.clearTimeout(timer);
    };
  }, []);

  async function mutateMemory(payload: Record<string, string>) {
    setBusy(true);
    setErr("");
    try {
      const res = await fetch("/api/memory", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw Error("메모리를 저장하지 못했어요.");
      if (payload.action === "append" && payload.rule) {
        setJustLearned(payload.rule);
      } else if (payload.action === "reset") {
        setJustLearned("");
      }
      setRule("");
      await queryClient.invalidateQueries({ queryKey: ["state"] });
    } catch (e) {
      setErr(e instanceof Error ? e.message : "메모리 저장 오류");
    } finally {
      setBusy(false);
    }
  }

  const inputStyle = {
    flex: "1 1 200px",
    minWidth: 0,
    border: "1px solid #d5dde8",
    borderRadius: "10px",
    padding: "10px 12px",
    background: "#f8fafc",
    fontSize: "13px",
    color: "var(--ink)",
    outline: "none",
  } as const;

  return (
    <section
      id="agent-memory-card"
      ref={cardRef}
      className="card"
      style={{
        marginTop: "14px",
        padding: "20px 22px",
        display: "grid",
        gap: "14px",
        borderColor: justLearned ? "#2563eb" : undefined,
        boxShadow: justLearned ? "0 0 0 3px rgba(37, 99, 235, 0.16)" : undefined,
        transition: "box-shadow 0.25s ease, border-color 0.25s ease",
      }}
    >
      <div className="pair" style={{ alignItems: "center" }}>
        <b style={{ display: "inline-flex", alignItems: "center", gap: "7px", fontSize: "15px" }}>
          <Brain size={16} />
          나만의 여행 기준
        </b>
        <span className="tag blue">{rules.length}개 기억 중</span>
      </div>
      {justLearned && (
        <div
          style={{
            background: "#eff6ff",
            border: "1px solid #bfdbfe",
            borderRadius: "10px",
            padding: "10px 12px",
            fontSize: "13px",
            color: "#1e40af",
            lineHeight: 1.5,
          }}
        >
          <b>방금 새 여행 기준을 기억했어요</b>
          <div style={{ marginTop: "2px" }}>{justLearned}</div>
        </div>
      )}
      {rules.length === 0 ? (
        <p style={{ margin: 0, fontSize: "13px", lineHeight: 1.55, color: "var(--muted)" }}>
          제안을 거절하며 이유를 남기거나 아래에 적어두면 AI가 기억해 두고,
          다음부터 비슷한 조건의 특가는 알아서 알림을 건너뜁니다.
        </p>
      ) : (
        <ul
          style={{
            margin: 0,
            padding: "10px 14px 10px 28px",
            background: "#f8fafc",
            border: "1px solid #e6ecf3",
            borderRadius: "10px",
            display: "grid",
            gap: "6px",
            fontSize: "13px",
            lineHeight: 1.5,
          }}
        >
          {rules.map((item, idx) => (
            <li key={idx}>{item}</li>
          ))}
        </ul>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!rule.trim()) return;
          void mutateMemory({ action: "append", rule: rule.trim() });
        }}
        style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}
      >
        <input
          type="text"
          value={rule}
          onChange={(e) => setRule(e.target.value)}
          placeholder="예: 3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 거절"
          style={inputStyle}
          disabled={busy}
        />
        <button className="secondary" type="submit" disabled={busy || !rule.trim()}>
          규칙 학습
        </button>
        {rules.length > 0 && (
          <button
            className="textbtn"
            type="button"
            disabled={busy}
            onClick={() => void mutateMemory({ action: "reset" })}
          >
            초기화
          </button>
        )}
      </form>
      {err && <small className="error">{err}</small>}
      {tok && (
        <div
          style={{
            background: "#f8fafc",
            border: "1px solid #e6ecf3",
            borderRadius: "12px",
            padding: "14px 16px",
            display: "grid",
            gap: "6px",
            fontSize: "13px",
          }}
        >
          <div className="pair" style={{ alignItems: "center" }}>
            <b style={{ display: "inline-flex", alignItems: "center", gap: "6px", color: "var(--ink)" }}>
              <Coins size={15} />
              AI 이용 현황
            </b>
            <span className="tag quiet">0원 차단 {tok.zeroTokenFiltered}건</span>
          </div>
          <p style={{ margin: 0, color: "var(--ink)", lineHeight: 1.5 }}>
            AI 검토 <b>{tok.liveRuns}회</b> · 누적{" "}
            <b>{tok.totalTokens.toLocaleString("ko-KR")} 토큰</b> · 유료 요금 환산{" "}
            <b>약 {tok.estimatedKrw.toLocaleString("ko-KR")}원</b>
            {tok.liveRuns > 0 && ` (건당 평균 ${tok.avgKrwPerRun}원)`}
          </p>
          <small style={{ color: "var(--muted)", lineHeight: 1.45 }}>
            Google 표준 유료 단가 기준 추정치예요. 무료 티어 키에서는 실제 청구되지 않아요.
          </small>
        </div>
      )}
    </section>
  );
}

export function HitlCancelPanel({
  proposal: p,
  send,
}: {
  proposal: Proposal;
  send: Send;
}) {
  const [recipient, setRecipient] = useState("support@agoda-demo.example");
  const [note, setNote] = useState("");
  const hitl = p.hitl;
  const isPaused = hitl?.status === "INTERRUPTED";

  return (
    <section className="guardbox" style={{ display: "grid", gap: "8px" }}>
      <div className="pair">
        <b style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
          <PauseCircle size={15} />
          문의 메일 발송 전 최종 승인
        </b>
        <span
          className={`tag ${
            isPaused || hitl?.status === "BLOCKED" || hitl?.status === "DELIVERY_UNKNOWN"
              ? "amber"
              : "blue"
          }`}
        >
          {isPaused
            ? "승인 대기 중"
            : hitl?.status === "DELIVERY_UNKNOWN"
              ? "발송 결과 확인 필요"
              : hitl?.status === "BLOCKED"
                ? "재검증 발송 차단"
                : hitl?.status === "RESUMED_APPROVED"
                  ? hitl?.dispatch?.mode === "gmail_smtp_sent"
                    ? "SMTP 접수 완료"
                    : hitl?.dispatch?.mode === "simulated_outbox"
                      ? "모의 저장 · 미발송"
                      : "발송 미확인"
                  : hitl?.status === "RESUMED_REJECTED"
                    ? "발송 취소됨"
                    : "발송 전 보호"}
        </span>
      </div>
      {!isPaused ? (
        <>
          <small style={{ color: "var(--muted)", lineHeight: 1.45 }}>
            문의 메일을 보내기 직전에 AI가 자동으로 멈추고, 직접 승인해야만 발송됩니다.
          </small>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
            <input
              type="email"
              value={recipient}
              onChange={(e) => setRecipient(e.target.value)}
              placeholder="문의 내용을 받을 이메일 주소"
              style={{
                flex: "1 1 180px",
                minWidth: 0,
                border: "1px solid #d5dde8",
                borderRadius: "10px",
                padding: "9px 12px",
                background: "#ffffff",
                fontSize: "13px",
              }}
            />
            <button
              type="button"
              className="secondary"
              onClick={() =>
                send({ action: "hitl_start", key: p.id, recipient }, false)
              }
            >
              문의 메일 발송 요청
            </button>
          </div>
          {hitl?.reply && <p style={{ margin: 0, fontSize: "13px" }}>{hitl.reply}</p>}
        </>
      ) : (
        <>
          <p style={{ margin: 0, fontSize: "13px", lineHeight: 1.5 }}>
            {hitl.allowSmtp ? "실제 Gmail 발송 전입니다." : "모의 실행으로 초안만 저장합니다."} 받는 사람(<b>{hitl.recipient}</b>)을 확인한 뒤
            승인해 주세요.
          </p>
          <small style={{ color: "var(--muted)" }}>
            {hitl.subject}<br />
            <span style={{whiteSpace: "pre-wrap"}}>{hitl.draft}</span><br />
            실행 일시정지 상태 · Deep Agents interrupt_on ({hitl.threadId})
          </small>
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="보내지 않을 이유 (선택)"
            style={{
              width: "100%",
              boxSizing: "border-box",
              border: "1px solid #d5dde8",
              borderRadius: "10px",
              padding: "9px 12px",
              background: "#ffffff",
              fontSize: "13px",
            }}
          />
          <div className="actions">
            <button
              type="button"
              className="secondary"
              onClick={() =>
                send(
                  {
                    action: "hitl_resume",
                    key: hitl.threadId,
                    decision: "reject",
                    reason: note,
                  },
                  false,
                )
              }
            >
              보내지 않고 중단
            </button>
            <button
              type="button"
              className="primary"
              onClick={() =>
                send(
                  {
                    action: "hitl_resume",
                    key: hitl.threadId,
                    decision: "approve",
                  },
                  false,
                )
              }
            >
              {hitl.allowSmtp ? "승인하고 Gmail로 발송" : "승인하고 모의 저장"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

export function LogTelemetry({ log }: { log: Log }) {
  if (!log.memoryRuleTriggered && !log.learnedRule) {
    return null;
  }
  return (
    <section
      className="guardbox"
      style={{
        display: "grid",
        gap: "4px",
        background: "#eff6ff",
        borderColor: "#bfdbfe",
      }}
    >
      {log.memoryRuleTriggered && (
        <p style={{ margin: 0, fontSize: "13px", color: "#1e40af" }}>
          <b>기억한 내 기준 적용:</b> {log.memoryRuleTriggered}
        </p>
      )}
      {log.learnedRule && (
        <p style={{ margin: 0, fontSize: "13px", color: "#1e40af" }}>
          <b>새로 기억한 기준:</b> {log.learnedRule}
        </p>
      )}
    </section>
  );
}
