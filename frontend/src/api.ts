export type Profile = {
  destination?: string;
  trip_start?: string | null;
  trip_end?: string | null;
  travelers?: number | null;
  hotel_area?: string;
  hotel_priority?: "price" | "quality" | "walk" | null;
  hotel_min_rating?: number | null;
  hotel_max_walk?: number | null;
  payment_limit?: number | null;
  minimum: number;
  breakfast: boolean;
  refundable: boolean;
  direct: boolean;
};
export type Booking = {
  id: string;
  kind: "hotel" | "flight";
  title: string;
  platform: string;
  room: string;
  start: string;
  end: string;
  guests: number;
  total: number | null;
  taxes: boolean | null;
  breakfast: boolean | null;
  direct: boolean | null;
  until: string | null;
  penalty: number | null;
  extra: number | null;
  deposit?: number;
  depart_time?: string | null;
  return_time?: string | null;
  source: string;
};
export type TokenUsage = {
  model: string;
  llmCalls: number;
  inputTokens: number;
  outputTokens: number;
  totalTokens: number;
  estimatedUsd: number;
  estimatedKrw: number;
};
export type TokenSummary = {
  liveRuns: number;
  zeroTokenFiltered: number;
  llmCalls: number;
  inputTokens: number;
  outputTokens: number;
  totalTokens: number;
  estimatedUsd: number;
  estimatedKrw: number;
  avgTokensPerRun: number;
  avgKrwPerRun: number;
  models: string[];
};
export type HitlState = {
  threadId: string;
  proposalId: string;
  status: string;
  recipient: string;
  subject: string;
  draft?: string;
  mode: string;
  allowSmtp?: boolean;
  executed?: boolean;
  reply?: string;
  blocked?: boolean;
  blockReason?: string;
  dispatch?: {
    mode?: string;
    savedPath?: string;
    recipient?: string;
    subject?: string;
  } | null;
};
export type Proposal = {
  alertError?: string;
  alertPending?: boolean;
  id: string;
  old: Booking;
  offer: Booking;
  gain: number;
  fee: number;
  status: string;
  reason: string;
  ceiling?: number;
  recovery?: { oldFee: number | null; newFee: number | null; draft: string };
  plan: string[];
  draft?: string;
  refund?: number;
  expectedGain?: number;
  refundMethod?: "simulation" | "user_confirmed";
  cancellationProof?: { evidence?: string; geminiVerified?: boolean; subject: string; sender: string; receivedAt: string; bookingId: string; method: string };
  cancelCheckSince?: number;
  cancelCheckMessage?: string;
  mailAttempted?: boolean;
  receipt?: { number: string; total: number; at: string };
  alternative?: boolean;
  manualChoice?: boolean;
  quote?: { area: string; rating: number; walk: number; size: number; title: string };
  hitl?: HitlState;
  at: string;
};
export type Log = {
  id: string;
  at: string;
  action: string;
  reason: string;
  bookingId?: string;
  title: string;
  engine?: string;
  gain?: number;
  fee?: number;
  offer?: Booking;
  original?: Booking;
  terms?: { source: string; count?: number; cost?: number }[];
  trace?: { tool: string; result: unknown; invokedBy?: string }[];
  profile?: Profile;
  previousProfile?: Profile;
  inquiry?: { draft: string; acceptsTotal: boolean };
  proposalId?: string;
  replyTo?: string;
  previousDecisionId?: string;
  resolvedBy?: string;
  confirmedExtra?: number;
  receipt?: Proposal["receipt"];
  draft?: string;
  expectedRefund?: number;
  refund?: number;
  simulation?: boolean;
  reviewId?: string;
  evidence?: string[];
  error?: string;
  usage?: TokenUsage | null;
  briefingPath?: string | null;
  memoryRuleTriggered?: string | null;
  learnedRule?: string | null;
  rejectionReason?: string | null;
};
export type State = {
  version: number;
  now: string;
  bookings: Booking[];
  profile: Profile;
  history: Log[];
  proposals: Proposal[];
  engine: string;
  liveAvailable: boolean;
  gmailAvailable?: boolean;
  setup?: {
    step: number;
    candidates: Booking[];
    selected: string[];
    scanned?: number;
    failed?: number;
    errors?: string[];
  };
  watchSummary: {
    total:number;
    groups:Record<string,string[]>;
    details:Record<string,string[]>;
  };
  monitor?: {
    sessionId?:string;
    checks?:number;
    lastDecisions?:number;
    lastSuccess?:string;
    active: boolean;
    bookingIds: string[];
    mode: "demo" | "test" | "live";
    status: string;
    lastAt?: string;
    nextAt: number;
  } | null;
  judge?: boolean;
  openInquiry?: string | null;
  hotelRecommendations?: {
    bookingId: string;
    source: string;
    total: number;
    reviewId: string | null;
    rows: {
      quote: { code: string; title: string; rating: number; walk: number };
      gain: number;
      required?: number;
    }[];
  }[];
  manualGmail?: { completed: string[]; counts: Record<string, number> } | null;
  agentMemory?: string;
  learnedRules?: string[];
  tokenSummary?: TokenSummary;
  hitlPending?: HitlState[];
};
export type Command = {
  mode?: string;
  search?: unknown;
  action: string;
  candidate_code?: string;
  key?: string;
  reason?: string;
  recipient?: string;
  decision?: string;
  send_mail?: boolean;
  confirmed_fee?: number;
  refund_amount?: number;
  receipt?: { number: string; total: number; terms_checked: boolean };
  profile?: Profile;
  booking?: Booking;
  selected?: string[];
};
export type Send = (command: Command, close?: boolean) => void;
export async function request(
  body?: Command & { version: number },
): Promise<State> {
  const res = await fetch(
    body ? "/api/commands" : "/api/dashboard",
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "입력값과 여행 일정을 확인해 주세요.",
    );
  return data;
}
export const won = (x?: number | null) =>
  x == null ? "미확인" : x.toLocaleString("ko-KR") + "원";
