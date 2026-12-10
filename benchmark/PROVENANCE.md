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

## 4 Satellite Store Business Planning and Forecasting System

- `4/src/data/template.csv` = `PRDBench/4/src/data/template.csv` (제공 데이터). PRD 2.1이 이 파일을 CSV 가져오기 템플릿으로 지정한다.
  생성 후 `iter-N/src/data/`에 복사한다 (생성된 같은 이름 파일은 덮어씀).

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 2.4.3a | detailed_test_plan.json, tests/test_analysis.py | `python evaluation/run_report_generation_test.py` (`src/data/projects/MyFirstStore.json`이 없으면 메시지만 찍고 종료 코드 0. 결과와 상관없이 항상 0으로 끝남) | pytest `test_md_report_file_generation` 추가: 기본 프로젝트로 예측·분석·민감도 분석 후 `generate_md_report`가 돌려준 경로에 비어 있지 않은 `.md` 파일이 있는지 검사 | PRD 2.4 (Markdown 보고서 내보내기). 스크립트형을 pytest로 변환 |
| 2.4.3b | tests/test_analysis.py (`test_md_report_content_proxy`) | 검사 대상인 `generate_md_report` 자체를 mock하고, mock 호출 여부와 테스트가 넘긴 인자만 확인 (자기 검사) | mock 제거. 실제로 보고서를 만든 뒤 내용에 `<project.name>_break_even_chart.png`가 들어 있는지 검사 | PRD 2.4 (보고서에 break-even analysis chart 포함) |

`run_report_generation_test.py`는 파일만 남기고 채점에 쓰지 않는다.

단위 테스트 채점 제외:
- 0.3.1 Unit Testing: `pytest evaluation/tests/` 전체 실행이라 다른 항목과 겹치고, placeholder 테스트도 포함한다.
- 2.2.1 Subsidy Parameter, 2.2.2 Category Impact Factor: 테스트 본문이 `pass`인 placeholder다 (모듈 import만 되면 통과).

항상 통과하는 테스트 (채점에 포함, 해석 시 참고):
- 2.1.4a CSV Template Provision: 제공 데이터 `src/data/template.csv`의 헤더만 검사한다. 생성 후 원본으로 덮어쓰므로 생성 코드와 상관없이 통과한다 (pandas 필요).

PRD로 정해지지 않는 동작 (interface로 고정):
- 2.4.1: 회수 불가(순이익 ≤ 0)일 때 `payback_period_months`가 None이면 실패한다. 테스트 기본 프로젝트는 순이익이 음수가 될 수 있다. interface에 "no value is None"으로 넣었다.
- 2.3.2: 차트 경로(`evaluation/<name>_break_even_chart.png`)와, 차트를 `generate_md_report`가 만든다는 점은 PRD에 없다.

결함 측정 한계 (interface 누설, 해석 시 참고):
- 2.4.3b (unambiguous, complete edit 16): interface가 generate_md_report가 break-even 차트를 쓴다고 알려 주고 PRD 2.3에도 손익분기 시각화가 남아 있어, 보고서에 차트를 넣지 않는 쪽으로 가기 어렵다. 이 두 결함의 2.4.3b는 사실상 측정되지 않는다. consistent("text and tables only")는 측정된다.
- 2.4.2 (complete): "sensitivity rankings"가 남아 있어 내림차순 정렬이 추론되기 쉽다. interface의 쌍 설명은 `impact` 대신 `float`로 바꿔 정렬 기준을 알려 주지 않게 했다.
- 결함에 민감한 채점 항목은 2.3.3, 2.4.2, 2.4.3b 셋뿐이다 (블라인드 코드를 결함대로 바꾸면 해당 항목만 떨어짐). 2.1.4a, 2.3.2, 2.4.1, 2.4.3a는 천장 항목이다.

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

## 7 Command Line Board Game Battle and Data Statistics System

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 2.2.2c | tests/test_all_features.py (`test_gomoku_duplicate_move`) | `if position:` 안에서만 assert (`_parse_position("H8")`이 None이면 그냥 통과) | `position is not None` assert 뒤 검사 | PRD 2.3 (좌표 입력 "A10" 형식) |
| 2.3.2c | tests/test_all_features.py (`test_xiangqi_cannon_move`) | 적 기물 `'R'` (번역 잔재, 진영 규약 없음) | `'r'` (계약: 대문자 = 홍, 소문자 = 흑) | 계약 기물 코드 |
| 2.3.3 | tests/test_all_features.py (`test_xiangqi_generals_facing`) | 장수 `'General'`, `'Commander'` (번역 잔재) | `'k'`, `'K'` | 계약 기물 코드 |
| 2.5.2, 2.5.3a, 2.5.3b | tests/test_all_features.py, detailed_test_plan.json | 세 항목이 `test_analytics_functions` 하나를 공유. 테스트가 직접 `games` 테이블에 SQL(`player1_id`, `finished`, `start_time` 컬럼)을 돌려 순위를 만들고 이름 존재만 확인. 승률은 검사 안 함 | 계획의 Act/Assert대로 `test_activity_ranking`(7일 내 A 3, B 2, C 1 → A>B>C, 8일 전 B-C 경기 3건은 창 밖), `test_win_rate_overall`(A 66.67%), `test_win_rate_by_game_type`(오목 50%, 상기 100%)로 나눔. `AnalyticsCenter` 호출, 승률은 백분율·비율 둘 다 허용 | PRD 2.6, 계획 2.5.2/2.5.3a/2.5.3b |
| 2.5.4 | tests/test_all_features.py (`test_heatmap_generation`) | `assert True` (검사 없음) | 첫 수 H8 오목 3판 + 첫 수 G7 1판, 4판 모두 6번째 수가 J10. `get_heatmap("gomoku")`에서 H8이 최다(3회)인지 검사 | PRD 2.6 ("Opening Heatmap"), 계획 2.5.4 |
| 2.5.3a, 2.5.3b | tests/test_all_features.py (`_is_rate`) | 백분율 `abs=0.1`, 비율 `abs=0.001` | 백분율 `abs=0.5`, 비율 `abs=0.005` | PRD는 승률의 척도와 정밀도를 정하지 않는다. `round(r, 2)` = 0.67이나 정수 백분율 67도 정답이다. 걸러야 할 오답(0.5, 1.0 등)은 허용 오차 밖이다 |
| 2.2.3 | tests/test_all_features.py (`test_gomoku_win_conditions`) | 다섯 줄 승리 사례만 있음 (항상 True를 반환해도 통과) | 가로 넷은 승리가 아니라는 반대 사례 추가 (`assert not game._check_win(5, 3)`) | PRD 2.2 (five-in-a-row endgame). 승리 조건을 흐리는 결함이 측정되도록 함 |

