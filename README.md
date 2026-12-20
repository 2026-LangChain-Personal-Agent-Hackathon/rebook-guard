# RebookGuard 로컬 해커톤 버전

## 여행 시작 설정

대시보드의 여행 시작 설정에서 여행 조건을 저장하고 Gmail 예약 가져오기 또는 직접 등록을 선택한다. 숙소와 항공권의 조건을 확인하고 감시할 예약을 선택한 뒤 가격 감시를 시작한다. 일반 장부의 서버는 실행 중 5분마다 Gmail 가격 알림을 수신한다. 심사용 대시보드에서는 기존 합성 예약 또는 수동 입력과 모의 감시를 사용할 수 있다.

## 3분 재현

84만 원 숙소를 이미 예약했다. 58만 원 특가에는 보증금 전액 반환과 일부 차감이 함께 적혀 있다. RebookGuard는 여러 견적의 약관과 명세를 대조해 **바꿀지, 확인이 더 필요한지, 알리지 않을지** 판단하고, 새 예약의 금액이 다르면 기존 예약 취소를 막는다.

### 심사용 ZIP에서 시작하기

압축을 모두 풀고 Python 3.12 환경에서 아래 명령을 실행한다. ZIP에는 React 빌드가 들어 있다. 최초 패키지 설치 후 심사 모드에는 인터넷, Node, API 키, Gmail 계정이 필요 없다. 소스만 있는 경우 아래 Windows 설치 절차의 프론트엔드 빌드 2단계도 실행한다.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-judge.lock
.\.venv\Scripts\python.exe app.py --judge
~~~

[심사용 대시보드](http://127.0.0.1:8767)에서 시작한다. 서버 종료 후 장부는 초기화된다. 기존 로컬 장부에는 영향이 없다.

1. 첫 화면 **비슷한 숙소 추천** 카드에서 동일 숙소 특가와 주변 숙소 4개 후보(판매처·예약 링크·예상 절약액)를 바로 확인한다. 카드 하단에서 **우선순위 → 높은 평점**, **최소 평점 → 9.0**으로 바꾸고 **설정 적용해 새로 받아보기**를 눌러 즉시 재정렬되는 것을 확인한다.
2. **여행 선호 설정 → 일시 결제 한도**에 700000을 입력하고 저장한다.
3. **비슷한 숙소 비교 → 전액 반환 문구 뒤의 차감 예외 → 기록으로 비교**를 누른다. 저장된 모델 추천 C가 차단되고 B가 165,000원 절약으로 선택된다. 한도 800,000원에서는 A가 220,000원 절약으로 1순위가 된다. 후보 상세와 승인 전 체크리스트의 **가격 다시 확인**은 `PRICE_RECHECK` 이력으로 **판단 기록**에 남으며, 가격 변동 감지 시 이전 비교안의 승인을 차단한다.
4. **실행 기록 7건 살펴보기 → 확정서 금액 불일치**와 **취소 초안과 모의 환불**을 비교한다. 실시간 모델을 다시 호출하지 않고 당시 도구 실행과 승인 과정을 본다.
5. [작품 설명서 및 100점 심사 기준 매핑](docs/SUBMISSION_GUIDE.md) · [직접 조작하는 시연과 동작 원리](docs/REBOOKGUARD_LOCAL_UPGRADE.md) · [최초 실패를 포함한 검증 기록](docs/REBOOKGUARD_VERIFICATION.md)

### 설치 없이 검토하기

[오프라인 숙소 비교 기록](docs/HOTEL_REPLAY.html)을 다운로드해 브라우저로 연다. 각 후보를 클릭하면 원문과 실제 Deep Agents 실행 기록이 펼쳐진다. 앱에서는 **비슷한 숙소 비교 → 기록으로 비교 → 높은 평점 → 기록으로 비교** 순서로 우선순위를 바꿔 볼 수 있다. [재현 안내](docs/REBOOKGUARD_LOCAL_UPGRADE.md) · [검증 결과](docs/REBOOKGUARD_VERIFICATION.md)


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

- backend/domain.py에서 예약 입력과 개인화, 시간, 비용을 검사합니다.
- agent/review.py에서 Deep Agents가 예약, 특가, 선호, 이력, 비용 검증 도구를 조회합니다. 원문 인용과 도구 호출 누락은 보류합니다.
- backend/pipeline.py에서 중복과 정정, 거절, 승인 순서, 취소 초안과 모의 환불을 처리합니다.
- backend/main.py는 GET /api/dashboard와 POST /api/commands를 제공합니다. 단일 로컬 사용자 기준으로 상태 전체를 SQLite에 저장하고 버전이 다른 변경은 409로 거절합니다.
- 기존 data/events 파일에서 여행 일자와 원문 일부를 재사용합니다. 새 입력은 예상 정답을 제외해 구성합니다. 이전 Streamlit 설명과 제출 초안은 원본 버전을 기록한 자료입니다.

사진은 Unsplash 예시 이미지입니다. 실제 예약 객실 사진은 아닙니다.
[도쿄](https://images.unsplash.com/photo-1540959733332-eab4deabeeaf) · [숙소](https://images.unsplash.com/photo-1611892440504-42a792e24d32) · [항공](https://images.unsplash.com/photo-1436491865332-7a61a109cc05)
