# RebookGuard — 작품 설명서 (2026 LangChain Personal Agent Hackathon)

- **작품명**: RebookGuard (무료취소 숙소·항공권 갈아타기 역전 감지 및 안전 재예약 퍼스널 에이전트)
- **저장소**: https://github.com/2026-LangChain-Personal-Agent-Hackathon/rebook-guard
- **핵심 스택**: LangChain `deepagents` (`create_deep_agent`), `langchain-google-genai` (Gemini API), FastAPI, React + TypeScript, SQLite

---

## 1. 해결하는 문제와 핵심 가치

무료취소 조건으로 미리 예약해 둔 여행자가 겪는 가장 큰 문제는 **“가격 하락 알림은 쏟아지지만, 진짜 이득인지·숨은 현장비/보증금/환불 함정이 없는지 검증하고 안전하게 갈아타기까지가 너무 번거롭고 위험하다”**는 점입니다.

RebookGuard는 단순 가격 알림을 넘어 다음을 끝까지 책임집니다:
1. **능동 탐색 + 이벤트 감시 병행**: 대시보드에서 기존 예약 조건(일정·인원·지역·선호)에 맞는 **동일 숙소 특가 + 주변 유사 숙소 4개 후보**를 판매처 링크·조회 시각과 함께 바로 제시하고, 우선순위·최소 평점·최대 도보를 바꿔 즉시 재조회할 수 있습니다. (Gmail 가격 알림 감시 및 24/7 GitHub Actions Cloud Watch도 병행 지원)
2. **Deep Agents 다중 문서 교차 검증 + 서버 이중 안전장치**: 광고·약관·결제 명세를 교차 검토해 **인당/1박당 숨은 현장 비용, 보증금 가승인 한도, 무료 취소와 환불 불가 조항 충돌, 전액 반환 뒤 차감 예외 문구**를 탐지합니다. 모델이 오판하더라도 서버 규칙이 다시 검증해 차단(`HOLD`/`EXCLUDE`)합니다.
3. **안전한 Human-in-the-Loop 실행과 복구**: **승인 전 가격 다시 확인(`PRICE_RECHECK`) → 변경 계획 승인 → 신규 예약 확정서 금액 대조 → 기존 예약 취소 요청 승인 → 취소/모의 환불** 순서를 강제합니다. 신규 확정서 금액이 다르거나 확정 후 조건이 바뀌면 기존 취소를 즉시 차단(`ON_HOLD`)하고 복구 경로(`RECOVERED`)를 안내합니다.

---

## 2. 심사 기준(100점)별 구현 및 검증 근거

| 심사 기준 | 배점 | 핵심 구현 내용 | 재현 및 검증 근거 |
| :--- | :---: | :--- | :--- |
| **실제 유용성** | 30 | 대시보드 4개 숙소 후보 즉시 추천 + 인라인 조건 재조회, 실제 숙소 구글 호텔 검색 링크(합성 후보는 모의 스냅샷 명시), 숨은 현장비/보증금/수수료 반영 순절약액 계산, 취소 메일 초안 및 선택적 실제 발송 | `app.py --judge` 첫 화면 `비슷한 숙소 추천` + `비슷한 숙소 비교` |
| **판단 정확성** | 25 | Deep Agents 4종 읽기 도구(`read_trip`, `read_quotes`, `read_policies`, `read_billing`) + `check_deposits` + 서버 단가/문서/환불충돌/예외문구 이중 검증 + 상태 기반 `PRICE_RECHECK`(마감·수수료·최신 정정 재검증 및 변동 시 승인 차단) | `python -m evaluation.run` (**19/19**), `python -m evaluation.judge` (**16/16**, 4개 묶음 4/4), `pytest` (**96 passed**) |
| **작업 완수** | 20 | 보류(`HOLD`) → 현장비 문의 → 재검토 → 승인 → 확정서 금액 대조 → 취소 초안 → 모의 환불(`COMPLETED`) 및 정정 철회(`WITHDRAWN`)·복구(`RECOVERED`) 전 과정 완수 | `python -m evaluation.journey` (**6개 연계 경로 통과**), 대시보드 `실행 기록 7건 살펴보기` |
| **개인화** | 15 | 최소 절약액, 일시 결제 한도(보증금 포함 경계 전환), 조식/무료취소/직항 필수 조건, 우선순위(순절약액/높은 평점/짧은 도보)·최소 평점·최대 도보 인라인 반영 및 거절 이력 기억 | 한도 70만 원(B) ↔ 80만 원(A) 전환, 우선순위 변경 시 A → C 전환, `node frontend/verify.mjs` |
| **통제 및 추적** | 10 | 모든 판단·도구 호출·승인·철회·가격 재확인(`PRICE_RECHECK`)을 SQLite 감사 로그로 기록 및 JSON 내보내기, 심사용 장부 외부 발송 완전 차단, 버전 충돌(409) 방어 | `판단 기록` 탭 + JSON 다운로드, [오프라인 심사 기록](HOTEL_REPLAY.html), [검증 기록](REBOOKGUARD_VERIFICATION.md) |

