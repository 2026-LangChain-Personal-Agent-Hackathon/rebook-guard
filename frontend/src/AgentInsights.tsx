import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Brain, Coins, PauseCircle, ShieldAlert } from "lucide-react";
import type { Log, Proposal, Send, State } from "./api";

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
    const onLearned = (ev: Event) => {
      const detail = (ev as CustomEvent<string>).detail || "";
      setJustLearned(detail || "새 개인 규칙이 AGENTS.md에 저장됐어요.");
      window.setTimeout(() => {
        cardRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 120);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setJustLearned(""), 8000);
    };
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
      await queryClient.invalidateQueries({ queryKey: ["dashboard"] });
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
          Deep Agents 장기 메모리 (AGENTS.md)
        </b>
        <span className="tag blue">{rules.length}개 학습</span>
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
          <b>방금 AGENTS.md에 새 규칙을 학습했어요</b>
          <div style={{ marginTop: "2px" }}>{justLearned}</div>
        </div>
      )}
      {rules.length === 0 ? (
        <p style={{ margin: 0, fontSize: "13px", lineHeight: 1.55, color: "var(--muted)" }}>
          제안을 거절하며 사유를 남기거나 아래에 입력하면 에이전트가 /memory/AGENTS.md에 기록하고,
          다음 유사 특가에서 규칙 코드 수정 없이 스스로 침묵(SILENCE)합니다.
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
              토큰 · 비용 효율 리포트
            </b>
            <span className="tag quiet">0원 선차단 {tok.zeroTokenFiltered}건</span>
          </div>
          <p style={{ margin: 0, color: "var(--ink)", lineHeight: 1.5 }}>
            라이브 호출 <b>{tok.liveRuns}회</b> ({tok.llmCalls}턴) · 누적{" "}
            <b>{tok.totalTokens.toLocaleString("ko-KR")} tokens</b> · 예상{" "}
            <b>{tok.estimatedKrw.toLocaleString("ko-KR")}원</b>
            {tok.liveRuns > 0 && ` (건당 평균 ${tok.avgKrwPerRun}원)`}
          </p>
          <small style={{ color: "var(--muted)", lineHeight: 1.45 }}>
            중복·기거절·날짜 불일치는 0토큰 프리게이트로 즉시 침묵하고, 비정형 약관/메모리 판단에만 저가형 Deep Agents를 호출합니다.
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
          Deep Agents 네이티브 HITL (interrupt_on)
        </b>
        <span className={`tag ${isPaused ? "amber" : "blue"}`}>
          {isPaused
            ? "그래프 일시정지"
            : hitl?.status === "RESUMED_APPROVED"
              ? "승인 재개 완료"
              : hitl?.status === "RESUMED_REJECTED"
                ? "거절 안전 중단"
                : "외부 발송 보호"}
        </span>
      </div>
      {!isPaused ? (
        <>
          <small style={{ color: "var(--muted)" }}>
            send_cancellation_email 호출 직전 LangGraph interrupt_on으로 실행이 자동 정지됩니다.
          </small>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
            <input
              type="email"
              value={recipient}
              onChange={(e) => setRecipient(e.target.value)}
              placeholder="수신자 이메일 (모의 outbox 또는 승인 SMTP)"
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
              HITL 취소 실행 시작
            </button>
          </div>
          {hitl?.reply && <p style={{ margin: 0, fontSize: "13px" }}>{hitl.reply}</p>}
        </>
      ) : (
        <>
          <p style={{ margin: 0, fontSize: "13px" }}>
            <b>스레드 {hitl.threadId}</b>가 <code>send_cancellation_email</code> 실행 직전에서
            일시정지했습니다. 수신자: <b>{hitl.recipient}</b>
          </p>
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="거절 시 사유 (선택)"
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
              거절하고 중단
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
              승인하여 그래프 재개
            </button>
          </div>
        </>
      )}
    </section>
  );
}

export function LogTelemetry({ log }: { log: Log }) {
  if (!log.usage && !log.memoryRuleTriggered && !log.learnedRule && !log.briefingPath) {
    return null;
  }
  return (
    <section className="guardbox" style={{ display: "grid", gap: "6px" }}>
      <b style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
        <ShieldAlert size={15} />
        Deep Agents 실행 메타 · 비용 · 메모리
      </b>
      {log.usage && (
        <p style={{ margin: 0, fontSize: "13px" }}>
          모델 <b>{log.usage.model}</b> · {log.usage.llmCalls}턴 · 입력{" "}
          {log.usage.inputTokens.toLocaleString("ko-KR")} / 출력{" "}
          {log.usage.outputTokens.toLocaleString("ko-KR")} (총{" "}
          <b>{log.usage.totalTokens.toLocaleString("ko-KR")} tokens</b> · 예상{" "}
          <b>{log.usage.estimatedKrw}원</b>)
        </p>
      )}
      {log.memoryRuleTriggered && (
        <p style={{ margin: 0, fontSize: "13px" }}>
          <b>적용된 개인 메모리 규칙:</b> {log.memoryRuleTriggered}
        </p>
      )}
      {log.learnedRule && (
        <p style={{ margin: 0, fontSize: "13px" }}>
          <b>AGENTS.md 신규 학습:</b> {log.learnedRule}
        </p>
      )}
      {log.briefingPath && (
        <small style={{ color: "var(--muted)" }}>
          워크스페이스 브리핑 저장: <code>{log.briefingPath}</code>
        </small>
      )}
    </section>
  );
}