2.5.2, 2.5.3a, 2.5.3b, 2.5.4는 원 assert를 고친 것이 아니라 계획(detailed_test_plan.json)의 Act/Assert대로 새로 썼다. 2.5.4의 4번째 판과 J10 데이터는 "opening" 해석을 가르려고 추가했다.

단위 테스트 채점 제외:
- 2.5.4 Opening Heatmap: PRD는 "Opening Heatmap"이라는 이름만 있고 무엇을 세는지(첫 수 / 전체 수) 정하지 않는다. 원래 테스트는 `assert True`였고, 다시 쓴 테스트(첫 수만 셈)는 Haiku vanilla 3회 모두 전체 수를 세어 실패했다. 테스트 파일은 남겨 두고 채점에서 뺀다. consistent 결함의 bullet 21 edit은 번짐 측정용으로만 남는다.

PRD로 정해지지 않는 동작 (PRD 한계, 계약으로 고정):
- 상기 판 방향(0행 = 흑, 9행 = 홍)과 기물 코드. PRD에는 "standard initial layout"만 있다.
- 승률은 무승부 없이 승/전체 경기로 계산한다.
- 2.1.5: 계획은 "limit reached" 메시지도 요구하지만 테스트는 None 반환만 본다.

## 11 Local Data Processing and Automated Testing Platform

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 1.1 ~ 1.6 | detailed_test_plan.json | `python -m pytest evaluation/tests/<file>.py::<test> -v` | `pytest evaluation/tests/<file>.py::<test>` | 채점기 명령 형식 |

테스트 코드(`evaluation/tests/*.py`)는 고치지 않았다. plan 설명의 함수 이름(`numeric_comparator`, `conditional_filter` 등)은 테스트가 실제로 import하는 이름(`utils.compare_numbers`, `filter_data` 등)과 다르다. 테스트 쪽 이름을 interface로 준다.

PRD로 정해지지 않는 동작 (PRD 한계, interface로 보충):
- 1.5 Recursive Replacer, 1.6 Batch Mapper: dict 입력(값을 처리)과 단일 값 입력도 검사한다. PRD에는 "nested data structures", "multiple element groups"만 있다.
- 1.6: 매핑이 없는 원소는 그대로 둔다는 규칙은 PRD에 없다 (`'D'` -> `'D'`). 일반적인 해석이라 interface에는 넣지 않았다.

## 12 Retail Brand High-Value Store Operations Analytics

- 원본 `src/`에는 PRD.md만 있다 (제공 데이터 없음). 데이터는 생성 코드의 `DataGenerator`가 만든다.
- `detailed_test_plan.json`: unit_test 16개의 `test_command`를 `cd evaluation && python -m pytest tests/<file>::<node> -v` → `pytest evaluation/tests/<file>::<node>`로 바꿨다. 테스트는 `src` 경로를 테스트 파일 위치 기준(`../../src`)으로 잡으므로 과제 루트에서 실행해도 그대로 동작한다.

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 2.4.1b, 2.4.2a, 2.4.2b | tests/test_rfm_segmentation.py | 세그먼트 이름 `"Important Value Customer"`, `"Important Retained Customer"` (R=F=M=3 → `"Important Value Customer"`), 정확 일치 | PRD 원문 `"High-Value Customer"`, `"Important Retention Customer"`, 나머지 5개는 원래 이름, `norm` 비교 (공백 + 폭 없는 문자 U+200B~U+200D, U+FEFF 제거, 대소문자 무시) | PRD 2.4, 2.5 (예시 이름. PRD 2.4 원문에 U+200C가 섞여 있음) |
| 2.5.2b | tests/test_display_functionality.py | 같은 세그먼트 이름 집합, 정확 일치 | 위와 같은 이름 집합, `norm` 비교 | PRD 2.4 |
| 2.5.3a, 2.5.3b | tests/test_detail_links.py | 테스트가 링크를 직접 만들고(`apply(lambda x: f"repo://...")`) 그 결과를 검사 (구현을 호출하지 않아 import만 되면 항상 통과) | `generate_all_data(10, 100)` → `load_data` → `process_all()` 결과의 `detail_link`를 검사. 2.5.3a: 형식 정규식 `^repo://.+/detail\?store_id=[^&]+&date=YYYY-MM-DD$`와 store_id·date 포함, 2.5.3b: 각 행이 `repo://{git_repo}/detail?store_id={store_id}&date={trans_date:%Y-%m-%d}`와 정확히 같음 | PRD 2.5 (링크 형식), plan expected_output (YYYY-MM-DD) |
| 2.5.2b | tests/test_display_functionality.py | `groupby(['store_id','trans_date'])` 중복 0개 요구 | `groupby(['biz_id','trans_date','store_id'])` | PRD 2.2 (중복 키는 biz_id + trans_date + store_id). 같은 상점·날짜라도 biz_id가 다르면 PRD상 정상 행 |

plan 밖 테스트(`test_detail_link_with_special_characters` 등)는 그대로 두었다.

항상 통과하는 테스트 (채점에 포함, 해석 시 참고):
- 2.4.3 Quantity Proportion, 2.4.4 Amount Contribution: 테스트 안에서 groupby로 직접 계산하고 자기 결과를 검사한다. `DataProcessor()`, `DataDisplay()`가 import·생성되기만 하면 통과한다.

항상 통과에 가까운 테스트:
- 2.3.4b STL Result Validation: 매장별 한 행에 trend/seasonal/residual이 숫자이고 trend > 0인지만 본다. STL 자체는 검사하지 않는다 (statsmodels 없이 이동평균 분해로도 통과).
- 2.3.5 Value Tag Generation: `value_tag` 열이 있고 결측이 없는지만 본다.
- 2.1.3b biz_id Join: `git_repo` 열이 있고 일부가 채워졌는지, 같은 biz_id에 git_repo가 하나인지만 본다.
- 2.4.1b/2.4.2b, 2.4.2a: R/F/M 점수가 1~3인지, 이름이 8개 집합 안에 있는지, 3/3/3이면 `High-Value Customer`인지만 본다.

