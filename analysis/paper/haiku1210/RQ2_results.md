# RQ2 결과: 실패한 테스트에서 결함 요구사항 찾기 (15 task, 논문 V.B)

## 무엇을 했나
- 입력: haiku-1210의 결함 PRD L0 run 450개(15 task × 결함 3종 × pipeline 2 × 5회). 피드백 없는 run만 쓴다.
- 조건: task × 결함 유형 × pipeline = 90개. 조건마다 그 조건의 5개 run을 합쳐 PRD 2장의 functional requirement(statement)에 순위를 매긴다.
- 정답(ground truth): defect log에서 수정된 요구사항 가운데, 그 수정이 겨냥한 테스트 항목이 실제로 실패한 것.
  - 이런 정답이 있는 조건은 72개이고, 정답 요구사항은 모두 180개다.
  - 삭제된 요구사항은 순위를 매길 수 없어서 빠진다.
- defect log는 채점에만 쓴다. 프롬프트와 그래프에는 쓰지 않는다.
- 비교한 방법
  - **Provenance, Ochiai**: 실패 항목이 실행한 코드와 용어가 겹치는 정도(reach)를 쓰고, 통과 항목과 대비해 순위를 매긴다(soft Ochiai).
  - **Provenance, reach only**: 실패 항목의 reach만 쓴다(통과 항목 대비 없음).
  - **Provenance, lines**: Ochiai와 같지만 함수 대신 실행된 줄 단위로 연결한다.
  - **Text of failed items**: 코드 없이, 실패 항목의 test plan 문구와 요구사항이 공유하는 용어로 순위를 매긴다.
  - **Random**: 같은 후보 수와 정답 수에서 무작위로 고를 때의 기대값.
- 지표: hit@k(정답이 상위 k에 있는 조건의 비율), MRR. 동점은 정답에 불리하게 처리한다.
- 95% CI: 결함 PRD(task × 결함 유형) 36개 단위로 bootstrap 10,000회, seed 20261216.

## 결과 (네 방법 모두 순위를 낸 68개 조건)

| 방법 | hit@1 | hit@3 | hit@5 | MRR |
|---|---|---|---|---|
| Provenance, Ochiai | 0.35 [0.22, 0.49] | 0.62 [0.49, 0.74] | 0.81 [0.70, 0.90] | 0.54 [0.43, 0.64] |
| Provenance, reach only | 0.34 | 0.54 | 0.75 | 0.50 |
| Provenance, lines | 0.34 | 0.54 | 0.68 | 0.49 |
| Text of failed items | 0.43 [0.26, 0.59] | 0.68 [0.51, 0.83] | 0.82 [0.70, 0.94] | 0.60 [0.47, 0.72] |
| Random (기대값) | 0.09 | 0.26 | 0.40 | – |

- 모든 방법이 무작위보다 크게 높다.
- **Text가 모든 k에서 그래프와 같거나 높다.** 차이는 유의하지 않다(hit@1 차이 −0.07 [−0.26, 0.12]).
- 3개 task(1127)에서 Ochiai가 앞섰던 결과는 15개 task에서는 유지되지 않았다.
- **도달은 되는데 구별이 안 된다.**
  - 실패 테스트가 정답 요구사항에 닿지 못한 경우는 함수 단위에서 180개 중 11개뿐이다(그중 8개는 task 43).
  - 대신 같은 함수가 같은 절의 여러 요구사항과 용어를 공유해서, 정답과 이웃 요구사항을 가르지 못한다.
- 줄 단위로 좁히면 더 나빠진다. 정답 180개 중 52개에 닿지 못한다.
- Text가 특히 강한 task: 7(Board game statistics), 47(Library management).
  - 두 task 모두 test plan 문구가 PRD 문장과 거의 같아서 모든 조건에서 정답을 1위로 올렸다.
- 빠진 4개 조건
  - task 43의 3개: 테스트가 프로그램을 별도 프로세스(subprocess)로 실행해서 coverage에 실행 코드가 잡히지 않는다(테스트 150개 중 0개).
  - task 11 consistent modeling 1개: 줄 단위 방식이 어떤 요구사항에도 닿지 않았다.
  - 빠진 조건을 실패(0)로 세도 Ochiai hit@1은 0.347이라 결론은 같다.
- 그림: `fig/fig_rq2_hitk.pdf`(k = 1–10, `rq2_hitk.csv`)

## 파일
| 파일 | 내용 |
|---|---|
| `metrics_provenance_cov.csv` | 조건 × 방법별 hit@1/3/5/10, MRR, first_rank (함수 단위) |
| `metrics_provenance_line.csv` | 같은 내용, 줄 단위 |
| `rankings_func.csv`, `rankings_line.csv` | 조건별 상위 10개 요구사항과 점수(정답에 *) |
| `spectra.csv` | 조건별 실패·통과 항목 수, 정답 수, 도달 가능한 정답 수 |
| `rq2_stats.csv` | cluster bootstrap 결과(위 표의 CI) |
| `rq2_hitk.csv` | hit@k 곡선 데이터 |
| `coverage_l0_defect.tgz` | 450개 run의 테스트별 coverage(재현용) |

## 재현
```bash
# 저장소 루트, feat/prdbench-kg, numpy pandas matplotlib openpyxl scipy coverage pytest 필요
mkdir -p /tmp/rq2root/Claude-Haiku-5.5
ln -s $PWD/output/Claude-Haiku-5.5/haiku-1210 /tmp/rq2root/Claude-Haiku-5.5/
python -m provenance.coverage_run --output-root /tmp/rq2root --out cov --only-defects --jobs 2
python -m provenance.localize --output-root /tmp/rq2root --out loc_func --reach coverage --coverage-dir cov
python -m provenance.localize --output-root /tmp/rq2root --out loc_line --reach coverage --granularity line --coverage-dir cov
python analysis/paper/rq3_stats.py <metrics가 있는 폴더>   # rq2_stats.csv (스크립트 이름은 예전 번호 체계 그대로)
```
- coverage 재실행의 통과 여부는 공식 채점과 일부 다르다: task 43·47에서 각 30 run, 그 밖에서 12 run.
- 순위 계산에는 coverage 재실행의 실패·통과를 쓴다.
