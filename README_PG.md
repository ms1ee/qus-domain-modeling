# Provenance Graph (PG) 설명서

이 브랜치(`feat/provenance`)는 이미 돌려 둔 생성 결과 위에 **출처 그래프(provenance graph, PG)** 를 얹는다. PG는 실패한 단위 테스트에서 출발해 "이 실패가 PRD의 어느 문장과 관련 있는가"를 거슬러 올라가게 해 준다. 모델을 새로 호출하지 않고, 저장된 결과만 읽는다.

이 문서는 다음 순서로 설명한다.

1. PG가 무엇이고 왜 필요한가
2. 우리 연구 파이프라인에서 PG가 연결하는 부분 (그림 1)
3. 동작 원리: 노드, 연결, 점수
4. 구현: 모듈별 역할과 데이터 흐름 (그림 2), 각 단계의 입력·출력 형식
5. 실행 방법
6. 출력 파일 읽는 법
7. 지금까지의 결과
8. 측정 단계에서 PG를 쓰는 방법
9. 한계와 주의사항, 용어

평가 계획과 결정이 필요한 항목은 [`docs/PG_EVAL_PLAN.md`](docs/PG_EVAL_PLAN.md)에 따로 있다. 모듈별 기술 메모는 [`provenance/README.md`](provenance/README.md).

---

## 1. PG가 무엇이고 왜 필요한가

우리 실험에서 LLM은 PRD를 읽고 코드를 만들고, 고정 단위 테스트가 채점한다. 결함 PRD로 만든 코드의 테스트가 실패하면, 지금까지는 그 실패 정보를 그대로 LLM에 돌려주고 코드를 고치게 했다 (피드백 L1·L2·L3). 이때 LLM은 "어느 테스트가 실패했는지"는 알지만, **그 실패가 PRD의 어느 문장 때문인지**는 모른다.

PG는 이 빈칸을 메우는 연결 정보다. 실패한 테스트가 실제로 실행한 코드, 그 코드에 쓰인 단어와 숫자, 그 단어와 숫자가 등장하는 PRD 문장을 이어서, 실패 → 코드 → PRD 문장의 경로를 만든다. 비유하면 산출물의 족보다. 코드 디버깅에서 "실패한 테스트가 지나간 코드 줄"을 보고 원인 줄을 추정하듯(스펙트럼 기반 결함 위치 추정, SBFL), PG는 그 대상을 코드 줄에서 PRD 문장으로 옮긴다.

PG의 결과물은 두 가지다.

- **순위(ranking)**: 같은 PRD로 여러 번 생성한 결과를 모아, 실패와 자주 함께 나타나는 PRD 문장일수록 의심 점수를 높게 매긴다 (Ochiai 점수).
- **근거(evidence)**: 실패한 테스트마다 "실행된 코드 → 연결된 PRD 문장 → 연결된 이유(겹친 단어)"를 LLM이 읽을 수 있는 텍스트로 정리한 블록. 측정 단계에서 LLM 진단·수정 프롬프트에 덧붙인다.

## 2. 연구 파이프라인에서 PG가 연결하는 부분

![PG overview](docs/figures/pg_overview.png)

그림 1. 위쪽 검은 줄이 이미 끝난 생성·평가 과정이다. 결함 PRD → (경로 B만) 도메인 모델 → 생성 코드 → 단위 테스트. 보라색 띠가 이 브랜치가 추가한 PG로, 같은 산출물을 거꾸로 이어 테스트에서 PRD 문장까지 연결한다. 오른쪽 출력(순위, 근거)이 다음 측정 단계의 입력이 된다. 정답(결함 로그)은 채점에만 쓰고 PG에는 들어가지 않는다.

