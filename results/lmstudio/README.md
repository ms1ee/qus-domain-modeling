# PRDBench 결과 · LM Studio L0~L2

2026년 11월 29일부터 12월 9일까지 두 모델로 진행한 **432개 독립 실험**을 정리했다.
채점 가능한 실험은 430개다. [프로젝트별 비교표](summary/five_dimension_results.csv)에서
세 seed의 결과를 나란히 보고, [독립 실험별 기록](summary/summary.csv)에서 한 조건을 자세히 볼 수 있다.

[한글 요약 PDF](figures/feedback012-results.pdf) · [English PDF](figures/feedback012-results-en.pdf) ·
[프로젝트별 그래프 9쪽](figures/all-metrics-by-project.pdf) · [L3 시작 자료 복원](#restore-l3)

## 결과 요약

단위 테스트 항목별 통과 수를 해당 프로젝트의 채점 항목 수로 나누고, 채점 가능한 독립 실험에
동일한 가중치를 주어 평균했다. 시간은 미채점 실험까지 포함한 조건별 72회 평균이다.

| 모델 | 수준 | 채점 완료 | 평균 최종 통과율 | 평균 소요 시간 | 전 항목 통과 |
|---|---|---:|---:|---:|---:|
| Qwen3-Coder-30B | L0 | 72/72 | 41.08% | 2.4분 | 0 |
| Qwen3-Coder-30B | L1 | 72/72 | 41.51% | 22.7분 | 0 |
| Qwen3-Coder-30B | L2 | 72/72 | 41.04% | 25.3분 | 0 |
| gpt-oss-20b | L0 | 70/72 | 19.00% | 4.1분 | 0 |
| gpt-oss-20b | L1 | 72/72 | 31.52% | 42.9분 | 1 |
| gpt-oss-20b | L2 | 72/72 | 33.51% | 46.9분 | 2 |

이번 세 프로젝트에서 Qwen의 평균은 세 수준 모두 41%대였다. gpt-oss는 L0보다 L2에서
평균 통과율이 높았고, 실험당 소요 시간도 길었다. L0와 L1·L2는 수정 기회가 다르다.
개별 조건당 표본은 최대 3개이며 gpt-oss L0의 평균에는 두 건이 빠져 있다.
피드백의 상세 수준만 비교하려면 같은 수정 예산을 사용한 L1과 L2를 같은 조건끼리 비교한다.

## 실험 설계

두 모델 × 세 프로젝트 × 두 생성 방식 × PRD 네 종류 × 피드백 세 수준 × 세 seed로 구성했다.
각 독립 실험에서 모델을 다시 로드하고, 수정 이력은 해당 실험 안에서만 사용했다.

| 구분 | 조건 |
|---|---|
| 프로젝트 | 37 추첨 15항목, 44 지하철 11항목, 29 배달 9항목 |
| `direct` | PRD와 인터페이스로 코드 생성 |
| `modeling` | PRD에서 도메인 모델을 한 번 만들어 고정하고, PRD·인터페이스와 함께 코드 생성에 사용 |
| PRD | 원본 `vanilla`, 모호성 결함 `unambiguous_defect`, 완전성 결함 `complete_defect`, 일관성 결함 `consistent_defect` |
| L0 | 최초 유효 코드 평가 후 종료. 테스트 결과를 통한 수정 0회 |
| L1 | 전체 통과 수와 해당 실험의 수정 이력 제공. 최대 10회 수정 |
| L2 | L1에 항목별 상태 추가. 최대 10회 수정. 테스트 명령·오류 본문은 숨김 |
| Seed | 독립 반복 번호 `iter` 0·1·2에 각각 42·43·44 사용 |

| 모델 | 양자화 | 컨텍스트 | Temperature | Top-p | Top-k | Min-p | 반복 패널티 | 추론 강도 | CPU 스레드 |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| Qwen3-Coder-30B-A3B-Instruct | Q4_K_M | 32,768 | 0.7 | 0.8 | 20 | 0 | 1.05 | 미지정 | 10 |
| gpt-oss-20b | MXFP4 | 32,768 | 1.0 | 1.0 | 0 | 0 | 1.0 | medium | 8 |

전체 실행 설정과 배치별 커밋은 [experiment_config.json](experiment_config.json)에 기록했다.
[실행 방법](../../README_LMSTUDIO.md)과 [채점 항목 변경 내역](../../benchmark/PROVENANCE.md)도 함께 참고한다.
여기서 측정한 성능은 저장소에서 지정한 단위 테스트 범위에 한정된다.
공식 PRDBench 종합 점수, 전체 CLI 기능, 사람의 검토 및 도메인 모델 F1은 포함하지 않는다.

## 파일 선택 가이드

| 파일 | 행 수 | 확인할 내용 |
|---|---:|---|
| [five_dimension_results.csv](summary/five_dimension_results.csv) | 144 | 모델·프로젝트·생성 방식·수준·PRD별 세 seed의 점수, 평균 통과율, 시간, 토큰 |
| [summary.csv](summary/summary.csv) | 432 | seed별 최초·최고·최종 점수, 예산·요청·실패·비용 및 원본 배치 |
| [group_summary.csv](summary/group_summary.csv) | 144 | 위 다섯 조건별 수정·복구·실패 유형 등 상세 통계 |
| [model_level_summary.csv](summary/model_level_summary.csv) | 6 | 모델과 피드백 수준별 성능·비용 |
| [prd_model_level_summary.csv](summary/prd_model_level_summary.csv) | 24 | PRD·모델·수준별 성능·비용 |
| [project_pipeline_level_summary.csv](summary/project_pipeline_level_summary.csv) | 36 | 프로젝트·생성 방식·모델·수준별 성능·비용 |
| [rounds.csv](details/rounds.csv) | 3,950 | 최초 코드 요청, 수정·재요청별 점수, 복구, 변경 파일, 토큰, 시간 |
| [item_results.csv](details/item_results.csv) | 5,010 | 최종 보관 코드의 항목별 상태, 대표 실패 유형, 연결된 테스트 명령 개수 |

- `summary.csv`와 두 상세표는 `model`, `task`, `pipeline`, `feedback_level`, `prd`, `seed`를 함께 사용해 연결한다.
  한 실험에 여러 요청과 여러 채점 항목이 있으므로 각 상세표를 실험 단위로 먼저 집계하면 중복 합산을 피할 수 있다.
- 다섯 조건 비교표의 `project`, `method`, `defect`는 각각 `task`, `pipeline`, `prd`에 해당한다.
  모델명 `qwen`과 `gpt-oss`는 다른 표의 `Qwen3-Coder-30B`와 `gpt-oss-20b`다.
- `folder`는 원본 `output/` 기준 상대 경로다. `batch`는 묶어서 분석한 배치, `source_batch`는 실제 결과가 저장된 배치다.
  `item_id`는 `2.5.2b` 같은 문자열이므로 스프레드시트로 읽을 때 텍스트로 지정한다.

### 점수와 수정 횟수

- 연결된 명령이 모두 통과해야 한 항목에 1점을 준다. 44번은 15개 명령을 11항목으로 채점한다.
  수집 오류, 건너뜀, 시간 초과는 통과에 포함하지 않는다. 같은 import 오류가 여러 항목을 막을 수 있다.
- `initial_passed`는 처음 채점된 코드의 점수다. 빈 답변과 형식 오류는 수정 예산에서 제외하고
  같은 단계에서 최대 3회 재요청했다. L0에도 이 규칙이 적용된다.
- `round`는 0부터 시작하는 코드 요청 번호다. `budget_round`는 최초 생성 0과 이후 수정 단계를 가리킨다.
  `counts_as_repair`로 예산 사용 여부, `evaluation_executed`로 실제 재채점 여부를 확인한다.
- `passed`는 해당 요청에 기록된 점수, `active_passed`는 복구 처리 후 유지한 점수다.
  점수가 떨어지면 최고점 코드로 복구했다. 이 자료의 채점 완료 건은 모두 `best_passed`와 `final_passed`가 같다.
- `final_pass_rate_pct`는 0~100, `final_macro_measured`는 0~1 범위다.
  `final_macro_unscored_zero_scenario`는 미채점 건에 0을 부여해 본 별도 계산이다.

### 누락 및 집계 범위

- **미채점 2건**은 gpt-oss L0, 37번, seed 42에서 발생했다. 각각 `vanilla / modeling`,
  `unambiguous_defect / direct`다. 최초 응답과 재요청 3회가 모두 형식 오류여서 점수는 빈칸으로 두었다.
  비용에는 포함했다. 이 두 조건의 평균 통과율은 각각 seed 43·44로 계산했다.
- **토큰 누락 6건**은 gpt-oss L1의 요청 5건과 L2의 요청 1건이다. 총계가 비어 있으면
  `*_known`은 확인된 하한이고 `*_missing_requests`는 누락 요청 수다.
  추론 토큰은 출력에 포함된다. 총 토큰은 입력과 출력만 더한다.
- `elapsed_seconds`에는 해당 실험의 도메인 모델 생성, 거부된 응답, 재요청 및 테스트가 포함된다.
  실험 전 모델 로드 시간은 제외했다. `rounds.csv`에는 코드 요청만 있고 도메인 모델 생성 비용은 `summary.csv`에 포함된다.
- L2 모호성 결함 배치에서 API 오류로 중단된 gpt-oss 37번 modeling seed 42의 부분 기록은 제외했다.
  기존 21건과 재개 배치의 3건·12건을 합쳐 36건을 한 번씩 집계했다.
  L1 원본 PRD는 커밋 `5986911`, 나머지 배치는 `2c1cc66`에서 실행했다.

<a id="restore-l3"></a>
## L3 시작 자료 복원

**이 브랜치에서 `--feedback-level 3`은 상세 오류 피드백이다.** KG를 이용하는 L3는
[`feat/provenance-kg`의 실행기 `463d887`](https://github.com/ms1ee/qus-domain-modeling/blob/463d887dcffd556c6eba6d28d8c6aeb737340ea2/README_LMSTUDIO.md)를 사용한다.
아래 명령은 현재 실험과 분리된 새 작업 폴더에서 그 버전을 준비한다.

[시작 자료 목록](reproduction/index.csv) · [L2 seed 42 ZIP](reproduction/l2-seed42.zip) · [복원 도구](reproduction/restore.py)

- ZIP은 **두 모델 × 세 프로젝트 × 두 방식 × 네 PRD = 48개**의 L2 시작 상태를 담는다.
  L3 결과와 seed 43·44의 코드는 포함하지 않는다. 각 조건에서 실제로 처음 채점된 코드 한 벌을 보존했다.
  40개는 `rounds/000`, 8개는 첫 응답이 거절돼 `rounds/001`에서 시작한다.
- `inputs.json`, 모델링 결과, 최초 채점 대상 `src/`, 첫 수정 `prompt.txt`는 원본 바이트를 유지했다.
  `run.json`에는 최초 채점 전 거절 이력과 이후 L2 점수·사용량 기록을, `validation.json`에는 최초 항목별 판정을 담았다.
  서버 경로, 실행 인스턴스 식별자, 테스트 오류 본문과 원본 로그는 제외했다.
  후속 L2 코드 스냅샷과 모델 응답 전체를 보관하는 용도로는 사용할 수 없다.
- `index.csv`의 `trial_path`는 복원한 `output/` 기준 경로다. `initial_source_hash`는 최초 코드 묶음의 해시다.
  `summary.csv`의 `source_hash`는 최종 보관 코드에 해당한다.

### 1. 새 작업 폴더에 복원

이 결과를 받은 `feat/lmstudio-prdbench` 저장소 루트에서 실행한다. 복원 도구는 Python 표준 라이브러리만 사용한다.
인자 없이 실행하면 ZIP의 SHA-256, CRC, 파일 수와 실험 수만 검사한다. `--output`으로 지정한 경로가 이미 있으면 덮어쓰지 않고 중단한다.

```bash
python3 results/lmstudio/reproduction/restore.py
git fetch origin feat/provenance-kg
git worktree add --detach ../qus-l3-seed42 463d887dcffd556c6eba6d28d8c6aeb737340ea2
python3 results/lmstudio/reproduction/restore.py --output ../qus-l3-seed42/output
```

### 2. 모델 호출 없이 48개 조건 확인

새 폴더 안에서 실행한다. 기존 Python 환경을 쓸 경우 의존성을 확인하고
`PRDBENCH_PYTHON`을 그 환경의 Python 절대 경로로 지정한다.

```bash
cd ../qus-l3-seed42
python3.12 -m venv .venv
export PRDBENCH_PYTHON="$PWD/.venv/bin/python"
"$PRDBENCH_PYTHON" -m pip install -r requirements-lmstudio.txt

for prd in vanilla unambiguous_defect complete_defect consistent_defect; do
  ./run_lmstudio.sh --feedback-level 3 --initial-from auto \
    --projects 37 44 29 --pipeline both --prd "$prd" \
    --iters 1 --seed-base 42 --max-repairs 5 --max-response-retries 3 --dry-run
done
```

각 PRD의 실행 계획에서 `initial_mode`는 `level2`, `paired_initials`는 12개여야 한다.
실제 실험은 새 작업 폴더의 `README_LMSTUDIO.md`에 따라 LM Studio와 모델을 준비하고,
같은 서버의 다른 실험이 끝난 뒤 위 반복문에서 `--dry-run`을 빼고 실행한다.
같은 초기 코드를 선택해도 이후 모델 출력과 실행 시간은 달라질 수 있다.

### 3. 같은 수정 예산으로 비교

L2 원 실험은 최대 10회, 여기서 재현할 L3 실험은 최대 5회 수정한다. L2의 열 번째 수정까지 포함한
최종 점수를 그대로 쓰면 수정 예산이 달라진다. KG 실행기의 `eval/paired_report.py`는
최초 코드 해시와 재채점 결과가 같은 쌍에서 양쪽 모두 5회까지의 복구 후 유지 점수를 비교한다.
조기 종료한 실험은 마지막 유지 점수를 사용한다. 재요청도 사용 시간과 토큰에 포함한다.

두 실행기가 안내한 수정 한도는 10회와 5회로 다르다. `first_prompt_match`는 KG 블록과 이 한도 표기를
제외한 첫 수정 프롬프트의 일치 여부다. 과거 L2 기록에는 테스트 시간대가 없어 `null`로 보존했고,
지정한 L3 실행기는 테스트 프로세스에 UTC를 적용한다.
