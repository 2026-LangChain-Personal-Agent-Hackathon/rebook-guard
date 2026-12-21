# RebookGuard — 작품 설명서 (2026 LangChain Personal Agent Hackathon)

- **작품명**: RebookGuard (무료취소 숙소·항공권 갈아타기 역전 감지 및 안전 재예약 퍼스널 에이전트)
- **저장소**: https://github.com/2026-LangChain-Personal-Agent-Hackathon/rebook-guard
- **핵심 스택**: LangChain `deepagents==0.7.53` (`create_deep_agent`, `FilesystemBackend`, `MemoryMiddleware`, `SkillsMiddleware`, `interrupt_on`), `langchain-google-genai` (`gemini-3.5-flash-lite`), FastAPI, React + TypeScript, SQLite

---

## 1. 해결하는 문제와 Deep Agents 네이티브 핵심 가치

무료취소 조건으로 미리 예약해 둔 여행자가 겪는 가장 큰 문제는 **“가격 하락 알림은 쏟아지지만, 영문·외화 숨은 현장비/보증금/환불 함정이 없는지 검증하고, 내 개인 취향을 기억해 쓸데없는 알림은 침묵하며, 안전하게 갈아타기까지 끝내는 과정이 번거롭고 위험하다”**는 점입니다.

RebookGuard는 **규칙 엔진이 아니라 LangChain Deep Agents의 네이티브 기능 4종을 중심으로 설계된 퍼스널 에이전트**입니다:

1. **비정형 한·영·외화 약관 자율 독해 (`SkillsMiddleware` + `convert_currency`, [agent/review.py](../agent/review.py)):**
   - `/skills/ota-terms-audit/SKILL.md` 플레이북을 Progressive Disclosure로 로드해, 정규식으로 처리할 수 없는 **영문·엔화(JPY)·달러(USD) 현장 필수 비용(City tax, Accommodation tax, Facility fee)**과 **부분 조식·보증금 차감 예외·환불 조항 충돌**을 교차 독해하고 원화로 환산합니다.
   - 결정론적 서버 검증(`backend/terms.py`, `backend/alternatives.py`)은 모델의 산술/단가 오판을 막아주는 **안전 하네스(Guardrail)**로 결합됩니다.
2. **거절 사유에서 스스로 진화하는 자연어 장기 메모리 (`MemoryMiddleware` + `/memory/AGENTS.md`, [agent/workspace.py](../agent/workspace.py)):**
   - 사용자가 특가를 거절하며 *"3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 안 감"*처럼 자연어로 이유를 남기면, Deep Agents(`learn_from_rejection`)가 `/memory/AGENTS.md`에 재사용 가능한 개인 금기 규칙을 직접 기록합니다.
   - 다음 유사 특가가 도착하면 **규칙 코드를 한 줄도 수정하지 않아도** `MemoryMiddleware`로 `AGENTS.md`를 읽은 에이전트가 스스로 **침묵(`SILENCE`)** 처리하고 학습된 메모리 규칙을 근거로 남깁니다.
3. **네이티브 Human-in-the-Loop 실행 통제 (`interrupt_on` + `MemorySaver`, [agent/executor.py](../agent/executor.py)):**
   - 외부 취소 요청 도구(`send_cancellation_email`)에 `interrupt_on={"send_cancellation_email": True}`를 걸어, 실행 직전 **LangGraph 그래프 자체가 자동 일시정지(`__interrupt__`)**됩니다.
   - 사용자가 승인하면 승인 직전 최신 제안 상태·취소 조건·중복 발송 여부를 재검증한 뒤(`MAIL_ATTEMPT` 선기록) `Command(resume={"decisions": [{"type": "approve"}]})`로 실행을 재개하고, 승인 대기 중 가격 정정·철회가 발생하면 `HITL_BLOCKED`로 발송을 차단합니다. 거절 시 외부 발송 없이 안전 중단합니다.
4. **0원 프리게이트 + 저가형 모델 토큰·비용 통제 ([agent/usage.py](../agent/usage.py)):**
   - 중복 알림·기거절·날짜 불일치는 LLM 호출 없이 **0토큰으로 즉시 침묵**하고, 실제 비정형 약관/메모리 판단에만 `gemini-3.5-flash-lite`를 2~3턴 호출해 **단계당 평균 약 1.62원**으로 운영합니다.

---

## 2. 실제 유용성: 동일 조건 단일 사례 비교 (사람 직접 검토 vs RebookGuard)