| 연구 산출물 | 파일 | PG에서의 역할 |
|---|---|---|
| 결함 PRD | `benchmark/<id>/<prd>_PRD.md` | PRD 문장 노드 |
| 도메인 모델 (경로 B) | `output/…/<run>/modeling.json` | 같은 이름의 코드 클래스에 어휘를 보탬 |
| 생성 코드 | `output/…/<run>/src/*.py` | 코드 심볼 노드 (함수, 클래스, 상수) |
| 단위 테스트 | `benchmark/<id>/evaluation/tests/*.py` | 테스트 노드 |
| 채점 결과 | `output/…/<run>/result.json` | 테스트별 통과/실패 (스펙트럼), 실패 메시지 |
| 결함 로그 | `benchmark/<id>/<prd>_log.json` | 정답. **평가 단계에서만** 읽음 |

## 3. 동작 원리

### 3.1 노드

| 노드 | 무엇 | 예 (44번 일관성 결함) |
|---|---|---|
| PRD 문장 | PRD 2장의 bullet 하나. 결함 로그와 같은 번호 규칙(2장 안에서 하위 bullet 포함 전역 번호) | `§2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"` |
| 용어 | 문장과 코드에서 뽑은 단어·숫자. 소문자화, snake/camel 분리, 가벼운 어간 처리, 두 자리 이상 숫자 유지 | `basic`, `tier`, `yuan`, `6000` |
| 코드 심볼 | 생성 코드의 함수, 클래스, 모듈 상수 | `fare_calculator.Sum_money`, `FARE_TABLE` |
| 테스트 | pytest 노드 하나. 채점 항목(metric)은 노드 여러 개로 구성될 수 있음 | `test_fare.py::TestFare::test_fare_boundary_conditions` (항목 6.1) |

### 3.2 연결

| 연결 | 만드는 방법 | LLM 사용 |
|---|---|---|
| 테스트 → 코드 심볼 | 테스트를 coverage로 다시 실행해, 그 테스트가 **실제로 실행한 함수**와 그 함수가 읽은 모듈 상수 (기본). 대안으로 테스트 코드의 호출 이름을 정적으로 따라가는 방식도 있음 | 없음 |
| 코드 심볼 → 용어 | 심볼의 식별자, 문자열, 숫자, docstring, 주석에서 용어 추출 | 없음 |
| 용어 → PRD 문장 | 같은 용어가 문장(또는 그 문장의 절 제목·상위 bullet)에 등장 | 없음 |
| 도메인 모델 → 코드 클래스 (경로 B) | 클래스 이름이 같으면 도메인 모델의 속성 어휘를 코드 클래스에 보탬 | 없음 |

### 3.3 점수

**도달 강도** r(테스트 m, 문장 s): 테스트 m이 실행한 심볼 중 문장 s와 가장 많이 겹치는 심볼 기준.

```
sim(s, x)  = 문장 s의 용어 중 심볼 x의 어휘에 있는 것의 idf 합 / 문장 s 용어 전체의 idf 합
             (절 제목·상위 bullet 용어는 0.5 가중, sim < 0.15 이면 0)
r(m, s)    = max over 실행된 심볼 x of sim(s, x)
```

idf는 같은 PRD 안에서 계산한다. 여러 문장에 흔한 단어("fare")는 낮고, 드문 단어("6000")는 높다.

**Ochiai 의심 점수** (조건 = 프로젝트 × 결함 PRD × 모델 × 경로, 그 조건의 모든 실행을 모음):

```
e_f(s) = 실패한 (실행, 채점항목) 쌍들의 r 합
e_p(s) = 통과한 쌍들의 r 합
F      = 실패한 쌍의 수
Ochiai(s) = e_f(s) / sqrt( F × (e_f(s) + e_p(s)) )
```

실패할 때는 자주 닿고 통과할 때는 잘 닿지 않는 문장일수록 1에 가깝다.

### 3.4 예시

![PG example](docs/figures/pg_example_44.png)

