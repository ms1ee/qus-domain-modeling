# qus-domain-modeling

LM Studio로 처음 실험하는 팀원은 **[LM Studio 실험 안내](README_LMSTUDIO.md)**부터 읽으면 됩니다.

**37·44·29·11·18번** 다섯 프로젝트의 [L0~L3 본실험 결과](results/lmstudio/study6v4-s42r5/README.md)와
[RQ2 결함 요구사항 탐색 결과](results/lmstudio/study6v4-s42r5/rq2/README.md)를 공유합니다.
6번은 두 결과의 집계에서 제외했습니다.

## Setup

```bash
conda create -n prdbench python=3.10 -y
conda activate prdbench
pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=..." > .env
```

## Usage

```bash
# 생성·검증·수정: PRD (-> 고정 도메인 모델) -> 코드 -> 단위 테스트
python generate/generate.py <model> <task> <prd> <iters> <outdir> [--modeling] [--max-repairs 20]

# 저장된 회차 평가의 무결성 확인 및 집계 (기존 단일 생성 결과는 여기서 채점)
python eval/evaluate.py <model> <outdir> [--force]
```

```bash
python generate/generate.py Claude-Haiku-5.5 37 vanilla 10 vanilla10-1124
python generate/generate.py Claude-Haiku-5.5 37 vanilla 10 vanilla10-1124 --modeling
python eval/evaluate.py Claude-Haiku-5.5 vanilla10-1124
```

- `<prd>`: `benchmark/<task>/<prd>_PRD.md` (`vanilla`, `<type>_defect`). 결과는 `output/<model>/<outdir>/`에 저장한다. 새 실험은 새 `<outdir>`를 사용한다.
- 각 요청의 프롬프트·응답을 저장하며, `gen.config`에도 커밋 해시와 실행 조건을 남긴다.
- `--force`는 `run.json`이 없는 기존 단일 생성 결과에만 적용된다. 수정 실험의 회차별 근거는 덮어쓰지 않는다.
- 벤치마크 테스트 수정 내역과 채점 제외 항목: `benchmark/PROVENANCE.md`

## LM Studio: Qwen3-Coder-30B-A3B-Instruct / gpt-oss-20b

공유한 결과와 같은 범위로 L0~L3 본실험을 실행하려면 프로젝트를 37 → 44 → 29 → 11 → 18 순서로 지정한다.

```bash
./run_lmstudio.sh --study --project-first --projects 37 44 29 11 18
```

seed 42 하나로 최초 코드 80개를 네 단계에서 비교하며 L1~L3는 각각 최대 5회 수정한다.
각 프로젝트를 마치면 `output/studies/<이름>/projects/<번호>/`에 64건의 결과를 집계하고 마지막에 총 320건을 저장한다.
18번에 필요한 NumPy 설치 방법은 [LM Studio 실험 안내](README_LMSTUDIO.md)를 참고한다.

기존 단일 배치에서 37·44·29번을 기본 설정으로 실행하려면 아래 명령을 사용한다.

```bash
./run_lmstudio.sh
```

기본값은 `both`, 모델·프로젝트·방식별 독립 실험 3회, 최초 생성 후 최대 10회 수정이다.
두 모델 × 세 프로젝트 × 두 방식 × 3회 = 총 36개 독립 실험을 순차 실행한다.
모델·프로젝트·방식·독립 반복마다 새 인스턴스를 로드하고 종료 시 해제한다.
한 독립 실험의 최초 생성과 수정 요청은 같은 인스턴스를 사용한다.
테스트 미통과 상태로 수정 예산을 소진하면 결과를 저장하고 다음 독립 실험으로 진행한다.

`--feedback-level`에서 1은 점수, 2는 점수와 항목별 상태, 3은 **2와 출처 그래프(PG) 근거**, 4는 상세 오류를 제공한다.
네 수준 모두 회차별 점수·변경 파일·동일 코드 반복 이력을 전달하며, 이력에도 선택한 피드백 수준을 적용한다.
`--feedback-level 0`은 수정 없이 최초 유효 코드만 평가하며 빈 응답·형식 오류 재요청은 유지한다.
Level 3은 현재 미통과 항목을 생성 코드와 PRD 문장에 연결해 **코드만 수정**한다.
현재 버전은 공개 인터페이스, PRD와 구현의 차이, 같은 실험에서 반복된 실패를 하나의 출처 그래프로
전달한다. 근거가 충분하면 먼저 검토할 위치와 다른 해석을 제시한다. `--feedback-level 3`으로 실행한다.
`--feedback-level 3 --initial-from auto --dry-run`으로 같은 모델·프로젝트·PRD·방식·seed의 Level 2 최초 코드가 준비됐는지 확인한다.
`--initial-from fresh`는 새로 생성한다. Level 2 코드를 재사용하면 독립적으로 다시 채점하고,
첫 평가 전 빈 응답이나 형식 오류가 있었던 경우 그 상태와 요청 번호를 복원한다. 이후의 Level 2 수정 결과는 전달하지 않는다.
Level 3 v5는 반복된 문제, 이미 시도한 대안과 통과한 항목의 실행 경로도 보여준다.
[같은 수정 횟수에서 비교하는 방법](README_LMSTUDIO.md#level-2와-같은-수정-횟수에서-비교하기)을 참고한다.
기존 Level 3의 상세 오류 조건은 4로 옮겼다. 새 결과는 `kg_policy`로 구분한다.
[PG 구성과 기록 항목](README_LMSTUDIO.md#level-3-출처-그래프를-활용한-코드-수정)을 참고한다.
기본값은 1이다. 기본 3회 반복은 seed 42·43·44, `--iters 5`는 42·43·44·45·46으로 반복하며,
`--seed-base`로 시작값을 바꿀 수 있다. 두 모델의 컨텍스트는 32,768,
gpt-oss의 추론 강도는 medium이다.

```bash
./run_lmstudio.sh --dry-run
```

입력은 기본 `vanilla`이며, `--prd`로 저장소에 포함된 결함 PRD 하나를 선택할 수 있다.

```bash
./run_lmstudio.sh --prd unambiguous_defect --dry-run  # 선택·파일 존재 확인만
./run_lmstudio.sh --prd unambiguous_defect           # 선택한 PRD로 실험
```

선택지는 `vanilla`, `unambiguous_defect`, `complete_defect`, `consistent_defect`다.
생성 응답의 문서화된 태그 오류는 파일 반영 전에 자동 정리하고 원본·정리 내역을 보존한다.
범위와 기존 결과 처리 방법은 [평가 안내](eval/README.md)를 참고한다.

설치, 모델·샘플링·CPU/GPU 설정, `direct`/`modeling`의 차이, 대화 관리, 실행 옵션,
결과 경로, 문제 확인 방법은 **[README_LMSTUDIO.md](README_LMSTUDIO.md)**에 정리했다.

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
  README.md                     # 자동 태그 정리, 기존 수동 절차, 결과 무결성
output/<model>/<outdir>/        # 생성 결과, gen.config, result.json (git 제외)
```