무료취소 도쿄 숙소(840,000원, 3박 2인, 조식 포함, 일시 결제 한도 700,000원)와 동일한 대안 후보 4곳(A·B·C·D) 원문을 양쪽에 똑같이 주고, **자료를 열기 시작한 시점부터 최종 선택 숙소·순절약액·판단 근거를 결론낼 때까지** 비교한 **단일 사례 실측** 결과입니다. *(합성 견적 기준 절약액은 모두 **예상** 수치)*

| 비교 항목 | 사람 직접 검토 (단일 사례 실측) | RebookGuard 사용 시 (동일 원문 라이브 실측) |
| :--- | :--- | :--- |
| **소요 시간** | **약 40초** (원문 읽기 → 결론 도출) | **5.69초** (`gemini-3.5-flash-lite` 라이브 교차 검증 · 저장 기록 재생 시 `0.007초`) |
| **최종 선택 · 예상 순절약액** | **C (요츠바 스테이)** *(약관 충돌 미인지 상태 선택)* | **B (신주쿠 하루 가든 · 예상 165,000원 절약)** *(무예외 안전 1순위)* |
| **빠뜨린 / 차단한 조건** | • C 약관 *"전액 반환합니다"* 뒤의 **`단, 비품 파손 시 일부 차감합니다`** 예외 문구(약관 충돌)를 인지하지 못한 채 최저가 C 선택 | • **C 보류(Fail-Closed)**: *"전액 반환"*과 *"일부 차감"* 충돌 원문 적발<br>• **A 차단**: 보증금 가승인 포함 `800,000원 > 한도 700,000원`<br>• **D 차단**: 객실 관리비 3박 `90,000원` 합산 `710,000원 > 한도 700,000원` |
| **직접 확인한 문서 · 결과물** | 기존 확정서 + 후보 4곳 약관/결제명세 (**5건** 수동 대조) | 근거 인용(`BOOKING:n`, `OFFER:n`) 비교표 **1화면** · 브리핑(`/briefings/*.md`) · 취소 초안(`/drafts/cancel_*.txt`) · 감사 로그 |

> **왜 RebookGuard는 C 대신 B를 1순위로 추천했는가 (Fail-Closed 안전 설계):** 단순 보증금 전액 손실만 가정하면 C(`580,000 + 50,000 = 630,000원`)가 B(`675,000원`)보다 저렴해 보일 수 있습니다. 그러나 RebookGuard는 **"전액 반환"과 "일부 차감"이 충돌하는 약관**에서 분쟁·추가 청구 가능성을 AI가 임의로 안전하다고 단정하지 않도록 Fail-Closed로 C를 자동 추천에서 보류(`HOLD`)하고, **별도 비용·예외 조항이 전혀 없으면서 한도(700,000원)를 충족하는 B를 안전한 1순위로 추천**한 뒤 C의 예외 원문을 근거로 함께 제시합니다. *(별도로 영문·엔화(JPY) 현장비 1건의 라이브 검토는 실측 `17.36초`([라이브 기록](../evaluation/records/deepagents_native_live.json))였습니다.)*

---

## 3. 심사 기준(100점)별 구현 및 검증 근거

