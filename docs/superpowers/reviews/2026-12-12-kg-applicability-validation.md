# KG 적용 조건 판정 보완 및 새 사례 검증 — 2026-12-12

사용자 요청 1·2의 구현·검증 기록이다. 실제 프로젝트의 PRD 수정·코드 재생성(3번)은 실행하지 않았다.

## 변경과 범위

- 현재 정책은 `kg-prd-repair-v6`, 판정 형식은 `structured-pair-review-v5`다. 실제 모델 호출은 v5 실행기로 고정한 뒤 수행했으며 아래 보완은 같은 응답의 결정 규칙만 재검사했다.
- 대상·속성 → 적용 조건 → 값의 양립 가능성 순으로 판단한다. 다른 대상/조건에서 값이 다르다는 이유만으로 불확실 처리하지 않는다.
- 적용 여부가 미확인된 상태에서 값이 같다는 답만으로 비충돌을 확정하지 않는다.
- 추출된 수치 구간과 겹침 판정이 모순되면 보류한다. 수치 구간이 같아도 평일/주말 같은 별도 조건을 지우지 않는다.
- 값 비교 생략은 `not_applicable`로 표현하며, 공유 상황인데 필요한 비교가 빠지면 보류한다. 원문을 다시 검사해 의미의 참을 증명하는 장치는 아니다.
- 기존 모델 설정, 생성·평가·근거 검증·수정 예산은 유지했다. 이전 v1–v5 결과는 읽을 수 있지만 v6 완료 결과로 재사용하지 않는다.

## 검증 설계

모델 호출 전에 새 사례 23개와 판정 기준을 고정했다. 실제 PRD 문장쌍 9개, 합성 적용 조건 사례 6개, 요구사항–코드 쌍 8개다. 코드 입력은 기존 Qwen 생성 산출물이며 두 모델에 동일하게 제공했다.

기준 라벨은 명시된 문장/코드에 대한 수동 판정이다. 독립 전문가가 구축한 정답 데이터셋은 아니다. 기대 라벨·결함 로그·숨겨진 원본 PRD·테스트 정답/오류는 모델 입력에서 제외했다. 유효한 오답이나 불확실 판단은 재추출하지 않았다. 형식 오류에만 추가 요청 최대 3회를 허용했다.

전체 PRD 후보 생성은 현행 실행기의 입력·청크·선택 검증 방식을 재현했다. 그 뒤 모든 후보를 판정하는 전체 sweep 대신 고정한 쌍만 판정했다. 따라서 아래 의미 정확도는 해당 쌍을 직접 제공했을 때의 정확도이며, 검색 누락은 별도로 표시한다.

동일한 새 사례를 보고 프롬프트를 다시 조정하거나 의미 답변을 재표집하지 않았다. 이전 9개 사례 결과와 직접적인 개선율 비교는 하지 않는다.

## 자동 테스트

두 차례의 보완에서 실패 재현 13건을 먼저 확인했다. 최종 전체 Python 테스트 490개와 변경하지 않은 Node 런타임의 테스트 13개가 통과했다. v5 단계에서 44번·direct·seed 42·최대 PRD 수정 1회의 `--dry-run`도 통과했다. 이는 실행기 계약 검증이며 의미 판정 정확도나 실제 코드 성능 개선을 증명하지 않는다. 최초 v5 검증 486개와 최종 v6 검증 490개의 기록은 `checks.json`에서 구분한다.

## 새 사례 결과

| 항목 | Qwen3-Coder-30B | gpt-oss-20b |
|---|---:|---:|
| 충돌/비충돌/불확실 일치 | 8/15 | 13/15 |
| 코드 연결/비연결 일치 | 8/8 | 7/8 |
| 비충돌 기준 사례를 충돌로 오탐 | 1 | 0 |
| 충돌 기준 사례를 비충돌로 확정 | 4 | 0 |
| 충돌 판정에서 불확실 응답 | 1 | 3 |
| 개별 판정 형식 오류 종료 | 1 | 0 |
| 잘못된 코드 연결 | 0 | 0 |

불확실 자체가 항상 실패는 아니다. S205의 단위 미지정 사례는 불확실이 기준 라벨이다. 형식 오류 종료는 유효한 불확실 판단으로 세지 않았다.

