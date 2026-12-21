# 📘 RebookGuard 초기 프로토타입(v1) 개발 기록 아카이브

> [!NOTE]
> 이 문서는 초기 프로토타입(v1, Streamlit 기반) 개발 과정 기록입니다.
> 현재 최종 제출 아키텍처(React + FastAPI + LangChain Deep Agents 네이티브 4종)는 [README.md](../README.md) 및 [작품 설명서](SUBMISSION_GUIDE.md)를 기준으로 확인해 주세요.

---

## 1. 프로젝트 개요
- **목표**: 2026 LangChain Personal Agent Hackathon 출품작 — *"내가 매번 묻지 않아도 가격 역전을 알아차리고, 취소 수수료와 내 선호를 따져 진짜 이득일 때만 갈아타기 실행을 준비하는 퍼스널 AI 에이전트"*
- **저장소**: `https://github.com/2026-LangChain-Personal-Agent-Hackathon/rebook-guard`
- **핵심 철학**: **“새 이득이 없으면 조용히 있는다 (Silence by Default)”** + **“외부 실행은 반드시 사용자 승인 후 (Human-in-the-loop)”**

---

## 2. 전체 연결 구조 (무엇이 어떻게 연결되어 있는가)

```mermaid
flowchart LR
    subgraph External["외부 서비스 (실제 연동)"]
        GMAIL_IN["Gmail 받은편지함\n(IMAP: 아고다/구글플라이트/스카이스캐너)"]
        GEMINI["Google Gemini API\n(gemini-3.5-flash-lite)"]
        GMAIL_OUT["Gmail 발송\n(SMTP: 알림 카드 & 취소 요청)"]
        GH_ACT["GitHub Actions\n(1시간 주기 24/7 Cron)"]
    end

    subgraph App["RebookGuard (Python)"]
        EMAIL_SVC["services/email_service.py\nHTML 파싱 · URL 추출 · 메일 발송"]
        PARSER["agent/booking_parser.py\n예약 확인서 AI 파싱"]
        CORE["agent/core.py + tools.py\nLangChain Deep Agent 판단"]
        BOOKING["services/mock_booking.py\n장부 · 이력 · 트레이스 저장"]
        GH_SVC["services/github_actions.py\nActions 원격 ON/OFF API"]
        UI["app.py (Streamlit)\n대시보드 · 주기 설정 · 승인/거절"]
        WATCHER["watcher.py\n헤드리스 / --once 워처"]
    end

    GMAIL_IN --> EMAIL_SVC
    EMAIL_SVC --> PARSER --> BOOKING
    EMAIL_SVC --> CORE
    CORE <--> GEMINI
    CORE --> BOOKING
    CORE --> GMAIL_OUT
    UI --> CORE
    UI --> BOOKING
    UI --> GH_SVC <--> GH_ACT
    GH_ACT --> WATCHER --> EMAIL_SVC
```

---

## 3. 모듈별 구현 상세 (뭘 어떻게 연결했는지)

### ① LangChain Deep Agents 코어 (`agent/core.py`, `agent/tools.py`, `agent/prompts.py`)
- **연결**: `deepagents.create_deep_agent()` + `ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")`
- **도구 4종**:
  1. `read_bookings`: `data/bookings.json`에서 확정 예약, 결제액, 무료취소 마감일, 취소 수수료 조회
  2. `read_user_profile`: `data/user_profile.json`에서 최소 순이익 기준(`min_net_gain_krw`), 경유/조식/지역 선호 조회
  3. `read_decision_history`: `data/decision_history.json`에서 기승인/기거절 중복 여부 확인
  4. `calculate_switch_net_gain`: `기존 가격 - 신규 특가 - 현재 취소 수수료 = 순이익` 계산
- **안전장치**:
  - Gemini 무료 티어 속도 제한(`429 RESOURCE_EXHAUSTED`, 15 RPM) 발생 시 **7초 대기 후 최대 2회 자동 재시도**, 그래도 실패하면 로컬 시뮬레이션(`dry_run_fallback`)으로 안전 폴백.
  - 모든 실행 결과와 도구 호출 이력은 `logs/traces/<event_id>_<timestamp>.json`에 자동 저장.

### ② 예약 확인서 AI 자동 파서 (`agent/booking_parser.py`)
- **연결**: Gmail IMAP 또는 사용자 붙여넣기 텍스트 → Gemini API → `data/bookings.json` 자동 등록
- **실전 튜닝 포인트**: 실제 아고다 원본 HTML 메일(128KB)로 테스트하면서 발견한 **"예약 요금의 67% 취소 수수료"**를 정확히 `round(total_price * 0.67)` 정수로 계산하도록 프롬프트를 보강했고, 숙소 고객센터 이메일(예: `support@hotel-example.com`)과 **원본 이메일(`raw_email`)**까지 함께 장부에 보관합니다.

### ③ 실제 Gmail 양방향 연동 (`services/email_service.py`)
- **연결**: Python 내장 `imaplib`(수신) + `smtplib`(발송) + **Google 앱 비밀번호(16자리)**
- **수신 (IMAP)**:
  - `fetch_gmail_booking_confirmations()`: `예약 확정`, `예약 확인`, `e-ticket` 등의 메일을 찾아 자동 등록용으로 추출.
  - `fetch_gmail_price_alerts()`: `agoda`, `trip.com`, `skyscanner`, `google flights`, `가격`, `특가` 키워드 메일을 찾아 **HTML 태그 제거 + 실제 OTA 예약 링크(URL) 자동 추출**.
  - **무한 루프 방지**: RebookGuard가 스스로 보낸 `[RebookGuard 알림]`, `[예약 취소 요청]` 메일은 수신 필터에서 제외.