| 심사 기준 | 배점 | 핵심 구현 내용 | 재현 및 검증 근거 |
| :--- | :---: | :--- | :--- |
| **실제 유용성** | 30 | 한·영·외화(JPY/USD) 비정형 OTA 특가·약관 분석 및 원화 예상 순절약액 산출, 실용 결과물(`/briefings/*.md`, `/drafts/cancel_*.txt`) 생성, Gmail IMAP/SMTP 및 24/7 GitHub Actions Cloud Watch 지원 | [실측 라이브 기록](../evaluation/records/deepagents_native_live.json), `app.py --judge` |
| **판단 정확성** | 25 | Deep Agents `SKILL.md` 기반 비정형 교차 독해 + 서버 단가·보증금 예외(C→B 반전)·환불충돌 이중 하네스 + 0원 중복·기거절 침묵 + 승인 직전 정정 차단(`HITL_BLOCKED`) | `pytest` (**106 passed**), `evaluation.run` (**19/19**), `evaluation.judge` (**16/16**), 라이브 (**3/3**) |
| **작업 완수** | 20 | 특가 분석 → 브리핑 생성 → 변경 승인 → 신규 확정서 금액 대조 → 네이티브 `interrupt_on` 일시정지 → 승인/거절 재개 → 취소/모의 환불(`COMPLETED`) 및 정정 철회(`WITHDRAWN`)·복구(`RECOVERED`) | `evaluation.journey` (**6/6**), `frontend/verify.mjs` (**10/10**), `evaluation.live_deepagents_native` (**3/3**) |
| **개인화** | 15 | **자연어 거절 사유 → `/memory/AGENTS.md` 자율 학습 → 다음 유사 특가 자율 침묵** + 최소 절약액·일시 결제 한도(70만↔80만 경계 전환 B→A)·조식/무료취소/직항·우선순위 설정 | 라이브 시나리오 2 (`PROPOSE_SWITCH` → `AGENTS.md` 학습 → `SILENCE`), 대시보드 `AGENTS.md` 카드 |
| **통제 및 추적** | 10 | `interrupt_on` 네이티브 실행 중단/재개, 승인 직전 최신 상태·조건 재검증, `MAIL_ATTEMPT` 선기록 중복 방지 및 SMTP 끊김 시 `발송 결과 확인 필요(DELIVERY_UNKNOWN)` 안내, 원문 근거(`BOOKING:n`/`OFFER:n`)·토큰/비용·`PRICE_RECHECK` SQLite 감사 로그 | `판단 기록` 탭 + 토큰/비용 리포트, [오프라인 숙소 비교 기록](HOTEL_REPLAY.html) |

---

## 4. 실측 토큰 및 비용 리포트 (`gemini-3.5-flash-lite` 라이브 측정)

`python -m evaluation.live_deepagents_native` 실행으로 실제 Gemini API(`gemini-3.5-flash-lite`)에서 측정한 **저장된 7개 측정 단계 합계**입니다([원본 JSON](../evaluation/records/deepagents_native_live.json), 거절 학습 단계 토큰 별도).

| 라이브 검증 시나리오 | 단계 | LLM 턴 | 입력 토큰 | 출력 토큰 | 총 토큰 | 예상 비용 (KRW) | 결과 |
|---|---|---:|---:|---:|---:|---:|:---:|
| **1. 영문·엔화(JPY) 현장비 환산** | Booking.com 영문 + 숙박세/시설비 JPY 5,700 환산 | 3 | 18,073 | 358 | 18,431 | **2.73원** | `PROPOSE_SWITCH` (예상 +176,990원) |
| **2. 자연어 장기 메모리 학습** | 학습 전 2층·엘리베이터 인접 특가 검토 | 3 | 18,200 | 384 | 18,584 | **2.76원** | `PROPOSE_SWITCH` (예상 +170,000원) |
| **2. 자연어 장기 메모리 적용** | 거절 후 `AGENTS.md` 학습 → 더 싼 유사 특가 재도착 | 2 | 12,139 | 317 | 12,456 | **1.88원** | **`SILENCE`** (메모리 규칙 인용) |
| **3. 네이티브 `interrupt_on` (거절)** | `send_cancellation_email` 직전 정지 → 거절 재개 | 1+2 | 12,493 | 352 | 12,845 | **1.95원** | `INTERRUPTED` → 안전 중단 (`executed=false`) |
| **3. 네이티브 `interrupt_on` (승인)** | `send_cancellation_email` 직전 정지 → 승인 재개 | 1+2 | 12,529 | 415 | 12,944 | **1.99원** | `INTERRUPTED` → 모의 보관함 저장 (`simulated_outbox`) |
| **합계 / 평균 (7개 측정 단계)** | **중복·조건불일치 이벤트는 0토큰 프리게이트 차단** | **14턴** | **73,434** | **1,826** | **75,260** | **총 11.31원 (평균 1.62원/단계)** | **3/3 통과** |

> 참고 단가: `gemini-3.5-flash-lite` 기준 입력 `$0.10 / 1M`, 출력 `$0.40 / 1M`, 환율 1,400원/USD 적용. 한 달에 유효 특가 100건을 라이브 검토해도 월 **약 300원 미만**입니다.

### 4-1. 처음 보는(미공개) 견적 4건 라이브 검증 (`4/4` 통과)

데모 데이터에 없는 신규 교토 예약(`KYT-2027-5501`, 교토 카모가와 리버사이드 호텔 3박 780,000원)을 대상으로 **실행 전 기대 판정을 고정**한 뒤 `gemini-3.5-flash-lite` 라이브 파이프라인으로 검증한 결과입니다 ([원본 로그](../evaluation/records/unseen_verification.json), 재현 명령: `python -m evaluation.evidence_runs`).