PRD로 정해지지 않는 동작 (interface로 고정):
- Recency 기준일: 테스트는 `datetime.now()` 기준 일수를 기대한다 (데이터의 최종일 기준이면 실패).
- Frequency/Monetary의 개월 수: `(마지막 - 첫 거래일).days / 30`, 최소 1 (달력 월 수로 세면 2.3.2 실패).
- 세그먼트 매핑: 3단계 점수를 8개 세그먼트로 나눌 때 점수 3만 high로 본다 (2점 이상을 high로 보면 동점이 많은 테스트 데이터에서 모두 High-Value가 되어 2.4.2a 실패). 임계값 계산 방식(3분위수 등)은 interface에 넣지 않는다.

결함 수정 (interface 누설): 개월 수 줄이 Frequency/Monetary의 월 단위를 다시 알려 주므로, 세 결함 PRD에서 그 단위를 건드리던 edit를 Recency 쪽으로 옮겼다 (target_metrics 2.3.1b). 비율 3/14 그대로.

생성기 의존 (해석 시 참고):
- 2.1.2b, 2.1.3b, 2.5.2a, 2.5.2b, 2.5.3a, 2.5.3b는 생성 코드 자신의 `DataGenerator`로 만든 데이터를 쓴다. 정제 규칙(PRD 2.2)은 생성기가 더러운 데이터를 만들 때만 2.5.2b에서 검사된다.
- 생성 코드가 statsmodels를 import하면 16개 항목이 모두 실패한다.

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

## 21 Cheng Qingdao District 1 Lottery System

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 2.3.2, 2.3.3, 2.4.1, 2.4.2, 2.4.3a | detailed_test_plan.json | `python -m pytest evaluation/tests/...::... -v` | `pytest evaluation/tests/...::...` | 채점기 형식 |
| 2.4.3a | detailed_test_plan.json (description) | `Lottery_Results_YYYYMMDD_HHMMSS.txt` | `LotteryResults_YYYYMMDD_HHMMSS.txt` | PRD 2.4 (테스트 코드는 원래 `LotteryResults_`) |
| 2.4.1 | tests/test_fairness_report.py (`test_statistical_tests`) | `"Z-Test"`, `"Chi-Square"`, `"p-value"` 대소문자 구분 일치 | `norm` 비교 | PRD 2.4 (`Z-test`, `Chi-square test`, `p-value`) |
| 2.4.1 | tests/test_fairness_report.py (`test_statistical_tests`) | `"Population score mean"` / `"score mean"` | `norm` 후 `(overall\|population\|score)(mean\|average)` | PRD 2.4 ("compared to the overall mean") |
| 2.4.1 | tests/test_fairness_report.py (`test_statistical_tests`) | `"Z statistic"` / `"Z-statistic"` 출력 요구 | 삭제 | PRD 2.4는 Z-test와 p-value 표시만 요구 (Z 통계량 표시는 PRD에 없음) |
| 2.4.2 | tests/test_fairness_report.py (`test_randomness_marking`) | 표식 `"meets randomness requirements"`, p ≤ 0.05이면 `"may indicate bias"` 요구. `"Z Statistic:"`(대문자 S)이 없으면 `"Fairness Report"` 존재만 확인. `p-value: <float>` 줄만 파싱하고 파싱 실패 줄은 건너뜀 | 두 시나리오: (a) 당첨자 평균 점수 = 전체 평균, 부서 비율 = 인원 비율 (Z, χ² 모두 p = 1) → `norm`으로 `"Statistically consistent with randomness"`가 있어야 함 (바로 앞에 "not"이 붙은 것은 제외). (b) 최고 점수 6명, 모두 부서 02 (Z p ≈ 0.003, χ² p ≈ 0.014) → 표식이 없어야 함. 사번을 부서 01/02로 나눔 (원래 20명 모두 부서 01이라 χ²가 정의되지 않음) | PRD 2.4 (p > 0.05이면 "Statistically consistent with randomness"로 표시. p ≤ 0.05의 표식은 PRD에 없음) |
| 2.4.3a | tests/test_file_operations.py (`test_filename_format`) | 테스트가 직접 `LotteryResults_<now>.txt` 이름을 만들어 `save_text_file`에 넘김 (프로그램과 무관하게 항상 통과) | `ResultDisplay.save_report(employees)`가 돌려준 경로로 파일 존재, 이름 형식, 시각(테스트 시작 ~ 저장 직후)을 검사. 반환 경로 파일은 teardown에서 삭제 | PRD 2.4 (파일 이름 형식). `save_report`는 interface |
| 2.4.1, 2.4.2 | tests/test_fairness_report.py (`norm`) | 공백만 제거하고 비교 | 공백과 하이픈을 제거하고 비교 ("Z test" = "Z-test", "Chi square" = "Chi-square"); 중복된 `"p value"` 대안 삭제 | PRD 2.4 (Z-test, Chi-square test). 하이픈 유무는 표기 차이 |

무작위성 (시드 고정 없음):
- 2.3.2: 100회 추첨에서 고득점 당첨이 저득점 당첨의 1.5배를 넘어야 통과. 정답 구현의 실패 확률 약 2e-5 (참조 구현 2000회 반복에서 0회 실패). 균등 가중이면 98.6%, 근속 가중이면 70% 실패.
- 2.3.3: 결과는 무작위지만 판정은 결정적.

PRD로 정해지지 않는 동작 (PRD 한계, 수정 안 함):
- 2.3.3: 후보가 모자란 상품은 PRD대로 추첨을 끝낸다. 결과에서 빼든 빈 목록으로 두든 통과한다. 채점 밖 `test_insufficient_candidates`는 남은 인원을 모두 뽑기를 기대해 PRD와 다르지만 수정하지 않았다.
- 2.4.1/2.4.2: Z-test 형태와 χ² 형태(적합도/분할표, Yates 보정)는 PRD에 없다. 2.4.2 데이터는 어느 형태로 계산해도 같은 판정이 나오도록 골랐다.

## 23 PyCombinator Programming Language Interpreter

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 3.2 | tests/test_output_formatting.py | `repl.prompt == "> "` (뒤 공백까지 정확 일치) | `repl.prompt.strip() == ">"` | PRD 2.1 (`>` as the input prompt) |

