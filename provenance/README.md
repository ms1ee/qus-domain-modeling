# Provenance graph + 요구사항 단위 결함 위치 추정 (v0, 탐색 단계)

`output/`에 이미 있는 생성 결과(Claude 3모델, L0)를 읽어서, 실패한 테스트로부터
결함을 넣은 PRD 문장을 찾아내는지 평가한다. LLM 호출과 API 비용은 없다.

```bash
python -m provenance.localize --out analysis/provenance        # 54개 조건, 약 20초
python -m provenance.localize --depth 1 --min-sim 0.3 --ctx-weight 0.0 --out /tmp/x   # 설정 바꿔 실행
```

## 구성

| 파일 | 역할 |
|---|---|
| `prd.py` | 2장 bullet을 후보 항목으로 파싱 (결함 로그와 같은 번호 규칙: 2장 안의 하위 bullet 포함 전역 번호). 항목마다 자기 용어 + 문맥 용어(절 제목, 상위 bullet). 결함 로그 → 결함 PRD 항목 매핑(`gold_items`) |
| `code_index.py` | 실행별 `src/` 정적 분석: 모듈·클래스·함수 심볼, 심볼별 어휘(식별자, 문자열, docstring, 주석), 호출 이름. 고정 테스트의 pytest 노드 → 호출하는 src 이름(import 별칭, fixture, setup 포함) |
| `graph.py` | 실행 1회의 출처 그래프. 테스트 노드 → 진입 심볼 → 호출(깊이 ≤ depth) → 도달 심볼 → 용어 겹침 → PRD 항목. 경로 B는 같은 이름의 도메인 모델 클래스 어휘를 코드 클래스에 붙인다. 결과는 `r(metric, item) ∈ [0,1]` |
| `localize.py` | 조건별 스펙트럼 집계, 방법별 점수·순위, 결함 로그와 비교한 평가, CSV 출력 |

## 점수

- 도달 강도: `r(m, s) = max_x sim(s, x) · decay^dist(x)`, `sim` = 항목 용어 idf 가중 중 심볼 어휘에 있는 비율(문맥 용어는 `ctx_weight` 가중). `sim < min_sim`은 0
- `ochiai` (제안): `e_f / sqrt(F · (e_f + e_p))`. `e_f`, `e_p`는 실패/통과 (실행, 채점항목) 쌍의 도달 강도 합, `F`는 실패 쌍 수
- `graph_only` (ablation): `e_f / F`, 통과 쌍 대비 없음
- `lexical` (기준선): 실패 채점항목의 test plan 문구와 항목의 용어 겹침 합. 코드를 보지 않는 텍스트 추적
- `section_tag` (기준선): 실패 채점항목 번호가 가리키는 PRD 절의 항목. 채점항목 번호가 PRD 절 번호를 따르는 #37만
- `random`: 무작위 순위의 기댓값(해석식)

## 평가

- 정답: 결함 로그의 `modified` 문장을 결함 PRD에서 찾은 항목. 삭제형 결함(`modified: null`)은 항목이 없으므로 항목 단위 정답에서 빠진다 (29 완전성 8/12, 44 완전성 10/14)
- `detectable`: 결함 로그의 대상 채점항목이 그 조건에서 한 번 이상 실패한 결함만 정답으로 삼음 (주 지표). `all`: 대상과 무관하게 전체
- 동점은 비관적으로 처리 (같은 점수면 정답이 아닌 항목을 앞에 둠)
- 지표: hit@k, precision@k, recall@k, 첫 정답 순위, MRR, EXAM(첫 정답 순위/항목 수), sec_hit@k(상위 k 안에 정답 절이 있는가)

결함 로그는 `localize.evaluate` 단계에서만 읽고, 점수 계산에는 쓰지 않는다.

## 출력 (`analysis/provenance/`)

- `metrics.csv`: 조건 × 방법 × 정답 기준별 지표
- `rankings.csv`: 조건 × 방법별 상위 10개 (`*` = 정답, 뒤는 점수)
- `spectra.csv`: 조건별 실행 수, 실패/통과 쌍 수, 정답 수, 실패한 채점항목
- `meta.json`: 실행 설정
- `summary_table.md`: 방법별 평균 (detectable 정답 기준)

## 알려진 한계

- 호출 해석이 단순 이름 기준이라 동적 디스패치를 과대 근사한다. 실제 실행 커버리지(pytest + coverage, 테스트별 context)를 쓰면 더 정확하지만 실행마다 테스트를 다시 돌려야 한다
- 숫자 단위 변환(km ↔ m)처럼 PRD와 코드의 표현이 다르면 용어 겹침이 약하다 (예: 44 일관성 2.3-b17 "0-5 kilometers" ↔ 코드 `FARE_TABLE`의 6000)
- 하나의 함수가 여러 항목을 구현하면 같은 테스트가 형제 bullet 모두에 닿아, 스펙트럼만으로는 형제 사이를 가르지 못한다
- 설정(depth, min_sim, ctx_weight)은 탐색 단계 값이다. 같은 데이터로 정답을 보며 고르지 않도록 민감도 표로만 보고한다

## 실제 실행 커버리지 (v0.1)

```bash
python -m provenance.coverage_run --jobs 2          # 실행별 테스트를 coverage로 재실행 (약 15분, 모델 호출 없음)
python -m provenance.localize --reach coverage --out analysis/provenance_cov
```

- `coverage_run.py`: 실행마다 고정 테스트를 pytest + pytest-cov(`--cov-context=test`)로 한 프로세스에서 다시 돌려, 테스트별로 실제 실행된 함수와 그 함수가 읽은 모듈 상수를 `analysis/provenance/coverage/<model>/<batch>/<run>.json`에 저장한다. 공식 채점(`result.json`)의 통과/실패를 그대로 쓰고, 여기서 본 상태는 비교용으로만 남긴다.
- 480회 중 478회 기록(2회는 생성 실패로 `src/` 없음). 테스트 노드 5,904개 중 97.2%가 공식 채점과 같은 상태였다. 나머지는 한 프로세스에서 같이 돌린 테스트가 중단돼 기록이 빠진 경우로, 이 노드들은 정적 추정으로 대신한다.
- 결과: 정적 추정과 거의 같다 (detectable 기준 hit@1 0.38, hit@3 0.60, hit@5 0.64). 결함 문장이 실패 테스트에서 아예 닿지 않은 경우는 139건 중 1건뿐이라, 병목은 도달 여부가 아니라 너무 많은 문장이 함께 닿는 것(구분력)이다.
