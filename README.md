# RebookGuard — LangChain Deep Agents 퍼스널 여행 재예약 비서

무료취소 숙소·항공권의 가격 하락과 비정형 한·영·외화(JPY/USD) 약관 함정을 **LangChain Deep Agents(`FilesystemBackend` · `/memory/AGENTS.md` · `/skills/ota-terms-audit/SKILL.md` · 네이티브 `interrupt_on`)**로 교차 검증하고, 거절 사유에서 개인 금기 사항을 스스로 학습해 불필요한 알림은 침묵(`SILENCE`)하는 퍼스널 AI 에이전트입니다.

- **핵심 Deep Agents 코드:** `agent/review.py` (비정형 약관·외화 환산·메모리 판단), `agent/executor.py` (`AGENTS.md` 거절 학습 · `interrupt_on` HITL 실행/재개), `agent/workspace.py`, `agent/skills/ota-terms-audit/SKILL.md`, `agent/usage.py` (토큰/비용 계측)
- **실측 토큰/비용 (`gemini-3.5-flash-lite`):** 저장된 7개 측정 단계 합계 **75,260 tokens / 약 11.31원 (단계당 평균 1.62원, 거절 학습 단계 별도)** · 중복/기거절은 0토큰 프리게이트 즉시 침묵 ([실측 기록](evaluation/records/deepagents_native_live.json))
- **작품 설명서 & 100점 기준 매핑:** [docs/SUBMISSION_GUIDE.md](docs/SUBMISSION_GUIDE.md)

## 여행 시작 설정

대시보드의 여행 시작 설정에서 여행 조건을 저장하고 Gmail 예약 가져오기 또는 직접 등록을 선택한다. 숙소와 항공권의 조건을 확인하고 감시할 예약을 선택한 뒤 가격 감시를 시작한다. 일반 장부의 서버는 실행 중 Gmail 가격 알림을 주기적으로 수신한다. 심사용 대시보드에서는 기존 합성 예약 또는 수동 입력과 모의 감시를 사용할 수 있다.

## 3분 재현

84만 원 숙소를 이미 예약했다. 58만 원 특가에는 보증금 전액 반환과 일부 차감이 함께 적혀 있다. RebookGuard는 여러 견적의 약관과 명세를 대조해 **바꿀지, 확인이 더 필요한지, 알리지 않을지** 판단하고, 새 예약의 금액이 다르면 기존 예약 취소를 막는다.

### 심사용 ZIP / 고정 커밋에서 시작하기 (권장 · 실제 Deep Agents `interrupt_on` 포함)

압축을 모두 풀고 Python 3.12 환경에서 아래 명령을 실행한다. ZIP에는 React 빌드가 들어 있다. **전체 의존성(`requirements.lock`)으로 설치하면 API 키·인터넷·Gmail 없이도 실제 Deep Agents / LangGraph `interrupt_on` 그래프의 중단 → 거절(미실행) → 승인 재개를 그대로 검증할 수 있다.** (소스만 있는 경우 아래 프론트엔드 빌드 2단계도 실행한다.)

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe app.py --judge
~~~

> 참고: 경량 설치(`requirements-judge.lock`)로도 화면과 판단 재현은 가능하지만, `deepagents` 미설치 환경에서는 승인 단계가 모의 보관함 경로(`judge_offline_hitl`)로 대체된다. 심사용 장부(`--judge`)는 실제 외부 메일을 발송하지 않고 로컬 보관함(`/drafts/`)까지만 기록하며, 서버 종료 후 장부가 초기화된다.

