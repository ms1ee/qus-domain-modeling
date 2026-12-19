# oracle15-1219: 결함 위치 oracle 본 측정 (15 task, 논문 V.C 보강)

- 모델 Claude Haiku 5.5, 코드 `38c986d` (`generate/run_oracle15.sh`)
- 15 task × 결함 PRD 3종 × direct/modeling × 5회 = 450 runs
  - pc1: task 4 6 7 11 12 18 21 23 (240)
  - 맥북: 25 29 37 43 44 47 48 (210)
- 조건 `fb2o` (oracle-loc-draft-v1, 파일럿과 같음)
  - L2 피드백 + 결함 edit이 겨냥한 실패 항목마다 그 요구사항의 **현재 PRD 문구**를 준다. 삭제된 경우는 섹션만 준다.
  - 정답(원래) 문구는 주지 않는다.
  - 수리 프롬프트는 L2와 같다.
- defect log는 이 위치 메시지를 만드는 데에만 쓴다(Jay 승인 예외).
- 실행 상태: 중단·재시도 0, 패키지 오류 0, API·크레딧 오류 0.
  - 맥북의 `No module named 'config'/'system'` 2건은 생성 코드의 구조 오류다(L2에도 같은 종류가 있음).
- `gen.config.pc1`, `gen.config.mac`: 두 기기 설정.

## 결과 (`analysis/paper/oracle15/`)
최종 통과율, 결함 PRD, task별 통과율의 15 task 평균. CI는 2단계 bootstrap이다.

| | L2 (haiku-1210) | L3 (kg15) | Oracle | Oracle − L2 [95% CI] |
|---|---|---|---|---|
| direct | 91.2 | 91.2 | 91.2 | 0.0 [−2.5, 2.5] |
| modeling | 90.7 | 90.7 | 91.1 | +0.4 [−2.0, 2.7] |
| 전체 | 90.9 | 90.9 | 91.2 | +0.2 [−1.5, 2.0] |

- **결함 유형별**: 모두 ±1.8%p 이내이고 CI가 0을 포함한다. 불일치 결함이 +1.5 [−1.8, 5.1]로 가장 크다.
- **라운드별 곡선**: 세 조건이 겹친다(`oracle15_rounds.csv`).
- **결함 대상 실패 항목의 다음 라운드 수리율**: L2 18.5%, L3 18.0%, Oracle 21.7%.
- **최종 실패 중 결함 대상 항목 비율**: L2 83%, L3 83%, Oracle 80%.
- **round 0**: Oracle 79.1, L2 80.0으로 배치마다 다르다. run 안에서 수리로 오른 폭은 Oracle 12.1, L2 10.9, L3 9.9%p다.
- **해석**: 결함 요구사항의 위치를 정확히 알려 줘도 최종 통과율은 L2와 같다. 병목은 위치가 아니라 의도된 내용이 없다는 데 있다.

## 재현
```bash
PYTHONPATH=<feat/prdbench-kg 체크아웃> python analysis/paper/oracle15/oracle15.py \
  <prdbench의 haiku-1210> <kg15-1218,kg15-1218r> output/Claude-Haiku-5.5/oracle15-1219 <benchmark> <out>
```
