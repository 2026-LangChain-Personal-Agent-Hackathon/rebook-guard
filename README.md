# RebookGuard — LangChain Deep Agents 퍼스널 여행 재예약 비서

무료취소 숙소·항공권의 가격 하락과 비정형 한·영·외화(JPY/USD) 약관 함정을 **LangChain Deep Agents(`FilesystemBackend` · `/memory/AGENTS.md` · `/skills/ota-terms-audit/SKILL.md` · 네이티브 `interrupt_on`)와 결정론적 안전 하네스(하이브리드)**로 교차 검증하고, 거절 사유에서 개인 기준을 학습해 불필요한 알림은 침묵(`SILENCE`)하는 퍼스널 AI 에이전트입니다.

- **핵심 제출 문서:** [작품 설명서 & 100점 심사 기준 매핑](docs/SUBMISSION_GUIDE.md) · [40건 평가 및 심사 재현실 (`/review`)](docs/REVIEW_LAB.md) · [오프라인 숙소 비교 기록 (HTML)](docs/HOTEL_REPLAY.html)
- **핵심 Deep Agents 코드:** `agent/review.py` (비정형 약관·외화 환산·메모리 판단), `agent/executor.py` (`AGENTS.md` 거절 학습 · `interrupt_on` HITL 실행/영속 복구), `agent/alternatives.py` (복수 후보 교차 검토), `agent/workspace.py`, `agent/skills/ota-terms-audit/SKILL.md`, `agent/usage.py`
- **비용·안전 원칙:** 중복·기거절 알림은 0토큰 프리게이트로 즉시 침묵하고, 라이브 모델(`gemini-3.5-flash-lite`)은 비정형 약관·메모리 판단에만 호출합니다. 외부 OTA 실시간 가격/재고 조회와 실제 은행 입금 확인은 수행하지 않습니다.

---

## 실행 방법 (Windows 기준 · Python 3.12 / Node 24)

`.env`에 `GOOGLE_API_KEY`를 설정하고 실행하면 앱 시작 시 **자동으로 실제 Deep Agents (`gemini-3.5-flash-lite`) 모드**가 활성화됩니다. API 키가 없는 환경에서는 로컬 규칙 및 저장 기록 재생 모드로 안전하게 동작합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
.\.venv\Scripts\python.exe app.py
```

브라우저에서 [대시보드 (`http://127.0.0.1:8765`)](http://127.0.0.1:8765)와 [40건 평가 재현실 (`http://127.0.0.1:8765/review`)](http://127.0.0.1:8765/review)을 엽니다. *(개발 중에는 별도 터미널에서 `npm.cmd run dev --prefix frontend` 실행 / API 키 없이 격리된 임시 장부로만 테스트하려면 `.\.venv\Scripts\python.exe app.py --judge` → `http://127.0.0.1:8767`)*

- **Gmail 자동 감시 (선택):** `.env`에 `GMAIL_USER`, `GMAIL_APP_PASSWORD`를 추가한 뒤 대시보드 **여행 시작 설정**에서 감시할 예약을 선택합니다. 별도 워처 실행은 `.\.venv\Scripts\python.exe watcher.py --once` (반복은 `--interval 300`)를 사용합니다.

### 주요 시연 흐름
1. **대시보드 요약 & 비슷한 숙소 비교:** 첫 화면 **가격 판단 요약**과 **비슷한 숙소 추천** 카드에서 예약별 절약 후보와 차단·보류 근거를 확인합니다.
2. **보증금·약관 예외 이중 검증:** **여행 선호 설정 → 일시 결제 한도**에 `700000`을 저장한 뒤, **추천 숙소 비교 · 변경하기 → 비교할 예시: 전액 반환 문구 뒤의 차감 예외 → 기록으로 비교**를 누릅니다. 모델 추천 C가 차감 예외 원문으로 차단되고 **B(예상 165,000원 절약)**가 선택됩니다. 한도를 `800000`으로 바꾸면 **A(예상 220,000원 절약)**로 전환됩니다.
3. **자연어 장기 메모리 학습 (`AGENTS.md`):** **데모 재생 → `2. 개인 메모리 테스트 (67만)`** 실행 → **`기존 예약 유지 (거절 · 학습)`**에서 사유를 저장 → **`3. 유사 특가 재도착 (66만)`** 실행 시 학습된 규칙으로 자동 침묵(`SILENCE`)됨을 확인합니다.
4. **네이티브 `interrupt_on` 승인/차단 & 안전 복구:** **조건 비교하기 → 변경 계획 승인 → 신규 예약 확정 → 취소 조건 재검증** 후 **고객센터 문의 메일 (선택)**에서 `승인 대기 중` → 거절/모의 저장 흐름을 확인합니다. 또한 **실행 기록 7건 살펴보기 → 확정서 금액 불일치**에서 기존 취소 차단을 확인합니다.
5. **설치 없이 브라우저로 바로 보기:** [오프라인 숙소 비교 기록 (HTML)](docs/HOTEL_REPLAY.html)을 열어 4세트 16개 후보의 원문 3건, Deep Agents 도구 출력, 서버 재검증 결과를 즉시 확인할 수 있습니다.

---

## 전체 자동화 검증 명령

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.run --output local/evaluation/verify-local
.\.venv\Scripts\python.exe -m evaluation.judge
.\.venv\Scripts\python.exe -m evaluation.journey
.\.venv\Scripts\python.exe -m evaluation.holdout --name verify_offline
npm.cmd --prefix frontend run build
node frontend/verify.mjs
node frontend/verify-watch.mjs
node frontend/verify-lab.mjs
```

---

## 코드 구조 & 참고 검증 기록

- `agent/review.py` · `agent/executor.py` · `agent/alternatives.py` · `agent/workspace.py` · `agent/usage.py`: Deep Agents 추론, `AGENTS.md` 장기 메모리, `SKILL.md` 외화·약관 감사, 네이티브 `interrupt_on` HITL(디스크 영속 복구 포함), 토큰/비용 계측
- `backend/pipeline.py` · `backend/terms.py` · `backend/alternatives.py` · `backend/hotel_memory.py` · `backend/mail.py` · `backend/main.py`: 0원 중복/기거절 프리게이트, 약관·보증금·취소 범위 안전 하네스, 확정서·환불 정산, FastAPI API 및 SQLite 상태 관리
- **세부 검증 기록:** [승인 보호 및 P0 검증](docs/P0_REVIEW.md) · [가격 감시 대시보드 검증](docs/WATCH_DASHBOARD.md) · [취소 확인·환불 정산 흐름](docs/CANCELLATION_FLOW.md) · [로컬 변경 및 클라우드 범위](docs/LOCAL_ACCEPTANCE.md) · [상세 검증 이력](docs/REBOOKGUARD_VERIFICATION.md)

사진은 Unsplash 예시 이미지이며 실제 예약 객실 사진이 아닙니다.
[도쿄](https://images.unsplash.com/photo-1540959733332-eab4deabeeaf) · [숙소](https://images.unsplash.com/photo-1611892440504-42a792e24d32) · [항공](https://images.unsplash.com/photo-1436491865332-7a61a109cc05)