| 검증 사례 | 입력 요약 | 기대 판정 | 실제 판정 | 원문 근거 및 실행 결과 |
| :--- | :--- | :---: | :---: | :--- |
| **1. 유리한 영문·엔화 특가** | 570,000원 + 교토 숙박세 `JPY 500/인/박` (2인×3박=JPY 3,000) | `PROPOSE_SWITCH` | **`PROPOSE_SWITCH`** | `convert_currency`로 숙박세 27,900원 차감 후 예상 순절약 **182,100원** 제안 |
| **2. 현장비 단가 누락 특가** | 540,000원이나 *"현장 필수 시설 이용료·입욕세 별도, 금액 체크인 시 안내"* | `HOLD` | **`HOLD`** | 필수 현장비 단가·총액 포함 여부 미기재로 0토큰 즉시 보류 |
| **3. 동일 특가 재수신** | 사례 1과 동일 조건·금액의 특가 재도착 | `SILENCE` | **`SILENCE`** | 0토큰 중복 프리게이트 즉시 침묵 |
| **4. 승인 대기 중 가격 정정** | `interrupt_on` 일시정지 상태에서 570,000원 → 750,000원 정정 도착(수동 상태 조작 없음) 후 승인 시도 | `HITL_BLOCKED` | **`HITL_BLOCKED`** | 가격 정정이 제안을 자동으로 `ON_HOLD` 전환 → 승인 직전 재검증으로 외부 발송 차단 (`executed=false`) |

### 4-2. 빈 메모리 개인화 특이성 + 조용한 객실 대조군 라이브 검증 (`4/4` 통과)

비어 있는 `/memory/AGENTS.md`에서 시작해 신규 오사카 예약(`OSK-2027-7701`, 760,000원)으로 **거절 학습이 이후 모든 특가를 무조건 숨기는 것이 아니라, 학습된 금기 조건에만 선택적으로 침묵**함을 검증한 단일 실행 기록입니다 ([원본 로그](../evaluation/records/memory_specificity_live.json)).

| 단계 | 입력 / 사용자 행동 | 기대 | 실제 | 소요 · 토큰 · 핵심 근거 |
| :--- | :--- | :---: | :---: | :--- |
| **1. 빈 메모리 첫 제안** | 2층 저층·엘리베이터 인접 특가 (590,000원) | `PROPOSE_SWITCH` | **`PROPOSE_SWITCH`** | `2.07s` · 11,788 tok (1.80원) · 예상 +170,000원 제안 |
| **2. 자연어 거절 → 학습** | *"3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 거절"* | `live_deep_agent` (규칙 1건) | **`live_deep_agent`** | `1.18s` · **8,511 tok (1.21원)** · `AGENTS.md`에 *"3층 이하 저층 및 엘리베이터 인접 객실은 소음 문제로 제외한다."* 1줄 저장 (폴백 중복 0건) |
| **3. 더 싼 소음 객실** | 2층 저층 엘리베이터 인접 특가 (**575,000원**) | `SILENCE` | **`SILENCE`** | `2.06s` · 13,031 tok (1.98원) · `AGENTS.md` 학습 규칙 인용 후 침묵 |
| **4. 대조군 (조용한 고층)** | **14층 고층 코너 객실 · 조용한 구역** (**580,000원**) | `PROPOSE_SWITCH` | **`PROPOSE_SWITCH`** | `2.68s` · 20,316 tok (3.06원) · 금기 미해당 확인 후 예상 **+180,000원 정상 제안** |

---

## 5. 3분 심사 재현 가이드 (API 키·네트워크 불필요 · 실제 `interrupt_on` 포함)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe app.py --judge
```

> **전체 의존성(`requirements.lock`) 기준**으로 설치하면 API 키 없이도 실제 Deep Agents / LangGraph `interrupt_on` 그래프의 중단 → 거절(미실행) → 승인 재개를 검증할 수 있습니다. (경량 `requirements-judge.lock` 사용 시 `deepagents` 미설치로 모의 경로 `judge_offline_hitl`로 대체됩니다. 심사 모드는 외부 메일을 발송하지 않고 로컬 보관함 `/drafts/`까지만 저장합니다.)

브라우저에서 `http://127.0.0.1:8767`을 연 뒤 아래 순서로 확인합니다:

