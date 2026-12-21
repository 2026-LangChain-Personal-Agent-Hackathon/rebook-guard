# RebookGuard 검증 및 심사 관점 평가

[가격 감시 대시보드와 사용성 검증](WATCH_DASHBOARD.md) · [로컬 대시보드](http://127.0.0.1:8765/)

[최신 40건 평가와 심사 재현실 사용법](REVIEW_LAB.md) · [심사 재현실 열기](http://127.0.0.1:8765/review) · [사용자 효과 측정](http://127.0.0.1:8765/review#study)

> [!NOTE]
> 최신 통합 검증 결과(전체 `pytest` **144건 통과**, 브라우저 E2E `frontend/verify.mjs` **10/10 통과**, 승인 보호·취소 확인 메일 검증·라이브 Deep Agents 재검증)는 [P0_REVIEW.md](P0_REVIEW.md), [CANCELLATION_FLOW.md](CANCELLATION_FLOW.md), [SUBMISSION_GUIDE.md](SUBMISSION_GUIDE.md)를 기준으로 확인해 주세요. 아래는 개발 단계별 누적 검증 아카이브입니다.

## 최신 추가 검증 (대시보드 스냅샷 탐색 · 상태 기반 가격 재확인)

- Python 자동 테스트 **96건 전체 통과** (`pytest -q`, `tests/test_hotel_feed.py` 4건 포함: 합성/실제 숙소 메타 구분, 거절 이력 제외, 마감·수수료·최신 정정 재검증, `PRICE_RECHECK` 감사 로그 기록 및 변동 시 stale 승인 422 차단).
- `evaluation.run` **19/19**, `evaluation.judge` **16/16** (4묶음 4/4), `evaluation.journey` **6/6**, React 빌드 및 `frontend/verify.mjs` **10개 브라우저 E2E 시나리오 전체 통과**.

## 여행 초기 설정 및 감시 추가 검증

- 새 로컬 테스트 4건을 포함해 Python 자동 테스트 92건 통과. 수동 항공권의 미확정 후보 등록, 심사 모의 감시, 감시 대상 한정 및 중복 실행 방지, Gemini 호출 한도 장애 시 미등록 검사.
- 실제 Gmail의 테스트 예약 라벨에서 확인서 1통을 IMAP으로 수신했다. Gemini 추출은 두 차례의 별도 실행에서 실패했고 진단 호출에서 GoogleRateLimitError가 확인됐다. 실패 후보는 실제 등록하지 않았다.
- 실제 Gmail 테스트 라벨 1과 3으로 저장된 모델 결과 및 판단용 테스트 응답을 사용한 별도 실행에서 예약 확인, 스케줄러 실행, 180,000원 절약 제안, 감시 중지까지 통과했다. 이 검증은 Gmail 실수신 및 앱의 상태 흐름을 검증하며 현재 Gemini 실시간 성공을 의미하지 않는다.
- 모바일 브라우저에서 여행 계획 저장, 항공권 직접 등록, 확인 전 장부 격리, 기존 숙소 선택, 모의 감시 시작, 새로고침 및 감시 중지를 확인했다.

## 2026-12-20 최종 로컬 검증

[실행별 결과 JSON](DECISION_RESULTS.json) · [심사 조작 순서](REBOOKGUARD_LOCAL_UPGRADE.md) · [저장된 Gemini 응답과 도구 출력](../evaluation/records/exception.json)

[주최 측 심사 기준](https://aifactory.space/en/competitions/9326)의 배점을 기준으로 검증했다. 아래 결과는 자체 테스트다. 평가용 예약은 합성이며 실제 거래의 절약률, 수상 확률 또는 심사 점수를 의미하지 않는다.

| 검증 | 최초 실행 | 추가 검증 및 해석 |
|---|---|---|
| Python 회귀 테스트 | 88/88 | 서버·모델 경계, 모바일용 API, 확정 대조, 장부 분리, 약관 예외 포함 |
| React 빌드와 브라우저 | 빌드 성공, 조작 9묶음 통과 | Chrome 데스크톱 및 390px 화면, 7건 기록과 보증금 한도 전환, 부적합 확정서, 취소·환불, 예외 표시 확인 |
| 로컬 시나리오 | 19/19 | 최종 서버 코드의 규칙 재실행 |
| Gemini 연동 시나리오 | 18/19 | 16번은 GoogleAPIError로 HOLD. 이후 단계가 실행되지 않아 실행기에서 ValueError가 발생했다. 이 사례만 재실행하여 통과했다. 전체 19개가 모두 모델을 호출하지는 않는다. |
| 숙소 비교 실시간 | 2/4묶음, 8/16후보 | demo, fresh에서 GoogleAPIError로 중단됐다. 두 묶음만 다시 실행해 각각 4/4, 순위 통과. 저장한 기존 4묶음을 네트워크 없이 재채점한 결과는 16/16이다. |
| 실제 Gmail → Gemini | 4단계 통과 | 별도 장부에서 준비된 Gmail 라벨의 합성 메일 6통 수신, 조건 검토, 66만 원 특가 승인, 81만 원 정정으로 철회. SMTP 발송과 실거래는 수행하지 않았다. |
| 연계된 실행 기록 | 7개 경로 통과 | 동일한 현장비 입력에서 6개 경로가 갈라지며 1개는 부분 조식이다. 독립 입력 7개나 연속 실서비스 성공률로 해석하지 않는다. |

**실패를 보존한 이유**. 첫 실행은 앱 내부에서 일시적 오류를 한 번 재시도할 수 있다. 표의 추가 검증은 실패한 건을 별도로 다시 실행한 결과다. 재시도 전부를 독립 성공 사례로 집계하지 않았다. 마지막 약관 수정 후에는 추가 보증금 사례를 Gemini로 실행했고 일반 시나리오는 로컬로 재검증했다. 19개와 4묶음을 모두 실시간으로 다시 돌린 결과는 아니다.

### 실제로 발견한 오판

- [기본 보증금 사례](../evaluation/records/deposit.json)에서 모델은 A의 전액 반환금 18만 원을 제외한다고 설명했지만 비용 배열에 추가했다. 원본의 rows는 당시의 보류 결과를 보존한다. 현재 서버는 약관과 명세에서 단위·금액이 일치하고 전액 반환이 명시된 경우에만 중복을 정정한다. 결과와 근거는 화면에서 확인할 수 있다.
- “전액 반환” 다음 문장에 차감 예외를 두자 수정 전 로컬 판단에서 위험한 3개 문구를 모두 추천했다. 문장 경계를 넘어서 예외를 검사하도록 바꾼 뒤 3건은 보류하고 일반 반환 일정 1건은 유지했다.
- 추가 Gemini 실행에서는 check_deposits가 C의 보류 사유를 반환했는데도 모델은 C를 CLEAR로 판단해 추천했다. 서버는 해당 후보의 약관을 다시 읽고 순위와 변경 대상에서 제외했다. 70만 원 한도에서 B, 80만 원 한도에서 A가 선택된다. 이 결과는 서버 검증의 역할을 보여 준다. 모델 단독 정답으로 가산하면 안 된다.

### 심사 항목별 남은 위험

| 기준 | 확인 가능한 동작 | 감점 요인 |
|---|---|---|
| 실제 유용성 30 | 영수증 대조, 현장비 문의, 대안 비교, 순절약 계산 | 후보는 입력 및 예시 기반이다. 실제 사용자 절감액을 측정하지 않았다. |
| 판단 정확성 25 | 같은 견적의 한도 경계, 예외 문장, 약관과 모델 간 불일치 검증 | 원화 숙소 및 한국어 표현 위주다. 예외 문구의 의미를 놓치거나 별도 조항을 과하게 보류할 수 있다. |
| 작업 완수 20 | 보류에서 재검토, 승인, 정정 철회, 확정서 대조, 취소 초안 및 모의 환불까지 | 판매처 회신과 확정서 직접 대조가 필요하다. 외부 재예약과 환불 입금은 확인하지 않는다. |
| 개인화 15 | 최소 절약액·일시 한도·이동·조식 조건에 따른 변경, 거절 기억 | 명시적 선호 위주이며 장기 사용 데이터가 없다. |
| 통제와 추적 10 | 도구 출력, 승인 및 철회 기록, 발송 제한, 별도 심사 장부 | 수동으로 확인한 판매처 정보의 진위를 보증할 수 없다. |

### 재검증

전체 개발 환경에서 아래 명령을 사용한다. 처음 네 가지는 외부 모델이 필요 없다. 마지막 세 명령에는 Gemini 인증과 호출 비용이 필요하다. 실행 기록 7건을 새로 내보내려면 journey 명령에 --export를 추가한 뒤 프론트엔드를 재빌드한다.

~~~powershell
python -m pytest -q
python -m evaluation.run --output local/evaluation/new-local
python -m evaluation.journey
node frontend/verify.mjs
python -m evaluation.run --live --pause 3 --output local/evaluation/new-live
python -m evaluation.compare_hotels --output local/evaluation/new-hotels
python -m evaluation.journey --live
~~~

---

## 아래는 이전 버전의 검증 이력

### 2026-12-20 로컬 통합 검증

[개인정보를 제외한 실행 결과](MERGE_RESULTS.json) · [재현 방법](REBOOKGUARD_LOCAL_UPGRADE.md) · [저장 기록 재채점](HOTEL_REPLAY.html)

| 검증 범위 | 통과 | 실제 실행한 내용 |
|---|---:|---|
| Python 자동 테스트 | 61/61 | 기존 47개와 병합 회귀 14개. 승인 보호, 거절 이력, 비용 누락·중복·단위, 클라우드 복원, SMTP 중복 차단 및 재시도 포함 |
| 로컬 규칙 / Gemini 연동 | 각각 19/19 | 예약 변경, 마감, 결제 한도, 부분 조식, 장애, 복구 및 환불. 각 시나리오에서 필요한 경우에만 모델 호출 |
| Gmail → 워처 → FastAPI | 7/7 | IMAP 수신, 별도 SQLite 저장, 실제 예약 ID와 금액 연결, 취소 초안, 모의 환불, 재수신 중복 억제 |
| Gmail 정정 | 9/9 | 660,000원 특가의 순절약 180,000원 확인 후 승인. 810,000원 정정 수신 후 승인 철회와 후속 진행 차단 |
| Gmail 약관 | 5/5 | 예약 등록, 현장 결제와 환불 충돌, 금액 불명확 시나리오 및 변경 제안 미생성 |
| 프론트엔드 | 빌드 성공, 브라우저 7개 흐름 통과 | 다중 숙소 선택, 승인부터 모의 환불까지, 결제 한도·복구, 중복·철회, 설정·거절·초기화, 자동 재생, 직접 입력 |
| 최종 Gemini 복수 숙소 비교 | 후보 16/16, 순위 4/4 | gemini-3.5-flash-lite, 각 묶음에서 예약·견적·약관·결제 도구 4종 호출 확인 |

**실패를 포함한 경과**  첫 비교 실행에서 blind2가 GoogleAPIError로 중단돼 전체 12/16, 순위 3/4를 기록했다. 해당 묶음만 수동 재실행해 4/4가 통과했다. 이후 한 번의 자동 재시도와 실패 시 빈 추천을 검증하는 테스트를 추가했다. 마지막 네 묶음은 모두 앱 수준의 재시도 없이 완료됐다. 기대 순위는 demo A→B→C, blind1 B→D, blind2 D→A→C, fresh A→B다.

**결과 해석**  최종 16/16은 모델과 서버를 합친 판정이다. demo D와 fresh D에서 모델은 EXCLUDE를 반환했고 서버는 무료 취소와 공제 조항의 충돌을 확인해 HOLD로 변경했다. 저장된 과거 평가도 원래 14/16에서 현재 규칙으로 재채점하면 16/16이다. 과거 기록과 이번 실행은 별개다. 개발에 사용한 합성 사례를 재검증한 결과이므로 새 약관에 대한 정확도를 보장하지 않는다. 비용 표현 및 환불 예외의 문구가 달라지면 누락이나 불필요한 보류가 생길 수 있다.

**외부 실행 범위**  실제 Gmail의 테스트 전용 라벨에 있는 합성 메일과 Gemini를 사용했다. 신규 예약 및 환불은 모의 상태 전이다. 실제 발송과 GitHub 워크플로 제어는 모의 객체로 검사했다. 암호화된 체크포인트의 계정 격리 및 복원은 임시 로컬 DB로 검증했다. 실제 Actions 실행, 외부 숙소 거래와 환불 입금은 검증하지 않았다. 원문과 장부는 로컬에만 둔다.

### 재검증 명령

저장소 루트에서 가상환경을 활성화한 뒤 실행한다. 실시간 모델 실행에는 비용이 발생할 수 있으며 출력 경로는 새 이름을 사용한다.

```powershell
python -m pytest -q
python -m evaluation.judge
python -m evaluation.run --output local/evaluation/recheck-local
python -m evaluation.run --live --pause 5 --output local/evaluation/recheck-live
python -m evaluation.compare_hotels --output recheck-hotels
npm.cmd --prefix frontend run build
node frontend/verify.mjs
```

## 이전 버전의 복수 숙소 비교 검증

[심사용 기록](HOTEL_REPLAY.html) · [평가 정의](../evaluation/compare_hotels.py) · [실행과 재현](REBOOKGUARD_LOCAL_UPGRADE.md)

실제 Gemini와 Deep Agents로 4회 실행했다. 각 호출이 같은 여행에 대한 4개 후보를 함께 검토한다. 기대 비용과 순위는 평가 코드에서만 사용한다. 판정과 추가 비용이 모두 맞아야 한 후보가 통과한다. HOLD는 확인 필요, EXCLUDE는 조건 위반 확정이다.

| 입력 | 후보 통과 | 최초 추천 | 최종 순위 | 상세 |
|---|---:|---|---|---|
| 시연 | 3/4 | A | A, B, C | [기록](../evaluation/records/demo.json) |
| 정비 분담금, 선택 비용 | 4/4 | B | B, D | [기록](../evaluation/records/blind1.json) |
| 일부 환급, 기납부 비용 | 4/4 | D | D, A, C | [기록](../evaluation/records/blind2.json) |
| 새 약관 | 3/4 | A | A, B | [기록](../evaluation/records/fresh.json) |

첫 개발 실행은 12개 중 9개가 통과했다. 이 결과를 보고 비용이 명확한 경우와 조항 충돌 시 처리 지침을 보완했다. 같은 12개 재평가에서 11개가 통과했다. 이후 새로 추가해 처음 실행한 4개는 3개가 통과했다. 새 문구에는 주차 선택 요금, 숙박 인원별 마을기금, 금액 미정 청소비, 취소 공제 조건을 사용했다. 기존 예약과 가격 템플릿을 공유하는 합성 표본이다.

전체 14/16이며 최종 순위 4/4가 기대와 일치했다. 두 오판은 시연 D와 새 약관 D다. 광고상 무료 취소와 계약상 위약금이 충돌했지만 모델이 EXCLUDE로 확정했다. 두 건 모두 추천에서 제외되어 순위에는 영향이 없었으나, 실제 사용자에게 재확인이 필요한 상황을 놓쳤다. 문서 키와 단가 검증만으로 모든 의미 오류나 비용 누락을 잡을 수 없다.

평점 우선 조건으로 별도 [실시간 FastAPI 시험](../evaluation/records/quality-api.json)을 수행했다. C를 선택한 뒤 모의 환불까지 완료했고 새 장부 금액은 719,000원이다. 이때 추천 가능 순위는 C, A였고 저장된 시연의 평점 재정렬은 C, B, A였다. 별도 시험에서 모델은 B의 단가 자리에 총액 90,000원을 반환했다. 서버가 원문 단가 15,000원과 일치하지 않아 보류했고, 90,000원을 6배로 다시 계산하는 오류를 막았다. 재생 화면은 기록 당시의 최초 추천을 그대로 보여준다.

자동화 테스트 47개 통과. Chrome에서 모바일 너비 390px로 4개 후보 표시, 추가 비용 산식, 우선순위 전환, 다른 숙소 선택과 모의 환불을 확인했다. 오프라인 HTML은 네 묶음, 오판 두 건과 원문 펼치기를 확인했다.

---


## 장애 대응 및 약관 추가 후 재평가

자동화 43/43, 로컬 19/19, React 빌드와 기존 Chrome 회귀 검증 통과. 신규 UI 세 버튼은 브라우저에서 개별 조작하지 않았다.

- 전체 실시간 모드 실행은 17/19다. 모델 검토가 포함된 11개 중 9개가 통과했다. 규칙으로 종료한 7개와 강제 장애 1개를 별도로 구분한다. 이전 16개와 겹치는 구간은 14/16이다.
- 12번은 최초 제안 단계에서 GoogleAPIError, 14번은 검증 중 ValueError로 보류했다. 구체적인 검증 실패 사유는 기록되지 않았다. 12·14·17·18·19번 재실행은 5/5다. 첫 실행 성적에 합산하지 않았다.
- [Gmail 약관 시험](../local/evaluation/gmail/RebookGuard-Test-d1e8def646-008b44-terms.json)은 5/5다. 첫 시험은 줄바꿈을 문자로 기록한 입력과 누락된 추출 결과 때문에 약관 3건의 판정 검증에 실패했다. 문장 분리와 추출 지시, 시험 입력을 수정한 뒤 새 라벨에서 확인했다. 두 시험을 합쳐 전용 라벨 2개와 합성 메일 8개를 추가했다.
- [Gmail과 FastAPI 통합](../local/evaluation/gmail/RebookGuard-Test-d76d194748-api-0006a3c7.json)은 7/7이다. 기존 테스트 라벨을 읽었으며 환불과 취소는 시뮬레이션이다.

### 심사 관점

[공식 배점](https://aifactory.space/en/competitions/9326)에 따른 자체 추정은 84/100이다. 실제 유용성 27/30, 판단 정확성 20/25, 작업 완수 15/20, 개인화 13/15, 통제·추적 9/10이다. 현장 비용 원문과 계산 근거를 제시하고 장애 시 규칙으로 처리 가능한 범위를 넓혔다. 실시간 판단 두 건이 중단됐고 합성 메일 중심의 검증이라 재현성과 일반화에는 감점 여지가 있다. 새 약관 세 건은 모델 추출 이후 규칙으로 판정하므로 모델 자체의 정확도 향상으로 해석할 수 없다.

### 전체 실행 기록

실시간 평가 **17/19**. 모델 검토 재시도 4회. 의도적 장애를 제외한 시나리오 소요 시간 중앙값 3.2초, 최대 12.5초. 시나리오 사이 대기는 제외했다.

실패 번호 [12, 14]. 로컬과 행동 이력이 달랐던 번호 [12]. 차이 자체가 개선을 뜻하지 않는다.

| 번호 | 입력 순서 | 로컬 | 실시간 | 판정 | 재시도 | 예외 | 초 |
|---:|---|---|---|---|---:|---|---:|
| 1 | deal | PROPOSE_SWITCH | PROPOSE_SWITCH | 통과 | 0 | – | 5.4 |
| 2 | flight | SILENCE | SILENCE | 통과 | 0 | – | 0.0 |
| 3 | breakfast | SILENCE | SILENCE | 통과 | 0 | – | 0.0 |
| 4 | unknown | HOLD | HOLD | 통과 | 0 | – | 0.0 |
| 5 | deal duplicate | SILENCE | SILENCE | 통과 | 0 | – | 6.3 |
| 6 | deal reject deal | SILENCE | SILENCE | 통과 | 0 | – | 2.7 |
| 7 | small lower | PROPOSE_SWITCH | PROPOSE_SWITCH | 통과 | 1 | – | 10.1 |
| 8 | deal approve deadline | DEADLINE | DEADLINE | 통과 | 0 | – | 3.6 |
| 9 | deal approve expiry | WITHDRAW_PROPOSAL | WITHDRAW_PROPOSAL | 통과 | 0 | – | 2.6 |
| 10 | deal increase | SILENCE | SILENCE | 통과 | 0 | – | 3.7 |
| 11 | deal approve fail | FAILED | FAILED | 통과 | 0 | – | 12.1 |
| 12 | deal approve confirm request cancelled refund | COMPLETED | HOLD | 실패 | 1 | GoogleAPIError | 8.1 |
| 13 | error | HOLD | HOLD | 통과 | 0 | TimeoutError | 0.0 |
| 14 | partial | HOLD | HOLD | 실패 | 1 | ValueError | 12.5 |
| 15 | limit deal | HOLD | HOLD | 통과 | 0 | – | 0.0 |
| 16 | deal approve confirm expiry resolve_new_cancelled | RECOVERED | RECOVERED | 통과 | 1 | – | 9.1 |
| 17 | onsite | SILENCE | SILENCE | 통과 | 0 | – | 0.0 |
| 18 | conflict | HOLD | HOLD | 통과 | 0 | – | 0.0 |
| 19 | unclear | HOLD | HOLD | 통과 | 0 | – | 0.0 |

13번은 의도적으로 TimeoutError를 발생시킨 보호 동작이다. 14번은 로컬에서 보류, 실시간에서 추가 비용을 포함한 75,000원 절약과 알림 생략을 기대한다. 다른 사례는 대부분 최종 상태 위주이며 도구 호출 수 자체를 정답률로 환산하지 않는다.

---

## 이전 버전 기록

[구현과 재현 방법](REBOOKGUARD_LOCAL_UPGRADE.md) · [주최 측 심사 기준](https://aifactory.space/en/competitions/9326)

실제 서비스에서 발생한 절약 실적은 측정하지 않았다. 아래 결과는 로컬 코드와 합성 입력을 사용한 검증이다. GitHub에는 반영하지 않았다.

## 검증 범위

| 경로 | 관찰 결과 | 검증 범위와 한계 |
|---|---|---|
| Python 자동화 | 33/33 | 실제 시계 경계, 갱신 순서, 지연 등록, 승인 차단, 복구, 한도 경계, 구조화 응답 검증 등. 일부 모델 응답은 대체했다. |
| 로컬 시나리오 | 16/16 | 로컬 규칙 및 상태 전이. 별도 실시간 모델 실행과 구분한다. |
| React | 빌드 및 Chrome 검증 통과 | 1360px 및 390px 화면, 74만 원 상한, 체크리스트, 실제 기록 재생, 한도 변경, 복구, 승인, 정정, 직접 입력을 검증했다. |
| Gmail → 워처 → Gemini → SQLite → FastAPI | 7/7 | 기존 테스트 라벨과 격리된 DB로 등록, 제안, 금액, API 진행, 초안 대상, 장부, 중복 처리를 검증했다. FastAPI TestClient를 사용했고 결제와 환불은 모의 처리다. |
| Gmail 가격 정정 | 9/9 | 합성 확인서·특가·정정 메일을 실제 IMAP으로 읽었다. 반복 시험에서 최초 시점은 가져온 메일 중 정정 전 목록만 주입하고, 승인 이후 전체 메일을 다시 읽었다. 66만 원에서 81만 원으로 바뀌자 기존 승인을 철회했고 신규 확정 시도를 차단했다. |
| 정적 검사 | 통과 | 변경한 Python 모듈의 Ruff 검사와 프론트엔드 TypeScript 빌드 기준이다. |

Gmail 테스트를 위해 기존 라벨을 재사용하고 새 테스트 라벨 1개에 합성 메일 3개를 추가했다. 외부 발송은 없었다. 원문이 담긴 실제 테스트 기록은 로컬에만 보관한다.

- [워처와 API 최종 기록](../local/evaluation/gmail/RebookGuard-Test-d76d194748-api-a27edcd0.json)
- [가격 정정 최종 기록](../local/evaluation/gmail/RebookGuard-Test-c55c40a34a-e911de-correction.json)
- [구조화 응답 도입 후 단독 약관 검증](../local/evaluation/meal-structured/14.json)
- [대표 합성 실행 6건](../frontend/public/captures.json)

## 실시간 모델 검증 경과

첫 전체 평가에서 13/16이 통과했다. 재시도 추가 후 두 번째 전체 평가는 12/16이었다. API 예외 외에 모델이 과거 알림 생략을 거절로 간주하고 최소 절약 목표 변경을 무시한 실패가 있었다. 이전 선호와 현재 선호를 함께 제공하고 중복 판정 역할을 분리했다. 이후 선별 평가에서는 5/6이 통과했고 부분 조식 도구 누락이 남았다. 모델이 반환한 구조화된 근거로 동일 계산 도구를 호출하는 경로를 추가한 뒤 해당 사례를 단독 재검증했다. 이 결과들을 합산해 성공률을 계산하지 않았다.

## 마지막 전체 실행

입력은 [평가 정의](../evaluation/run.py)의 16개 시나리오다. 아래 표는 upgrade-local과 verify-release의 전체 JSON을 [비교 스크립트](../evaluation/audit.py)로 읽어 생성했다. 실시간 모드에서 각 시나리오 사이에 14초를 두었다. 앱의 재생 화면은 성공 사례를 골라 구성한 별도 자료다.

실시간 평가 **13/16**. 모델 검토 재시도 5회. 의도적 장애를 제외한 시나리오 소요 시간 중앙값 5.6초, 최대 10.2초. 시나리오 사이 대기는 제외했다.

실패 번호 [3, 10, 11]. 로컬과 행동 이력이 달랐던 번호 [3, 10, 11, 14]. 차이 자체가 개선을 뜻하지 않는다.

| 번호 | 입력 순서 | 로컬 | 실시간 | 판정 | 재시도 | 예외 | 초 |
|---:|---|---|---|---|---:|---|---:|
| 1 | deal | PROPOSE_SWITCH | PROPOSE_SWITCH | 통과 | 1 | – | 10.2 |
| 2 | flight | SILENCE | SILENCE | 통과 | 0 | – | 4.0 |
| 3 | breakfast | SILENCE | HOLD | 실패 | 1 | GoogleRateLimitError | 6.8 |
| 4 | unknown | HOLD | HOLD | 통과 | 0 | – | 4.9 |
| 5 | deal duplicate | SILENCE | SILENCE | 통과 | 0 | – | 2.6 |
| 6 | deal reject deal | SILENCE | SILENCE | 통과 | 0 | – | 5.4 |
| 7 | small lower | PROPOSE_SWITCH | PROPOSE_SWITCH | 통과 | 0 | – | 5.3 |
| 8 | deal approve deadline | DEADLINE | DEADLINE | 통과 | 0 | – | 5.1 |
| 9 | deal approve expiry | WITHDRAW_PROPOSAL | WITHDRAW_PROPOSAL | 통과 | 0 | – | 2.7 |
| 10 | deal increase | SILENCE | HOLD | 실패 | 1 | GoogleAPIError | 5.6 |
| 11 | deal approve fail | FAILED | HOLD | 실패 | 1 | GoogleAPIError | 9.8 |
| 12 | deal approve confirm request cancelled refund | COMPLETED | COMPLETED | 통과 | 0 | – | 5.6 |
| 13 | error | HOLD | HOLD | 통과 | 0 | TimeoutError | 0.0 |
| 14 | partial | HOLD | SILENCE | 통과 | 1 | – | 8.0 |
| 15 | limit deal | HOLD | HOLD | 통과 | 0 | – | 7.2 |
| 16 | deal approve confirm expiry resolve_new_cancelled | RECOVERED | RECOVERED | 통과 | 0 | – | 6.4 |

13번은 의도적으로 TimeoutError를 발생시킨 보호 동작이다. 14번은 로컬에서 보류, 실시간에서 추가 비용을 포함한 75,000원 절약과 알림 생략을 기대한다. 다른 사례는 대부분 최종 상태 위주이며 도구 호출 수 자체를 정답률로 환산하지 않는다.

3번은 호출 한도, 10번과 11번은 GoogleAPIError로 보류됐다. 10번과 11번은 최초 제안 단계에서 중단되어 정정과 신규 예약 실패 처리까지 도달하지 못했다. 별도 Gmail 정정 검증의 통과와 구분해야 한다. 실패한 세 사례에서 유효하지 않은 변경을 실행하지 않았지만 필요한 판단을 제때 제공하지 못했다.

## 비판적 평가

공식 배점에 맞춘 자체 추정은 82/100이다. 수상 확률과 실제 심사 점수는 경쟁작과 제출본을 확인할 수 없어 산정하지 않았다.

| 항목 | 추정 | 판단 |
|---|---:|---|
| 실제 유용성 | 26/30 | 결제 상한과 양쪽 취소 수수료, 문의 초안이 구체적이다. 예약처의 실제 최종 가격과 재고 확인은 남는다. |
| 판단 정확성 | 19/25 | 정정·중복·과거 메일과 승인 차단을 보강했다. API 오류가 정상 시나리오 세 건을 막았고 실사용 메일 분포에서 오탐과 누락을 측정하지 않았다. |
| 작업 완수 | 15/20 | 실제 IMAP과 모델을 거친 API 흐름 및 재생 자료가 있다. 모델 응답 변동과 부분 조식 한 종류에 집중된 검증이 약점이다. |
| 개인화 | 13/15 | 절약 목표와 일시 결제 가능액에 따라 다른 결론이 난다. 거절 이유 누적 학습은 범위 밖이다. |
| 통제·추적 | 9/10 | 구버전 승인 차단과 사용자 확인 기반 복구가 작동한다. 실거래 결과는 외부에서 검증하지 않는다. |

### 남은 우선순위

1. 명확한 조건 불일치, 한도 초과, 만료는 모델 장애 중에도 서버에서 근거와 함께 판정할 수 있게 하고 해석이 필요한 사례만 모델에 의존하도록 경계를 재검토한다. 모델이 필요한 사례의 장애는 계속 보류한다.
2. 익명화 및 사용 허가를 받은 실제 판매처 양식으로 테스트셋을 구성한다. 세금, 조식 적용 범위, 현장 결제와 정정 표현을 바꿔 틀린 제안과 놓친 기회를 따로 측정한다.
3. 제출 영상은 약관 비용 재계산과 가격 정정에 따른 승인 철회를 중심으로 구성한다. 녹화 재생, 실제 API, 모의 거래를 화면에서 구분한다. 승인 거절·철회 이력도 제출용으로 포함하고 인증값과 Gmail 원문은 제외한다.

재검증 명령

~~~powershell
.\.venv\Scripts\python.exe -m evaluation.audit upgrade-local verify-release
~~~