- **발송 (SMTP)**:
  - `send_real_email()`: 승인 시 실제 취소 요청 메일 발송 (`CANCEL_RECIPIENT_EMAIL` 설정 시 테스트용으로 본인 메일로 안전 발송).
  - `send_proactive_alert_email()`: 갈아타기 이득(`PROPOSE_SWITCH`) 포착 시 PC·모바일 모두 보기 편한 **`max-width: 560px` HTML 카드형 이메일** 발송 *(침묵 시에는 절대 발송 안 함)*.

### ④ 3가지 자동 감시 실행 방식 (`app.py`, `watcher.py`, `.github/workflows/auto-watch.yml`)
1. **Streamlit 대시보드 (`app.py`)**:
   - `@st.fragment(run_every=watch_interval)`로 브라우저가 켜져 있는 동안 **15초 / 1분 / 5분 / 15분** 주기로 새 예약 확인서 자동 등록 + 새 가격 알림 자동 판단.
   - `📑 내 예약 장부`(원본 이메일 보기 포함), `➕ 예약 자동 등록`, `🕒 판단·승인 이력`, `🔄 데모 데이터 초기화`, `누적 확보 순이익` 지표 제공.
2. **백그라운드 워처 (`watcher.py`)**:
   - 브라우저 없이 터미널에서 상시 실행(`python watcher.py --interval 300`) 또는 1회 실행(`python watcher.py --once`).
3. **24시간 무료 클라우드 감시 (GitHub Actions + `services/github_actions.py`)**:
   - `.github/workflows/auto-watch.yml`이 **1시간마다(`0 * * * *`)** `python watcher.py --once`를 실행하므로 **PC를 꺼도 24시간 감시**.
   - 실행 후 `data/bookings.json`이나 `data/decision_history.json`에 변경이 생기면 **RebookGuard Bot이 자동으로 저장소에 커밋·푸시(Auto-sync)**하여 수동 `git push` 없이도 새 예약과 중복 방지 이력이 유지됨.
   - `services/github_actions.py`가 GitHub REST API(`/actions/workflows/auto-watch.yml/enable|disable`)를 호출해 **Streamlit 사이드바 토글 1번으로 원격 ON/OFF** 가능.

---

## 4. 개발 타임라인 & 실전 테스트로 잡아낸 버그들

| 단계 | 구현 내용 | 실전 테스트에서 발견 & 해결한 이슈 |
| :---: | :--- | :--- |
| **1** | 프로젝트 구조, 샘플 데이터, 시나리오 5종, Deep Agent MVP | `silenced` 이력이 중복 체크에 걸려 개인화 반전이 막히던 버그 → 기승인/기거절만 중복 처리하도록 수정 |
| **2** | Live Gemini API 연동 | `gemini-2.5-flash` 404 → `gemini-3.5-flash-lite`로 교체 / 무료 티어 15 RPM `429` → 7초 대기 자동 재시도 추가 |
| **3** | Streamlit UI 정리 & 데모 초기화 버튼 | 상단 `누적 확보 순이익` 제목 클리핑 → `padding-top: 3.2rem` 조정 / 승인·거절 시 `st.rerun()` 즉시 갱신 |
| **4** | 실제 Gmail SMTP 발송 & IMAP 수신 + 능동 자동 감시 | 자기 알림 메일 무한 루프 방지 필터 추가 / PC에서 평문 메일이 너무 넓어 보이던 문제 → `560px` HTML 카드 이메일로 업그레이드 |
| **5** | 실제 아고다 원본 HTML 메일(128KB) 테스트 | `67%` 퍼센트 취소 수수료가 `0원`으로 파싱되던 문제 → 비율 계산 규칙 추가로 정확히 `254,292원` 추출 |
| **6** | 예약 확인서 자동 감지 등록 + 24시간 GitHub Actions | PC 꺼도 1시간마다 자동 감시 + Fine-grained PAT로 Streamlit에서 1클릭 ON/OFF 구현 |

---

## 5. 환경변수(`.env`) 및 GitHub Secrets 연결표

| 변수명 | 용도 | 로컬 `.env` | GitHub Secrets |
| :--- | :--- | :---: | :---: |
| `GOOGLE_API_KEY` | Gemini API 호출 (무료 티어) | 필수 | 필수 |
| `GEMINI_MODEL` | 모델명 (`gemini-3.5-flash-lite`) | 선택 | 워크플로우 내장 |
| `GMAIL_USER` | Gmail IMAP/SMTP 계정 | 선택(실연동) | 필수 |
| `GMAIL_APP_PASSWORD` | Google 16자리 앱 비밀번호 | 선택(실연동) | 필수 |
| `CANCEL_RECIPIENT_EMAIL` | 테스트 시 취소 메일 수신처(본인 메일) | 선택 | 필수 |
| `GITHUB_TOKEN` | Streamlit에서 24시간 클라우드 감시 ON/OFF | 선택 | 불필요 |
