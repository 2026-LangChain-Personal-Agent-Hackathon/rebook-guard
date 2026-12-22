# RebookGuard

RebookGuard는 무료 취소가 가능한 숙소나 항공권을 예약한 여행자를 위한 개인 에이전트입니다. 가격 알림에서 숨은 비용과 환불 조건을 확인하고, 내 기준에 맞는 변경 기회를 골라 새 예약부터 기존 예약 취소와 환불 확인까지 안내합니다.

팀명: **awake** (1인 팀)
[실행 방법](#실행-방법) · [API 키 없이 시연하기](#오프라인-재현-선택) · [핵심 실행 기록](#핵심-실행-기록)


![메인 화면](docs/assets/ui-hero.png)

> **대회 제출작.** 본 산출물은 LangChain KR(랭체인코리아)이 주최하고 AIFactory(인공지능팩토리)가 주관하는 “2026 LangChain Personal Agent Hackathon”에 제출하기 위해 작성했습니다.

| 항목 | 내용 |
|---|---|
| 대회 | [2026 LangChain Personal Agent Hackathon](https://aifactory.space/ko/competitions/9326) (LangChain Community 공식 행사) |
| 주최·주관·후원 | LangChain KR(랭체인코리아), AIFactory(인공지능팩토리), 한빛앤, Braincrew |
| 과제 | 랭체인 Deep Agents로 한 사람의 업무·학습·생활을 돕는 개인 에이전트 구현 |
| 대회 주제 | “내가 매번 묻지 않아도 무엇을 해야 하는지 알아차리고, 실제로 도움이 되는 다음 단계까지 준비할 수 있는가?” |
| 구현 내용 | 가격 하락 알림과 기존 예약·취소 수수료·외화 현장비·개인 기준을 대조해 진짜 순절약 기회만 제안하고, 6단계 안전 재예약·취소 링크·문의 초안과 사용자 승인 통제를 제공 |

## 개요

RebookGuard는 사용자의 컴퓨터에서 실행하는 개인 여행 재예약 에이전트입니다. 해외·국내 여행을 준비하며 무료취소 조건의 숙소나 항공권을 미리 예약해 둔 여행자는 출발일까지 수많은 가격 변동 알림을 받습니다. 하지만 취소 수수료를 빼면 오히려 손해이거나 영문·외화(JPY/USD) 현장 필수 비용, 부분 조식, 보증금 차감 예외, 환불 제한 충돌이 숨어 있는 경우가 많아 일일이 대조하기 어렵습니다.

같은 특가가 다시 도착하거나 일정·인원처럼 명확한 조건이 맞지 않으면 사전 필터가 모델 호출 없이 알림을 생략하고 사유를 기록합니다. 영문 약관이나 자연어로 남긴 거절 이유를 해석해야 할 때는 LangChain Deep Agents가 원문과 개인 기준(`AGENTS.md`)을 읽습니다. 서버는 판단 근거를 원문과 대조하고, 비용이나 환불 조건이 불분명하면 변경을 보류합니다.

새 예약의 확정서와 결제액을 확인한 뒤 사용자가 판매처의 공식 예약 관리 페이지에서 기존 예약을 직접 취소합니다. 취소 조건이 불분명하면 고객센터 문의 초안을 준비합니다. 문의 메일은 `interrupt_on`으로 발송 직전에 멈추고 사용자 승인을 기다립니다. 새 요청이 생기면 이전 요청을 폐기하고 승인 직전에 활성 `threadId`를 확인합니다. 서버 재시작 후에는 저장된 요청 정보로 로컬 승인 절차를 재구성합니다.

Python 회귀 테스트 225건, 8유형 40건 평가 회귀(최초 실연동 34/40 오판 기록 보존 후 보완), 신규 미공개 교토 4건과 빈 메모리 특이성 대조군 4건 실제 Gemini 호출, Chrome E2E 3종을 모두 통과했습니다. 40건 평가 세트는 자체 작성한 합성 사례이며, 검증하지 못한 부분은 아래 한계 항목에 적었습니다.

## 제출 자료

- **설명서(10쪽):** [PDF](docs/RebookGuard_설명서_10p.pdf)
- **시연 영상(2분 49초):** [MP4](docs/RebookGuard_데모영상.mp4)
- **핵심 실행 기록 & 실연동 원본:** [evaluation/records/](evaluation/records) · [docs/P0_LIVE.json](docs/P0_LIVE.json) · [frontend/public/decisions.json](frontend/public/decisions.json)
- **8유형 40건 평가 세트와 최초 오판·회귀 결과:** [evaluation/holdout40.json](evaluation/holdout40.json) · [evaluation/published/](evaluation/published) · [40건 평가 및 재현실 상세](docs/REVIEW_LAB.md)
- **오프라인 숙소 비교 기록(설치 없이 열람):** [docs/HOTEL_REPLAY.html](docs/HOTEL_REPLAY.html)
- **예제 데이터:** [data/](data) *(인물·예약번호·금액은 모두 시연용 합성 자료)*
- **주요 코드:** Deep Agents [agent/](agent) · 스킬 [agent/skills/ota-terms-audit/SKILL.md](agent/skills/ota-terms-audit/SKILL.md) · 서버 하네스 [backend/](backend) · 프론트엔드 [frontend/src/](frontend/src) · 테스트 [tests/](tests)

## 서비스 구성

브라우저 화면과 Python FastAPI 단일 서버로 구성했습니다. 비정형 약관 독해와 장기 메모리는 Deep Agents가 맡고, 금액 산술·원문 일치·상태 전이·외부 발송 차단은 결정론적 서버 안전 하네스가 분리해 검증합니다.

![서비스 구성](docs/assets/architecture.svg)

| 구성 요소 | 역할 | 코드 |
|---|---|---|
| 0원 프리게이트 | 동일 지문 중복, 기거절 이력, 일정·인원 불일치, 필수 조건 명백 위반을 모델 호출 없이 즉시 침묵 | `backend/pipeline.py` |
| Deep Agents 추론 | 예약·특가 원문과 `SKILL.md`, `AGENTS.md`를 읽고 외화 현장비·조식·보증금·개인 기준을 교차 검토 | `agent/review.py`, `agent/alternatives.py` |
| Fail-Closed 하네스 | 도구 호출 누락, 원문에 없는 금액, 부과 단위 오류, 보증금 차감 예외, 환불 충돌을 재검증해 자동 보류 | `backend/terms.py`, `backend/alternatives.py` |
| HITL 실행 · 정산 | 신규 확정서 상한 대조, `interrupt_on` 일시정지·이전 요청 폐기 및 활성 `threadId` 검증·재시작 재구성 복구, 취소 완료 메일 검증, 실수령 환불 차액 정산 | `agent/executor.py`, `backend/followup.py` |
| 웹 화면 · 재현실 | 가격 감시 요약, 6단계 안전 재예약 카드, 비슷한 숙소 비교, 여행 선호 설정, `/review` 40건 격리 재실행 | `frontend/src/` |

### 실행 모드와 외부 연동

| 항목 | 연동 방식 | 검증 현황 |
|---|---|---|
| Google Gemini 실연동 | `langchain-google-genai`로 `gemini-3.5-flash-lite` 호출. `.env`에 `GOOGLE_API_KEY`가 있으면 신규 장부 생성·초기화·키 저장 시 자동 활성화(기존 장부는 마지막 선택 엔진 유지) | 40건 실연동 회귀(40/40), 미공개 교토 4/4, 빈 메모리 특이성 4/4, 3대 시나리오 재검증 |
| 로컬 규칙 · 저장 재생 | API 키가 없는 환경에서 결정론적 규칙과 저장된 모델 응답으로 같은 흐름을 오프라인 재현 | `app.py --judge`, `evaluation.judge` 16/16, Chrome E2E 3종 |
| Gmail · Cloud Watch | Gmail IMAP 수신 감시, SMTP 승인 후 발송(`MAIL_ATTEMPT` 선기록), GitHub Actions 기반 24시간 암호화 체크포인트 감시 | 실제 Gmail SMTP→IMAP→Gemini 연동 확인, SMTP 끊김(`DELIVERY_UNKNOWN`)·중복 차단 pytest 검증 |

## 주요 화면

| | |
|---|---|
| ![대시보드](docs/assets/ui-hero.png) 대시보드. 누적 가격 판단 요약(제안·생략·보류)과 변경 제안 카드 | ![비슷한 숙소 비교](docs/assets/ui-compare.png) 비슷한 숙소 추천. 환불 충돌 후보 자동 보류 및 안전 후보 정렬 |
| ![예약 조건 비교](docs/assets/ui-proposal.png) 6단계 안전 재예약. 결제 상한, 체크리스트, 장단점, 공식 취소 링크 | ![판단 기록 상세](docs/assets/ui-trace.png) 판단 기록 상세. 순절약 계산, 도구 호출 순서, 원문 근거 확인 |
| ![여행 선호 설정](docs/assets/ui-prefs.png) 여행 선호 설정. 최소 절약액·일시 결제 한도·우선순위 변경 미리보기 | ![심사 재현실](docs/assets/ui-review-lab.png) 심사 재현실(`/review`). 40건 평가 첫 실행·중간·최종 비교 |

## Deep Agents 활용

비정형 영문·외화 약관 독해, 자연어 장기 메모리 학습, 외부 메일 발송 일시정지에 LangChain Deep Agents 네이티브 기능을 적용했습니다.

| 기능 | 적용 내용 | 코드 |
|---|---|---|
| `FilesystemBackend` | 예약·특가 원문, 비교 문서, 브리핑(`/briefings/*.md`), 취소 조건 문의 초안(`/drafts/cancel_*.txt`)을 격리 워크스페이스에 동기화 | `agent/workspace.py` |
| `MemoryMiddleware` | 자연어 거절 사유에서 추출한 재사용 개인 금기 1줄을 `/memory/AGENTS.md`에 저장. 모호한 거절("별로")은 전역 규칙 승격 차단 | `agent/executor.py`, `backend/hotel_memory.py` |
| `SkillsMiddleware` | `/skills/ota-terms-audit/SKILL.md`에 영문·외화 현장비, 부분 조식, 보증금 가승인·차감 예외, 환불 충돌 감사 지침 배치 | `agent/skills/ota-terms-audit/SKILL.md` |
| 조회·환산 도구 8종 | `read_booking`, `read_offer`, `read_profile`, `read_history`, `verify_terms`, `convert_currency`, `price_breakfast`, `check_deposits` | `agent/review.py`, `agent/alternatives.py` |
| `interrupt_on` | `send_cancellation_email` 실행 직전 LangGraph 네이티브 `__interrupt__` 정지, 새 요청 시 이전 요청 즉시 폐기 및 활성 `threadId` 일치 검증 후 `Command(resume)` 재개 | `agent/executor.py`, `backend/main.py` |
| 재시작 복구 | 승인 대기 요청 메타데이터를 `/hitl_pending/<thread_id>.json`에 저장하고 서버 재시작 시 로컬 HITL `interrupt_on` 그래프를 재구성(`rehydrated_hitl_graph`)해 승인·거절 재개 | `agent/executor.py` |
| 토큰·비용 계측 | 단계별 모델 호출 수, 입력·출력 토큰, Google 표준 유료 요금 기준 원화 환산 비용을 감사 로그에 기록 | `agent/usage.py` |

## 처리 절차

1. **이벤트 수신:** Gmail IMAP 실시간 감시(선택), 24시간 Cloud Watch, 로컬 재생, 직접 원문 입력
2. **0원 프리게이트:** 동일 `offer_fingerprint` 중복, 기거절 이력, 일정·인원 불일치, 필수 조건 명백 위반은 모델 호출 없이 즉시 `SILENCE` 기록
3. **Deep Agents 교차 검토:** `create_deep_agent`가 원문, `SKILL.md`, `AGENTS.md`, 환율·조식·보증금 도구를 호출해 원문 줄 번호(`BOOKING:n`, `OFFER:n`)를 인용한 구조화 판정 반환
4. **Fail-Closed 서버 검증:** 원문에 없는 금액, 부과 단위(`stay`/`night`/`guest`/`guest_night`) 오류, "전액 반환" 뒤 차감 예외, 무료 취소·환불 불가 충돌을 재검증하고 오판 시 자동 `HOLD`
5. **6단계 안전 재예약** — 변경 계획 검토·승인 → 신규 예약 확정 → 취소 조건 재검증 → 공식 예약 관리 페이지에서 직접 취소 → 취소 확인 메일 대조 및 환불액 확인 → 장부 갱신. 신규 결제액이 상한을 넘거나 가격 상승 정정이 도착하면 진행을 보류합니다(`ON_HOLD`).
6. **장기 학습 환류:** 거절 시 `learn_from_rejection`이 개인 규칙을 `AGENTS.md`에 기록하고 다음 이벤트 판단부터 즉시 반영

## 실행 방법

Windows PowerShell에서 Python 3.12와 Node.js 24로 검증했습니다. 처음에는 공통 설치를 마친 뒤 **일반 실행과 오프라인 재현 중 하나만** 선택하세요.

### 공통 설치

```powershell
git clone https://github.com/2026-LangChain-Personal-Agent-Hackathon/rebook-guard
cd rebook-guard
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
```

### 일반 실행

내 예약과 여행 선호를 저장하거나 Gmail·Gemini를 연결하려면 일반 모드를 사용하세요. 서버가 시작되면 [대시보드](http://127.0.0.1:8765)를 엽니다.

```powershell
.\.venv\Scripts\python.exe app.py
```

`.env`에 `GOOGLE_API_KEY`를 설정하면 새 장부를 만들거나 초기화할 때, 또는 API 키를 저장할 때 Gemini가 활성화됩니다. `.env` 파일을 직접 편집하지 않아도 화면 우측 상단 **데모 재생 → API · Gmail · GitHub 키 설정**에서 `GOOGLE_API_KEY`와 Gmail 앱 비밀번호를 바로 입력해 저장·적용할 수 있습니다. 기존 장부는 마지막 엔진 설정을 유지하며 **데모 재생 → Gemini 켜기**에서 전환할 수 있습니다. 키가 없으면 로컬 규칙과 저장 기록을 사용합니다.

### 오프라인 재현 (선택)

API 키나 Gmail 계정 없이 시연하려면 아래 명령으로 시작하세요. 임시 장부와 작업 폴더를 사용하므로 기존 예약과 개인 기억에 영향을 주지 않습니다. [예시 대시보드](http://127.0.0.1:8767)에서 변경 절차를 따라가거나 [심사 재현실](http://127.0.0.1:8767/review)에서 평가 결과와 판단 근거를 확인할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe app.py --judge
```

### Gmail 한 번 확인하기 (선택)

일반 모드에서 `.env`에 `GMAIL_USER`와 `GMAIL_APP_PASSWORD`를 설정한 경우 별도 터미널에서 실행합니다.

```powershell
.\.venv\Scripts\python.exe watcher.py --once
```

### 자동 검증 (선택)

프로젝트 루트에서 실행합니다. 브라우저 검사에는 Chrome이 필요합니다.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.run --output local/evaluation/verify-local
.\.venv\Scripts\python.exe -m evaluation.judge
.\.venv\Scripts\python.exe -m evaluation.journey
.\.venv\Scripts\python.exe -m evaluation.holdout --name verify_offline
node frontend/verify.mjs
node frontend/verify-watch.mjs
node frontend/verify-lab.mjs
```

## 핵심 실행 기록

저장소에 원본 JSON으로 보존된 실제 실행 기록 중 행동, 중복 침묵, 정보 부족 보류, 거절 학습 후 침묵, HITL 승인 거절, 승인 대기 중 가격 정정 차단의 6건입니다.

| # | 사례 | 입력 상황 | 판정 | 핵심 근거 및 원본 파일 |
|---|---|---|---|---|
| 1 | 미공개 교토 외화 특가 | 교토 예약(780,000원)에 영문 특가 570,000원 + 숙박세 JPY 500/인/박 | 제안 | `convert_currency(500, "JPY", 6)`로 27,900원 환산 차감 → 순절약 182,100원 제안 (`evaluation/records/unseen_verification.json`) |
| 2 | 동일 특가 중복 재수신 | 사례 1과 동일한 교토 특가 알림 재도착 | 침묵 | 동일 `offer_fingerprint` 감지 → 0토큰 프리게이트 즉시 침묵 (`evaluation/records/unseen_verification.json`) |
| 3 | 현장비 단가 누락 | 540,000원 특가이나 "현장 시설비·입욕세 별도, 체크인 시 안내" | 보류 | 단가 미기재 → 억지 추천 차단 및 판매처 문의 초안 생성 (`evaluation/records/unseen_verification.json`) |
| 4 | 거절 학습 후 소음 객실 | 오사카 예약에서 "3층 이하 저층·엘리베이터 인접 거절" 학습 후 더 싼 2층 특가(575,000원) 재도착 | 침묵 | `AGENTS.md` 규칙 인용 후 침묵(2.06초). 반면 14층 조용한 고층 대조군(580,000원)은 정상 제안(+180,000원) (`evaluation/records/memory_specificity_live.json`) |
| 5 | 취소 메일 HITL 거절 | `send_cancellation_email` 직전 `interrupt_on` 정지 → 사용자 거절 | 거절 재개 | `Command(resume=reject)` 재개 → 외부 발송 0건 (`docs/P0_LIVE.json`) |
| 6 | 승인 대기 중 가격 정정 | 승인 대기 상태에서 570,000원 → 750,000원 정정 도착 후 승인 시도 | 발송 차단 | 자동 `ON_HOLD` 전환 및 승인 직전 재검증으로 `HITL_BLOCKED` (`evaluation/records/unseen_verification.json`) |

## 검증 결과

### 8유형 40건 평가 추이 (`evaluation/holdout40.json`)

개발 과정에서 발생한 최초 오판을 삭제하지 않고 [evaluation/published/first.json](evaluation/published/first.json)과 [docs/REVIEW_LAB.md](docs/REVIEW_LAB.md)에 보존했습니다. 40건 평가 세트는 개발 중 작성한 합성 사례이며, 최초 실행(34/40)과 미공개 교토 4건(4/4)만이 사전 미노출 결과이고 40/40은 보완 후 회귀 검증 결과입니다.

| 실행 단계 | 일치율 | 발견된 오판·오류 및 보완 조치 |
|---|---|---|
| 실연동 첫 실행 | 34 / 40 | `RG15` 필수 현장비 단위 누락, `RG19` 환불 제한 충돌, `RG26·30` 개인 선호 경계 오판, `RG29·35` API 호출 한도 오류 |
| 실연동 중간 검증 | 37 / 40 | 현장비 단위·환불 거절·부분 취소 보완 후에도 `RG26` 층수 경계, `RG29` 체크인 마감, `RG30` 엘리베이터 위치 오판 잔존 |
| 실연동 최종 회귀 | 40 / 40 | 명백한 단순 수치 조건은 사전 비교 결과를 추적 기록에 남기고 모호·비정형 조건은 Deep Agents + 안전 하네스 유지 |
| 로컬 첫 실행 → 최종 | 37/40 → 40/40 | `RG25`(투숙객 1명만 취소된 메일) 로컬 오판을 실연동 교차 검증에서 발견해 부분 취소 범위 검사 보강 |

### 전체 자동 검증 스위트 및 라이브 비용 실측

| 스위트 / 측정 | 결과 | 범위 및 실측 |
|---|---|---|
| `pytest -q` | 225 / 225 | 승인 보호, 이전 HITL 요청 폐기·활성 `threadId` 검증, 재시작 재구성 복구, SMTP 끊김(`DELIVERY_UNKNOWN`)·중복 차단, 취소 메일, 환불 차액, 메모리, 감시 세션, 미빌드 503 안내 |
| `evaluation.run` · `judge` · `journey` | 19 · 16 · 6 | 단건 19건, 저장된 Gemini 복수 숙소 4세트 오프라인 재채점 16건, 복합 연계 경로 6건 전 건 통과 |
| `evaluation.evidence_runs` | 4/4 · 4/4 | 실제 `gemini-3.5-flash-lite` 호출: 미공개 교토 4건 + 빈 메모리 특이성·조용한 고층 대조군 4건 |
| `frontend/verify*.mjs` (3종) | 전체 통과 | `verify.mjs`(핵심 E2E 11개), `verify-watch.mjs`(360~1360px 반응형·감시 제어), `verify-lab.mjs`(`/review` 격리 실행) |
| 라이브 토큰 · 비용 (`gemini-3.5-flash-lite`) | 29.9 / 93.9원 | 3대 시나리오 7단계 60,198 tok(29.93원), 빈 메모리 4단계 53,646 tok(8.05원*), 40건 실연동 15회 호출 189,964 tok(93.92원 · 25건 0토큰 차단) |

*\* Google 표준 유료 요금(입력 $0.30/1M, 출력 $2.50/1M, 환율 1,400원) 기준 환산. 빈 메모리 8.05원은 이전 단가 기준 기록.*

## 기존 자산과 신규 구현 범위

- **기존 자산:** 초기 예약 장부와 가격 비교 프로토타입을 바탕으로 기능 확장
- **공개 패키지:** `deepagents`, `langgraph`, `langchain-google-genai`, FastAPI, React, Vite, SQLite, Playwright
- **대회 기간 구현:** Deep Agents 약관 감사·장기 메모리·`interrupt_on` 승인 통제(`agent/`), 0원 프리게이트·Fail-Closed 안전 하네스·6단계 안전 재예약·취소 메일·환불 정산(`backend/`, `services/`), 가격 감시 대시보드·`/review` 재현실(`frontend/src/`), 225개 테스트·40건 평가·Chrome E2E 3종(`tests/`, `evaluation/`)

## 한계

검증하지 못한 부분과 구현 범위에서 제외한 부분입니다.

- **외부 실시간 가격·재고·입금 미조회:** 가격 감시는 Gmail 알림(또는 로컬 재생) 기반이며 주변 대안 숙소는 저장된 비교 견적입니다. 실제 OTA 결제, 취소 확정, 은행 환불 입금은 사용자가 직접 확인하고 입력합니다.
- **합성 평가 세트의 해석 범위:** 40건 평가 세트와 정답은 자체 작성한 합성 사례입니다. 최초 실연동(34/40)과 미공개 교토 4건(4/4) 외의 40/40 통과는 보완 후 회귀 결과이며 실제 OTA 익명 메일 대규모 표본 정확도는 측정하지 않았습니다.
- **약관·선호 일반화 범위:** 한국어·영문·주요 외화 현장비와 숫자 기반 선호(층수, 면적, 평점, 도보, 체크인) 위주로 검증했으며 처음 보는 자유 형식 약관에서는 과보류하거나 오판할 가능성이 남아 있습니다.
- **실사용자 비교 실험 미완료:** 8문항 비교 실험 도구(`/review#study`)와 단일 사례 비교(사람 40초·예외 누락 vs 실연동 5.69초·안전 추천)를 구현했으나 외부 다수 참가자 대상 실측은 수행하지 못했습니다.
- **HITL 재시작 복구 범위:** 서버 재시작 복구는 Gemini가 실행하던 전체 그래프 체크포인트를 영속화하는 방식이 아니라, 디스크(`/hitl_pending/<thread_id>.json`)에 저장된 승인 요청 메타데이터로 로컬 HITL `interrupt_on` 그래프(`rehydrated_hitl_graph`)를 재구성해 승인·거절을 이어가는 방식입니다.
- **장부 미도착 변동과 메일 인증:** 승인 직전 재검증은 장부에 반영된 최신 수신 내역 기준이므로 메일함에 아직 도착하지 않은 가격 변동은 감지할 수 없습니다. 메일 도메인 인증(SPF, DKIM)은 별도로 검사하지 않습니다.

---

라이선스: [MIT License](LICENSE)

사진은 Unsplash 예시 이미지이며 실제 예약 객실 사진이 아닙니다.
[도쿄](https://images.unsplash.com/photo-1540959733332-eab4deabeeaf) · [숙소](https://images.unsplash.com/photo-1611892440504-42a792e24d32) · [항공](https://images.unsplash.com/photo-1436491865332-7a61a109cc05)