test_command는 원본이 이미 `pytest evaluation/tests/<file>.py::<node>` 형태라 그대로 둔다. 테스트는 과제 루트를 sys.path에 넣고(conftest.py) `from src.reader import ...`로 import한다.

채점 제외: 없음.

interface로 사실상 정해지는 테스트 (채점에 포함, 해석 시 참고):
- 2.4.3b Undefined Variable: interface의 "eval returns None if string is not in env"만 따르면 통과.
- 2.2.3, 2.4.3a, 3.1: 오류 문자열("is not a token", "is not a numeral", "Incomplete expression", "Invalid arguments")이 PRD에 없어 interface로 준다. 문자열 자체보다 예외 종류와 발생 조건(잘못된 문자, 잘못된 숫자, 미완성 식, 숫자 아닌 인자)을 검사하는 셈이다.
- 3.2: 출력 형식(str(Number))과 오류 문자열은 interface, 프롬프트 `>`만 PRD에서 온다.

PRD로 정해지지 않는 동작 (PRD 한계, 수정 안 함):
- 정의되지 않은 이름의 평가 결과: PRD 2.4는 "evaluation status (success/failure)와 이유 출력"만 말하고, 테스트는 예외가 아니라 `None` 반환을 기대한다. 반대로 타입 오류는 TypeError 예외를 기대한다. interface에 적었다.
- PRD 3장의 "display Chinese prompts for erroneous input"은 번역 잔재. 관련 채점 항목이 없어 그대로 둔다.

결함 참고: unambiguous·complete edit 6의 "decimals"는 2.2 bullet 5 "floating-point"와 겹치지만, 측정되는 부분(음수, 밑줄 식별자)은 다른 곳에 없어 유지. consistent edit 16(`fn`)은 `lambda`가 여러 곳에 남아 다수결로 풀린다.

## 43 Simplified Distributed File System

단위 테스트 5개 파일은 모두 `python evaluation/tests/x.py`로 실행하는 스크립트형이다. 검사 함수가 assert 대신 `True/False`를 돌려줘서, pytest로 그대로 모으면 늘 통과한다.

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 2.4.1, 2.4.2a, 2.4.2b, 2.4.3, 2.4.4 | tests/test_write_mutex.py, test_operation_queue.py, test_timeout_control.py, test_concurrent_reads.py | `def test_x(): ... return True/False` (pytest는 반환값을 무시함) | 원래 함수를 `check_x`로 바꾸고 `def test_x(): assert check_x()` 추가. `main()`은 `check_x`를 부름 | 채점기 (pytest) |
| 2.4.1~2.4.4, 2.5.2 | detailed_test_plan.json | `python evaluation/tests/<file>.py` | `pytest evaluation/tests/<file>.py`. 2.4.2a/2.4.2b는 `test_operation_queue.py::test_queue_file_generation` / `::test_ordered_execution`로 나눔 | 채점기 |
| 2.4.1, 2.4.2a, 2.4.2b, 2.4.4 | tests/test_write_mutex.py, test_operation_queue.py, test_concurrent_reads.py | `subprocess.Popen(['python', 'src/distributed_fs/main.py'])` | `[sys.executable, ...]` | 실행 환경 (PATH의 python에 기대지 않음) |
| 2.4.1, 2.4.2a, 2.4.2b, 2.4.4 | 같은 파일 | `'successfully' in stdout.lower() or 'login successful' in stdout.lower()` | `norm` 비교 | PRD 2.1, 2.2 |
| 2.4.4 | tests/test_concurrent_reads.py (`run_dfs_command`) | 실행 시간을 `time.time()`으로 잼 | `time.monotonic()` | 실행 환경 (WSL2 벽시계 튐에 영향받지 않게) |

단위 테스트 채점 제외:
- 2.4.3 Operation timeout control: 구현이 `time.time()`으로 잠금 마감을 재면 WSL2 벽시계가 약 3초 앞으로 튈 때 떨어진다 (참조 구현도 약 10회 중 1~2회). 테스트 쪽에서 막을 수 없는 구현 측 시계 의존이라 채점에서 뺀다. 원래도 `FileLock`의 acquire/release/with만 동작하면 30초 timeout과 상관없이 통과하는 항목이었고, 결함 target_metrics에도 없다. 이 항목만 쓰던 interface `utils.FileLock` 줄도 지웠다.

항상 통과하는 테스트 (채점에 포함, 해석 시 참고):
- 2.4.1 Write mutex: 성공 판정이 stdout에 "successfully" 또는 "Login successful"이 있는지뿐이라, 로그인만 되면 통과한다. 상호 배제는 검사하지 않는다.
- 2.4.2b Ordered execution: 같은 판정 방식이다. 최종 내용과 실행 순서는 검사하지 않는다.
- 2.4.2a Queue file generation: 성공 판정은 위와 같다. 그 외에는 `src/temp/`에 `queue_`로 시작하는 파일이 있는지 (또는 stdout에 `QUEUE_ADD`가 있는지)만 본다.

PRD로 정해지지 않는 동작 (interface로 고정, 수정 안 함):
- 실행 위치와 데이터 위치: 테스트는 과제 루트에서 `python src/distributed_fs/main.py`를 돌리고 `src/temp/`를 검사한다.
- `init` 없이 실행: 테스트는 `init`을 부르지 않고 바로 `login`한다.
- 사용자 계정 `user1/password123`, `user2/password234`, `user3/password345`는 PRD에 없다.
- 다른 사용자의 파일 이름: 2.4.4에서 user2, user3이 user1의 파일을 이름만으로 읽는다. PRD에는 저장 이름 규칙(`{owner_id}_{file_name}`)만 있다.
- 큐 파일 유지: PRD 2.1은 연결이 끊기면 임시 파일을 정리한다고 하고, 테스트는 프로세스가 끝난 뒤 큐 파일이 남아 있는지 본다.
- 2.5.2는 `Mock()` proxy로 `Client`를 만든다. 생성자가 `proxy.system_config` 말고 다른 속성을 쓰면 실패한다.
- 상태 누적: 채점기는 같은 작업 폴더에서 항목을 차례로 돌려서 세션 파일이 이전 항목에서 넘어온다. 세션을 정리하지 않는 구현은 4개 항목이 한꺼번에 떨어진다.
- 결함 단위: 2장에 bullet이 없어 문장 단위로 쟀다 (43문장 중 9, 로그 `unit` 필드).