1. **자연어 장기 메모리 학습 & 자율 침묵 (`나만의 여행 기준` · `AGENTS.md`):**
   - **데모 재생 → 2. 개인 메모리 테스트 (67만)** 실행 → 변경 제안 생성 확인.
   - 제안 상세에서 **기존 예약 유지 (거절 · 학습)** 클릭 → 사유 입력 후 **규칙 학습하고 거절** 클릭 → 대시보드 **나만의 여행 기준**(`AGENTS.md`) 카드에 규칙 자동 등록 확인.
   - **데모 재생 → 3. 유사 특가 재도착 (66만)** 실행 시 **규칙 코드 변경 없이 자동으로 침묵(`SILENCE`)** 확인.
2. **네이티브 `interrupt_on` HITL 승인/거절 & 정정 시 차단:**
   - 변경 제안 승인 → 신규 예약 확정 재생 → **취소 메일 발송 전 최종 승인**에서 실행 시작 → **`승인 대기 중`** 상태 확인 → **[보내지 않고 중단]**(미실행 확인) 또는 **[승인하고 발송하기]**(심사 모드에서는 실제 외부 발송 대신 모의 보관함 `/drafts/` 저장 및 `승인 · 모의 보관함 저장` 배지 확인).
   - 승인 대기 중 가격 정정이 도착하면 승인 시 **`재검증 발송 차단(HITL_BLOCKED)`**으로 발송이 차단됨을 확인.
3. **약관·보증금·한도 경계 이중 검증 & 토큰 리포트:**
   - 대시보드 **토큰 · 비용 효율 리포트**에서 0원 프리게이트 침묵 건수 및 라이브 호출 비용 확인.
   - **여행 선호 설정 → 일시 결제 한도 `700000` 저장 → 약관 · 보증금 교차 비교 열기 → 전액 반환 문구 뒤의 차감 예외 → 기록으로 비교**: 모델 오판(C)을 서버 하네스가 보증금 차감 예외 원문으로 차단하고 **B(예상 165,000원 절약)** 선택 확인. 한도를 **`800000`**으로 바꾸면 **A(예상 220,000원 절약)**로 전환 확인.

---

## 6. 핵심 Deep Agents 코드 진입점 & 자동화 검증 명령

- **핵심 Deep Agents 파일:**
  - [agent/review.py](../agent/review.py) — `create_deep_agent` + `FilesystemBackend` + `memory` + `skills` + `convert_currency` + `usage_metadata`
  - [agent/executor.py](../agent/executor.py) — `AGENTS.md` 거절 사유 학습 에이전트 + `interrupt_on` 네이티브 HITL 실행/재개 에이전트
  - [agent/workspace.py](../agent/workspace.py) & [agent/skills/ota-terms-audit/SKILL.md](../agent/skills/ota-terms-audit/SKILL.md) — 워크스페이스·장기 메모리·약관 분석 스킬
  - [agent/alternatives.py](../agent/alternatives.py) — 복수 후보 교차 문서 검토 Deep Agent
- **전체 자동화 검증 (전부 통과):**
```powershell
.\.venv\Scripts\python.exe -m pytest -q                           # 106 passed
.\.venv\Scripts\python.exe -m evaluation.run --output local/evaluation/verify-local  # 19/19
.\.venv\Scripts\python.exe -m evaluation.judge                    # 16/16 (4/4)
.\.venv\Scripts\python.exe -m evaluation.journey                  # 6/6
node frontend/verify.mjs                                          # 10/10 브라우저 E2E
.\.venv\Scripts\python.exe -m evaluation.live_deepagents_native   # 3/3 (실제 Gemini 라이브, API 키 필요)
npm.cmd --prefix frontend run build
```

---

## 7. 투명하게 밝히는 범위와 한계

- **실제 동작 범위:** Gmail IMAP/SMTP 연동(일반 장부), Gemini Deep Agents 라이브 약관 독해·환율 환산·`AGENTS.md` 학습·`interrupt_on` 일시정지/재개, 승인 직전 상태/조건 재검증 및 `MAIL_ATTEMPT` 선기록 중복 차단, SQLite 감사 로그, GitHub Actions 24/7 Cloud Watch.
- **모의/스냅샷 범위:** 심사용 모드(`--judge`)의 외부 취소 메일은 로컬 보관함(`/drafts/`) 모의 저장까지만 실행합니다. 실시간 OTA 자동 결제/환불 입금은 외부 시스템 제약상 모의 처리하며, 대시보드 하단의 주변 숙소 추천 카드는 심사용 오프라인 재현성을 위한 스냅샷 프리뷰입니다.