그림 3. 44번 일관성 결함 실제 사례 (Opus, 1회). 요금 경계 테스트 6.1이 40회 중 38회 실패한다. 테스트는 `Sum_money`를 실행하고, 그 함수는 요금 구간 용어를 통해 PRD의 두 문장에 닿는다. 하나는 결함을 넣은 2.3절 문장(0–5 km), 다른 하나는 원래 값이 남은 4.2절 문장(0–6 km)이다. 채점 항목 번호 6.1은 PRD 절 번호와 대응하지 않아서, 산출물을 따라가야만 후보 문장에 닿는다. (4.2절은 2장 밖이라 현재 후보 문장 목록에는 들어가지 않는다. 한계 9절 참고)

## 4. 구현과 데이터 흐름

![PG data flow](docs/figures/pg_dataflow.png)

그림 2. 각 줄이 한 단계다. 왼쪽 회색이 입력 파일, 가운데 보라색이 모듈, 오른쪽이 출력이다. 흰 상자는 메모리에서 다음 단계로 넘어가는 값, 초록 상자는 디스크에 쓰는 파일이다.

### 단계 1. `provenance/prd.py`: PRD 문장 파싱

- 입력: `benchmark/<id>/<prd>_PRD.md`
- 출력 (메모리): `Item` 목록. 필드 `idx`(2장 전역 bullet 번호), `section`("2.3"), `text`, `terms`(자기 용어), `ctx_terms`(절 제목 + 상위 bullet 용어). `idf(items)`는 용어별 idf 딕셔너리
- 평가용 `gold_items(items, log_path)`: 결함 로그의 `modified` 문장을 결함 PRD에서 찾아 정답 문장 번호로 바꾼다. 삭제형 결함(`modified: null`)은 문장이 없으므로 `item_idx=None`, 대신 같은 절의 이웃 문장을 `neighbors`로 둔다

### 단계 2. `provenance/code_index.py`: 코드와 테스트 정적 분석

- 입력: `output/…/<run>/src/` (실행 하나의 생성 코드), `benchmark/<id>/evaluation/tests/`
- 출력 (메모리):
  - `index_src(src_dir)` → `{sid: Symbol}`. `sid`는 `"<파일>::<이름>"` (예: `fare_calculator.py::Sum_money`). `Symbol`은 `kind`(module/class/function/const), `vocab`(용어 빈도), `calls`(호출 이름), `loads`(읽은 이름), `lines`(함수 본문 줄 범위)
  - `index_tests(test_dir)` → `{pytest 노드: 호출하는 이름 집합}`. import 별칭, fixture, setup 메서드 포함. coverage가 없는 노드의 대체 경로로 쓴다

### 단계 3. `provenance/coverage_run.py`: 실제 실행 기록 (한 번만 미리 실행)

- 입력: 실행 하나의 `src/`, 고정 테스트, `result.json`(돌릴 pytest 노드 목록)
- 처리: 임시 폴더에 `src/`와 `evaluation/`을 복사하고, 노드들을 한 pytest 프로세스에서 `pytest-cov --cov-context=test`로 실행
- 출력 (디스크): `analysis/provenance/coverage/<model>/<batch>/<run>.json`

```json
{
 "run": "output/Claude-Opus-5.5/opus-1127/44-consistent_defect-direct-iter-0",
 "timed_out": false,
 "nodes": {
  "evaluation/tests/test_fare.py::TestFare::test_fare_boundary_conditions": {
   "functions": ["fare_calculator.py::Sum_money"],
   "classes": [],
   "consts": ["fare_calculator.py::EXTENDED_BASE", "fare_calculator.py::EXTENDED_STEP", "fare_calculator.py::FARE_TABLE"],
   "lines": {"fare_calculator.py": [18, 20, 21, 24, 26, 27, 28, 29]},
   "status_here": "fail",
   "status_official": "fail"
  }
 }
}
```

