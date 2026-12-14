# 🛡️ RebookGuard

**LangChain Deep Agents 기반 항공권·숙소 무료취소 갈아타기 역전 감지 퍼스널 AI 에이전트**

> *"내가 매번 묻지 않아도 가격 변동 알림을 뒤에서 지켜보다가, 기존 취소 수수료와 내 여행 선호를 모두 따져 **진짜 순이익이 남을 때만** 갈아타기 계산서와 실행 버튼(신규 예약 딥링크 + 기존 예약 취소)을 준비해 주는 퍼스널 에이전트"*

---

## 1. 해결하는 문제

- **기존 가격 알림의 한계**: 구글 플라이트·스카이스캐너·아고다 등에서 가격 하락 메일이 수시로 오지만, 막상 확인해 보면 **기존 예약의 취소 수수료가 더 비싸거나, 무료취소 기한이 지났거나, 본인이 피하는 조건(경유·새벽 비행기·조식 미포함)**인 경우가 대부분입니다.
- **RebookGuard의 해법**:
  1. **원칙적 침묵 (Silence by Default)**: 손해·기준 미달·중복·조건 위반 알림은 조용히 침묵 처리합니다.
  2. **근거 기반 판단**: 기존 예약서, 사용자 선호, 과거 승인/거절 이력을 도구(Read Tools)로 조회하고 취소 수수료를 반영한 **실제 순이익**을 계산합니다.
  3. **Human-in-the-loop 통제**: 외부에 영향을 주는 행동(기존 예약 취소 메일 발송, 장부 갱신)은 **사용자 승인 없이 절대 실행하지 않습니다.**

---

## 2. 주요 기능 (전체 구현 현황)

### ① LangChain Deep Agents 코어 (`agent/`)
- **`deepagents.create_deep_agent` + Google Gemini (`gemini-3.5-flash-lite`)** 기반 판단 파이프라인 ([agent/core.py](agent/core.py))
- **도구(Tools)** ([agent/tools.py](agent/tools.py)):
  - `read_bookings`: 현재 확정된 항공권·숙소 예약서(가격, 무료취소 마감일, 취소 수수료, 상태) 조회
  - `read_user_profile`: 최소 순이익 기준(`min_net_gain_krw`), 경유/새벽편 허용, 조식 필수, 선호 지역 조회
  - `read_decision_history`: 과거 승인·거절·침묵 이력 조회 (중복 개입 방지)
  - `calculate_switch_net_gain`: `기존 가격 - 신규 가격 - 취소 수수료 = 순이익` 계산
- **429 속도 제한 자동 재시도**: Gemini 무료 티어(15 RPM) 초과 시 7초 대기 후 자동 재시도 (최대 2회) 및 로컬 시뮬레이션 폴백
- **깐깐한 조건 비교** ([agent/prompts.py](agent/prompts.py)): `AUTO_MATCH` 예약 자동 매칭, 무료취소 마감 임박(D-1) 경고, 조식/객실 등급·새벽편·수하물 비교

### ② AI 예약 자동 등록 & 원본 보관 (`agent/booking_parser.py`)
- **자동 감지 등록**: 자동 감시 중 아고다·트립닷컴·항공사에서 새 **예약 확정/확인서 메일**이 도착하면 클릭 없이 자동으로 파싱해 `data/bookings.json`에 등록합니다. (수동 붙여넣기 및 `📥 Gmail에서 예약 확인서 불러오기`도 지원)
- **퍼센트(%) 취소 수수료 계산**: 실제 아고다 원본 HTML 메일(128KB) 기반으로 *"예약 요금의 67% 부과"* 같은 비율 수수료를 정확한 원화 금액으로 계산하고 숙소 실제 이메일을 추출합니다.
- **이메일 원본 보관 & 시각 표시**: 등록된 모든 예약 카드에 `🕒 등록 시각`과 `📄 예약 확인 이메일 원본 보기`를 제공합니다.

### ③ 실제 Gmail 수신(IMAP) & 발송(SMTP) (`services/email_service.py`)
- **실제 가격 알림 수신 (IMAP)**: Gmail 받은편지함에서 아고다·트립닷컴·스카이스캐너·구글 플라이트 등의 **HTML 메일 본문 파싱** 및 **실제 예약 링크(URL) 자동 추출**
- **실제 취소 요청 메일 발송 (SMTP)**: 승인 시 취소 요청 메일을 실제 Gmail로 발송 (미설정 시 `logs/outbox/` 로컬 저장)
- **HTML 카드형 능동 알림 발송**: 자동 감시 중 갈아타기 이득(`PROPOSE_SWITCH`) 포착 시 PC·모바일 모두 보기 편한 **`max-width: 560px` 반응형 HTML 카드 이메일**을 발송 *(침묵 시 발송 안 함 / 자기 메일 무한 루프 방지 적용)*

