# qus-domain-modeling

## Setup

```bash
conda create -n prdbench python=3.10 -y
conda activate prdbench
pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=..." > .env
```

## Usage

```bash
# 생성: PRD (-> 도메인 모델) -> 코드
python generate/generate.py <model> <task> <prd> <iters> <outdir> [--modeling] [--feedback {0,1,2,3}] [--max-repairs N]

# 채점: unit test
python eval/evaluate.py <model> <outdir> [--force]
```

```bash
python generate/generate.py Claude-Haiku-5.5 37 vanilla 10 vanilla10-1124
python generate/generate.py Claude-Haiku-5.5 37 vanilla 10 vanilla10-1124 --modeling
python generate/generate.py Claude-Haiku-5.5 37 vanilla 10 fb-1203 --feedback 2
python eval/evaluate.py Claude-Haiku-5.5 vanilla10-1124
```

- `--feedback`: 테스트 결과 피드백. 0(기본)은 단발 생성. 1·2는 생성 → 단위 테스트 채점 → 결과를 다음 user 턴으로 보내 수정 요청(멀티턴)을 모두 통과하거나 `--max-repairs`(기본 5)회까지 반복한다.
  - 1: `13 of 17 test items passed.`
  - 2: 1 + 실패 항목의 metric 제목(`detailed_test_plan.json`의 `metric`에서 ID를 뺀 것). 설명·오류 메시지·테스트 코드는 주지 않는다.
  - 3: 2 + KG 근거만 더한 ablation (`provenance/loop.py`, `kg_policy=kgonly-v1`, 보고서 표기 **L3-kgonly**). 채은 학생 LM Studio 실행기의 Level 3(`pg-3665973-code-repair-v5`: KG + 인터페이스 점검·이력·회귀 안내)과는 다른 정의이므로 결과를 섞지 않는다. 채점이 끝난 회차마다 그 회차의 `src/`를 coverage로 다시 실행해, 실패 항목의 테스트가 실행한 함수·상수와 그 코드와 단어를 공유하는 PRD 문장을 실패 항목 제목 아래에 붙인다. 항목 ID, pytest 노드 이름, 오류 메시지는 주지 않아 2와의 차이는 KG 근거뿐이다. 결함 로그는 읽지 않는다. `pip install pytest-cov coverage` 필요.
    - 회차별 `rounds/NN/kg/`에 `coverage.json`, `evidence.json`, `block.txt`(붙인 텍스트), `meta.json`(소요 시간, block sha256, 설정, 실패 시 오류)을 남기고, `usage.json`의 각 repair에 `kg` 요약을 둔다. 근거 계산이 실패한 회차는 `(not available for this round)`를 보내고 `kg.ok: false`로 따로 센다.
    - `generate/run_kg.sh <outdir> [iters] [jobs]`: 29(결함 3종) + 44 complete, direct·modeling에서 2와 3을 같은 코드 버전으로 함께 실행한다.
  - `--clarify` (2 또는 3과 함께): 수정 회차에서 모델이 `<clarify section="2.3">질문</clarify>`으로 제품 책임자에게 요구사항을 물을 수 있다 (`generate/clarify.py`, `oracle_rule=clarify-draft-v1`, **DRAFT**). 시뮬레이션된 제품 책임자는 결함 로그를 보고, 질문과 겹치는 편집이 있으면 원래 문장을, 없으면 "stands as written"을 다음 피드백에 붙인다. 결함 로그를 채점 밖에서 읽는 유일한 곳이며 `result.json`에는 남기지 않는다. 회차별 `rounds/NN/clarify.json`, `usage.json`의 `clarify` 요약. run 폴더 이름은 `-fb2c`, `-fb3c`.
    - `generate/run_clarify.sh <outdir> [iters] [jobs] [vanilla_iters]`: 29(결함 3종) + 44 complete와 두 과제의 vanilla(오탐 측정)에서 2c, 3c 실행.
  - 수정 응답은 바뀐 파일만 받고, 나머지 파일은 이전 회차 것을 유지한다.
  - run 폴더는 `<task>-<prd>-<pipeline>-fb<N>-iter-<i>/`. `rounds/NN/`에 회차별 `feedback.txt`(받은 피드백), `response.txt`, `src/`, `result.json`을 두고, 최종 `src/`와 `result.json`(`rounds`: 회차별 통과 수, `initial_passed`, `final_passed`, `gain`)을 run 폴더에 둔다. 주 지표는 마지막 회차 점수.
- 태그 정리(`eval/README.md`)는 생성 단계에서 자동으로 하고, 정리한 파일은 `tag_cleanup.txt`에 남긴다.

- `<prd>`: `benchmark/<task>/<prd>_PRD.md` (`vanilla`, `<type>_defect`). 결과는 `output/<model>/<outdir>/`에 쌓이고, 끝난 반복은 건너뛴다.
- 프롬프트는 실행마다 저장하지 않고 `gen.config`에 커밋 해시만 남기므로, 실험 전에 커밋한다.

## Structure

```
benchmark/
  PROVENANCE.md                 # PRDBench 출처, 테스트 수정 내역, 채점 제외 항목
  DEFECTS.md                    # 결함 정의와 주입 규칙
  interface_contracts.csv       # PRD에 없지만 테스트 때문에 interface에 남긴 줄
  <task>/vanilla_PRD.md
  <task>/<type>_defect_PRD.md   # 결함 PRD
  <task>/<type>_defect_log.json # 결함 위치와 대상 metric
  <task>/evaluation/            # 채점 테스트
generate/                       # config.py (모델, interface), prompt.py, generate.py, llm.py
eval/
  evaluate.py
  README.md                     # 채점 전 정리 (태그 정리 규칙)
output/<model>/<outdir>/        # 생성 결과, gen.config, result.json (git 제외)
```