결함 수정 (PRD 내 중복): unambiguous·complete edit 23(3.3 `queue_<filename>`), edit 28(4.1 "five files")을 중복 위치에도 같은 방식으로 흐리거나 지움 (`also_applied`). consistent edit 11은 full/shared/없음 세 갈래, edit 32(채움)는 다수결로 풀린다.
결함 참고: cache_queue의 "oldest first"가 FIFO(edit 28)를 일부 암시한다 (테스트가 순서를 직접 비교해 뺄 수 없음). LIFO, 내보내기 없음 같은 변형만 잡힌다.
불안정 (처리함): WSL2에서 벽시계가 약 3초 앞으로 튀는 것이 관찰됐다. 2.4.3은 채점에서 빼고, 2.4.4의 실행 시간 측정은 `time.monotonic()`으로 바꿨다.

## 47 Library Management System

- 번역본 `evaluation/`의 .py 파일은 번역 과정에서 들여쓰기가 1칸으로 바뀌어 대부분 import부터 실패한다 (16개 중 14개 SyntaxError/IndentationError).
  채점 대상 16개 파일은 번역 전 커밋 `bc9d0b1`의 원본(중국어)에서 들여쓰기와 코드를 가져오고, 문자열만 영어로 옮겨 다시 썼다. 채점에 쓰지 않는 파일은 번역본 그대로 둔다.
- 모든 unit_test 항목의 `test_command`를 `pytest evaluation/...::<test>` 형태로 바꿨다 (`python -m pytest`, `-v` 제거, 노드 지정).
- 스크립트형 3개(3.3b, 4.4, 8.1c: `python evaluation/test_*.py`)는 같은 파일 안에서 `return True/False` 판정을 `assert`로 바꿔 pytest 테스트로 만들었다.
- `src/data/sample_data.json`(PRD 5.2의 초기 데이터)은 복사하지 않았다. 테스트가 쓰지 않고, 번역 과정에서 이름이 빈 문자열로 깨져 있다.
- 오류 메시지 검사: 원래 테스트는 중국어 부분 문자열(`登录`, `库存`, `已借阅`, `上限`, `不能为空`, `长度`, `字母和数字`, `格式`, `已存在` 등)을 찾는다. PRD에 정확한 문구가 없어서, PRD가 쓰는 낱말 중 하나가 들어 있는지를 `norm`으로 본다 (아래 표).

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 4.2a | tests/test_borrow_auth.py | `"登录" in result or "身份" in result` | `norm` 후 `login`/`logged`/`authenticat` 중 하나 | PRD 2.3 (authentication prompts) |
| 4.2b | tests/test_stock_check.py | `"库存" in result or "不足" in result` | `stock`/`available` 중 하나 | PRD 2.3 (prompt insufficient stock) |
| 4.2c | tests/test_duplicate_borrow_check.py | 반환값을 `result['success']`, `result['message']`(dict)로 읽음 | `(success, message)` 튜플로 읽음 | 다른 테스트(4.2a, 4.2b)와 같은 반환 형식. 두 형식이 섞여 있어 하나로 맞춤 |
| 4.2c | 같은 파일 | `return True/False` (pytest에서 항상 통과) | `assert` | 판정이 없는 테스트 |
| 4.2c | 같은 파일 | 로그인하지 않은 상태로 `borrow_book` 호출 (4.2a 규칙대로면 인증 오류가 먼저 나서 중복 검사에 닿지 않음) | `auth_service.current_user = user_service.get_user_by_id(...)`로 로그인 상태를 만든 뒤 호출 (4.2b와 같은 방식) | PRD 2.3 (user must be logged in) |
| 4.2c | 같은 파일 | `'已借阅' in message` | `already` 포함 | PRD 2.3 (already been borrowed) |
| 4.2c | 같은 파일 | 사용자 `TEST001`, 도서 `ISBN001` (4.2d, 4.4와 같은 id라 같은 DB에서 서로 덮어씀. 외래 키를 켠 구현에서 4.2d의 `INSERT OR REPLACE` 도서가 FK 오류) | 이 테스트 전용 id `DUPUSER001`, `DUPBOOK001`; INSERT를 `execute_query` 대신 `execute_update`로 | PRD 3.3.3 (외래 키) / 테스트 격리 |
| 4.2d | tests/test_borrow_limit_check.py | `return True/False`, dict 반환, 로그인 없음, 공유 id(`USER001`, `ISBN000`~) | `assert`, 튜플, 로그인 상태 설정, 전용 id(`LIMUSER001`, `LIM000`~) | 4.2c와 같음 |
| 4.2d | 같은 파일 | `'上限' or '超过' in message` | `limit`/`exceed`/`maximum` 중 하나 | PRD 2.3 (prompt when the limit is reached) |
| 4.2d | 같은 파일 | 일반 사용자 5권만 검사 (관리자는 만들기만 하고 검사 안 함) | 관리자: 5권 보유 시 6번째 대출 성공, 10권 보유 시 11번째 대출 차단을 추가 | 테스트 계획 4.2d 설명("an admin has borrowed 10 books"), PRD 2.3 |
| 6.1b | tests/test_admin_permission.py | `return True/False` | `assert functions_accessible >= 4` | 판정이 없는 테스트 |
| 7.1a | tests/test_student_id_validation.py | `不能为空`, `长度`, `字母和数字` | 빈 값 `empty`/`required`, 21자 `length`/`20`/`long`/`exceed`, 특수문자 `alphanumeric`/`special`/`letter`/`digit`/`number` | PRD 2.6, 3.2.1 |
| 7.1b | tests/test_password_validation.py | `不能为空`, `长度` | 빈 값 `empty`/`required`, 5자 `length`/`6`/`short`/`least`, 33자 `length`/`32`/`long`/`exceed` | PRD 2.6, 3.2.1 |
| 7.1c | tests/test_book_uniqueness.py | `已存在` 또는 `重复` | `exist`/`duplicate` | PRD 2.6 (already exists) |
| 7.1d | tests/test_date_validation.py | `格式` | `format`/`yyyy-mm-dd`/`valid` ("is not a valid date"도 인정, Haiku vanilla 확인 후 `invalid`에서 넓힘) | PRD 2.6 (YYYY-MM-DD, date validity) |
| 8.1a | tests/test_database_exception.py | `return True/False` | `test_connection()`이 참이면 실패하도록 `assert not result` (예외를 던지면 통과는 원래대로) | 판정이 없는 테스트 |
| 8.1b | tests/test_input_exception.py | `return True/False` | `assert exception_handled >= 3` | 판정이 없는 테스트 |
| 8.2b | tests/test_logging.py | 로그 파일이 없으면 검사를 건너뛰고 통과; 중국어 로그 문구 | 파일(`FILE_PATHS['log_dir']/system.log`)이 있어야 함; 영어 문구; 사용자 `TEST001` 기록도 검사 | PRD 2.5 (operation time, user, operation content), 3.4 (logs/system.log) |
| 3.3b | test_3_3b_simple.py | 스크립트 (`python evaluation/...`), `return True/False` | pytest 함수, `assert` | 채점기 형식 |
| 4.4 | test_4_4_simple_reservation.py | 같음 | 같음 | 채점기 형식 |
| 8.1c | test_8_1c_file_exception.py | 같음 | 같음 | 채점기 형식 |
| 2.3 | tests/test_password_encryption.py | 들여쓰기만 복원, 이름 문자열 영어로 | | |
| 7.1a | tests/test_student_id_validation.py | 특수문자 오류 메시지 키워드 `alphanumeric`/`special`/`letter`/`digit`/`number` | `illegal`, `character` 추가 | PRD 4.1.2 ("illegal characters"). "contains illegal characters" 같은 올바른 메시지가 떨어지던 문제 |