### ④ 3가지 감시·실행 모드
1. **Streamlit 웹 대시보드 (`app.py`)**:
   - 5종 시나리오 로컬 이벤트 재생 + `📬 실제 Gmail 불러오기`
   - **`🤖 자동 감시 모드`**: 감시 주기(`15초` / `1분` / `5분` / `15분`)를 직접 선택해 클릭 없이 새 예약 확인서 자동 등록 + 새 가격 알림 자동 판단
   - **`☁️ 24시간 클라우드 감시 (GitHub)` 원격 토글**: 대시보드에서 버튼 하나로 GitHub Actions ON/OFF ([services/github_actions.py](services/github_actions.py))
   - **`📑 내 예약 장부`**(등록 시각 · 원본 이메일 보기), **`➕ 예약 자동 등록`**, **`🕒 판단·승인 이력`**(기록 시각 · 거절 사유), **`🔄 데모 데이터 초기화`**, 상단 **`누적 확보 순이익`** 지표
2. **백그라운드 헤드리스 워처 (`watcher.py`)**:
   - 브라우저 없이 터미널에서 상시 실행 (`python watcher.py --interval 300`)
3. **24시간 무료 클라우드 감시 (`.github/workflows/auto-watch.yml`)**:
   - PC가 꺼져 있어도 **GitHub Actions**가 **1시간마다(`0 * * * *`)** `python watcher.py --once`를 자동 실행
   - 새 예약 확정 메일 등록(`data/bookings.json`) 및 판단 이력(`data/decision_history.json`)이 생기면 **GitHub Actions 봇이 스스로 저장소에 자동 커밋·푸시(Auto-sync)**하여 수동 `git push` 없이도 상태를 유지하고 중복 알림을 방지합니다.

> 📘 더 상세한 구현 과정과 연결 구조는 [docs/BUILD_LOG_AND_ARCHITECTURE.md](docs/BUILD_LOG_AND_ARCHITECTURE.md)에서 확인하실 수 있습니다.

---

## 3. 시스템 아키텍처

```mermaid
flowchart TD
    A["가격 변동 알림\n(Gmail IMAP 실시간 수신 / 로컬 시나리오 5종)"] --> B["LangChain Deep Agent\n(Gemini API + LangSmith Trace)"]
    B --> C1["read_bookings\n(예약서 · 취소 수수료 · 마감일)"]
    B --> C2["read_user_profile\n(최소 순이익 · 선호 조건)"]
    B --> C3["read_decision_history\n(과거 승인 · 거절 이력)"]
    C1 & C2 & C3 --> D["calculate_switch_net_gain\n(실제 순이익 계산)"]
    D --> E{"개입 필요 여부"}
    E -- "손해 / 기준 미달 / 중복 / 조건 위반" --> F["🤫 조용히 침묵\n(보류 사유만 로그 기록)"]
    E -- "순이익 >= 기준 & 조건 충족" --> G["💡 갈아타기 제안 + 본인 Gmail 알림\n(손익표 · 체크리스트 · 취소 초안 · 신규 딥링크)"]
    G --> H{"Human-in-the-loop 승인"}
    H -- "✅ 승인" --> I["실제 Gmail 취소 메일 발송\n+ 신규 예약 딥링크 오픈\n+ 장부 & 이력 갱신"]
    H -- "❌ 거절" --> J["실행 즉시 중단\n+ 거절 사유 이력 저장"]
```

---

## 4. 핵심 테스트 시나리오 5종 (`data/events/`)