- `status_official`은 `result.json`의 공식 채점, `status_here`는 이번 재실행에서 본 상태. 통과/실패 판정은 항상 공식 채점을 쓴다. 현재 480회 중 478회 기록(2회는 생성 실패로 `src/` 없음), 노드 5,904개 중 97.2% 일치. 불일치는 대부분 같은 프로세스에서 다른 테스트가 중단돼 기록이 빠진 경우(`missing`)이고, 이런 노드는 단계 2의 정적 추정으로 대신한다

### 단계 4. `provenance/graph.py`: 실행 하나의 PG (`RunGraph`)

- 입력: 단계 1의 문장 목록과 idf, 단계 2의 심볼과 테스트 인덱스, 단계 3의 coverage 파일, (경로 B) `modeling.json`
- 주요 메서드:
  - `use_coverage(path)`: 테스트 → 심볼 연결을 coverage 기록으로 바꿈
  - `reach(nodes)` → `{문장 번호: 도달 강도}`. 채점 항목 하나(노드 여러 개)의 도달 강도
  - `explain(nodes, item_idx)` → `[(강도, 노드, 심볼, 거리, 겹친 용어)]`. 연결의 근거
  - `use_lines(path)`: 함수 단위 대신 실행된 문장 단위로 연결하는 실험용 모드 (7절에서 성능이 더 낮게 나옴)
- 디스크에 쓰지 않는다. 단계 5·6이 실행마다 하나씩 만든다

### 단계 5. `provenance/localize.py`: 순위와 평가

- 입력: 조건 하나의 모든 실행(`result.json` + 단계 4), `detailed_test_plan.json`(텍스트 기준선), 결함 로그(평가에서만)
- 순위 방법:

| 방법 | 설명 |
|---|---|
| `ochiai` | PG 도달 강도 + Ochiai (제안 방법) |
| `graph_only` | 실패 쌍의 도달 강도만 (통과 대비 없음, ablation) |
| `lexical` | 실패한 채점 항목의 test plan 문구와 문장의 용어 겹침 (코드를 보지 않는 텍스트 추적) |
| `section_tag` | 실패 항목 번호가 가리키는 절의 문장. 항목 번호가 PRD 절을 따르는 #37만 |
| `hybrid_rrf` | `ochiai`와 `lexical` 순위의 reciprocal rank fusion (k0=60) |
| `hybrid_lin` | 두 점수를 min-max 정규화해 평균 |
| `random` | 무작위 순위의 기댓값 |

- 출력 (디스크, 기본 `--out analysis/provenance`): `metrics.csv`, `rankings.csv`, `spectra.csv`, `meta.json`. 형식은 6절

### 단계 6. `provenance/evidence.py`: LLM용 근거 블록

- 입력: 실행 하나의 단계 4, `result.json`(실패 메시지), `src/`(상수 값), 조건 단위 Ochiai 순위
- 출력 (디스크): `analysis/provenance/evidence/<model>/<batch>/<run>.json`, `.L2.md`, `.L3.md`
  - `L2`: 실패 항목 번호 + PG 근거 (피드백 L2와 같은 정보 수준에 PG만 더함)
  - `L3`: L2 + 실패 메시지 첫 줄 (피드백 L3과 같은 수준)
- 결함 로그는 읽지 않는다

`.L2.md` 예 (44번 일관성 결함, Opus 1회 중 항목 6.1 부분):

```
[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE = 32000
  reads EXTENDED_STEP = 20000
  reads FARE_TABLE = [ (6000, True, 3), (12000, True, 4), (22000, False, 5), (32000, True, 6), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, ...)"
      <- EXTENDED_STEP  0.36; additional, extend, 32, yuan
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  ...
[Possible conflict] b19 [...] vs b26 [...] (shared: extend, fare, kilometer, tier, yuan)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b10 0.40, §2.5 b50 0.40, ...
```

`.L3.md`는 같은 블록에 `message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan` 같은 줄이 더해진다. 이 예에서 정답 문장(b17, b23)은 상위 8개 안에 없다. 근거 블록은 PG가 찾은 것을 그대로 보여 줄 뿐, 정답을 보장하지 않는다.