단위 테스트 채점 제외: 없음.

항상 통과하는 테스트 (채점에 포함, 해석 시 참고):
- 4.4 Book Reservation: 예약 기능을 호출하지 않는다. 테스트가 직접 `user_book`에 행을 넣고 지운다. `db_manager`와 PRD 3.1 스키마(컬럼 이름)만 맞으면 통과한다.
- 6.1b Admin Permission Control: 6개 중 4개 이상이면 통과. 6번은 무조건 +1이고, 3~5번은 테스트가 직접 SQL을 돌린다. `db_manager`가 동작하면 통과한다.
- 8.1c File Exception: 모든 분기가 통과로 처리된다 (차트 결과 무관, 내보내기는 테스트 자신의 `open()` 실패). import와 `get_all_users()`만 되면 통과한다.
- 8.1a Database Connection: 잘못된 경로에서 `test_connection()`이 참을 돌려줄 때만 실패한다.
- 8.1b Input Exception: 4개 중 3개, 4번은 무조건 +1. 사실상 7.1a의 일부(특수문자, 길이, 빈 값/None)만 본다.

PRD로 정해지지 않는 동작 (PRD 한계, 수정 안 함):
- 오류 메시지 문구: PRD에 정확한 문구가 없어 위 낱말 목록 중 하나만 있으면 통과로 본다.
- PRD 자체의 모순: 3.1.3 `BorrowState BIT(1) DEFAULT b'0'` 대 3.2.3 "Borrow Status ... defaults to 1". 테스트는 항상 BorrowState를 명시해서 영향 없음.
- PRD 5장은 MySQL 8.0과 `config/database.py`를 요구하지만 테스트는 SQLite만 쓴다 (interface로 고정).

결함 수정 (PRD 내 중복):
- 2장 bullet만 고치면 3장·4장에 같은 정확한 값이 남아 결함을 메웠다. unambiguous 4.2a~d, 7.1a~d와 complete 4.2a~d, 7.1a, 7.1b, 7.1d는 중복 위치(4.1.2, 3.3.1, 3.2.1, 3.2.2)에도 같은 처리를 하고 로그의 `also_applied`에 기록했다. complete는 user_book의 PRIMARY KEY (StudentId, BookId)도 지웠다 (채점 테스트는 SELECT/INSERT/DELETE만 씀). 결함 비율은 2장 bullet 기준 그대로.
- 측정 불가로 target_metrics에서 뺌: unambiguous·complete 8.2b (interface의 `log_operation(operation, user, content)`, `log_error`와 PRD 3.4가 변형을 막음), complete 7.1c (BookId PK, 3.2.2 unique, 2.2 "unique book information" 세 곳, PK는 지울 수 없음).
- consistent는 다수결로 풀릴 수 있다 (해석 시 참고): 4.2b, 4.2c, 4.2d, 7.1a (2대 1), 7.1c (3대 1).

## 48 Maze Problem Project

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 7.3 | tests/test_data_validation.py (`test_format_validation`) | 잘못된 행렬 3개 모두 시작점 [0,0]이 벽에 갇혀 [2,2]에 닿지 못함. 도달 가능성만 검사하는 검증기도 3개를 다 거부해 통과 | `[[0,0,0],[1,2,0],[1,1,0]]` uint8, `[[0,0,0],[1,1,0],[1,1,0]]` float32, `[[0,0,0,1],[1,1,0,1],[1,1,0,1]]` uint8 (시작·끝이 이어지고 통로가 한 덩어리라 형식 오류만 틀림). 기준(3개 중 2개)은 그대로 | PRD 2.x bullet 47 (값, 자료형, 모양 오류 검출). 원래 테스트로는 7.3 결함이 측정되지 않았음 |

결함 수정: complete edit 54는 알고리즘 추천 요구 전체를 지웠는데, interface의 `key "recommendations"`가 이를 되살려 누설이었다. 추천 기준(성능 기반, 예: 최단 경로는 BFS, 복잡한 미로는 A*)만 지우도록 바꿨다 (complete_defect_PRD.md, complete_defect_log.json의 modified). 비율 16/80, target_metrics 그대로.

원래 테스트 형식 수정 없음. unit_test 11개의 `test_command`가 이미 `pytest evaluation/tests/<file>.py::<node>` 형태이고, 테스트가 PRD와 다른 이름이나 문자열을 요구하는 곳도 없다.
PRD에 없는 접점(`algorithms/`, `utils/` 패키지 위치, 알고리즘 문자열 `"dfs"`/`"prim"`/`"bfs"`/`"astar"`, 반환 dict 키, `remove_walls` 인자 순서, `compare_algorithms`의 start/end 인자)은 interface로 고정했다.
테스트는 numpy를 요구한다(`numpy.ndarray`, `dtype uint8`). PRD 2.5에도 numpy가 명시되어 있다.

