# haiku-1210 분석 (15 task, Claude Haiku 5.5)

입력: `output/Claude-Haiku-5.5/haiku-1210/` (origin/prdbench 7d39544, 생성 커밋 c7594a0, 1,800 runs)

## RQ1 / 피드백 (`rq1_1210.py`)
- 셀 값 = task별 통과율(5회 합산 passed/total)의 15개 task 평균. results-1210.md 값과 같다.
- CI: 2단계 bootstrap(task 재표집 → task 안에서 run 재표집), 10,000회, seed 20261216.
- 대비(contrast)는 같은 task 표본을 양쪽에 써서 task 대응.
- `rq1_1210_cells.csv`, `rq1_1210_contrasts.csv`, `rq1_1210_recovery.csv`(하락 ≥10%p인 48개 조합의 R1, R2).

## RQ2 (출처 그래프 위치 추정)
- L0 결함 run 450개를 coverage로 재실행: `python -m provenance.coverage_run --output-root <haiku-1210만 있는 root> --only-defects --jobs 2`
- `python -m provenance.localize --reach coverage [--granularity line]` → `metrics_provenance_cov.csv`, `metrics_provenance_line.csv`
- `../rq3_stats.py .` → `rq2_stats.csv` (결함 PRD = task×결함 유형 단위 cluster bootstrap)
- `rq2_hitk.csv`: 네 방법 모두 점수가 있는 68개 조건의 hit@k (비관적 순위)
- 메모
  - task 43은 테스트 대부분이 프로그램을 subprocess로 실행해 coverage에 실행 함수가 잡히지 않는다(150 테스트 중 0). 43의 조건 3개는 ochiai 점수가 없어 비교에서 빠진다. 빠진 것을 실패로 세면 ochiai hit@1 0.347, hit@5 0.778 (72 조건).
  - coverage 재실행의 통과 여부가 공식 채점과 다른 테스트: 43과 47에서 각 30 run, 그 밖 12 run.