---

## 3. 3분 심사 재현 가이드 (API 키·네트워크 불필요)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-judge.lock
.\.venv\Scripts\python.exe app.py --judge
```

브라우저에서 `http://127.0.0.1:8767`을 연 뒤 아래 순서로 확인합니다:

1. **대시보드 자동 추천 & 인라인 개인화 재조회**:
   - 첫 화면 **비슷한 숙소 추천** 카드에서 동일 숙소 특가 + 주변 숙소 4개 후보(판매처·예약 링크·예상 절약액/보류 상태)를 바로 확인합니다.
   - 카드 하단에서 **우선순위 → 높은 평점**, **최소 평점 → 9.0**으로 바꾸고 **설정 적용해 새로 받아보기**를 눌러 `요츠바 스테이`가 1순위로 재정렬되는 것을 확인합니다.
2. **약관·보증금·한도 경계 이중 검증**:
   - **여행 선호 설정 → 일시 결제 한도**에 `700000`을 저장합니다.
   - **비슷한 숙소 비교 → 전액 반환 문구 뒤의 차감 예외 → 기록으로 비교**를 실행하면, 모델이 추천한 C가 서버 예외 문구 검증으로 차단되고 B(165,000원 절약)가 선택됩니다.
   - 후보 상세에서 **가격 다시 확인** / **가격 변동 시뮬레이션**을 눌러 `PRICE_RECHECK` 감사 로그 기록과 가격 변동 시 stale 승인 차단을 확인합니다.
3. **작업 완수 및 안전 복구**:
   - **실행 기록 7건 살펴보기**에서 **확정서 금액 불일치**(기존 취소 차단)와 **취소 초안과 모의 환불**(전 과정 완료)을 확인합니다.
   - **판단 기록** 탭에서 도구 호출 내역, 원문 근거, `PRICE_RECHECK` 이력 및 JSON 다운로드를 확인합니다.

---

## 4. 자동화 검증 명령 (전체 통과)

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.run --output local/evaluation/verify-local
.\.venv\Scripts\python.exe -m evaluation.judge
.\.venv\Scripts\python.exe -m evaluation.journey
npm.cmd --prefix frontend run build
node frontend/verify.mjs
```

---

## 5. 기존 자산 vs 새로 구현한 범위 및 한계

- **기존 프레임워크**: LangChain `deepagents`, `langchain-google-genai`, FastAPI, React, Vite
- **직접 구현한 핵심 범위**:
  - Deep Agents 교차 검증 에이전트 (`agent/review.py`, `agent/alternatives.py`)
  - 약관·현장비용·보증금 예외 검증 및 상태 머신 (`backend/terms.py`, `backend/alternatives.py`, `backend/pipeline.py`, `backend/followup.py`, `backend/onboarding.py`, `backend/hotel_feed.py`)
  - React 통합 대시보드 및 비교/승인/감사 UI (`frontend/src/main.tsx`, `frontend/src/HotelCompare.tsx`, `frontend/src/DecisionTools.tsx`)
  - 오프라인 재채점 및 회귀 테스트 스위트 (`evaluation/*`, `tests/*`, `frontend/verify.mjs`)
- **투명하게 밝히는 한계**:
  - 심사용 재현성 확보를 위해 숙소 가격 탐색 및 재확인 기본 피드는 로컬 스냅샷 기반으로 동작하며, 실제 OTA 결제/환불 입금은 모의 처리합니다.
  - 실시간 운영을 위한 Gmail IMAP/SMTP 연동, 인앱 `.env` 설정 UI, 24/7 GitHub Actions Cloud Watch는 별도 일반 모드에서 선택적으로 활성화할 수 있습니다.