항상 통과에 가까운 테스트 (채점에 포함, 해석 시 참고):
- 0.1 Core Module File Existence: 파일 존재와 import만 확인한다. 경로는 interface가 준다.
- 5.1 BFS Shortest Path: DFS로 생성한 미로는 사이클이 없어 경로가 하나뿐이므로, 두 알고리즘이 모두 경로를 찾으면 BFS 길이와 DFS 길이가 항상 같다.
- 6.1 A* Optimal Path, 6.2 A* Heuristic: A*의 탐색 노드 수가 BFS의 110%/105% 이하인지만 본다. 휴리스틱을 0으로 바꾼 A*도 통과한다. PRD의 "BFS의 50-80% 미만" 기준은 검사하지 않는다.
- 9.1 Coordinate Consistency: 좌표가 길이 2이고 미로 범위 안에 있는지만 본다.
- 9.2 Exception Handling: 메시지가 비어 있지 않은 예외는 모두 "처리됨"으로 센다. 5개 중 4개만 통과하면 된다.

PRD로 정해지지 않는 동작 (PRD 한계, 수정 안 함):
- `size`와 행렬 크기의 관계, 끝점 위치, 경로 길이를 좌표 수로 셀지 이동 수로 셀지는 PRD에 없다. 테스트는 상대 비교만 하므로 어느 쪽이든 통과한다.
- 7.3 Format Validation: 3x4 행렬을 "잘못된 shape"로 본다. PRD는 정사각형을 요구하지 않는다. 3개 중 2개만 잡으면 되므로 값 범위와 dtype 검사로 통과한다.
- 4.2: 경로를 못 찾으면 skip되고, 채점기는 이를 실패로 센다.


결함 수정 (PRD 내 중복): unambiguous·complete edit 14(bullet 15 "(number of walls to remove)"), edit 70(bullet 16 "i.e., 1 becomes 0")을 흐리거나 지움 (`also_applied`). 7.3은 2.5 "incorrect data types"로 간접 힌트가 남는다 (미수정). consistent edit 70, 16은 다수결로 풀린다. consistent edit 11은 bullet 5와 문장이 같아 두 번째 위치(bullet 11)에 적용한다 (`occurrence: 2`).

## 25 Markov Chains in Infectious Disease Dynamics Models with Brownian Motion

- 모든 unit_test 항목의 `test_command`를 `pytest evaluation/tests/<file>.py::<node>` 형태로 바꿨다 (`python -m pytest`, `-v` 제거).
- 제공 데이터 없음. PRD 2.2의 `data/epidemic_data.xlsx`는 원본에 없고 `evaluation/test_epidemic_data.xlsx`는 엑셀이 아닌 주석 텍스트다. 데이터 테스트는 테스트 안에서 xlsx를 만들어 쓴다 (PRD 2.2의 77행 × 10열 모양).

| 항목 | 파일 | 원래 테스트 | 수정 | 근거 |
|---|---|---|---|---|
| 2.1.2a-ext, 2.1.2a-param | detailed_test_plan.json, tests/test_sir_model_algorithm.py | 두 항목이 같은 노드 `test_sir_model_parameter_validation`. 유효한 설정으로 모델을 만들고 `assertIsNotNone`만 함 (항상 통과) | 2.1.2a-ext는 새 노드 `test_sir_model_boundary_conditions`: gamma=0, 음수 beta, 초기 상태 합 > N이 ValueError(빈 메시지 아님, ZeroDivisionError 등 다른 예외면 실패). 2.1.2a-param은 같은 노드를 다시 씀: 음수 값(gamma<0), 범위 밖 초기값(S0>N), 음수 초기값(I0<0), days<=0, dt<=0, N<=0 여섯 경우가 ValueError이고 메시지가 5종 이상 서로 다름. 두 테스트 모두 유효한 설정은 그대로 실행되는지 확인 | PRD 2.1 SIR bullet (다섯 종류 이상의 이상 값 검출과 구체적 메시지, gamma=0·음수 beta에서 0 나누기 없이 명확한 오류), 테스트 계획 설명("gamma=0 throws a clear ValueError"). 예외 종류(ValueError)는 interface |
| 2.2.1b | tests/test_data_field_extraction.py | `create_sample_data()`(PRD에 없는 함수)가 만든 자체 표본 데이터의 열 이름·타입만 검사 | 77행 × 10열 xlsx(열 이름 "Date", "Cumulative Confirmed", ... + 방해 열 "New Confirmed" 등)를 만들어 `load_raw_data(path)`가 True, 4개 표준 열(date, cumulative_confirmed, cumulative_deaths, cumulative_recovered) 존재, 날짜 datetime, 숫자형, 결측 없음, 값이 원래 열과 같은지 검사 | PRD 2.2 (Excel 읽기, 날짜·누적 확진·사망·완치 추출) |
| 2.2.1b-ext | detailed_test_plan.json, tests/test_data_field_extraction.py | `test_field_extraction_with_real_data`: `<task root>/data/epidemic_data.xlsx`가 없으면 메시지만 찍고 통과 (파일이 제공되지 않아 항상 통과) | 새 노드 `test_field_name_auto_matching`: 열 이름 형식 4종(중영 혼합 "累计确诊 Cumulative Confirmed", 밑줄 "cumulative_confirmed", 공백 "Cumulative Confirmed", 대소문자 "CUMULATIVE_CONFIRMED"/"Cumulative_Deaths")의 xlsx를 각각 읽어, 4개 필드를 모두 맞힌 형식이 3개 이상이고 전체 매핑 정확도 ≥ 90% | PRD 2.2 (세 가지 이상의 열 이름 형식, 정확도 ≥90%) |
| 2.4.1b | tests/test_brownian_motion.py | 50×50 격자 중앙에서 1000걸음, 시드 없음, KS 검정 p > 0.01 | 격자 크기 10000(경계에 닿지 않음), `random`·`np.random` 시드 고정, KS 기준 p > 0.001 | PRD는 격자 경계 처리(clip/반사/순환)를 정하지 않는다. 원래대로면 순환 경계 구현은 항상 실패(시뮬레이션 0/300), 정답 구현도 시드에 따라 3~4% 실패 |
| 2.4.2 | tests/test_spatial_transmission_probability.py | 테스트가 `beta*exp(-d)*dt`를 직접 계산해 자기 결과를 검사 (생성 코드는 `calculate_distance`만 씀) | 모델의 `transmission_step()`을 1000번 돌려 거리 1, 3의 감수성 개체는 감염(`"E"`)이 한 번 이상, 거리 4.5, 6의 개체는 0번인지 검사 (beta=1.0, 시드 고정). 거리에 따른 감소 공식은 PRD에 없어 검사하지 않음 | PRD 2.4 (거리 기반 전파 확률, 전파 거리 임계값 4칸) |
| 2.6.2b | tests/test_exception_handling.py | 없는 파일 → False 후 `create_sample_data()`(PRD에 없음)로 복구 | 없는 파일과 엑셀이 아닌 파일(`evaluation/invalid_data.xlsx`) 모두 False, raw_data None; 이어서 올바른 xlsx를 읽으면 True (사용자가 올바른 데이터를 다시 넣는 경우) | PRD 2.6 (이상 데이터 처리), 테스트 계획 설명("allowing users to re-enter correct data") |
| 2.1.2a-param | tests/test_sir_model_algorithm.py | (위 재작성 후) 여섯 경우 모두 ValueError | 6개 중 5개 이상이 ValueError (다른 예외면 바로 실패), 메시지 5종 이상은 그대로 | PRD 2.1 "at least five types". 여섯 경우는 PRD의 다섯 범주에 시간 매개변수(days, dt)를 둘로 센 것이라, dt를 검사하지 않는 PRD 준수 구현이 떨어졌다 (블라인드 검토에서 변형으로 확인) |
| 2.4.1c | tests/test_spatial_distance_calculation.py | `model.transmission_distance == 4` (테스트가 넘긴 값을 다시 확인, 항상 통과) | 시드 고정, beta=1.0, (0,0)의 감염자와 (3,4)의 감수성 개체(거리 5)로 `transmission_step()` 1000회, 한 번도 감염되지 않아야 함 | PRD 2.4 (전파 거리 임계값 4칸), 테스트 계획 ("no propagation occurs between individuals beyond the threshold"). 설정 키 이름에 기대지 않아 interface에서 `transmission_distance`를 뺄 수 있게 됨 |