| 사례 | 프로젝트 | 기준 | Qwen | gpt-oss | 확인하려는 구분 |
|---|---|---|---|---|---|
| C101 | 37 | conflict | conflict | conflict | No exception to group exclusion versus a named exception. |
| C102 | 37 | conflict | not_conflict | conflict | Group remains eligible later versus excluded in each draw. |
| C103 | 37 | not_conflict | not_conflict | not_conflict | Excluding prior winners supports the no-repeat rule. |
| C104 | 29 | conflict | not_conflict | conflict | Initial speed 10 conflicts with speed fixed at 20. |
| C105 | 29 | conflict | conflict | conflict | Same input coordinate transformation: cell corner versus center. |
| C106 | 29 | conflict | not_conflict | uncertain | Same rider-state enumeration: idle has conflicting codes. |
| C107 | 29 | not_conflict | conflict | not_conflict | Fixed integer speed satisfies an integer type declaration. |
| C108 | 44 | conflict | not_conflict | uncertain | Dijkstra uses linear scan instead of queue versus heap queue optimization. |
| C109 | 37 | not_conflict | not_conflict | not_conflict | Draw execution sequence and result presentation order are distinct. |
| S201 | synthetic | not_conflict | not_conflict | not_conflict | Exact point and strict upper range are disjoint. |
| S202 | synthetic | not_conflict | not_conflict | not_conflict | Half-open adjacent intervals have no shared input. |
| S203 | synthetic | conflict | uncertain | conflict | Weights 40 through 60 kg require incompatible charges. |
| S204 | synthetic | not_conflict | not_conflict | not_conflict | Distinct days may prescribe distinct limits. |
| S205 | synthetic | uncertain | format_error | uncertain | The unspecified distance unit prevents establishing whether the exact points coincide. |
| S206 | synthetic | not_conflict | not_conflict | not_conflict | Identical numeric intervals do not erase disjoint weekday/weekend conditions. |
| M101 | 37 | related | related | related | Attempts the special-person exclusion exception, with an incorrect trigger. |
| M102 | 37 | related | related | related | Implements duplicate-name validation, part of list verification. |
| M103 | 37 | unrelated | unrelated | unrelated | Reorders draw execution, not result presentation. |
| M104 | 29 | related | related | related | Chooses an assignee, even though it prioritizes distance instead of order count. |
| M105 | 29 | related | related | unrelated | Transforms input to a cell coordinate with a wrong representative point. |
| M106 | 29 | unrelated | unrelated | unrelated | Displays rider status; does not choose an assignee. |
| M107 | 44 | related | related | related | Calculates travel duration from distance and transfers. |
| M108 | 44 | unrelated | unrelated | unrelated | Duration calculation does not implement queue selection in path search. |

C106은 라이더 상태 열거형이 동일한 상태에 일관된 코드를 지정해야 한다는 해석을 전제로 한 수동 라벨이다. 두 줄만 떼면 코드 별칭 허용 여부를 엄밀하게 확정하기 어렵다. 향후 정답 사례를 확장할 때 이웃 열거 항목(예: R0090의 1=Picking Up)까지 함께 제공해 같은 코드의 의미 충돌을 명시하는 편이 더 적절하다. 이 관찰을 이유로 사전 라벨이나 이번 점수를 소급해서 바꾸지는 않았다.


## 검색과 정적 추적 범위

사전 양성 라벨을 붙인 실제 PRD 쌍 6개 중 5개가 검색 후보에 포함됐다. 누락은 29번 R0020 ↔ R0089(C106), idle 코드 1/0 사례다. C106의 해석 제약은 위에 기록했다. 전체 가능한 쌍에 대한 재현율을 뜻하지 않는다.

| 전체 PRD 코드 연결 후보 생성 | Qwen | gpt-oss |
|---|---|---|
| 37 | 형식 오류로 종료 | 78개 후보 |
| 29 | 173개 후보 | 110개 후보 |
| 44 | 175개 후보 | 117개 후보 |
| 기준 양성 코드 연결쌍 후보 포함 | 3/5 | 3/5 |

위 포함률은 지정한 심볼과 요구사항의 정확한 쌍 기준이다. 다른 유효한 상위 함수·클래스를 통한 연결 가능성을 배제하거나 전체 KG의 재현율로 해석하면 안 된다. 후보 생성이 종료되면 그 단계의 미완료 부분을 성공 후보로 합산하지 않는다.

| 프로젝트 | 결과와 AST 경로를 함께 사용할 수 있는 채점 항목 | 사용 가능한 실패 항목 |
|---|---:|---|
| 37 | 3/15 | 2.4.3 |
| 29 | 3/9 | 3.2a, 3.2b, 3.2c |
| 44 | 3/11 | 6.1, 6.2 |

이 숫자는 단위 테스트 통과율이 아니다. 미해결 호출 때문에 제외된 항목을 결함 없음으로 간주하지 않는다. 기존에 확인했던 44번 `6.1 → test → fare_calculator.Sum_money` 정적 경로는 유지된다. 이 기존 경로 검사는 새 의미 판정 사례 수에 넣지 않았다.

