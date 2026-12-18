## L2 vs L3-kgonly (Haiku 5.5, kg-1216)

- 출력: `output/Claude-Haiku-5.5/kg-1216/` (160 run). 생성 커밋 6e1b5b7, `kg_policy=kgonly-v1`, 최대 수정 5회.
- 조건: 29 complete·consistent·unambiguous, 44 complete × direct·modeling × L2·L3 × 10회.
- L3 = L2 문구 + 회차별 PG 근거(실행 함수·상수, 연결된 PRD 문장 최대 5개). 항목 ID, 테스트 이름, 오류 메시지는 주지 않는다. 결함 로그는 쓰지 않는다.
- 실행: 2026-12-16, Mac, `generate/run_kg.sh kg-1216 10 8`. 미완료 0, 근거 계산 실패 0, 응답 잘림 0. 조건별 요약은 `output/.../kg-1216/summary_kg.md`.
- 실행 순서상 L2 run이 대부분 L3보다 먼저 돌았다.
- v1은 시간 초과 항목을 근거에서 뺐다 (L3 run 2개의 9개 회차). 이후 `kgonly-v1.1`에서 수정.

| PRD | 경로 | L2 | L3 | 차이 [95% CI] |
|---|---|---|---|---|
| 29 complete | direct | 75.6 | 77.8 | +2.2 [−2.2, 7.8] |
| | modeling | 77.8 | 76.7 | −1.1 [−4.4, 2.2] |
| 29 consistent | direct | 55.6 | 53.3 | −2.2 [−6.7, 0.0] |
| | modeling | 57.8 | 56.7 | −1.1 [−4.4, 2.2] |
| 29 unambiguous | direct | 78.9 | 76.7 | −2.2 [−7.8, 3.3] |
| | modeling | 80.0 | 73.3 | −6.7 [−17.8, 2.2] |
| 44 complete | direct | 90.0 | 77.3 | −12.7 [−26.4, −2.7] |
| | modeling | 85.5 | 80.0 | −5.5 [−20.0, 5.5] |
| 합산 (결함 PRD 4개 단위 bootstrap) | | | | −3.7 [−7.2, −0.6] |

- 시간 초과가 대부분 회차에서 난 L3 run 2개를 빼면 합산 −2.2%p.
- 회차가 모두 assertion 실패일 때 다음 수정에서 실패 항목이 하나라도 통과한 비율: L2 0.21, L3 0.18.
- 파일 없이 답한 수정: L2 31/390, L3 64/396. PRD 모순·모호를 지적한 응답(키워드): L2 7, L3 23.
- 재현: `analysis/paper/README.md`.
