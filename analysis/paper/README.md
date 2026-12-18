# 논문 수치 재현 (Team 5 final paper)

repo 최상위에서 실행. bootstrap 10,000회, seed 20261216. API 호출 없음.

| 논문 | 스크립트 | 입력 | 결과 파일 |
|---|---|---|---|
| 7절 대상 적중 18/55, 18/20 | `rq1_stats.py <out>` | `output/*/*-1127` | `target_hits.txt`, `rq1_cells.csv`, `rq1_drops.csv` |
| 5.2절 Table (RQ2) | `rq3_stats.py <dir>` | feat/provenance의 `analysis/provenance_cov|provenance_line/metrics.csv`를 `<dir>/metrics_provenance_cov.csv`, `metrics_provenance_line.csv`로 | `rq3_stats.csv` (결함 PRD 9개 단위 cluster bootstrap) |
| 5.3절 Table (RQ3) | `rq4_stats.py output/Claude-Haiku-5.5/kg-1216 output/Claude-Haiku-5.5/haiku-1127 <out>` | kg-1216, haiku-1127 | `rq4_stats.csv` |
| 5.3절 의미 오류 회차 비교 | `rq4_strata.py output/Claude-Haiku-5.5/kg-1216 <out>` | kg-1216 | `rq4_strata.csv`, `rq4_steps.csv` |
| 5.3절 응답 수 (수정 보류 31/64, PRD 결함 지적 7/23) | `response_flags.py output/Claude-Haiku-5.5/kg-1216` | kg-1216 | 표준 출력 (키워드 매칭, 사람 분류로 교체 예정) |
| 6절 로컬 모델 실패 유형 | `fail_composition.py . <runnerC summary csv> <out>` | 1127 + feat/lmstudio-prdbench `results/lmstudio/summary/prd_model_level_summary.csv` | `fail_composition.csv` (Runner C 집계 단위 미확인) |

- RQ2 스크립트 이름이 `rq3_stats.py`, RQ3이 `rq4_*`인 것은 RQ를 3개로 합치기 전 번호를 따른 것이다.
- `failtypes.py`: 실패 유형 분류 (semantic = assertion, runtime, load = import·syntax·collection, timeout).
