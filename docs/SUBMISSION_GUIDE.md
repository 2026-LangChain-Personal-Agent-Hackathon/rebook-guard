# RebookGuard — 작품 설명서 (2026 LangChain Personal Agent Hackathon)

- **작품명**: RebookGuard (무료취소 숙소·항공권 갈아타기 역전 감지 및 안전 재예약 퍼스널 에이전트)
- **팀명**: *(미정 — 제출 전 기입)*
- **저장소**: https://github.com/2026-LangChain-Personal-Agent-Hackathon/rebook-guard
- **핵심 스택**: LangChain `deepagents` (`create_deep_agent`, `FilesystemBackend`, `MemoryMiddleware`, `SkillsMiddleware`, `interrupt_on`), `langchain-google-genai` (`gemini-3.5-flash-lite`), FastAPI, React + TypeScript, SQLite

---

## 1. 해결하는 문제와 아키텍처 설계 (Deep Agents + 안전 하네스 하이브리드)

무료취소 조건으로 미리 예약해 둔 여행자가 겪는 가장 큰 문제는 **“가격 하락 알림은 쏟아지지만, 영문·외화 숨은 현장비/보증금/환불 함정이 없는지 검증하고, 내 개인 취향을 기억해 쓸데없는 알림은 침묵하며, 안전하게 갈아타기까지 끝내는 과정이 번거롭고 위험하다”**는 점입니다.

RebookGuard는 **LangChain Deep Agents의 자율 추론·메모리·HITL 제어**와 **결정론적 서버 안전 하네스(Guardrail)**를 결합한 하이브리드 퍼스널 에이전트입니다:

1. **비정형 한·영·외화 약관 교차 독해 (`SkillsMiddleware` + `convert_currency`, [agent/review.py](../agent/review.py)):**
   - `/skills/ota-terms-audit/SKILL.md` 플레이북을 로드해 영문·엔화(JPY)·달러(USD) 현장 필수 비용(City tax, Accommodation tax, Facility fee), 부분 조식, 보증금 차감 예외, 환불 조항 충돌을 교차 독해하고 원화로 환산합니다.
   - 결정론적 서버 검증(`backend/terms.py`, `backend/alternatives.py`)은 모델의 단가·산술·예외 누락 오판을 차단하는 **Fail-Closed 안전 하네스** 역할을 수행합니다.
2. **거절 사유에서 학습하는 장기 메모리 (`MemoryMiddleware` + `/memory/AGENTS.md`, [agent/workspace.py](../agent/workspace.py), [backend/hotel_memory.py](../backend/hotel_memory.py)):**
   - 사용자가 특가를 거절하며 *"3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 안 감"*처럼 사유를 남기면, `learn_from_rejection`이 `/memory/AGENTS.md`에 개인 기준을 저장합니다.
   - 이후 유사 특가가 도착하면 `AGENTS.md` 메모리와 구조화 조건 대조를 결합해 자동 침묵(`SILENCE`) 처리하며, 빈 메모리/조용한 고층 대조군에서는 정상 제안합니다.
3. **네이티브 Human-in-the-Loop 실행 통제 및 재시작 복구 (`interrupt_on`, [agent/executor.py](../agent/executor.py)):**
   - 외부 메일 실행 도구(`send_cancellation_email`)에 `interrupt_on={"send_cancellation_email": True}`를 걸어 실행 직전 LangGraph 그래프가 자동 일시정지(`__interrupt__`)됩니다.
   - 중단 상태 메타데이터를 워크스페이스(`/hitl_pending/`)에 영속 저장해 **서버 재시작 이후에도 승인/거절 재개가 유지**됩니다. 승인 직전에는 최신 제안 상태·취소 수수료·중복 발송 여부를 재검증하고(`MAIL_ATTEMPT` 선기록), 가격 정정·철회가 발생하면 `HITL_BLOCKED`로 차단하며 SMTP 연결 끊김 시 `DELIVERY_UNKNOWN`으로 중복 재발송을 막습니다.
4. **0원 프리게이트 + 저가형 모델 토큰·비용 통제 ([agent/usage.py](../agent/usage.py)):**
   - 중복 알림·기거절·날짜 불일치는 LLM 호출 없이 **0토큰으로 즉시 침묵**하고, 비정형 약관·메모리 판단에만 `gemini-3.5-flash-lite`를 호출합니다.

---

