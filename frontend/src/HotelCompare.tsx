import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, CheckCircle2 } from "lucide-react";
import { active, labels, won, type State, type Send, type Log } from "./api";
import "./hotels.css";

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
  fees: { charge: { amount: number }; count: number; cost: number }[];
};
type Review = Log & {
  ranking: string[];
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

export function ComparisonResult({ log }: { log: Log }) {
  const r = log as Review;
  if (r.error)
    return (
      <p className="error">
        검토를 마치지 못해 기존 예약을 유지합니다. {r.error}
      </p>
    );
  const list = [...r.rows].sort(
    (a, b) =>
      (r.ranking.indexOf(a.quote.code) + 1 || 99) -
      (r.ranking.indexOf(b.quote.code) + 1 || 99),
  );
  const winner = r.ranking.length ? list[0] : null;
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
          : "Gemini 실시간 검토"}{" "}
        · {priorities[r.search.priority]} 우선
      </small>
      <div className="hotelSummary">
        <strong>{winner ? winner.quote.title : "기존 예약 유지"}</strong>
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
                  {rank >= 0 ? won(row.gain) + " 절약" : labels[row.decision]}
                </b>
                <small>
                  {rank >= 0 ? rank + 1 + "순위 · " : ""}표시가 {won(q.total)}
                </small>
              </div>
              <ChevronRight size={16} />
            </summary>
            <p>{row.reason}</p>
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
            <p>
              <b>근거 대조</b>{" "}
              {r.review?.assessments.find((a) => a.code === q.code)?.reason}
            </p>
          </details>
        );
      })}
      <details>
        <summary>Deep Agents 검토 기록</summary>
        <p>
          모델의 최초 추천 {r.review?.recommendation} · 최종 순위는 선택한
          기준과 비용을 적용합니다.
        </p>
        <p>{r.review?.rationale}</p>
        {log.trace?.map((entry, i) => (
          <details key={i}>
            <summary>{(entry as { tool: string }).tool}</summary>
            <pre>{JSON.stringify(entry, null, 2)}</pre>
          </details>
        ))}
      </details>
    </section>
  );
}

export function HotelCompare({ state, send }: { state: State; send: Send }) {
  const hotels = state.bookings.filter((b) => b.kind === "hotel");
  const [id, setId] = useState(hotels[0].id);
  const [form, setForm] = useState<Search>();
  const [dirty, setDirty] = useState(false);
  const [submitted, setSubmitted] = useState("");
  const { data: example, error } = useQuery<Search>({
    queryKey: ["hotel-example"],
    queryFn: async () => {
      const res = await fetch("/api/hotel-example");
      if (!res.ok) throw Error();
      return res.json();
    },
  });
  const data = form ?? example;
  const old = hotels.find((h) => h.id === id);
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
  const latest = state.history[0] as Review | undefined;
  const result =
    submitted &&
    submitted !== latest?.id &&
    latest?.action === "HOTEL_REVIEW" &&
    latest.original?.id === old.id
      ? latest
      : null;
  const compare = (mode: string) => {
    setSubmitted(latest?.id ?? "initial");
    send({ action: "compare_hotels", key: id, mode, search: data }, false);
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
      <details>
        <summary>비교 견적 {data.quotes.length}개 확인 및 수정</summary>
        <p>
          기본값은 신주쿠 합성 예시입니다. 직접 입력 시 위 예약과 일정·인원·무료
          취소 기한이 같은 견적을 사용하세요.
        </p>
        {data.quotes.map((q) => (
          <details key={q.code}>
            <summary>
              {q.code} · {q.title} · {won(q.total)}
            </summary>
            <div className="hotelInputs">
              {(Object.keys(numeric) as (keyof typeof numeric)[]).map((k) => (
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
              ))}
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
          </details>
        ))}
        {data.quotes.length < 6 && (
          <button className="secondary" onClick={addQuote}>
            견적 추가
          </button>
        )}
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
      </details>
      <p>
        {dirty ? "수정한 견적" : "합성 숙소 예시"} · 실시간 검토 시 예약과
        견적을 Gemini에 전송합니다.
      </p>
      <div className="actions">
        {id === "AGD-2026-88412" && !dirty && (
          <button className="secondary" onClick={() => compare("archive")}>
            기록으로 비교
          </button>
        )}
        {state.engine === "live" ? (
          <button className="primary" onClick={() => compare("live")}>
            Gemini로 비교
          </button>
        ) : (
          <small>실시간 비교는 데모 재생에서 Gemini를 켜세요.</small>
        )}
      </div>
      {result && (
        <>
          <ComparisonResult log={result} />
          {!!result.ranking.length && (
            <>
              <p>
                {pending
                  ? "기존 검토 대기 제안이 새 제안으로 교체됩니다. "
                  : ""}
                승인 전까지 현재 예약을 유지합니다.
              </p>
              <button
                className="primary"
                onClick={() => send({ action: "select_hotel", key: result.id })}
              >
                <CheckCircle2 size={16} />
                추천 숙소로 변경안 만들기
              </button>
            </>
          )}
        </>
      )}
    </section>
  );
}