### 단계 7. `provenance/message_leak.py`: 실패 메시지의 정답 노출

- 입력: 모든 실행의 `result.json`
- 출력: `analysis/provenance/message_leak.csv`. 실패 케이스를 `expected_value`(기대값을 말로 밝힘), `assert_compare`(pytest 비교식), `error_only`, `other`로 분류
- PG와 독립적이며, L2와 L3 비교를 설계할 때 근거로 쓴다 (7절)

## 5. 실행 방법

```bash
git checkout feat/provenance
pip install pytest pytest-cov coverage          # 3단계에만 필요

# 3단계: 실제 실행 기록 (480회 약 15분, 2코어 기준). 이미 브랜치에 결과가 들어 있음
python -m provenance.coverage_run --jobs 2                 # 없는 것만 실행
python -m provenance.coverage_run --jobs 2 --force --only-defects   # 결함 PRD만 다시

# 5단계: 순위와 평가
python -m provenance.localize --reach coverage --out analysis/provenance_cov          # 기본 설정 (권장)
python -m provenance.localize --out analysis/provenance                               # 정적 추정
python -m provenance.localize --reach coverage --granularity line --out analysis/provenance_line

# 6단계: 근거 블록 (결함 PRD 실행 358개, 약 1분 30초)
python -m provenance.evidence
python -m provenance.evidence --task 44 --prd consistent_defect --model Claude-Opus-5.5

# 7단계
python -m provenance.message_leak
```

- 모든 명령은 repo 최상위에서 실행한다. 모델 호출, API 키, 네트워크가 필요 없다
- 새 실행 결과(`output/<model>/<batch>/<task>-<prd>-<pipeline>-iter-<n>/`)를 추가하면 3단계부터 다시 돌리면 된다. 폴더 이름 규칙과 `result.json`, `src/`만 같으면 그대로 동작한다
- 설정 값: `--depth`, `--decay`(정적 추정), `--min-sim`(0.15), `--ctx-weight`(0.5). 탐색 단계 값이며, 같은 데이터로 정답을 보며 고르지 않도록 바꾼 결과는 민감도로만 보고한다

## 6. 출력 파일 읽는 법

| 파일 | 한 줄의 의미 | 주요 열 |
|---|---|---|
| `metrics.csv` | 조건 × 방법 × 정답 기준 하나 | `task, defect, model, pipeline, method, gold, n_items, n_gold, hit@k, p@k, r@k, first_rank, mrr, exam, sec_hit@k` |
| `rankings.csv` | 조건 × 방법의 상위 10개 | `top10` = `문장번호[*]:점수` 공백 구분. `*`는 정답 |
| `spectra.csv` | 조건 하나의 스펙트럼 요약 | `runs, items, fail_pairs, pass_pairs, edits, deleted_edits, gold_items, detectable_gold, failing_metrics` |
| `meta.json` | 실행 설정 | `params`, `seconds`, `conditions` |
| `summary_table.md` | 방법별 평균 (detectable 기준) | |

지표:

| 지표 | 뜻 |
|---|---|
| `hit@k` | 상위 k개 안에 정답 문장이 하나라도 있으면 1 |
| `p@k`, `r@k` | 상위 k개 중 정답 비율, 정답 중 상위 k개에 든 비율 |
| `first_rank`, `mrr` | 첫 정답의 순위, 그 역수 |
| `exam` | 첫 정답까지 봐야 하는 문장 비율 (낮을수록 좋음) |
| `sec_hit@k` | 상위 k개 안에 정답 문장과 같은 절이 있으면 1 |
| `gold=detectable` | 결함 로그의 대상 채점 항목이 그 조건에서 한 번 이상 실패한 결함만 정답으로 셈 (주 지표) |
| `gold=all` | 대상 항목 실패 여부와 무관하게 전체 |