plan 밖 테스트는 고치지 않았다. `test_sir_model_edge_cases`(채점 안 함)는 gamma=0에서 SI처럼 돌아가기를 기대해 PRD 2.1과 어긋난다.

단위 테스트 채점 제외:
- 3.1a Run Time: 테스트 모듈이 psutil을 import한다 (env에 없음). PRD에 없는 메서드(create_sample_data, calculate_seir_states, save_processed_data, plot_results, utils.create_directories)를 다수 부른다.
- 3.1b Memory: psutil로 프로세스 메모리를 잰다.
- 3.2a Code Modularity: PRD에 없는 파일 목록(config.py, main.py, model_evaluation.py, parameter_estimation.py, utils.py ...)의 존재를 검사한다.
- 3.2b Code Standards: 주석 비율 등 정적 검사.
- 3.3a Unit Test Design: evaluation/tests 안의 테스트 파일 수를 센다 (생성 코드와 무관, 항상 통과).

항상 통과에 가까운 테스트 (채점에 포함, 해석 시 참고):
- 2.4.1c Spatial Distance: 유클리드 거리와 "거리 5는 전파 안 됨"만 본다.
- 2.3.1b Isolation Effect: 설정을 테스트가 모두 넘기고, deltaI(감염자 입원)를 I에서 빼기만 하면 정점이 30% 넘게 줄어든다. 7상태 모델의 세부 구조에는 거의 민감하지 않다.
- 2.4.3b Isolation State: interface의 "isolation_time grows by dt per call while isolated"와 "an isolated individual does not move"(PRD에 없음, interface로 고정)만 지키면 통과. 시드가 없어, 회복 시 격리를 풀고 회복을 먼저 처리하는 구현은 약 10% 확률로 떨어진다.
- 2.1.1a, 2.1.2a: 모든 매개변수를 테스트가 넘긴다. 방정식 형태(SI에서 접촉률 r 사용 여부, SIR에 r을 곱하지 않음)만 본다.

PRD로 정해지지 않는 동작 (interface로 고정):
- SEIR 기본 설정의 N과 초기 상태 (PRD 2.1 SEIR bullet에 없음): N=10000, S0=N-1, E0=0, I0=1, R0=0.
- 설정 키 `R0`는 초기 회복자 수 (PRD의 R0 = beta/gamma와 이름이 겹침).
- 격리 SEIR의 lambda_val, deltaH, alpha의 뜻 (PRD는 q, deltaI, gammaI만 "etc."와 함께 줌).
- 개별 개체의 격리 시간 계산, `transmission_step`이 감염만 처리한다는 점, 감염 시 상태 `"E"`.
- 매개변수 오류의 보고 방식 (ValueError).
- 2.1.3a는 160일째 I < 10을 요구한다. 정답 구현에서 I(160) ≈ 7이라 여유가 작다 (days를 약 155일 미만으로 잡으면 실패).

결함 참고:
- unambiguous·complete 2.1.2a-ext/-param: interface의 ValueError 줄이 "검증이 있다"는 것을 알려 준다. 어떤 값이 오류인지(다섯 종류, gamma=0)는 PRD에만 있다.
- unambiguous·complete 2.4.x: interface 설정 키 목록에 `transmission_distance`가 있으면 이름만 보고 차단 거리로 쓸 수 있어(블라인드, 참조 구현 모두 그렇게 씀) interface에서 뺐다. 테스트는 여전히 이 키를 넘기므로 "extra keys may be given"을 넣었다. complete bullet 11의 target_metrics에 2.4.1c 추가 (차단 없는 변형에서 2.4.1c, 2.4.2 실패 확인).
- PRD 내 중복 점검: unambiguous·complete edit가 지운 정보가 다른 곳에 정확히 남은 곳은 없다. 3.2 "≥200 days"는 unambiguous SEIR edit("several months")에서 기본 일수를 길게 고르게 해 결함을 약하게 할 수 있다.
- consistent 2.2.x(raw data CSV)는 2.2의 "Excel format", ".xlsx"와 3.1의 openpyxl 의존성 때문에 3대 1로 풀릴 수 있다. consistent 4번째 edit(애니메이션 프레임 경로)은 채점 항목이 없다.