## 2. 심사 기준(100점)별 구현 및 검증 근거

| 심사 기준 | 배점 | 핵심 구현 내용 | 재현 및 검증 근거 |
| :--- | :---: | :--- | :--- |
| **실제 유용성** | 30 | 한·영·외화(JPY/USD) 비정형 OTA 특가·약관 분석 및 원화 예상 순절약액 산출, 브리핑(`/briefings/*.md`)·취소 초안(`/drafts/cancel_*.txt`) 생성, 가격 감시 대시보드·공식 OTA 관리 페이지 연결, Gmail IMAP/SMTP 및 24/7 Cloud Watch 지원 | [단일 사례 비교(섹션 3)](#3-실제-유용성-동일-조건-단일-사례-비교-사람-직접-검토-vs-rebookguard), `python app.py`, [감시 대시보드 검증](WATCH_DASHBOARD.md) |
| **판단 정확성** | 25 | Deep Agents `SKILL.md` 교차 독해 + 서버 단가·보증금 예외(C→B 차단)·환불충돌·부분취소 차단 이중 하네스 + 0원 중복·기거절 침묵 + 승인 직전 재검증(`HITL_BLOCKED`) | `pytest` (**223 passed**), `evaluation.run` (**19/19**), `evaluation.judge` (**16/16**), `evaluation.holdout` (**40/40**), 미공개 4건 라이브 (**4/4**) |
| **작업 완수** | 20 | 특가 분석 → 브리핑 생성 → 변경 승인 → 신규 확정서 금액 대조 → 네이티브 `interrupt_on` 일시정지/재개 → 취소 확인 메일 교차 검증 → 실제 환불액 차액 정산(`COMPLETED`) 및 정정 철회(`WITHDRAWN`)·복구(`RECOVERED`) | `evaluation.journey` (**6/6**), `frontend/verify.mjs` (**11/11**), `verify-watch.mjs`, `verify-lab.mjs` |
| **개인화** | 15 | 자연어 거절 사유 → `/memory/AGENTS.md` 학습 → 금기 조건 선택적 침묵(조용한 고층 대조군 통과) + 최소 절약액·일시 결제 한도(70만↔80만 경계 전환 B→A)·조식/무료취소/직항·우선순위 설정 | [빈 메모리 특이성 라이브(4/4)](../evaluation/records/memory_specificity_live.json), 대시보드 `AGENTS.md` 카드 |
| **통제 및 추적** | 10 | `interrupt_on` 네이티브 중단/재개 + **서버 재시작 복구**, 승인 직전 재검증, `MAIL_ATTEMPT` 선기록 및 `DELIVERY_UNKNOWN` 중복 차단, 원문 근거(`BOOKING:n`/`OFFER:n`)·토큰/비용·`PRICE_RECHECK` SQLite 감사 로그, 심사용 장부 외부 발송 차단 | `판단 기록` 탭, [오프라인 숙소 비교 기록](HOTEL_REPLAY.html), [심사 재현실(`/review`)](REVIEW_LAB.md) |

---

## 3. 실제 유용성: 동일 조건 단일 사례 비교 (사람 직접 검토 vs RebookGuard)

무료취소 도쿄 숙소(840,000원, 3박 2인, 조식 포함, 일시 결제 한도 700,000원)와 동일한 대안 후보 4곳(A·B·C·D) 원문을 양쪽에 주고, **자료를 열기 시작한 시점부터 최종 선택 숙소·순절약액·판단 근거를 결론낼 때까지** 비교한 **단일 사례 실측** 결과입니다. *(개발자 자체 단일 사례 비교이며, 다수 외부 참가자 실험 결과는 아직 확보하지 않았습니다.)*

| 비교 항목 | 사람 직접 검토 (단일 사례 실측) | RebookGuard 사용 시 (동일 원문 라이브 실측) |
| :--- | :--- | :--- |
| **소요 시간** | **약 40초** (원문 읽기 → 결론 도출) | **5.69초** (`gemini-3.5-flash-lite` 라이브 교차 검증 · 저장 기록 재생 시 `0.007초`) |
| **최종 선택 · 예상 순절약액** | **C (요츠바 스테이)** *(약관 충돌 미인지 상태 선택)* | **B (신주쿠 하루 가든 · 예상 165,000원 절약)** *(무예외 안전 1순위)* |
| **빠뜨린 / 차단한 조건** | • C 약관 *"전액 반환합니다"* 뒤의 **`단, 비품 파손 시 일부 차감합니다`** 예외 문구(약관 충돌)를 놓치고 C 선택 | • **C 보류(Fail-Closed)**: *"전액 반환"*과 *"일부 차감"* 충돌 원문 적발<br>• **A 차단**: 보증금 가승인 포함 `800,000원 > 한도 700,000원`<br>• **D 차단**: 객실 관리비 3박 `90,000원` 합산 `710,000원 > 한도 700,000원` |
| **결과물** | 기존 확정서 + 후보 4곳 약관/명세 (**5건** 수동 대조) | 근거 인용 비교표 **1화면** · 브리핑(`/briefings/*.md`) · 취소 초안(`/drafts/cancel_*.txt`) · 감사 로그 |

> **Fail-Closed 안전 설계:** RebookGuard는 *"전액 반환"*과 *"일부 차감"*이 충돌하는 C를 AI가 임의로 안전하다고 단정하지 않고 보류(`HOLD`)하며, 별도 비용·예외 조항 없이 한도(700,000원)를 충족하는 B를 안전한 1순위로 추천하고 C의 예외 원문을 함께 보여줍니다.

---

## 4. 라이브 검증 기록 및 토큰·비용 실측 (`gemini-3.5-flash-lite`)

### 4-1. 40건 평가 스위트 & 라이브 3대 시나리오
- **40건 평가 (`evaluation/holdout40.json` · 8유형 × 5건):** 실연동 첫 실행 **34/40** → 현장 요금 단위·환불 충돌·부분 취소·선호 경계 보완 후 **40/40** 회귀 통과 ([상세 및 첫 오판 기록](REVIEW_LAB.md)).
- **3대 네이티브 시나리오 재검증 ([P0_LIVE.json](P0_LIVE.json)):** 영문·엔화(JPY 5,700 → 53,010원 환산 후 176,990원 절약), 거절 학습 후 침묵, `interrupt_on` 거절/승인 분기 **3/3 통과** (계측 7단계 총 60,198토큰 · Google 표준 요금 기준 약 29.93원 / 단계 평균 4.28원, 거절 학습 단계 사용량 별도).

### 4-2. 처음 보는(미공개) 교토 예약 4건 라이브 검증 (`4/4` 통과)
데모 데이터에 없는 신규 교토 예약(`KYT-2027-5501`, 3박 780,000원)을 대상으로 **실행 전 기대 판정을 고정**한 뒤 `gemini-3.5-flash-lite`로 검증한 결과입니다 ([원본 로그](../evaluation/records/unseen_verification.json), 재현: `python -m evaluation.evidence_runs`).

| 검증 사례 | 입력 요약 | 기대 판정 | 실제 판정 | 핵심 결과 |
| :--- | :--- | :---: | :---: | :--- |
| **1. 영문·엔화 특가** | 570,000원 + 교토 숙박세 `JPY 500/인/박` (JPY 3,000) | `PROPOSE_SWITCH` | **`PROPOSE_SWITCH`** | `convert_currency`로 27,900원 차감 후 예상 순절약 **182,100원** |
| **2. 현장비 단가 누락** | 540,000원, *"현장 필수 시설비·입욕세 별도, 체크인 시 안내"* | `HOLD` | **`HOLD`** | 단가·총액 포함 여부 미기재로 0토큰 즉시 보류 |
| **3. 동일 특가 재수신** | 사례 1과 동일 조건·금액 재도착 | `SILENCE` | **`SILENCE`** | 0토큰 중복 프리게이트 즉시 침묵 |
| **4. 승인 대기 중 가격 정정** | `interrupt_on` 정지 중 570,000원 → 750,000원 정정 도착 후 승인 시도 | `HITL_BLOCKED` | **`HITL_BLOCKED`** | 자동 `ON_HOLD` 전환 → 승인 직전 재검증으로 외부 발송 차단 |

### 4-3. 빈 메모리 개인화 특이성 + 조용한 고층 대조군 라이브 (`4/4` 통과)
비어 있는 `/memory/AGENTS.md`에서 신규 오사카 예약(`OSK-2027-7701`, 760,000원)으로 **학습된 금기 조건에만 선택적으로 침묵하고, 안전한 대조군은 정상 제안**함을 검증했습니다 ([원본 로그](../evaluation/records/memory_specificity_live.json)).

| 단계 | 입력 / 사용자 행동 | 기대 | 실제 | 핵심 근거 |
| :--- | :--- | :---: | :---: | :--- |
| **1. 빈 메모리 첫 제안** | 2층 저층·엘리베이터 인접 특가 (590,000원) | `PROPOSE_SWITCH` | **`PROPOSE_SWITCH`** | `2.07s` · 11,788 tok · 예상 +170,000원 제안 |
| **2. 자연어 거절 → 학습** | *"3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 거절"* | `live_deep_agent` | **`live_deep_agent`** | `1.18s` · 8,511 tok · `AGENTS.md`에 1줄 규칙 저장 |
| **3. 더 싼 소음 객실** | 2층 저층 엘리베이터 인접 특가 (**575,000원**) | `SILENCE` | **`SILENCE`** | `2.06s` · 13,031 tok · `AGENTS.md` 학습 규칙 인용 후 침묵 |
| **4. 대조군 (조용한 고층)** | **14층 고층 코너 객실 · 조용한 구역** (**580,000원**) | `PROPOSE_SWITCH` | **`PROPOSE_SWITCH`** | `2.68s` · 20,316 tok · 금기 미해당 확인 후 예상 **+180,000원 제안** |

---

## 5. 핵심 실행 기록 6건 대표 요약 (행동 · 침묵 · 보류 · 거절학습 · 승인 거절 · 정정 차단)

저장소 내 실제 실행 기록 파일에서 대표 유형 6건을 선별했습니다:

| # | 유형 | 시나리오 | 최종 판정 | 핵심 근거 및 원본 기록 파일 |
| :-: | :--- | :--- | :---: | :--- |
| **1** | **행동 (제안)** | 신규 교토 예약(78만 원)에 영문·엔화 특가(57만 원 + 숙박세 JPY 3,000) 도착 | `PROPOSE_SWITCH` | `convert_currency`로 27,900원 환산 차감 → 예상 순절약 **182,100원** ([unseen_verification.json](../evaluation/records/unseen_verification.json)) |
| **2** | **침묵 (중복)** | 사례 1과 동일한 조건·금액 특가 재수신 | `SILENCE` | 0토큰 중복 프리게이트로 LLM 호출 없이 즉시 침묵 ([unseen_verification.json](../evaluation/records/unseen_verification.json)) |
| **3** | **보류 (정보 부족)** | 54만 원 특가이나 *"현장 필수 시설비·입욕세 별도, 체크인 시 안내"*로 단가 누락 | `HOLD` | 필수 현장비 단가 미기재 → 억지 추천 대신 안전 보류 ([unseen_verification.json](../evaluation/records/unseen_verification.json)) |
| **4** | **개인화 거절학습 → 침묵** | *"3층 이하 저층·엘리베이터 인접 소음 거절"* 학습 후 더 싼 2층 특가(57.5만 원) 재도착 *(조용한 14층 대조군은 정상 제안)* | `SILENCE` | `/memory/AGENTS.md` 규칙 1줄 학습 후 금기 조건만 선택적 침묵 ([memory_specificity_live.json](../evaluation/records/memory_specificity_live.json)) |
| **5** | **승인 거절 (HITL)** | `send_cancellation_email` 직전 `interrupt_on` 일시정지 → 사용자가 거절 선택 | `RESUMED_REJECTED` | `Command(resume={"decisions": [{"type": "reject"}]})` → 외부 발송 미실행(`executed=false`) ([P0_LIVE.json](P0_LIVE.json)) |
| **6** | **정정 차단 (HITL)** | `interrupt_on` 승인 대기 중 57만 원 → 75만 원 가격 정정 도착 후 승인 시도 | `HITL_BLOCKED` | 정정으로 자동 `ON_HOLD` 전환 → 승인 직전 재검증으로 외부 발송 차단 ([unseen_verification.json](../evaluation/records/unseen_verification.json)) |

---

## 6. 기존 자산과 새로 구현한 범위

| 구분 | 항목 | 세부 내용 |
| :--- | :--- | :--- |
| **기존 자산<br>(오픈소스 프레임워크)** | LangChain `deepagents`, `langgraph`, `langchain-google-genai`, FastAPI, React, Vite, SQLite, Playwright | `create_deep_agent`, `FilesystemBackend`, `MemoryMiddleware`, `SkillsMiddleware`, `interrupt_on` 그래프 제어, 웹 서버·UI 런타임, E2E 테스트 러너 |
| **새로 구현한 범위<br>(직접 개발)** | **Deep Agents 에이전트 계층**<br>(`agent/review.py`, `agent/executor.py`, `agent/alternatives.py`, `agent/workspace.py`, `agent/usage.py`, `agent/skills/ota-terms-audit/SKILL.md`) | 한·영·외화 현장비 환산 도구(`convert_currency`), 조식/보증금 교차 검토, 자연어 거절 사유 → `AGENTS.md` 자율 학습, `interrupt_on` HITL 중단·재개 및 서버 재시작 영속 복구(`/hitl_pending/`), 토큰·비용 계측 |
| **새로 구현한 범위<br>(직접 개발)** | **안전 하네스 · 상태 머신 · 감시 백엔드**<br>(`backend/pipeline.py`, `backend/terms.py`, `backend/alternatives.py`, `backend/hotel_memory.py`, `backend/mail.py`, `backend/followup.py`, `backend/onboarding.py`, `backend/main.py`) | 0원 중복/기거절 프리게이트, 보증금 차감 예외·환불 충돌 Fail-Closed 검증, 승인 직전 재검증·확정서 금액 대조·부분취소 메일 차단·실제 환불액 차액 정산, Gmail IMAP/SMTP 및 24/7 Cloud Watch |
| **새로 구현한 범위<br>(직접 개발)** | **웹 UI · 오프라인 평가 · 회귀 테스트**<br>(`frontend/src/*`, `evaluation/*`, `tests/*`) | 가격 감시 대시보드(`WatchOverview`), 복수 숙소 비교(`HotelCompare`), 40건 심사 재현실(`/review`), 223개 `pytest` 회귀 테스트, 40건 평가 스위트(`holdout40.json`), 3종 Chrome 브라우저 E2E(`verify*.mjs`) |

---

## 7. 실행 방법 및 자동화 검증 명령

`.env`에 `GOOGLE_API_KEY`를 설정하고 실행하면 자동으로 실제 **Deep Agents (`gemini-3.5-flash-lite`)** 모드로 시작합니다. API 키가 없는 환경에서는 로컬 규칙 및 저장 기록 재생 모드로 안전하게 동작합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
.\.venv\Scripts\python.exe app.py
```

브라우저에서 `http://127.0.0.1:8765` (대시보드) 및 `http://127.0.0.1:8765/review` (40건 평가 재현실)을 엽니다. *(API 키 없이 격리된 임시 장부로만 테스트하려면 `.\.venv\Scripts\python.exe app.py --judge`로 `http://127.0.0.1:8767`에서 실행할 수 있습니다.)*

```powershell
.\.venv\Scripts\python.exe -m pytest -q                                            # 223 passed
.\.venv\Scripts\python.exe -m evaluation.run --output local/evaluation/verify-local # 19/19
.\.venv\Scripts\python.exe -m evaluation.judge                                      # 16/16 (4/4)
.\.venv\Scripts\python.exe -m evaluation.journey                                    # 6/6
.\.venv\Scripts\python.exe -m evaluation.holdout --name verify_offline              # 40/40
npm.cmd --prefix frontend run build
node frontend/verify.mjs                                                            # 11/11 브라우저 E2E
node frontend/verify-watch.mjs                                                      # 감시 대시보드 반응형·흐름
node frontend/verify-lab.mjs                                                        # 심사 재현실 격리 재실행
```

---

## 8. 투명하게 밝히는 현재 한계

- **외부 실시간 가격·재고·입금 미조회:** 가격 감시는 Gmail 알림 수신(또는 로컬 이벤트 재생) 기반이며, 유사 숙소 비교 후보는 저장된 비교 견적·스냅샷입니다. 실제 OTA 결제·취소 확정과 은행 환불 입금은 사용자가 직접 확인·입력합니다.
- **언어·규칙 범위:** 한국어·영문·주요 외화 현장비와 숫자 기반 선호 조건(층수·면적·평점·도보·체크인) 위주로 검증했으며, 처음 보는 실제 판매처의 자유 형식 약관에서는 보수적 보류(`HOLD`) 또는 오판 가능성이 남아 있습니다.
- **사용자 실험 데이터:** 다수 외부 참가자를 대상으로 한 실사용자 시간 절감 측정은 아직 완료되지 않았습니다.