동점은 비관적으로 처리한다 (같은 점수면 정답이 아닌 문장을 앞에 둔다).

## 7. 지금까지의 결과

결함 PRD 54개 조건 중 정답이 잡히는 42개, `detectable` 기준 평균:

| 방법 | hit@1 | hit@3 | hit@5 | hit@10 | MRR |
|---|---|---|---|---|---|
| PG(실제 실행, 함수 단위) + Ochiai | 0.38 | 0.60 | 0.64 | 0.69 | 0.50 |
| PG(정적 추정) + Ochiai | 0.36 | 0.57 | 0.67 | – | 0.50 |
| PG(실제 실행, 문장 단위) + Ochiai | 0.21 | 0.31 | 0.40 | 0.57 | 0.31 |
| 텍스트 매칭 | 0.31 | 0.50 | 0.93 | 0.95 | 0.50 |
| PG + 텍스트 (RRF) | 0.36 | 0.64 | 0.69 | 0.88 | 0.53 |
| 무작위 | 0.07 | 0.20 | 0.31 | 0.55 | – |

읽는 법:

- 모든 방법이 무작위보다 낫지만, 관찰 신호(PG, 커버리지, 텍스트)만으로는 hit@1이 0.31–0.38에서 멈춘다
- 결함 문장이 실패 테스트에서 아예 닿지 않는 경우는 139건 중 1건이다. 문제는 도달이 아니라 구분력이다. 한 함수가 실행되면 용어를 공유하는 형제 문장들이 함께 닿고, 이 문장들은 통과한 실행에서도 똑같이 닿아 Ochiai가 차이를 만들지 못한다 (SBFL의 모호성 그룹 문제)
- 문장 단위로 좁히면 닿는 문장 비율은 62% → 40%로 줄지만, 정답을 놓치는 경우가 1건 → 32건으로 늘어 전체가 나빠진다
- 텍스트 매칭은 1등은 약해도 상위 5개 안에 0.93을 넣는다. 후보 좁히기에는 텍스트가 충분하고, PG의 역할은 좁힌 후보를 LLM이 판단할 때의 근거로 보는 것이 데이터에 맞다
- 조건 42개는 독립이 아니다 (서로 다른 결함 PRD는 9개). 소수점 둘째 자리 차이는 의미가 없다

실패 메시지의 정답 노출 (`message_leak.csv`): 결함 PRD 실행의 실패 케이스 중 기대값이나 비교식이 드러나는 비율은 #29 0.88, #37 0.97, #44 0.83이다. 예를 들어 완전성 결함으로 지운 배달원 초기 좌표가 `assert (0 == 435)`로 그대로 보인다. 그래서 L3는 사실상 정답 일부를 주는 조건이고, PG의 효과는 L2와 L2+P, L3와 L3+P처럼 같은 정보 수준끼리 비교해야 한다.

## 8. 측정 단계에서 PG를 쓰는 방법

자세한 조건과 가설은 [`docs/PG_EVAL_PLAN.md`](docs/PG_EVAL_PLAN.md). 여기서는 연결 방법만 정리한다.

### 8.1 LLM 진단 (Q1)

- 실행 하나를 고르고, 그 실행의 `analysis/provenance/evidence/…/<run>.L2.md`(또는 `.L3.md`)를 프롬프트에 붙인다
- 비교 조건은 같은 실행에 대해: PRD만(Q), PRD + 실패 정보(F), F + 생성 코드(F+C), 검색 상위 k개 + 실패 정보(K), K + 근거 블록(K+P)
- 검색 상위 k개는 `analysis/provenance_cov/rankings.csv`의 `lexical` 또는 `hybrid_rrf` 줄에서 가져오거나, `localize.score_condition`을 직접 호출한다
- 출력은 문장 번호 순위 + 결함 유형으로 받아, `localize.evaluate`와 같은 방식으로 채점한다. 정답은 `prd.gold_items`