| # | 파일명 | 시나리오 | 기대 동작 |
| :-: | :--- | :--- | :--- |
| **1** | `01_hotel_big_drop.json` | 도쿄 신주쿠 호텔 18만 원 하락 (무료취소 D-3) | `PROPOSE_SWITCH` (+180,000원) → 승인 시 취소 메일 발송 & 장부 갱신 |
| **2** | `02_flight_fee_exceeds_saving.json` | 항공권 7만 원 하락 (취소 수수료 10만 원) | `SILENCE` (순손실 -30,000원) |
| **3** | `03_duplicate_rejected_offer.json` | 어제 이미 거절한 동일 특가 재수신 | `SILENCE` (중복 침묵) |
| **4** | `04_personalization_threshold_flip.json` | 호텔 5.5만 원 하락 | 기준 10만 원일 때 `SILENCE` → **3만 원으로 변경 시 `PROPOSE_SWITCH` 반전** |
| **5** | `05_shibuya_hotel_for_rejection.json` | 시부야 호텔 13만 원 하락 | `PROPOSE_SWITCH` → 사용자 `[거절]` 시 실행 중단 및 사유 기록 |

---

## 5. 디렉터리 구조

```text
rebook-guard/
├── app.py                              # Streamlit 대시보드 (프로필 · 이벤트 · 자동 감시 · 승인/거절)
├── watcher.py                          # 백그라운드 헤드리스 워처 (--interval / --once)
├── agent/
│   ├── core.py                         # LangChain Deep Agent + Gemini + 429 재시도 + 트레이스 저장
│   ├── tools.py                        # 읽기 도구 3종 + 순이익 계산 도구
│   ├── prompts.py                      # 침묵/개입 판단 원칙 및 깐깐한 조건 비교 프롬프트
│   └── booking_parser.py               # 예약 확인 메일/바우처 AI 자동 파싱 & 등록
├── services/
│   ├── mock_booking.py                 # 예약 장부 · 이력 · 트레이스 · 데모 초기화
│   ├── email_service.py                # Gmail IMAP(HTML 파싱/URL 추출) & SMTP(취소/알림 발송)
│   └── github_actions.py               # GitHub Actions 24/7 워크플로우 원격 ON/OFF API
├── data/
│   ├── bookings.json                   # 내 예약 장부
│   ├── user_profile.json               # 개인화 선호 프로필
│   ├── decision_history.json           # 과거 판단 · 승인 · 거절 이력
│   └── events/                         # 로컬 재현용 시나리오 5종
├── .github/workflows/auto-watch.yml    # GitHub Actions 1시간 주기 24/7 자동 감시
├── docs/SUBMISSION_GUIDE.md            # 해커톤 제출용 설명서 초안
├── requirements.txt
└── .env.example
```

---

## 6. 설치 및 실행 방법

### 1) 로컬 실행
```bash
git clone https://github.com/jihun18/rebook-guard.git
cd rebook-guard
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

### 2) 환경변수 설정 (`.env`)
`.env.example`을 참고해 프로젝트 루트에 `.env` 파일을 생성합니다.
```env
GOOGLE_API_KEY=your_google_api_key
GEMINI_MODEL=gemini-3.5-flash-lite

# (선택) 실제 Gmail 수신/발송 연동 (Google 앱 비밀번호 16자리)
GMAIL_USER=your_email@gmail.com
GMAIL_APP_PASSWORD=your_16_char_app_password
CANCEL_RECIPIENT_EMAIL=your_email@gmail.com

# (선택) Streamlit에서 24시간 클라우드 감시(GitHub Actions) 원격 ON/OFF
GITHUB_TOKEN=your_github_pat_with_actions_write
GITHUB_REPO=jihun18/rebook-guard
```

### 3) 실행
```bash
# 웹 대시보드 실행
streamlit run app.py

# (선택) 브라우저 없이 백그라운드 감시만 실행 (5분 주기)
python watcher.py --interval 300
```

### 4) 24시간 클라우드 자동 감시 (GitHub Actions)
저장소 **Settings → Secrets and variables → Actions**에 `GOOGLE_API_KEY`, `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `CANCEL_RECIPIENT_EMAIL`을 등록하면 PC가 꺼져 있어도 1시간마다 자동 감시합니다.

---

## 7. 알려진 한계 및 향후 확장
- **결제 자동화 한계**: 실제 OTA(아고다·트립닷컴)의 결제·본인인증은 보안상 자동화하지 않고, **조건이 채워진 신규 예약 딥링크 오픈 + 기존 예약 취소 메일 발송**으로 안전하게 보조합니다.
- **Polling 주기 및 메일 포맷**: 짧은 주기(15초)는 데모용이며 실사용은 5분~1시간을 권장합니다. 이미지로만 구성된 일부 프로모션 메일은 향후 멀티모달(Vision) 파싱으로 확장 가능합니다.
