# kg15: L3(provenance 근거) 15개 task 결과 (논문 V.C)

- 모델: Claude Haiku 5.5. 15개 task × 결함 PRD 3종 × direct/modeling × 5회 = 450 runs.
- 실행 조건: `--feedback 3 --max-repairs 5`, KG policy `kgonly-v1.1`.
- 비교 대상: haiku-1210의 L2(같은 조건, 450 runs).

## 출력 폴더
| 폴더 | task | 코드 커밋 | 비고 |
|---|---|---|---|
| `output/Claude-Haiku-5.5/kg15-1218/` | 7 11 23 29 37 43 44 (210 runs) | 6b03f07 | pc1·맥북 분담 |
| `output/Claude-Haiku-5.5/kg15-1218r/` | 4 6 12 18 21 25 47 48 (240 runs) | b90cd6c | 재실행 |

- **재실행 이유**: kg15-1218의 나머지 8개 task는 pc1과 맥북의 `.venv`에 numpy·pandas·matplotlib·openpyxl·scipy가 없었다.
  - 그래서 테스트가 round 0부터 `ModuleNotFoundError`로 실패했고, 잘못된 피드백으로 수리가 진행됐다.
  - 이 결과는 무효로 보고 저장소에 넣지 않았다(실행한 기기에만 남아 있음).
  - b90cd6c는 실행 전에 이 패키지들을 확인한다.
- kg15-1218r의 맥북 쪽 run 15개는 두 번 중단돼 다시 돌렸다. 중단 원인은 잠자기·네트워크 타임아웃 9개, API 사용 한도 6개다.
  - 중단된 폴더는 맥북의 `output/archive/kg15-1218r-incomplete/`에 있다. 지우지 않았다.
  - 각 run의 재시도는 1회 이내다.
- `gen.config.pc1`, `gen.config.mac`: 두 기기의 실행 설정.

## 결과 (분석: `analysis/paper/kg15/`)
| | 수리 전 | 최종 |
|---|---|---|
| L2 (haiku-1210) | 80.0 | 90.9 |
| L3 | 81.0 | 90.9 |

- 차이 0.0 [−1.6, 1.7]. bootstrap은 task 단위 → task 안 run 단위의 2단계다. 라운드별 곡선도 겹친다.
- 90개 조건: L3가 높음 21, 같음 45, 낮음 24.
  - p<0.05(보정 없음)는 1개뿐이다: task 47 불일치 direct, −11.3.
- **근거에 결함 요구사항이 있었나**: 결함을 겨냥한 실패 항목(수정형 edit)의 67%에서 근거에 포함됐고, 1위는 23%다.
- **포함되면 고쳐졌나**: 다음 라운드 통과율은 포함 17%, 미포함 17%로 같다.
- **남은 실패**: 최종 실패의 83%가 결함이 겨냥한 항목이다. 이런 항목은 전체 항목의 52%다.
- **응답 행동**: 파일 없이 끝난 응답이 L3 12.6%, L2 6.5%다. PRD 결함을 지적한 응답(키워드 매칭)은 2.8%, 2.1%다.

## 재현
```bash
python analysis/paper/kg15/rq3_kg15.py <fb2·fb3 run을 모은 폴더> output/Claude-Haiku-5.5/haiku-1210 <out>
PYTHONPATH=. python analysis/paper/kg15/why_l3.py <같은 폴더> benchmark <out>
```
- `<fb2·fb3 run을 모은 폴더>`: haiku-1210의 결함 PRD fb2 run과 kg15-1218(r)의 fb3 run에 대한 링크를 한 폴더에 둔다.
