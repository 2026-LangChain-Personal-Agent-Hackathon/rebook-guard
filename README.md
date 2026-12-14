# 🛡️ RebookGuard — 항공권·숙소 무료취소 갈아타기 퍼스널 AI 에이전트

> **2026 LangChain Personal Agent Hackathon** 출품작  
> *"내가 매번 묻지 않아도 가격 역전을 알아차리고, 취소 수수료와 내 선호를 따져 진짜 이득일 때만 갈아타기 실행을 준비하는 퍼스널 에이전트"*

## 핵심 기능
- **읽기 기반 판단 (`LangChain Deep Agents`)**: 기존 예약서(`bookings.json`), 사용자 선호(`user_profile.json`), 과거 이력(`decision_history.json`)을 조회해 실제 순이익 계산
- **원칙적 침묵 (Silence by Default)**: 취소 수수료 역전(손해), 최소 순이익 미달, 중복/기거절 특가에는 개입하지 않고 로그만 기록
- **개인화 반영**: `최소 순이익 기준` 등 프로필 설정을 바꾸면 동일 이벤트에 대한 개입 여부가 즉시 달라짐
- **Human-in-the-loop 승인 통제**: 외부 영향 행동(기존 예약 취소 메일 발송·장부 변경)은 반드시 사용자 승인 후 실행하며, 거절 시 중단 및 사유 기록
- **추적성**: LangSmith Trace + 로컬 `logs/traces/` JSON 실행 기록 저장

## 빠른 실행 방법
```bash
# 1. 가상환경 활성화 및 의존성 설치
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 환경변수 설정 (.env)
cp .env.example .env
# .env 파일에 GOOGLE_API_KEY (무료 Gemini API) 및 LANGSMITH_API_KEY 입력

# 3. Streamlit 대시보드 실행
streamlit run app.py
```
*(참고: `GOOGLE_API_KEY`가 없어도 로컬 시뮬레이션 모드로 5가지 시나리오 전체를 즉시 체험할 수 있습니다.)*
