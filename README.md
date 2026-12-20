# RebookGuard 로컬 해커톤 버전

### 심사자 빠른 시작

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
3. 조건 비교에서 변경 승인 → 신규 확정 재생 → 기존 취소 요청 승인 → 취소 확인 → 환불 확인 순으로 진행하세요. 각 단계는 로컬 시뮬레이션이며 초안을 복사할 수 있습니다. 결제·취소·환불은 모의 처리합니다. 별도 버튼으로 실제 메일을 발송할 수 있어 시연에서는 초안 복사까지만 사용하세요.
4. 개인화는 빈 이력으로 시작 → 소폭 가격 하락 → 여행 선호 3만 원 → 저장 순으로 확인합니다. 동일한 55,000원 절약 기회를 재검토합니다.
5. 내 예약에서 직접 숙소를 등록한 다음 예약 상세에서 같은 상품의 새 가격을 입력할 수 있습니다. 등록된 예약과 이력은 local/rebook.sqlite에 저장됩니다. 초기화 시 개인이 입력한 내역도 삭제됩니다.
6. 판단 기록을 열면 원문, 계산값, 처리 방식, 실행 기록과 JSON 다운로드가 표시됩니다.

## 실제 모델과 Gmail 연결

기본값은 로컬 규칙입니다. .env에 GOOGLE_API_KEY와 사용 가능한 GEMINI_MODEL을 설정하고 서버를 다시 시작하세요. 데모 재생에서 Gemini를 활성화한 다음 빈 이력으로 시작하거나 자동 재생하세요. 첫 화면 복원은 로컬 규칙으로 돌아옵니다. 모델을 활성화하면 이후 예약과 특가 정보가 Gemini로 전송됩니다. LangSmith는 LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_PROJECT를 설정할 때만 사용하세요.

선택 사항인 Gmail 수신은 GMAIL_USER와 GMAIL_APP_PASSWORD 설정 후 Gemini를 활성화하고 별도 터미널에서 `.\.venv\Scripts\python.exe watcher.py --once`를 실행합니다. 반복 확인은 `--interval 300`을 사용합니다. IMAP에서 최근 메일을 읽어 후보 메일을 Gemini로 추출합니다. 원화 숙소만 지원합니다. 명칭·인원·날짜·객실이 정확히 일치하는 예약 한 건만 연결합니다. 실시간 OTA 가격 재조회와 실제 환불 확인을 지원하지 않습니다. 워처는 실제 시각을 사용하므로 고정된 시각의 데모와 함께 사용하지 마세요. 기본값은 알림 미발송입니다. 옵션과 클라우드 실행 조건은 [병합 후 동작](docs/REBOOKGUARD_LOCAL_UPGRADE.md)을 참고하세요.

## 테스트와 기록

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.run
node frontend/verify.mjs
.\.venv\Scripts\python.exe -m evaluation.run --live
```

마지막 명령은 API 키가 필요하며 유료 호출이 발생할 수 있습니다. local/evaluation/local과 local/evaluation/live에 실행 기록이 분리됩니다. tests/test_agent.py는 모델 응답만 대체하여 실제 Deep Agents 그래프의 도구 호출과 출력 연결을 검증합니다. 브라우저 검증은 설치된 Chrome과 별도 임시 DB를 씁니다.

## 코드

- backend/domain.py에서 예약 입력과 개인화, 시간, 비용을 검사합니다.
- agent/review.py에서 Deep Agents가 예약, 특가, 선호, 이력, 비용 검증 도구를 조회합니다. 원문 인용과 도구 호출 누락은 보류합니다.
- backend/pipeline.py에서 중복과 정정, 거절, 승인 순서, 취소 초안과 모의 환불을 처리합니다.
- backend/main.py는 GET /api/dashboard와 POST /api/commands를 제공합니다. 단일 로컬 사용자 기준으로 상태 전체를 SQLite에 저장하고 버전이 다른 변경은 409로 거절합니다.
- 기존 data/events 파일에서 여행 일자와 원문 일부를 재사용합니다. 새 입력은 예상 정답을 제외해 구성합니다. 이전 Streamlit 설명과 제출 초안은 원본 버전을 기록한 자료입니다.

사진은 Unsplash 예시 이미지입니다. 실제 예약 객실 사진은 아닙니다.
[도쿄](https://images.unsplash.com/photo-1540959733332-eab4deabeeaf) · [숙소](https://images.unsplash.com/photo-1611892440504-42a792e24d32) · [항공](https://images.unsplash.com/photo-1436491865332-7a61a109cc05)