export const date = (value: string) => value.slice(5, 10).replace("-", ".");
export const period = (b: Booking) => date(b.start) + " – " + date(b.end);
export const labels: Record<string, string> = {
  MAIL_ATTEMPT: "발송 시도",
  MAIL_SENT: "발송 접수",
  MAIL_UNKNOWN: "발송 미확인",
  ALERT_SENT: "알림 메일 발송",
  ALERT_FAILED: "알림 메일 실패",
  HOTEL_REVIEW: "숙소 비교",
  PRICE_RECHECK: "가격 재확인",
  EXCLUDE: "조건 제외",
  REGISTERED: "예약 등록",
  PROPOSE_SWITCH: "변경 제안",
  HOLD: "판단 보류",
  SILENCE: "알림 생략",
  WITHDRAW_PROPOSAL: "제안 철회",
  DEADLINE: "마감 임박",
  PROPOSED: "검토 대기",
  APPROVED: "예약 대기",
  CONFIRMED: "신규 예약 확정",
  REQUESTED: "직접 취소·확인 대기",
  CANCELLED: "환불 대기",
  COMPLETED: "변경 완료",
  REJECTED: "거절",
  FAILED: "예약 실패",
  WITHDRAWN: "제안 철회",
  RECOVERED: "기존 예약 유지",
  ON_HOLD: "변경 보류",
  HITL_INTERRUPT: "발송 전 승인 대기",
  HITL_APPROVED: "취소 메일 승인 결과",
  HITL_REJECTED: "발송 취소됨",
  HITL_BLOCKED: "재검증 발송 차단",
  HITL_DELIVERY_UNKNOWN: "발송 결과 확인 필요",
};
export const active = (p: Proposal) =>
  [
    "ON_HOLD",
    "PROPOSED",
    "APPROVED",
    "CONFIRMED",
    "REQUESTED",
    "CANCELLED",
  ].includes(p.status);
export const featuredScenarios = [
  ["en_jpy_tax", "1. 영문·엔화(JPY) 현장비 특가", "61만 + 숙박세·시설비 JPY 5,700 자동 환산"],
  ["memory_deal", "2. 개인 메모리 테스트 (67만)", "2층 저층 · 엘리베이터 인접 (거절 학습용)"],
  ["memory_deal_retry", "3. 유사 특가 재도착 (66만)", "학습 후 원클릭 자율 침묵(SILENCE) 확인"],
  ["deal", "4. 호텔 특가 도착 (66만)", "승인 → 확정 → 취소 발송 전 최종 승인 테스트"],
  ["flight_deal", "5. 항공권 직항 특가 (40만)", "대한항공 직항 · 수수료 10만 차감 후 +12만 절약"],
  ["flight_layover", "6. 항공권 경유 특가 (38만)", "1회 경유(14:20→20:50) · 직항 필수 위반 침묵"],
];
export const scenarios = [
  ...featuredScenarios,
  ["onsite", "현장 필수 결제", "2인 3박 · 시설 이용료 별도"],
  ["conflict", "환불 조건 충돌", "무료 취소와 즉시 환불 불가"],
  ["unclear", "현장 요금 미기재", "필수 비용의 단가 누락"],
  ["partial", "1인만 조식 포함", "AI 검토 · 3박 추가 비용 계산"],
  ["deal", "호텔 특가 도착", "66만 원 · 조식 포함"],
  ["duplicate", "동일한 특가 재수신", "다른 메일로 다시 도착"],
  ["increase", "가격 정정", "기존 특가가 81만 원으로 상승"],
  ["better", "추가 가격 인하", "64만 원 · 조식 포함"],
  ["small", "소폭 가격 하락", "78만 5천 원 · 5만 5천 원 차이"],
  ["breakfast", "조식 제외 특가", "60만 원 · 조식 별도"],
  ["unknown", "세금 정보 누락", "59만 원 · 세금 미확인"],
  ["flight", "항공권 할인 (손실 차단)", "55만 원 · 취소 비용 10만 원"],
  ["deadline", "4시간 경과", "무료 취소 마감 확인"],
  ["expiry", "7시간 경과", "수수료 재계산"],
  ["error", "AI 장애 재현", "응답 시간 초과"],
];
