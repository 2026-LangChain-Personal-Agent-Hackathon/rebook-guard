# RebookGuard 검증 및 심사 관점 평가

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
