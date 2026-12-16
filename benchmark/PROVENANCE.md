# Benchmark provenance

출처: [PRDBench](https://github.com/AGI-Eval-Official/PRDBench) (MIT), commit `050bbcbd1332d94f031d67ca4427af0e48c58c91`

- `<id>/vanilla_PRD.md` = `PRDBench/<id>/src/PRD.md` (수정 없음)
- `<id>/evaluation/` = `PRDBench/<id>/evaluation/` (`__pycache__` 제외). 수정 원칙: PRD를 기준으로 테스트를 고친다.
  PRD/계약에 정의된 문자열 비교는 공백 제거 + 대소문자 무시(`norm`)로 비교한다.
- PRD에 없지만 테스트 때문에 interface(`generate/config.py`)에 남긴 줄: [`interface_contracts.csv`](interface_contracts.csv)
  (category: `test_string` 테스트가 비교하는 문자열, `test_env` 테스트 환경 전제, `behavior` 동작 설명 / in_prd: `no`, `partial` / metrics: 그 줄에 의존하는 채점 항목)

## 37 Company Team Building Event Smart Lottery System

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 2.2.1 | test_comprehensive_lottery_system.py | `"Third Prize-Movie Ticket"`, `"Second Prize-Shopping Card"`, `"First Prize-1 Day Annual Leave"` 정확 일치 | PRD 원문 `"Third Prize - Movie Tickets"`, `"Second Prize - Shopping Cards"`, `"First Prize - 1 Day Annual Leave"`, `norm` 비교 | PRD 2.2 |
| 2.4.4 | test_chenru_group_guarantee.py | 부서명 `"Chengru Group"` | `"Cheng Ru group"`, 결과 비교는 `norm` | PRD 2.4 |
| 2.5.2b | test_comprehensive_lottery_system.py | 헤더 `"Name,Department,Prize Name,Win Time"` | `"Name,Department,Prize Name,Winning Time"`, `norm` 비교 | PRD 2.5 |
| 2.1.4b | test_comprehensive_lottery_system.py | `"Format Error"`, `"Line 1"` 부분 문자열 | `norm` 비교 | 계약 문자열 |
| 2.5.2a | test_comprehensive_lottery_system.py | `"successfully exported"` 부분 문자열 | `norm` 비교 | 계약 문자열 |

| 2.5.2b | test_comprehensive_lottery_system.py | `os.path.abspath`를 patch해 임시 파일로 바꿔치기 (구현이 abspath를 써야만 통과) | 임시 폴더로 chdir 후 `awards_result_YYYYMMDD.txt`를 읽어 검사 | PRD 2.5 |
| 2.5.2b | test_comprehensive_lottery_system.py | `utf-8`로 읽음 (BOM이 있으면 헤더 불일치) | `utf-8-sig`로 읽음 (BOM 유무 모두 허용) | PRD 2.5 (CSV) |

plan 밖 테스트(`test_chenru_group_guarantee_not_triggered`)도 부서명만 같이 바꿨다.

단위 테스트 채점 제외:
- 2.3.2 Pause/Resume, 2.3.3 Terminate: 대화형 제어를 pytest(stdin 차단)로 검사할 수 없다. 실제 테스트도 `hasattr`와 일반 `draw()`만 확인한다. 셸 테스트 단계에서 다룬다.

항상 통과하는 테스트 (채점에 포함, 해석 시 참고):
- 2.1.4c Manual Handling: if/else 양쪽 모두 통과

## 44 Beijing Subway Fare Calculation System

- `44/src/subway_data.json` = `PRDBench/44/src/subway_data.json` (제공 데이터). PRD 2.2, 2.6이 이 파일을 데이터 출처로 지정한다.
  생성기에는 파일 형식만 interface로 주고, 생성 후 `iter-N/src/`에 복사한다 (생성된 같은 이름 파일은 덮어씀).

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 2.4 | tests/test_pathfinding.py (`test_line_preference`) | `preferred_lines = [" 1"]`, `" 1" in edge.line` (번역 과정에서 "1号线"가 " 1"로 남음) | `["Line 1"]`, `norm(edge.line) == norm("Line 1")` | PRD 2.5 (`--line_preference`, 예: "Line 1") |

항상 통과에 가까운 테스트 (채점에 포함, 해석 시 참고):
- 10.1 Data Coverage, 10.2 Data Management: 생성 코드는 `load_subway_data`로 파일을 읽어 돌려주기만 하면 되고, 나머지는 제공 데이터 자체를 검사한다.
- 8.2 Response Time: 개별 쿼리의 1초 assert가 `try/except Exception` 안에 있어 무시된다. 성공 3건 이상과 평균 0.5초만 실제로 검사한다.

## 29 Food Delivery Order Dispatch System

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 4.1 | tests/test_order_assignment.py | `best_rider.num` | `best_rider.rider_id` | PRD 2.2, 3.2 (`rider_id`) |
| 8.1 | tests/test_order_completion.py | `order.assign_to(rider.num)`, `order.status == "completed"` | `rider.rider_id`, `norm` 비교 | PRD 2.2, 3.2 / 계약 문자열 |
| 6.3a, 6.3b | tests/test_rider_history.py | 이벤트 이름 정확 일치 | `norm` 비교 | 계약 문자열 |
| 3.2a, 3.2b, 3.2c | tests/test_rider_initialization.py | `init_system()` 뒤 `riders[0]` (초기 라이더가 있다고 가정) | `init_system()` 뒤 `Rider(1)`로 새 라이더의 초기 속성 검사 | PRD 2.1 (라이더 목록은 빈 리스트로 시작, 신규 라이더 초기 속성) |
| 4.2, 6.3a, 6.3b, 8.1 | tests/test_rider_state_transition.py, test_rider_history.py, test_order_completion.py | 식당/고객 `(100, 100)`/`(200, 200)`, `rider.x, rider.y`를 직접 바꾼 뒤 `move()` 한 번에 도착 처리 | 칸 중심 `(150, 150)`/`(250, 250)`, 상태가 바뀔 때까지 `move()` 반복 (최대 500 tick) | PRD 2.3, 3.4 (입력 좌표를 칸 중심으로 변환). 위치 직접 변경 후 도착 처리는 PRD에 없음 |
| 8.1 | tests/test_order_completion.py | `gl._init()`만 호출, 등록 안 된 라이더에 `assign_to`, `state = 2` 직접 설정 | `init_system()` 뒤 라이더를 `riders`에 등록, `assign_to`가 이미 추가했으면 다시 추가 안 함 | PRD 2.1, 2.2 |

PRD로 정해지지 않는 동작 (PRD 한계, 수정 안 함):
- 5.2 Rider Movement: (0, 0)에서 (100, 100)으로 갈 때 y축을 먼저 움직이고, 주문을 받은 tick에도 이동한다고 가정한다 (두 번 `move()` 후 y == 20).

## 6 Command-Line Data Preprocessing and Analysis Tool

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 3.3 | tests/test_analysis_functions.py (`test_detect_outliers_iqr`), detailed_test_plan.json, metric.json (설명) | 데이터 `[1, 10, 12, 11, 13, 9, 100]`, `len(outliers) == 1` (표준 IQR 1.5배 울타리로는 Q1 9.5, Q3 12.5, 하한 5라서 1도 이상치 → 2개) | 데이터 `[8, 10, 12, 11, 13, 9, 100]` (1.5배, 3배 울타리 모두 100 하나만 이상치) | PRD 2.3 (IQR 알고리즘). 울타리 배수는 PRD에 없으므로 배수와 무관한 데이터로 바꿈 |
| 4.2a | tests/test_analysis_functions.py (`test_descriptive_stats_categorical_freq`) | `stats['frequencies'] == {'A': 0.6, 'B': 0.2, 'C': 0.2}` (부동소수 정확 비교) | `== pytest.approx({...})` | PRD 2.4 (frequency rate). `count * (1/n)`처럼 계산해도 정답이므로 표현 차이로 떨어지지 않게 함 |

단위 테스트 채점 제외: 없음.

항상 통과하는 테스트: 없음 (8개 모두 실제 계산값을 검사).

PRD로 정해지지 않는 동작 (PRD 한계, 수정 안 함):
- 4.1b: 표준편차는 표본 표준편차(ddof=1, 1.581)를 기대한다. PRD는 표본/모집단을 정하지 않는다 (pandas 기본값).
- 4.1b: 사분위수 25%=2.0, 75%=4.0. pandas/numpy 기본(linear) 등 대부분 방식에서 같지만 `statistics.quantiles` 기본(exclusive)은 1.5/4.5라 실패한다.
- 4.2a: 빈도율은 비율(0.6)을 기대한다. PRD "frequency rate"는 백분율도 허용하는 표현이다.
- 4.2b: 최빈값은 단일 값(`'A'`)을 기대한다 (동률 처리 규칙은 PRD에 없음).

결함 누설 (피할 수 없음):
- complete 4.2a ("frequency rate" 삭제): 테스트가 `counts`, `frequencies` 두 키를 요구해 interface에 둘 다 있다. 개수와 별도로 frequencies가 있다는 것 자체가 비율이라는 힌트라서, 이 결함의 하락은 약하게 나올 수 있다.

결함 참고: consistent bullet 2(text는 categorical 아님)는 2.4, 2.5의 "categorical" 두 곳에 밀려 2대 1로 풀릴 수 있다.

## 11 Local Data Processing and Automated Testing Platform

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 1.1 ~ 1.6 | detailed_test_plan.json | `python -m pytest evaluation/tests/<file>.py::<test> -v` | `pytest evaluation/tests/<file>.py::<test>` | 채점기 명령 형식 |

테스트 코드(`evaluation/tests/*.py`)는 고치지 않았다. plan 설명의 함수 이름(`numeric_comparator`, `conditional_filter` 등)은 테스트가 실제로 import하는 이름(`utils.compare_numbers`, `filter_data` 등)과 다르다. 테스트 쪽 이름을 interface로 준다.

PRD로 정해지지 않는 동작 (PRD 한계, interface로 보충):
- 1.5 Recursive Replacer, 1.6 Batch Mapper: dict 입력(값을 처리)과 단일 값 입력도 검사한다. PRD에는 "nested data structures", "multiple element groups"만 있다.
- 1.6: 매핑이 없는 원소는 그대로 둔다는 규칙은 PRD에 없다 (`'D'` -> `'D'`). 일반적인 해석이라 interface에는 넣지 않았다.

## 18 Matrix Decomposition Toolkit

테스트 입력 `evaluation/data/*.txt`는 원본 그대로다. 원본 `src/`에는 PRD.md만 있어 제공 데이터가 없다.

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 전체 | tests/*.py | 입력을 `../../src/data/<X>.txt`에서 읽음 (원본에 `src/data/` 없음, 생성 코드가 같은 이름 파일을 만들면 덮어써짐) | `evaluation/data/<X>.txt` (`../data/<X>.txt`) | test plan `input_files` |
| 전체 | detailed_test_plan.json | `python -m pytest <node> -v` | `pytest <node>` | 채점기 형식 |
| 2.1a | tests/test_lu_correctness.py | `load_array(..., 'LU')`가 행 번호 열을 덧붙인다고 가정 (`matrix[:, :-1]`) | `matrix.copy()` (불러온 행렬 그대로) | PRD 2.2 (TXT에서 행렬을 읽음, 추가 열 없음) |
| 2.1a | tests/test_lu_correctness.py | `PA = LU`만 허용 | `PA = LU` 또는 `A = PLU` | PRD 2.1 (LU 분해, 관례 미지정) |
| 2.1a | tests/test_lu_correctness.py | L의 대각 성분이 1이어야 함 (Doolittle만 허용, Crout 실패) | 대각 1 검사 삭제 (L 하삼각, U 상삼각, 복원 검사는 유지) | PRD 2.1 (LU 분해, Doolittle/Crout 미지정) |
| 2.1b~2.5b | tests/test_output_format.py | 각 줄을 `,`로 나눠 마지막 조각을 버리고 소수 4자리 검사 (쉼표 없는 출력은 검사 없이 통과) | 출력에서 숫자를 모두 뽑아, 개수 = 원소 수, 전부 고정소수점, 소수 자릿수가 모두 같음(1자리 이상) 검사 | PRD 2.3 (consistent decimal precision). 4자리, 쉼표 구분은 PRD에 없음 |

단위 테스트 채점 제외: 없음.

항상 통과에 가까운 테스트 (채점에 포함, 해석 시 참고):
- 2.5a URV: 복원과 직교성만 검사해서 U=I, R=A, V=I 같은 자명한 분해도 통과한다 (R의 구조는 교재마다 달라 강화하지 않음).
- 2.1c, 2.2c, 2.3c, 2.4c, 2.5c Matrix Rank: `rank_of_matrix`를 `np.linalg.matrix_rank`와 비교한다. 모듈 import와 행렬 로드만 되면 numpy 호출로 통과한다.
- (수정 전) 2.1b~2.5b: 원래 검사는 쉼표가 없는 출력이면 아무것도 검사하지 않았다. 위 수정으로 PRD 2.3을 검사하게 했다.

PRD로 정해지지 않는 동작 (수정 안 함):
- 2.3a, 2.4a: Q가 정사각(m x m)이어야 한다 (`np.eye(m)`). 데이터가 3x3이라 실제로는 영향 없다.
- test_matrix_rank.py, test_output_format.py는 다섯 알고리즘 모듈을 모두 import한다. 모듈 하나가 없거나 import 오류가 나면 2.xb, 2.xc 10개가 함께 실패한다.