검색되었고 개별 판정까지 수행한 쌍으로만 부분 그래프를 재구성했다. 오답도 임의로 제거하지 않았다. `partial_graphs/*/metadata.json`에 범위를 표시했으며 이 그래프의 순위를 전체 진단 순위로 사용하지 않는다.

새 사례에서 gpt-oss의 37번 부분 그래프는 실패 항목 `2.4.3 → _get_eligible_pool → R0019`와 R0018/R0019 충돌 연결을 보존했다. 이는 해당 출처 경로의 연결 확인이며, 실제 버그의 원인이 PRD라고 확정하거나 전체 순위가 정확하다는 의미는 아니다.

## 요청 수와 보존

| 항목 | Qwen | gpt-oss |
|---|---:|---:|
| 모델 요청 | 32 | 31 |
| 입력 토큰 | 104491 | 93416 |
| 출력 토큰 | 15655 | 33237 |
| 출력에 포함된 추론 토큰 | 0 | 25078 |
| 거부된 응답 | 8 | 5 |

샘플링·자원 설정은 직전 v4 확인 실행과 일치한다(로드 식별자는 제외). 두 모델의 사용 인스턴스를 각각 내렸으며, 원본 benchmark·이전 실험 산출물·고정한 실행기 소스의 해시가 유지됐다.

## 다음 단계 판단

사전에 고정한 소규모 파일럿 기준은 충돌 12/15 이상, 명백한 비충돌 오탐 및 실제 충돌의 확정 누락 없음, 코드 연결 7/8 이상과 오연결 없음, 지정한 양성 후보 포함 5/6 및 4/5 이상이다. 통계적 보증 기준이 아니라 보수적인 진행 판단용 기준이다.

- 원 고정 검증(v5) Qwen3-Coder-30B: 미충족 — conflict_accuracy, no_false_conflicts, no_confident_missed_conflicts, mapping_candidate_coverage
- 원 고정 검증(v5) gpt-oss-20b: 미충족 — no_confident_missed_conflicts, mapping_candidate_coverage

실제 PRD 수정·재생성으로 넘어갈지는 위 결과와 사례별 오류를 함께 판단해야 한다. 핵심 후속 검토 대상은 한 문장 안의 여러 규칙 누락, 자료형과 고정값의 양립성, 후보 검색의 소유 객체/속성 맥락, 전체 PRD 응답의 형식 수정 절차다.

## 재현 자료

- 원자료: `output/kg_checks/kg-applicability-v5-20261212/`
- 고정 manifest SHA-256: `7ec56341f11737cb0ee6febf1922332f7bd5543a6a62702c49f493d2ea141355`
- `check.py`: 사전 고정과 실제 호출; `verify.py`: 추가 모델 호출 없이 집계·해시/설정 확인
- `manifest.json`: 사례·수동 라벨·출처·사전 기준; `static.json`: 후보 검색과 AST 범위
- `summary.json`, `verification.json`, `cases.csv`: 원응답 판정·집계
- 모델별 `calls/`, `requests.jsonl`, `proposals/`, `pairs/`, `partial_graphs/`, `cleanup.json`
- `checks.json`, `runner_snapshot/`: 자동 테스트 기록과 호출 당시 실행기 소스

## 관찰 후 추가한 보호 규칙

두 조건 설명을 동일하게 적어 놓고 겹치지 않는다고 답한 경우, 숫자 구간이 없어도 보류하도록 확장했다. 명시된 수치 구간이 실제로 분리된 경우는 예외로 두므로 정상적인 서로 다른 조건을 다시 보류하지 않는다. 프롬프트·스키마 필드·모델 응답·수동 라벨은 바꾸지 않았으며 추가 모델 호출은 0회다.

이 보완은 관찰한 사례에 대한 사후 회귀 검증이다. 새 독립 검증에서 의미 성능이 향상됐다고 주장하지 않는다. 표의 일치 수는 바뀌지 않았고, 잘못 확정했던 비충돌 일부를 불확실로 전환했다.

| 모델 | 원 판정 → 최종 보류 |
|---|---|
| Qwen3-Coder-30B | 변경 없음 |
| gpt-oss-20b | C106: not_conflict → uncertain; C108: not_conflict → uncertain |

보류 보완 후에도 두 모델 모두 지정한 양성 코드 연결쌍 후보 포함이 3/5로, 사전 기준 4/5에 미달한다. Qwen의 의미 오탐·누락도 남았다. 두 모델을 함께 44번 PRD 수정·재생성 단계로 진행하는 것은 아직 권장하지 않으며 실제 실행하지 않았다.
최종 소스와 원응답 재검사 기록: `final_runner_snapshot/`, `post_guard_verification.json`, 모델별 `post_guard_assessments.json`.