[심사용 대시보드](http://127.0.0.1:8767)에서 시작한다. 기존 로컬 장부에는 영향이 없다.

1. 첫 화면 **비슷한 숙소 추천** 카드에서 주변 숙소 후보(예상 절약액·평점·도보)를 확인하고 **약관 · 보증금 교차 비교 열기**를 눌러 우선순위·최소 평점·최대 도보별 재정렬과 약관 교차 검증을 확인한다.
2. **여행 선호 설정 → 일시 결제 한도**에 `700000`을 입력하고 저장한다.
3. **약관 · 보증금 교차 비교 열기 → 전액 반환 문구 뒤의 차감 예외 → 기록으로 비교**를 누른다. 저장된 모델 추천 C가 보증금 차감 예외 원문 근거로 차단되고 B가 165,000원 절약 예상으로 선택된다. 한도 `800000`원에서는 A가 220,000원 절약 예상으로 1순위가 된다. 후보 상세와 승인 전 체크리스트의 **가격 다시 확인**은 `PRICE_RECHECK` 이력으로 **판단 기록**에 남으며, 가격 변동 감지 시 이전 비교안의 승인을 차단한다.
4. **조건 비교하기 → 변경 계획 승인 → 신규 예약 확정 재생 → 취소 메일 발송 전 최종 승인(Deep Agents `interrupt_on`)**에서 중단 → 거절(발송 미실행 확인) → 승인 재개 흐름을 확인한다. (일반 장부에서는 승인 직전 최신 제안 상태·취소 조건·중복 발송 여부를 재검증하며, 변동이 있으면 `HITL_BLOCKED`로 발송을 차단한다.)
5. **실행 기록 7건 살펴보기 → 확정서 금액 불일치**와 **취소 초안과 모의 환불**을 비교한다. 실시간 모델을 다시 호출하지 않고 당시 도구 실행과 승인 과정을 본다.
6. [작품 설명서 및 100점 심사 기준 매핑](docs/SUBMISSION_GUIDE.md) · [직접 조작하는 시연과 동작 원리](docs/REBOOKGUARD_LOCAL_UPGRADE.md) · [최초 실패를 포함한 검증 기록](docs/REBOOKGUARD_VERIFICATION.md)

### 설치 없이 검토하기

[오프라인 숙소 비교 기록](docs/HOTEL_REPLAY.html)을 다운로드해 브라우저로 연다. 각 후보를 클릭하면 원문과 실제 Deep Agents 실행 기록이 펼쳐진다. 앱에서는 **약관 · 보증금 교차 비교 열기 → 기록으로 비교 → 높은 평점 → 기록으로 비교** 순서로 우선순위를 바꿔 볼 수 있다. [재현 안내](docs/REBOOKGUARD_LOCAL_UPGRADE.md) · [검증 결과](docs/REBOOKGUARD_VERIFICATION.md)


무료 취소 숙소의 특가를 검토하고 사용자의 필수 조건, 세금, 수수료, 승인 상태를 확인하는 개인 여행 비서입니다. React와 FastAPI가 한 주소에서 실행됩니다.

[추가 기능과 시연 방법](docs/REBOOKGUARD_LOCAL_UPGRADE.md) · [실측 결과와 한계](docs/REBOOKGUARD_VERIFICATION.md)

## Windows에서 시작하기

이미 설치된 이 PC에서는 저장소 폴더에서 아래 명령을 실행하고 http://127.0.0.1:8765 를 여세요. 서버가 이미 켜져 있다면 주소만 열면 됩니다.

```powershell
.\.venv\Scripts\python.exe app.py
```

새 환경은 Python 3.12와 Node 24 기준입니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
.\.venv\Scripts\python.exe app.py
```

개발 중에는 FastAPI 실행 후 별도 터미널에서 `npm.cmd run dev --prefix frontend`를 실행하세요. Vite가 /api를 8765로 전달합니다.

## 재현 순서

1. 첫 화면의 도쿄 예약은 합성 예시입니다. 데모 시각은 2027-01-12 17시 59분입니다. 취소 수수료는 마감 시각부터 부과합니다.
2. 데모 재생에서 6개 이벤트 자동 재생을 선택하면 기존 로컬 상태가 초기화됩니다. 조식 제외, 기준 미달, 18만 원 절약, 중복, 가격 정정과 철회, 새 20만 원 절약 제안 순서입니다. 화면에서 작업을 열면 자동 재생은 멈춥니다.
3. 조건 비교에서 변경 승인 → 신규 확정 재생 → 기존 취소 요청 승인 → 취소 확인 → 환불 확인 순으로 진행하세요. 각 단계는 로컬 시뮬레이션이며 초안을 복사할 수 있습니다. 결제·취소·환불은 모의 처리합니다. 심사용 장부에서는 외부 발송이 차단됩니다. 일반 장부의 취소 메일은 사용자가 신규 확정서를 직접 대조하고 취소 요청을 승인한 뒤 별도 확인해야 발송됩니다.
4. 개인화는 빈 이력으로 시작 → 소폭 가격 하락 → 여행 선호 3만 원 → 저장 순으로 확인합니다. 동일한 55,000원 절약 기회를 재검토합니다.
5. 내 예약에서 직접 숙소를 등록한 다음 예약 상세에서 같은 상품의 새 가격을 입력할 수 있습니다. 등록된 예약과 이력은 local/rebook.sqlite에 저장됩니다. 초기화 시 개인이 입력한 내역도 삭제됩니다.
6. 판단 기록을 열면 원문, 계산값, 처리 방식, 실행 기록과 JSON 다운로드가 표시됩니다.

## 실제 모델과 Gmail 연결

기본값은 로컬 규칙입니다. .env에 GOOGLE_API_KEY와 사용 가능한 GEMINI_MODEL을 설정하고 서버를 다시 시작하세요. 데모 재생에서 Gemini를 활성화한 다음 빈 이력으로 시작하거나 자동 재생하세요. 첫 화면 복원은 로컬 규칙으로 돌아옵니다. 모델을 활성화하면 이후 예약과 특가 정보가 Gemini로 전송됩니다. LangSmith는 LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_PROJECT를 설정할 때만 사용하세요.

이 PC에 준비한 [Gmail 단계별 테스트](http://127.0.0.1:8766)는 전용 라벨과 별도 장부로 작동합니다. 이미 서버가 실행 중이면 대시보드의 단계 버튼만 사용하세요. 해당 설정과 메일은 ZIP에 포함하지 않았습니다.

일반 장부에서 선택 사항인 Gmail 수신은 GMAIL_USER와 GMAIL_APP_PASSWORD 설정 후 Gemini를 활성화하고 별도 터미널에서 `.\.venv\Scripts\python.exe watcher.py --once`를 실행합니다. 반복 확인은 `--interval 300`을 사용합니다. IMAP에서 최근 메일을 읽어 후보 메일을 Gemini로 추출합니다. 원화 숙소만 지원합니다. 명칭·인원·날짜·객실이 정확히 일치하는 예약 한 건만 연결합니다. 실시간 OTA 가격 재조회와 실제 환불 확인을 지원하지 않습니다. 워처는 실제 시각을 사용하므로 고정된 시각의 데모와 함께 사용하지 마세요. 기본값은 알림 미발송입니다. 옵션과 클라우드 실행 조건은 [병합 후 동작](docs/REBOOKGUARD_LOCAL_UPGRADE.md)을 참고하세요.

## 테스트와 기록

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.run
node frontend/verify.mjs
.\.venv\Scripts\python.exe -m evaluation.run --live
```

위 테스트는 전체 의존성과 프론트엔드 개발 도구를 설치한 환경에서 실행합니다. 마지막 명령은 API 키가 필요하며 유료 호출이 발생할 수 있습니다. local/evaluation/local과 local/evaluation/live에 실행 기록이 분리됩니다. tests/test_agent.py는 모델 응답만 대체하여 실제 Deep Agents 그래프의 도구 호출과 출력 연결을 검증합니다. 브라우저 검증은 설치된 Chrome과 별도 임시 DB를 씁니다.

## 코드

- `agent/review.py`에서 Deep Agents(`FilesystemBackend` + `/memory/AGENTS.md` + `/skills/ota-terms-audit/SKILL.md`)가 예약·특가·선호·이력·환율(`convert_currency`)·조식 계산 도구를 조회하고 토큰/비용(`agent/usage.py`)과 워크스페이스 브리핑(`/briefings/*.md`)을 기록합니다.
- `agent/executor.py`에서 사용자 자연어 거절 사유를 `/memory/AGENTS.md`에 자율 학습(`learn_from_rejection`)하고, `interrupt_on={"send_cancellation_email": True}`로 외부 취소 메일 발송 직전 LangGraph 네이티브 일시정지·승인/거절 재개를 수행합니다.
- `agent/alternatives.py`에서 복수 숙소 후보의 광고·약관·결제 명세를 교차 검토합니다.
- `backend/pipeline.py`와 `backend/terms.py`는 0원 중복/기거절 프리게이트, 모델 오판 방지 안전 하네스, 승인 순서·확정서 금액 대조·모의 환불을 처리합니다.
- `backend/main.py`는 `/api/dashboard`, `/api/commands`, `/api/memory`를 제공하며 SQLite 상태와 버전 충돌(409)을 관리합니다.
- `agent/core.py`는 초기 단일 이벤트 프로토타입 참고용이며, 현재 서비스의 핵심 Deep Agents 진입점은 `agent/review.py`, `agent/executor.py`, `agent/alternatives.py`입니다.

사진은 Unsplash 예시 이미지입니다. 실제 예약 객실 사진은 아닙니다.
[도쿄](https://images.unsplash.com/photo-1540959733332-eab4deabeeaf) · [숙소](https://images.unsplash.com/photo-1611892440504-42a792e24d32) · [항공](https://images.unsplash.com/photo-1436491865332-7a61a109cc05)