### 8.2 수정 루프 (Q2, Q3)

수정 루프 안에서는 매 회차의 코드가 새로 생기므로, 회차마다 근거를 다시 만든다.

```python
import os
from provenance.prd import parse_items, idf
from provenance.code_index import index_tests
from provenance.coverage_run import cover_run, cov_path
from provenance.evidence import build_run_evidence, render
from provenance.graph import DEFAULTS

items = parse_items(f"benchmark/{task}/{prd}_PRD.md"); I = idf(items)
tests = index_tests(f"benchmark/{task}/evaluation/tests")
params = dict(DEFAULTS, reach="coverage", granularity="function")

# round_dir: 이번 회차의 src/와 result.json이 있는 폴더 (실행기 출력 형식과 같게)
cover_run(round_dir, os.path.abspath("benchmark"), cov_path(cov_root, round_dir))
ev = build_run_evidence(round_dir, items, I, tests, params, cov_root)
feedback_text = render(ev, spectrum=None, level="L2")   # 여러 실행 순위가 없으면 spectrum=None
```

- `feedback_text`를 기존 L2 피드백(실패 항목 번호) 뒤에 붙이면 L2+P가 된다
- 같은 seed, 같은 수정 한도(10회), 같은 복구 규칙으로 L1, L2, L2+P를 돌려 통과율과 회복률을 비교한다

## 9. 한계와 주의사항

- **후보 문장은 PRD 2장 bullet만**: 결함 주입 범위와 맞춘 것이다. 4.2절처럼 다른 장의 문장은 후보에 없다
- **삭제형 결함**: 지워진 문장은 순위에 올릴 수 없다. 29번·44번 완전성 결함의 대부분이 여기에 해당하며, 절 단위로만 평가된다
- **표현 차이**: PRD는 "0-5 kilometers", 코드는 미터 단위 `6000`처럼 표현이 다르면 용어가 겹치지 않는다
- **공유 프로세스 coverage**: 테스트를 한 프로세스에서 같이 돌려, 공식 채점(케이스별 별도 실행)과 2.8% 불일치가 있다. 불일치 노드는 정적 추정으로 대신한다
- **한 실행에서 44번 vanilla 실행 1회가 시간 제한으로 기록이 비었다** (결함 PRD 분석에는 영향 없음)
- **충돌 후보 쌍은 휴리스틱**: 같은 정보성 단어를 공유하면서 숫자가 다른 문장 쌍일 뿐, 실제 모순 판정이 아니다
- **설정 값은 탐색 단계**: `min_sim`, `ctx_weight` 등은 정답을 보며 고르지 않았고, 바꾼 결과는 민감도로만 보고한다

## 10. 용어

| 용어 | 뜻 |
|---|---|
| PG (provenance graph, 출처 그래프) | 테스트 → 코드 → 용어 → PRD 문장 연결. 팀 대화의 "KG"와 같은 대상 (최종 용어는 정해야 함) |
| 조건 | 프로젝트 × PRD 종류 × 모델 × 경로. 같은 조건의 여러 실행으로 스펙트럼을 만든다 |
| 실행(run) | 생성 1회. `output/<model>/<batch>/<task>-<prd>-<pipeline>-iter-<n>/` |
| 채점 항목(metric) | `result.json`의 항목 하나 (예: 6.1). pytest 노드 여러 개로 구성될 수 있음 |
| 스펙트럼 | 조건의 모든 실행 × 채점 항목의 통과/실패와 도달 강도 |
| SBFL, Ochiai | 스펙트럼 기반 결함 위치 추정과 그 대표 점수 (Abreu et al., TAIC PART 2007) |
| detectable 정답 | 대상 채점 항목이 실제로 실패한 결함 문장 |
| L0–L3, +P | 피드백 정보 수준과, PG 근거 블록을 덧붙인 조건 |
