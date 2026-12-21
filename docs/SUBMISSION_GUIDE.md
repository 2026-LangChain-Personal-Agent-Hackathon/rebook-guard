# RebookGuard — 작품 설명서 (2026 LangChain Personal Agent Hackathon)

[최신 40건 평가와 심사 재현실 사용법](REVIEW_LAB.md) · [심사 재현실 열기](http://127.0.0.1:8765/review) · [사용자 효과 측정](http://127.0.0.1:8765/review#study)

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
   - 보조 고객센터 문의 도구(`send_cancellation_email`)에 `interrupt_on={"send_cancellation_email": True}`를 걸어, 실행 직전 **LangGraph 그래프 자체가 자동 일시정지(`__interrupt__`)**됩니다.
   - 사용자가 승인하면 `Command(resume={"decisions": [{"type": "approve"}]})`로 실행을 재개하고, 거절하면 외부 발송 없이 안전 중단합니다. 또한 신규 확정서 금액 불일치 시 기존 취소를 즉시 차단(`ON_HOLD`)하고 복구(`RECOVERED`)합니다.
4. **0원 프리게이트 + 저가형 모델 토큰·비용 통제 ([agent/usage.py](../agent/usage.py)):**
   - 중복 알림·기거절·날짜 불일치는 LLM 호출 없이 **0토큰으로 즉시 침묵**하고, 실제 비정형 약관/메모리 판단에만 `gemini-3.5-flash-lite`를 2~3턴 호출해 **단계당 평균 약 4.28원**으로 운영합니다.

---

## 2. 심사 기준(100점)별 구현 및 검증 근거

| 심사 기준 | 배점 | 핵심 구현 내용 | 재현 및 검증 근거 |
| :--- | :---: | :--- | :--- |
| **실제 유용성** | 30 | 한·영·외화(JPY/USD) 비정형 OTA 특가·약관 분석 및 원화 순절약액 산출, 실용 결과물(`/briefings/*.md`, `/drafts/cancel_*.txt`) 파일 생성, Gmail IMAP/SMTP 및 24/7 GitHub Actions Cloud Watch 지원, 계측 단계 평균 약 4.28원 | [실측 라이브 기록](P0_LIVE.json), `app.py --judge` |
| **판단 정확성** | 25 | Deep Agents `SKILL.md` 기반 비정형 교차 독해 + `convert_currency` / `price_breakfast` / `check_deposits` + 서버 단가·환불충돌·예외문구 이중 하네스 + 0원 중복·기거절 침묵 | `pytest` (**144 passed**), `evaluation.run` (**19/19**), `evaluation.judge` (**16/16**), 라이브 3대 시나리오 (**3/3**) |
| **작업 완수** | 20 | 특가 분석 → 브리핑 생성 → 변경 승인 → 신규 확정서 금액 대조 → 네이티브 `interrupt_on` 일시정지 → 승인/거절 재개 → 취소/모의 환불(`COMPLETED`) 및 정정 철회(`WITHDRAWN`)·복구(`RECOVERED`) | `evaluation.journey` (**6/6**), `evaluation.live_deepagents_native` (**3/3**) |
| **개인화** | 15 | **자연어 거절 사유 → `/memory/AGENTS.md` 자율 학습 → 다음 유사 특가 자율 침묵** + 최소 절약액·일시 결제 한도(70만↔80만 경계 전환)·조식/무료취소/직항·우선순위 설정 | 라이브 시나리오 2 (`PROPOSE_SWITCH` → `AGENTS.md` 학습 → `SILENCE`), 대시보드 `AGENTS.md` 카드 |
| **통제 및 추적** | 10 | `interrupt_on` 네이티브 실행 중단/재개, 모든 도구 호출·원문 근거(`BOOKING:n`/`OFFER:n`)·토큰/비용(`usage_metadata`)·`PRICE_RECHECK` SQLite 감사 로그 및 JSON 내보내기, 심사용 장부 외부 발송 차단 | `판단 기록` 탭 + 토큰/비용 리포트, [오프라인 숙소 비교 기록](HOTEL_REPLAY.html) |

---

## 3. 실제 Gemini 재검증

[새 실행 요약](P0_LIVE.json)과 [수정 및 실패 기록](P0_REVIEW.md)을 함께 확인하세요. 합성 입력으로 영어·엔화 비용, 거절 선호 반영, 승인과 거절 분기를 확인했습니다. 승인 결과는 모의 초안 저장입니다.

입력 58,690개와 출력 1,508개로 총 60,198토큰입니다. [Google 표준 요금](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)을 적용해 100만 토큰당 입력 0.30달러, 출력 2.50달러, 환율 1,400원으로 계산했습니다. 단계별 반올림 후 합계 약 29.93원이며 계측한 7단계 평균은 4.28원입니다. 거절 규칙 저장 단계의 사용량은 누락되어 전체 청구액을 추정할 수 없습니다.

소스에서 시작할 때는 먼저 npm.cmd ci --prefix frontend 및 npm.cmd run build --prefix frontend를 실행하세요. 최초 의존성 설치에는 인터넷이 필요합니다.

## 4. 3분 심사 재현 가이드 (API 키·네트워크 불필요)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-judge.lock
.\.venv\Scripts\python.exe app.py --judge
```

브라우저에서 `http://127.0.0.1:8767`을 연 뒤 아래 순서로 확인합니다:

1. **자연어 장기 메모리 학습 & 자율 침묵 (`AGENTS.md`):**
   - **데모 재생 → `2. 개인 메모리 테스트 (67만)`** 실행 → 변경 제안 생성 확인.
   - 제안 상세에서 **`기존 예약 유지 (거절 · 학습)`** → 거절 사유에 `"3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 거절"` 입력(또는 `+ 예시 사유 자동 입력`) → **`규칙 학습하고 거절`** → **판단 기록 탭의 `나만의 여행 기준 (AGENTS.md)`** 카드에 규칙이 강조 표시되는지 확인.
   - **`3. 유사 특가 재도착 (66만)`** 실행 시 **규칙 코드 변경 없이 자동으로 침묵(`SILENCE`)** 및 판단 기록에 메모리 규칙 근거 표시 확인.
2. **네이티브 `interrupt_on` 발송 전 최종 승인:**
   - `4. 호텔 특가 도착 (66만)` → **`변경 계획 승인` → `신규 예약 확정` → `취소 조건 재검증`** → **`고객센터 문의 메일 (선택)`** 펼치기 → **`문의 메일 발송 요청`** → **`승인 대기 중`** 확인 → **`보내지 않고 중단`** 또는 **`승인하고 모의 저장`** 실행 → **`취소 확인` → `환불 확인`**.
3. **약관·보증금·한도 경계 이중 검증 & AI 이용 현황:**
   - 판단 기록 탭의 **`AI 이용 현황`**에서 0원 프리게이트 침묵 건수 및 라이브 호출 비용(유료 요금 환산 추정치) 확인.
   - **여행 선호 설정 → 일시 결제 한도 `700000` 저장 → 추천 숙소 비교 · 변경하기 → 비교할 예시: 전액 반환 문구 뒤의 차감 예외 → 기록으로 비교**: 모델 오판(C)을 서버 하네스가 차단하고 B(165,000원 절약) 선택 확인.
   - *(라이브 Gemini 키가 있는 환경)* **데모 재생 → Gemini 켜기 → 1. 영문·엔화(JPY) 현장비 특가** 실행 시 `convert_currency` 도구 호출 및 실측 토큰/비용 배지 확인.

---

## 5. 핵심 Deep Agents 코드 진입점 & 자동화 검증 명령

- **핵심 Deep Agents 파일:**
  - [agent/review.py](../agent/review.py) — `create_deep_agent` + `FilesystemBackend` + `memory` + `skills` + `convert_currency` + `usage_metadata`
  - [agent/executor.py](../agent/executor.py) — `AGENTS.md` 거절 사유 학습 에이전트 + `interrupt_on` 네이티브 HITL 실행/재개 에이전트
  - [agent/workspace.py](../agent/workspace.py) & [agent/skills/ota-terms-audit/SKILL.md](../agent/skills/ota-terms-audit/SKILL.md) — 워크스페이스·장기 메모리·약관 분석 스킬
  - [agent/alternatives.py](../agent/alternatives.py) — 복수 후보 교차 문서 검토 Deep Agent
- **전체 자동화 검증 (전부 통과):**
```powershell
.\.venv\Scripts\python.exe -m pytest -q                           # 144 passed
.\.venv\Scripts\python.exe -m evaluation.run --output local/evaluation/verify-local  # 19/19
.\.venv\Scripts\python.exe -m evaluation.judge                    # 16/16 (4/4)
.\.venv\Scripts\python.exe -m evaluation.journey                  # 6/6
.\.venv\Scripts\python.exe -m evaluation.live_deepagents_native   # 3/3 (실제 Gemini 라이브, API 키 필요)
npm.cmd --prefix frontend run build
```

---

## 6. 투명하게 밝히는 범위와 한계

- **실제 동작 범위:** Gmail IMAP/SMTP 연동, Gemini Deep Agents 라이브 약관 독해·환율 환산·`AGENTS.md` 학습·`interrupt_on` 일시정지/재개, SQLite 감사 로그, GitHub Actions 24/7 Cloud Watch *(암호화 체크포인트 `state.enc`에 `profile`과 `AGENTS.md`를 함께 보관하며 `cloud_watch.py --sync-local` 또는 `REBOOK_PROFILE_JSON`/`REBOOK_MEMORY_MD`로 로컬 개인화 동기화 지원)*.
- **모의/스냅샷 범위:** 실시간 OTA 자동 결제/환불 입금은 외부 시스템 제약상 모의 처리하며, 대시보드 하단의 주변 숙소 추천 카드는 심사용 오프라인 재현성을 위한 스냅샷 프리뷰입니다(실제 판단 핵심은 비정형 특가/이메일 수신 → Deep Agents 분석 흐름입니다).


기본 취소 흐름은 예약 관리 링크에서 직접 취소하고 Gmail 취소 완료 메일을 대조합니다. 심사 모드에서 같은 검증 로직을 모의 메일로 실행할 수 있습니다. [상세 검증](CANCELLATION_FLOW.md)
