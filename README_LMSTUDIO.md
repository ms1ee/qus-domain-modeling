# LM Studio 실험 안내

이 문서는 `feat/lmstudio-prdbench` 브랜치에서 **Qwen3-Coder-30B-A3B-Instruct와
gpt-oss-20b로 PRDBench의 37·44·29번을 실행하는 방법**을 설명한다.
처음에는 아래 빠른 시작을 따라 하고, 설정과 결과 해석이 필요할 때 뒤의 항목을 보면 된다.

## 1. 무엇을 비교하는 실험인가

| 프로젝트 | 내용 | 현재 채점 범위 |
|---|---|---|
| 37 | 회사 행사 추첨 시스템 | 15개 지표 / 15개 테스트 명령 |
| 44 | 베이징 지하철 요금 계산 시스템 | 11개 지표 / 15개 테스트 명령 |
| 29 | 음식 배달 주문 배정 시스템 | 9개 지표 / 9개 테스트 명령 |

PRD를 읽어 Python 코드를 만들고, 저장소의 단위 테스트로 검증한 뒤 실패 내용을
모델에 전달해 수정한다. 모델이 직접 셸 도구를 선택해 작업하는 에이전트 방식과는 다르다.
파일 반영과 테스트 실행은 이 저장소의 실행기가 담당한다.

- 기본 입력은 `benchmark/<번호>/vanilla_PRD.md`다. `--prd`로 이미 준비된 결함 PRD를 선택할 수 있다.
  실행 중 PRD에 새 결함을 생성하거나 주입하는 기능은 아니다.
- 기본 실행은 두 모델 × 세 프로젝트 × `both`(두 방식) × 3회 = **36개 독립 실험**이다.
- **독립 실험마다 모델을 새로 로드하고 종료 시 해제**한다. 같은 실험 안의 코드 수정은 같은 인스턴스를 사용한다.
- 기본 피드백은 **1: 전체 통과 수만 전달**이며, 독립 반복의 seed는 **42 → 43 → 44**다.
- 피드백 1·2·3·4 모두 **회차별 점수·변경 파일·동일 코드 반복 이력**을 전달한다.
  이력의 테스트 정보에도 선택한 피드백 수준을 적용한다.
- 기존 상세 오류 피드백은 **4**로 옮겼다. **3은 Level 2에 출처 그래프 근거를 추가**해 코드 수정을 요청한다.
- Level 3에서 `--initial-from auto`를 쓰면 같은 조건의 Level 2 최초 코드로 시작한다. 자세한 내용은 아래 Level 3 절을 참고한다.
- 기본 실험은 **최초 생성 + 최대 수정 10회**이며, 채점 대상이 모두 통과하면 바로 끝난다.
  빈 응답·형식 오류는 수정 횟수에서 제외하고 같은 단계에서 최대 3회 추가 요청한다.
- `--feedback-level 0`은 **수정 없이 최초 유효 코드만 평가**한다. 빈 응답·형식 오류 재요청은 유지한다.
- 이 점수는 저장소의 단위 테스트 채점 결과다. PRDBench 전체 공식 점수,
  CLI 인수 테스트, human inspection까지 완료했다는 뜻은 아니다.
- 테스트의 원본 대비 변경·제외 항목과 해석상 한계는 [PROVENANCE](benchmark/PROVENANCE.md)를 참고한다.
  37번의 대화형 제어 항목 2.3.2·2.3.3은 현재 단위 테스트 채점에서 제외된다.

## 2. 현재 연구 서버에서 빠르게 시작하기

`/home/kg` 서버에는 Python 환경, Node.js, LM Studio SDK와 두 모델이 준비되어 있다.
**같은 서버에서 다른 실험이 모델을 사용 중이면 그 실험이 끝난 뒤 시작한다.**
아래 상태 확인 명령은 모델을 로드하거나 해제하지 않는다.

```bash
cd /home/kg/qus-domain-modeling
export PATH="$HOME/.lmstudio/bin:$PATH"
lms server status
lms ps --json

# 실행 계획만 확인: 모델 요청·로드·파일 생성 없음
./run_lmstudio.sh --dry-run

# 서버가 실행 중이고 로드된 모델 목록이 비어 있을 때 시작
./run_lmstudio.sh
```

기본 순서는 **Qwen 37 → 44 → 29 → gpt-oss 37 → 44 → 29**다.
각 프로젝트에서 `direct` 3회 후 `modeling` 3회를 실행한다.
**모델 × 프로젝트 × 방식 × 독립 반복**마다 `새 모델 로드 → 생성·검증·수정 → 모델 해제`를 반복한다.
예를 들어 Qwen 37번 direct의 seed 42 실행을 마치면 해제하고, seed 43은 새 인스턴스로 시작한다.
direct에서 modeling으로 넘어갈 때도 새로 로드한다. 기본 배치는 총 36번의 로드·해제 주기를 가진다.
진행 중인 모델을 수동으로 해제하거나 같은 배치를 한 번 더 시작하지 않는다.

터미널 연결이 끊겨도 계속 실행하려면 tmux 안에서 시작한다.

```bash
tmux new-session -s lmstudio
cd /home/kg/qus-domain-modeling
./run_lmstudio.sh
```

`Ctrl+B`를 누른 뒤 `D`로 화면에서 나올 수 있다. 이미 실행 중인 세션은
`tmux attach -t lmstudio`로 다시 확인한다. 새로 실행할 필요가 없다.

## 3. 다른 서버에서 처음 준비하기

현재 실행기는 **Linux/Bash, NVIDIA GPU와 `nvidia-smi`, Python, Node.js, LM Studio**를
전제로 한다. 파일 잠금에 `fcntl`을 사용하고, GPU 메모리는 실행기 호스트의 GPU 0에서
측정하므로 LM Studio도 같은 서버에서 실행하는 구성이 기준이다.
macOS/Windows나 원격 GPU 서버에서 그대로 동작하는 구성으로 검증하지 않았다.

확인한 개발 환경은 Python **3.12.3**, Node.js **18.19.1**, LM Studio JS SDK **2.1.0**이다.
생성 모델에는 Python 3.10 문법과 표준 라이브러리만 사용하도록 지시한다.
현재 연구 서버는 RTX 2070 SUPER 8 GiB와 약 62 GiB RAM을 사용하며, 모델 가중치 일부는
CPU/RAM에 둔다. 이 사양은 확인 환경이며 모든 프로젝트의 성공이나 실행 시간을 보장하지 않는다.

### Python 환경

저장소를 받은 후 루트에서 실행한다.

```bash
python3.12 -m venv .venv
export PRDBENCH_PYTHON="$PWD/.venv/bin/python"
"$PRDBENCH_PYTHON" -m pip install -r requirements-lmstudio.txt
```

`run_lmstudio.sh`의 기본 Python 경로는 `/home/kg/.venvs/prdbench/bin/python`이다.
다른 환경에서는 **`PRDBENCH_PYTHON`을 셸에서 export**해야 한다. 이 변수는 래퍼가
Python을 실행하기 전에 읽으므로 `.env`에만 넣어서는 적용되지 않는다.
LM Studio 실행에는 Anthropic 패키지나 Claude API 키가 필요 없다.
Level 3은 `coverage`와 `pytest-cov`를 사용한다. 이전 가상환경에서는 위의 패키지 설치 명령을
해당 환경의 Python으로 한 번 더 실행한다. 배치는 모델을 로드하기 전에 두 패키지를 확인한다.

### 모델과 서버

LM Studio와 `lms` CLI를 설치한 환경에서 다음 모델을 다운로드한다.
이미 같은 양자화 파일이 있으면 다시 받을 필요가 없다.

```bash
export PATH="$HOME/.lmstudio/bin:$PATH"
lms get qwen/qwen3-coder-30b@q4_k_m --gguf
lms get openai/gpt-oss-20b --gguf
```

Qwen은 **Q4_K_M**, gpt-oss는 **MXFP4**를 선택한다. 다른 양자화는 현재 설정 검증에서
거절된다. 단순히 GGUF 파일명이 비슷한 것만으로는 충분하지 않으며 아래 모델 키로
LM Studio에서 로드할 수 있어야 한다.

```bash
# 서버가 꺼져 있을 때 실행
lms server start --port 1234
lms server status
lms ps --json
```

배치 실행 전에는 모델을 수동으로 미리 로드하지 않는다. 배치가 자신의 식별자로
로드한다. 기존 모델이 있으면 재사용하거나 강제 해제하지 않고 중단한다.

### JavaScript SDK

기본 탐색 경로는 다음과 같다.

```text
~/.lmstudio/extensions/plugins/lmstudio/rag-v1/node_modules/@lmstudio/sdk/dist/index.mjs
```

이 파일이 없는 환경에서는 SDK를 별도로 설치하고 실제 경로를 지정할 수 있다.

```bash
npm install --prefix .lmstudio-sdk @lmstudio/sdk@2.1.0
export LMSTUDIO_SDK_PATH="$PWD/.lmstudio-sdk/node_modules/@lmstudio/sdk/dist/index.mjs"
```

설치 폴더는 Git에서 제외된다. `node`가 PATH에 있어야 하며, HTTP API뿐 아니라
같은 호스트·포트의 SDK WebSocket 연결도 필요하다.

## 4. 모델 설정

실험 설정의 기준 파일은 [generate/lmstudio_profiles.json](generate/lmstudio_profiles.json)이다.
다음 값은 이 실험에서 고정한 기본값이다. 모두 모델 제작사의 권장값이라는 의미는 아니다.
샘플링 값은 요청마다 API로 전달하므로 LM Studio 화면의 기본값과 달라도 요청값이 적용된다.

| 항목 | Qwen3-Coder-30B-A3B-Instruct | gpt-oss-20b |
|---|---|---|
| 이 저장소의 모델 선택 이름 | `Qwen3-Coder-30B` | `gpt-oss-20b` |
| LM Studio 모델 키 | `qwen/qwen3-coder-30b` | `openai/gpt-oss-20b` |
| 양자화 | Q4_K_M | MXFP4 |
| temperature | 0.7 | 1.0 |
| top_p / top_k | 0.8 / 20 | 1.0 / 0 |
| repeat_penalty / min_p | 1.05 / 0 | 1.0 / 0 |
| seed | 반복별 42, 43, 44, … | 반복별 42, 43, 44, … |
| reasoning_effort | 지정하지 않음 | medium |
| CPU expert 배치 비율 | `0.85` | `0.5` |
| 백엔드 CPU 스레드 | `10` | `8` |

공통 자원·요청 설정은 다음과 같다.

| 항목 | 설정과 의미 |
|---|---|
| CPU/GPU | 위 비율만큼의 레이어에 있는 MoE expert를 CPU에 두고, 나머지는 가능한 한 GPU에 배치 |
| CPU 스레드 | 프로필의 모델별 `runtime.cpu_threads`를 모델 로드 시 적용. 아래 설명 참고 |
| 컨텍스트 | 두 모델 모두 32,768로 고정. 다른 크기의 기존 모델은 거절하며, 메모리 부족 또는 로드 후 GPU 여유 768 MiB 미만이면 중단 |
| KV cache | GPU에 배치, F16, KV 양자화 비활성화 |
| Flash Attention / 동시 예측 | 활성화 / 1개 |
| 출력 상한 | API의 `max_tokens=-1`. 실제 출력은 컨텍스트와 모델의 종료 조건에 제한됨 |
| 입력 예산 | 실제 컨텍스트 − 출력 여유 8,192 − 템플릿 여유 1,024토큰 |
| API 재시도 | 최초 요청 후 최대 5회, 1/2/4/8/16초 대기. 일시적 연결·HTTP 오류에만 적용 |
| 시간 제한 | API 연결 10초, 응답 대기 상한 없음. 테스트 명령마다 60초 |

출력 여유 8,192는 입력을 너무 많이 넣지 않기 위한 예약량이며 **출력 길이의 상한은 아니다**.
두 모델의 입력 예산은 각각 23,552토큰이다. 실제 로드값은 결과의
`*-runtime.json`에서 확인한다. 고정 시드도 하드웨어·런타임이 다르면 동일 출력을 보장하지 않는다.

**CPU 스레드는 이제 실행기가 로드 단계에서 적용한다.** 이전에는 네이티브 설정과
`prediction_config.cpuThreads`가 10이어도, 이 서버의 llama-server는 `--threads 7`로
시작했다. 추론 요청의 `cpuThreads`를 바꿔도 이 스레드 풀은 바뀌지 않았다.
현재는 SDK의 공개 옵션 `llamaCppArgumentsOverride`로 `--threads`만 교체한다.
모델 YAML을 따로 편집할 필요는 없다.

프로필의 공통 `runtime`에 모델별 `models.<모델 키>.runtime`을 중첩 병합한다.
CPU expert 비율은 레이어 수 기준의 배치 설정이며, 전체 가중치 바이트 중 CPU 비중을
정확히 뜻하지 않는다. 실제 레이어 수로 변환할 때 반올림이 개입한다.
스레드 로드 설정은 결과의 `load_config.llamaCppArgumentsOverride`에서 확인한다.
이 기록에는 스레드 관련 설정만 저장한다.
`prediction_config.cpuThreads`는 네이티브 추론 기본값을 별도로 기록한 것이며
실제 백엔드 스레드 풀 크기와 같다고 해석하면 안 된다. 이 값이 다르다는 이유로 실행을 막지는 않는다.

이 방식은 현재 설치된 SDK 2.1.0과 CUDA llama.cpp 런타임 2.73.0에서 실제 서버 인자까지
확인했다. `llamaCppArgumentsOverride`는 실험적 SDK 옵션이므로 다른 버전/백엔드에서는
지원 여부와 로드 로그를 확인해야 한다.

2026-11-27 하드웨어 측정 결과와 조건은
[CPU/GPU 속도 측정 기록](docs/benchmarks/2026-11-27-lmstudio-runtime.md)에 있다.
컨텍스트 32,768·F16 KV cache·양자화·샘플링·gpt-oss medium은 유지했다.

같은 최초 생성 입력으로 512토큰을 생성한 2회 중앙값은 다음과 같다.
수정 입력까지 포함하면 출력 속도 향상은 Qwen 약 17~18%, gpt-oss 약 49~52%였다.

| 모델 | 기존 출력 토큰/초 | 변경 후 출력 토큰/초 | 측정 중 최소 GPU 여유 |
|---|---:|---:|---:|
| Qwen | 23.55 | 27.64 | 1,216 MiB |
| gpt-oss | 21.87 | 32.53 | 928 MiB |

약 1만 9천 토큰 입력의 메모리 검사도 완료했다. 이는 현재 서버에서 측정한 짧은 요청의
속도이며, 전체 PRDBench 실행 시간이나 통과율의 개선을 보장하는 수치는 아니다.

## 5. 실험 과정과 대화 관리

```text
direct:   PRD + 인터페이스 ──────────────────────→ 코드 생성
modeling: PRD → 도메인 모델 1회 생성·고정
                PRD + 인터페이스 + 도메인 모델 → 코드 생성

코드 생성 → 문서화된 태그 정리·경로 검증 → 파일 반영 → 단위 테스트
                         ├─ 모두 통과 → 종료
                         └─ 미통과 → 최신 상태로 입력 재구성 → 코드 수정 → 다시 검증
                                      최대 10회 수정 후 미통과해도 종료
```

인터페이스는 [generate/config.py](generate/config.py)에 있는 모듈 경로·클래스·함수·인자 계약이다.
코드 생성·수정에 제공하며, 도메인 모델 생성에는 PRD만 제공한다.

`text-only-final-v1` 정책으로 두 LM Studio 모델에 같은 **고정 시스템 메시지**를 보낸다.
도구가 없는 환경임을 명시하고, 추론 후 요청한 형식의 결과를 비어 있지 않은 최종 답변으로
반환하도록 안내한다. 도메인 모델 생성과 코드 생성·수정에 모두 적용한다. 이 메시지는
이전 실험 내용을 포함하지 않으며 입력 토큰 계산에도 포함된다.
원인 재현과 검증 결과는 [2026-11-28 응답 형식 보완 기록](docs/benchmarks/2026-11-28-output-contract.md)에 정리했다.

각 수정 요청에는 **고정 PRD·인터페이스·도메인 모델 + 현재 생성 코드 전체 + 선택한 수준의
검증 피드백 + 수정 이력**을 넣는다. 이전 대화를 계속 붙이거나 별도 LLM 요약을 호출하지 않는다.

| `--feedback-level` | 모델에게 전달하는 테스트 결과 |
|---|---|
| `0` | 테스트 피드백과 수정 이력 없이 최초 유효 코드만 1회 평가하고 종료. 빈 응답·형식 오류의 재요청은 유지 |
| `1` (기본) | 현재·과거 회차의 통과 수 / 전체 항목 수. 예: `8/9`. 실패 항목 식별자는 전달하지 않음 |
| `2` | 1번 + 현재 모든 항목의 pass/fail, 과거 회차별 실패 항목. 오류·skip·timeout도 현재 결과와 이력에서 fail로 표시 |
| `3` | 2번과 같은 결과·이력에 실행 경로, 공개 인터페이스와 구현의 차이, PRD 충돌 근거, 동일 실험에서 반복된 구현 패턴을 추가 |
| `4` | 기존 Level 3의 상세 피드백: 상세한 원래 상태, 실패 함수·명령·오류 로그와 그 안에 노출된 테스트 코드, 과거 회차별 실패 항목의 원래 상태 |

2026-12-10부터 기존 Level 3의 동작을 Level 4로 옮겼다. Level 0·1·2와 기본값 1은 유지한다.
이 변경 전 결과의 `feedback_level: 3`은 당시의 **상세 오류 조건**이다.
현재 Level 3은 `kg_policy=pg-3665973-code-repair-v5`다. 이전 `v1`은 2장 함수 단위 연결을 사용했고
`v2`는 실행 줄과 PRD 전체의 관련 근거, Level 2 최초 코드 재사용을 도입했다.
`v3`은 공개 인터페이스와 반복 관측을 추가했다. `v4`는 코드에서 확인할 수 있는 연산을 PRD와 비교하고
검토 우선순위, 연속 반복, 실제로 바뀐 함수와 연산을 기록했다. `v5`는 Level 2 최초 평가 전의
응답 상태를 복원하며, 반복된 오류와 시도한 대안, 기존에 통과한 항목의 실행 경로를 보여준다.
요약과 수동 재실행 검사에서는 과거 결과와 구분한다.

테스트 파일 전체를 추가로 읽어 모델에 제공하지 않는다. 테스트 코드가 오류 로그에 없으면
별도로 추출하지 않는다. **수정 이력도 같은 수준으로 제한한다.** 1번에는 과거 실패 항목을
넣지 않고, 2·3번의 검증 결과와 이력에는 원래 오류 상태·메시지·테스트 함수·명령·테스트 코드를 넣지 않는다.
3번의 별도 PG 근거에는 생성 코드와 공개 입력에서 확인한 문제 후보와 그 우선순위가 표시된다.
파일 블록 형식·프로토콜 오류 안내는 기록하며, 다음 요청이 허용되면 전달한다.
level 0도 빈 응답·형식 오류 재요청에는 응답 형식 안내를 제공하지만 테스트 결과는 제공하지 않는다.
연구자용 상세 평가 결과·오류 로그·이력·토큰 통계는 수준과 관계없이 모두 저장한다.
아직 유효한 검증 결과가 없을 때는 0점으로 만들지 않고 미측정으로 알린다.

`RepairHistory`는 1·2·3·4 수준에서 공통으로 회차, 점수, 변경 파일, 응답 상태,
동일 코드가 있었던 회차(`repeat_of_round`), 해당 점수를 얻은 테스트 회차(`validation_round`)를 전달한다.
형식 오류나 동일 코드 재제출로 테스트를 다시 실행하지 않은 경우에도 이전 점수의 출처를 알 수 있다.
처음부터 유효한 평가가 없으면 점수와 테스트 회차는 `null`이다. 모델·프로젝트·방식·독립 반복 간에는
이력을 공유하지 않는다. 이전 코드 전체·응답 원문·모델의 추론 내용을 누적하는 기능은 아니다.

1·2·3·4 수준 모두 최근 두 회차에는 코드 해시를 추가하고, 이전 회차는 구조화한 짧은 이력으로 전달한다.
Level 3은 각 이력 범위에서 KG 근거를 먼저 줄인다. 입력이 여전히 크면 오래된 이력 → 최근 이력 → 오류 본문 순으로 줄인다. 오류 본문은 4번의 테스트 오류나
모든 수준의 응답 형식 안내를 뜻한다. 필수 입력도 들어가지 않으면
PRD·도메인 모델·코드를 자르지 않고 `context_limit`으로 중단한다.
`context.json`에 선택한 `feedback_level`, 실제 `history_mode`, `error_chars`, `omissions`를 기록한다.
충분한 입력 예산이 있으면 `history_mode=full`, 축소 시 `recent` 또는 `none`이다.
level 0은 정책상 `history_mode=none`이며, 컨텍스트 부족으로 이력을 생략했다는 뜻은 아니다.

### Level 3 출처 그래프를 활용한 코드 수정

Level 3은 Level 2와 같은 항목별 pass/fail과 이력에 출처 그래프(PG) 근거를 더한다.
**PRD·Interface·제공 파일·도메인 모델은 고정하고 코드만 수정한다.** 실행기는 코드를 대신 수정하지 않는다.
[팀의 원본](https://github.com/ms1ee/qus-domain-modeling/tree/366597306967a28c23a9c8e2e3d1fb81e48881dd/provenance)을
[실험 실행기](generate/provenance)에 옮겼다. v5는 공개 인터페이스 점검, 요구사항과 구현 비교, 수정 이력을
하나의 PG로 제공한다. 별도 모드 선택은 필요 없다.

#### 같은 Level 2 최초 코드로 비교하기

먼저 모델을 로드하지 않고 비교 대상을 확인한다. 아래 예는 두 모델의 44번 일관성 결함, direct, seed 42에 해당한다.

```bash
./run_lmstudio.sh --feedback-level 3 --initial-from auto --projects 44 \
  --prd consistent_defect --pipeline direct --iters 1 --dry-run
```

계획의 `initial_mode`가 `level2`인지 확인한다. `paired_initials`에는 모델별 출처와 해시가 표시된다.
실제 실행에서는 `--dry-run`을 뺀다. 최대 수정 횟수는 기본 10회다.

| 시작 옵션 | 동작 |
|---|---|
| 생략 | 배치 실행기는 선택한 모델과 PRD에 현재 수정 정책의 Level 2 기록이 있으면 짝을 찾는다. 해당 기록이 전혀 없으면 새로 생성한다. |
| `--initial-from auto` | 모든 조합에 대응하는 Level 2 최초 코드를 요구한다. 비교 실험에 추천한다. |
| `--initial-from BATCH` | 지정한 배치에서만 찾는다. 재개한 실험은 `BATCH1,BATCH2,BATCH3`처럼 공백 없이 지정할 수 있다. |
| `--initial-from fresh` | 최초 코드와 modeling의 도메인 모델을 새로 생성한다. |

- 이 옵션은 LM Studio Level 3 전용이다. 직접 `generate/generate.py`를 호출하면 생략 시 새로 생성한다.
- `output/<모델>/<배치>` 아래의 완료된 Level 2에서 모델·프로젝트·PRD·방식·seed로 짝을 찾는다.
  중단된 시행과 구형 수정 정책은 제외한다. 누락·중복·해시 불일치 시 모델 로드 전에 중단한다.
  후보가 둘 이상이면 원하는 배치를 지정한다. 한 배치 안에서 재사용과 신규 생성을 섞지 않는다.
- 벤치마크·고정 입력·최초 평가 기록과 생성 파일 해시를 대조한다. 형식 재요청 때문에 최초 평가가
  `rounds/001` 이후일 수 있다. 최초 평가 코드와 고정 도메인 모델을 가져온다.
  최초 평가 전의 `empty_response`·`format_error`는 상태와 번호만 복원한다. 거부된 응답 원문,
  Level 2의 이후 수정본과 수정 결과, 다른 seed의 기록은 전달하지 않는다. 모델은 독립 실험마다 새로 로드한다.
- 예를 들어 Level 2에서 첫 요청이 형식 오류이고 요청 1에서 처음 코드를 평가했다면 Level 3에서도
  첫 수정 요청은 모델에 2번으로 보인다. 저장 폴더는 최초 재평가 `rounds/000`, 첫 수정 `rounds/001`이다.
  `context.json`의 `prompt_round`와 `restored_initial_attempts`로 두 번호를 대조할 수 있다.
  복원한 이력은 신규 요청 수와 수정 예산, 토큰 집계에 들어가지 않는다.
- 새 출력 폴더의 `rounds/000`에서 테스트를 다시 실행한다. 이 단계에는 LLM 요청이나 응답 파일이 없다.
  이후 재평가 결과를 사용하며 모두 통과하거나 `--max-repairs 0`이면 종료한다.
  `initial_recheck_match`는 총점 일치, `initial_item_recheck_match`는 항목별 통과 여부 일치를 뜻한다.
  불일치 시 로그에 경고하고 새 평가로 계속 진행하므로 분석에서 따로 확인한다.
- `initial_batch`, `initial_source_round`, `initial_source_hash`, `initial_baseline_passed`가 출처다.
  `reused_llm_seconds`와 `reused_*_tokens`에는 Level 2의 모델링과 최초 유효 코드까지의 재요청을 포함한다.
  새 실행의 요청 수·토큰·시간에는 이 비용을 더하지 않는다. 대신 최초 재채점은 `evaluation_count`에 포함된다.

#### 실패에서 요구사항까지 연결하는 방식

1. 각 채점 명령을 별도 프로세스에서 한 번 실행한다. JUnit으로 채점하고 pytest-cov로 생성 코드의
   실행 줄을 수집한다. 실행 추적 시간은 테스트 시간과 기존 60초 제한에 포함된다.
2. 미통과 명령에서 실행된 함수, 조건문과 계산식의 AST, 실제로 실행된 본문을 함께 본다.
   함수 단어 일치도와 실행 줄 단서를 결합한다. 클래스와 상수는 간접 근거다.
   실행 정보가 부족하면 AST 호출 관계를 깊이 2까지 추정하고 `static`으로 표시한다.
3. 문법·import·테스트 수집 오류는 실행되지 않은 기능의 호출 경로를 추측하지 않는다.
   오류는 관련 파일이나 선언을 고르는 데만 쓴다. 파싱 위치는 생성 코드에서 다시 구하고,
   최상위 모듈로 명시된 파일의 상대 import를 표시한다. 패키지 내부의 상대 import는 허용한다.
   공개 속성이 실제 클래스에 선언됐는지도 확인한다. 상속, 동적 속성, 해석할 수 없는 데코레이터가 있으면
   누락 판단을 보류한다. 원본 테스트·함수명·오류 본문·기대값은 PG에 넣지 않는다.
   근거가 없으면 Level 2 정보로 진행한다.
4. 결함 주입 범위인 **2장의 목록 문장**을 우선 순위화하고, 선택한 PRD 전체에서 관련 규칙과
   상충하는 근거를 찾는다. 단위 환산, 같은 조건의 구간·증가량, 상반된 표현, 상위 규칙 등을 Python으로 비교한다.
   예를 들어 44번의 2.3절과 4.2절에서 32km 초과 시 적용하는 서로 다른 증가량을 함께 보여줄 수 있다.
   기준점부터 연속된 예시 구간의 폭, 방향을 나타내는 용어, 같은 조건의 다른 구간을 비교한다.
   충돌 후보별로 각 해석을 뒷받침하는 관측을 한 건씩만 제시한다. 같은 예시를 여러 표로 세지 않는다.
   어느 쪽이 정답인지는 지정하지 않는다. 삭제된 문장의 원문은 복원하지 않는다.
5. 항목별 상위 3개에 관계를 최대 2개 연결한다. 구현 검토에 필요한 문장은 추가로 표시한다.
   같은 연결 경로는 묶고 문장 원문은 한 번만 넣는다. 입력 예산이 부족하면 1개로 줄이고
   충돌 비교, 구현 검토와 PG 이력을 뺀다.
   그래도 초과하면 PG를 생략한다. 실제 전송 내용은 `prompt.txt`로 확인한다.
   모델에 보내지 않는 분석용 순위는 `kg.json`에 최대 5개까지 남긴다.
6. 동일 평가의 재요청에서는 근거를 재사용한다. 최고점 복구 후에는 복구된 평가와 코드 해시를 사용한다.
   캐시는 해당 독립 실험에서만 사용한다. 그래프 생성과 근거 선택에는 별도 LLM 호출이 없다.

#### 모델이 받는 수정 우선순위와 이력

- 전체 근거를 전달할 때 `Review first`로 첫 검토 위치를 한 곳 표시한다. 파싱·import 문제나 공개
  인터페이스 불일치가 확인되면 먼저 보여준다. 그다음에는 대안을 뒷받침하는 근거가 있는지,
  미통과 항목이 얼마나 많이 연결됐는지, 동일한 관측이 몇 회 이어졌는지 순으로 구현 후보를 정렬한다.
  기존 항목별 경로와 PRD 근거도 유지한다. 실행기는 수정 순서를 강제하거나 코드를 자동 수정하지 않는다.
- `kg.json`의 `failing[].reviews`에 함수·줄·PRD 문장 번호와 구현 관측을 기록한다.
  예를 들어 한 메서드가 정방향으로만 연결을 저장하면 역방향을 호출부에서 처리하는지도 확인하도록 안내한다.
  공개 인터페이스에서 입력 단위가 확인되면 구간 경계, 증가 폭, 기준점과 나눗셈의 올림 시점을 비교한다.
  정렬·제외 조건, 상태 전환, 우선순위, 공개 설정값을 읽는 코드가 같은 모듈에 있는지도 제한적으로 검사한다.
  실행 줄 근거는 `coverage`, 정적 추정은 `static`, 모듈 내 설정 확인은 `module scan`으로 표시한다.
- 같은 미통과 항목·실패 유형·연산이 활성 평가에서 연속으로 나타나면 `streak`가 증가한다.
  2회부터 반복을 표시하고 3회부터 유지된 로직을 강조한다. 4회부터는 근거가 뒷받침하는 다른 해석을
  우선 검토하도록 안내한다. 상충하는 방향·증가 폭의 보강 근거가 없거나 양쪽을 모두 지지하면 선택을 보류한다.
  후보를 묶을 때는 모두 같은 대안을 지지해야 제안한다. 재요청은 횟수를 늘리지 않으며 복구된 코드는
  복구 당시의 그래프를 다시 사용한다. 이력은 독립 반복 간에 공유하지 않는다.
- 공개 인터페이스와 대조한 구문 오류, 최상위 모듈의 상대 import, 패키지와 모듈의 이름 충돌,
  속성 누락 후보도 반복을 추적한다. 2회부터 연속 관측을 표시하고 3회부터 실행을 막은 항목 수를
  함께 보여준다. 4회부터 우선순위가 가장 높은 문제에 해결을 먼저 요청한다.
- 확인 가능한 대안은 이미 평가한 후보와 비교한다. 최고점 복구로 폐기한 후보에서도 관측한 대안은
  시도한 요청 번호와 복구 여부를 표시한다. 현재 코드의 반복 횟수에는 폐기한 후보를 포함하지 않는다.
  관측 가능한 연산에 한정하므로 표시가 없는 시도가 있었을 수도 있다.
- 통과한 항목에서 실제로 실행한 함수 중 최대 5개를 보여준다. 미통과 항목과 공유하는 함수를 우선한다.
  과거 수정으로 통과를 잃은 항목은 현재 통과 여부와 함께 안내한다. 코드 변경은 모델이 결정하며,
  총점이 하락할 때만 최고점으로 복구하는 규칙은 유지한다.
- `kg.json`의 `observations`에는 공개 선언과의 차이, 실행된 코드의 나눗셈·경계 비교와
  PRD 수치의 대응 등을 기록한다. 명시적 수치 단서가 없으면 관련 정의의 AST가 같은지 비교할 수 있다.
  점수만 같아도 같은 실수로 판단하지 않는다. `history`에는 같은 항목·실패 유형·구현 패턴이
  관측된 이전 평가 번호를 기록한다. `alternative`에는 같은 코드 심벌에서 달라진 수치 표현을 기록한다.
  PG를 만든 활성 평가만 비교하며 형식 재요청, 동일 평가 재사용, 복구로 폐기된 후보는 이 이력에 추가하지 않는다.
  이 자료만으로 특정 구현이 실패 원인이라고 확정할 수 없다.

#### PG 지표 읽는 법

`run.json`, 유효한 `result.json`, `summary.csv`와 `summary.json`에서 확인한다.

| 지표 | 집계 기준 |
|---|---|
| `kg_build_count`, `kg_seconds` | 새로 만든 그래프 수와 구축·텍스트 변환 시간 합계. 캐시 재사용과 pytest 시간 제외 |
| `kg_failed_items`, `kg_linked_items` | 새 그래프마다 미통과 채점 항목과 PRD 문장까지 연결된 항목을 누적 |
| `kg_coverage_items`, `kg_static_items` | 실행된 함수 또는 정적 추정 함수가 있는 항목을 새 그래프마다 누적. 여러 명령이 있는 항목은 두 수치에 모두 포함될 수 있음 |
| `kg_request_count`, `kg_feedback_count` | 평가 후 실제로 요청을 시작한 횟수와 그중 근거를 포함한 횟수. 형식 재요청 포함 |
| `kg_interface_items` | 새 그래프마다 공개 Interface 근거가 연결된 미통과 항목 수를 누적 |
| `kg_input_tokens` | 동일한 코드와 이력을 유지하고 PG만 뺀 입력과의 토큰 차이 합계. 입력 토큰에 이미 포함되며 측정 불가 시 `null` |
| `kg_feedback_rate` | 근거 포함 횟수 / 평가 후 요청 횟수. 해당 요청이 없으면 `null` |
| `kg_interface_mismatch_count` | 최상위 모듈의 상대 import와 공개 속성 누락 후보 수. 같은 그래프에서 같은 파일·위치·내용은 한 번만 집계 |
| `kg_blocked_test_rate` | 문법·import·수집 오류로 차단된 pytest 명령 수 / 실제 실행한 명령 수. 최초 평가 포함 |
| `kg_blocker_resolution_rate` | 이전에 차단된 채점 항목 중 새 후보에서 모든 명령이 pass 또는 fail까지 도달한 비율. 기능 실패도 차단 해소에 포함 |
| `kg_evidence_coverage` | 각 요청에서 실제로 전달한 근거가 있는 미통과 항목 수 / 요청별 전체 미통과 항목 수. 공개 인터페이스 근거와 재요청 포함 |
| `kg_evidence_change_rate` | 근거에 나온 파일을 하나 이상 변경한 후보 수 / 파일 근거를 전달하고 평가한 수정 후보 수 |
| `kg_repeated_failure_rate` | 새 그래프에서 이전과 같은 실패 유형·구현 패턴이 하나 이상 반복된 항목 수 / 현재와 과거 양쪽에 관측이 있는 미통과 항목 수 |
| `kg_item_repair_rate` | 수정 직전 미통과 항목 중 새 후보에서 통과한 비율 |
| `kg_regression_rate` | 수정 직전 통과 항목 중 새 후보에서 미통과로 바뀐 비율 |
| `kg_persistent_failure_rate` | 수정 직전 미통과 항목 중 새 후보에서도 미통과인 비율 |
| `kg_behavior_candidates` | 새 그래프별 구현 검토 후보 수의 합계. 같은 심벌·종류·연산 위치는 여러 항목에서 공유해도 한 번만 집계 |
| `kg_function_change_rate` | 전달한 함수 중 후보에서도 같은 경로와 이름으로 확인된 함수의 AST 변경 비율. 주석·공백·docstring은 제외 |
| `kg_passing_function_change_rate` | 직전 통과 항목이 실행한 함수 중 수정 전후를 비교할 수 있는 함수의 AST 변경 비율. 표시 한도와 관계없이 집계하며 실제 통과 손실은 `kg_regression_rate`로 측정 |
| `kg_pattern_change_rate` | 전달한 구현 관측 중 수정 전후 모두 식별된 연산의 값이 달라진 비율 |
| `kg_pattern_unknowns` | 수정 후 같은 연산을 찾을 수 없는 건수. 위 변경률과 불일치 해소율 분모에서 제외 |
| `kg_mismatch_resolution_rate` | 비교 가능한 권고 대상 연산과 공개 설정 읽기 후보 중 대상 패턴이 확인된 비율 |
| `kg_alternative_adoption_rate` | 실제 전달한 대안 중 수정 코드에서 해당 패턴을 확인한 비율. 확인 불가 건도 분모에 포함 |

비율은 분모가 0이면 `null`이다. 수정 전후 비교는 실제 재평가한 후보만 대상으로 하고,
직전 활성 코드와 최고점 복구 전 후보를 비교한다. 재요청과 재평가하지 않은 동일 코드는 이 비교에서 제외한다.
항목별 비교 수는 `record.json`의 `kg_evaluation`, 전달한 파일 목록은 `kg.shown_files`에서 확인한다.
`kg_effect`에는 항목별 개선·회귀·계속 실패 목록과 비교한 함수, 연산별 수정 전후 값이 남는다.
복잡한 수식이나 간접 호출은 놓칠 수 있다. 패턴 일치는 모델의 수정 의도나 기능 정답을 보장하지 않는다.
파일 수정 자체가 근거 채택을 증명하지는 않는다. 이 통합 조건의 실험으로 각 기능의 효과를 독립적으로 추정할 수 없다.

최초 생성 후 통과했거나 수정 예산이 없으면 그래프를 만들지 않는다.
`rounds/001/kg.json`은 001번 **요청으로 전달할 근거**를 담는다. 실제 근거의 원본 회차와
코드는 `validation_round`, `source_hash`로 확인한다. `record.json`의 `kg.delivery`는
`shown`, `no_links`, `context_limit` 중 하나다. 최종 전달 내용은 `prompt.txt`에서 확인한다.

#### Level 2와 같은 수정 횟수에서 비교하기

아래 조건은 별도로 지정할 때만 적용된다. 두 모델, 세 프로젝트, 두 방식, 네 PRD와 seed 42를
조합해 총 48개를 실행한다. 독립 실험당 최대 5회 수정하며 각 단계의 응답 재요청 한도는 3회다.

```bash
set -e
series="paired_$(date +%Y%m%d_%H%M%S)"
for prd in vanilla unambiguous_defect complete_defect consistent_defect; do
  ./run_lmstudio.sh --feedback-level 3 --initial-from auto --projects 37 44 29 \
    --pipeline both --prd "$prd" --iters 1 --seed-base 42 --max-repairs 5 \
    --max-response-retries 3 --run-name "${series}_${prd}"
done
/home/kg/.venvs/prdbench/bin/python eval/paired_report.py output/batches/"${series}_"* \
  --csv "output/${series}.csv" > "output/${series}.json"
```

이미 완료한 배치는 마지막 명령에 해당 폴더들을 직접 지정한다. CSV는 새 파일 이름을 사용한다.
같은 조건의 사전 검증과 본실험을 동시에 넣으면 중복으로 처리한다. 비교기는 생성 과정과 분리돼 있다.

- 모든 피드백 수준에서 단위 테스트를 실행하는 하위 프로세스의 시간대를 UTC로 고정한다.
  예를 들어 37번의 날짜가 들어간 파일명을 검사할 때, 한국 시간 자정부터 오전 9시 전까지
  로컬 날짜와 UTC 날짜가 달라 생기던 채점 차이를 방지한다. 실행기와 로그의 시간대는 유지한다.
  실행 계획, `manifest.json`, `run.json`, `result.json`과 요약에는 `test_timezone`을 기록한다.
  쌍별 비교 결과의 `l2_test_timezone`과 `l3_test_timezone`은 각각의 기록을 사용한다.
  시간대를 기록하지 않은 과거 실험은 JSON에서 `null`, CSV에서 빈칸으로 표시한다.
- Level 3의 수정 예산을 기준으로 Level 2의 `budget_round`를 자른다. 5회라면 형식 재요청과
  복구까지 처리한 5번째 수정의 `active_passed`를 비교한다. 조기 통과 시 마지막 점수를 사용한다.
- `first_prompt_match`는 두 수준의 첫 수정 입력에서 PG 블록과 수정 한도 표기 차이를 제외한 일치 여부다.
  Level 2가 10회를 안내받고 Level 3이 5회를 안내받았다면 그 차이는 실제 입력에 남아 있다.
  `baseline_limit`과 `budget`으로 확인한다. 입력이 없는 경우 일치 여부는 `null`이다.
- JSON의 `overall`과 `groups`는 독립 실험별 통과율을 같은 비중으로 평균한다. `delta_pp`는
  Level 3에서 Level 2를 뺀 퍼센트포인트 차이다. `trials`와 CSV에는 각 쌍의 지표가 있다.
  검색 지표에서 비교 대상이 없는 값은 평균에서 제외한다.
- 시간에는 최초 재채점에 해당하는 평가 시간과 수정 단계 전체를 포함한다. 요청·토큰은 수정 중
  재요청까지 포함하며 최초 코드와 도메인 모델 생성은 제외한다. `*_known`은 확인된 부분 합계다.

#### 실험 후 검색 품질 평가

종료된 배치 또는 개별 실험 폴더를 지정한다. 아래 예에서는 연구 서버의 Python 환경을 사용한다.

```bash
/home/kg/.venvs/prdbench/bin/python eval/provenance_report.py output/batches/pg44-pilot-s42
```

별도 분석기가 JSON을 표준 출력에 쓴다. 생성·수정 과정에는 결함 주입 기록의 정답을 전달하지 않는다.
분석기는 실행 시점의 PRD와 대조한 후 `*_defect_log.json`의 변경 문장과 대상 항목을 이용한다.

- `ranked`는 새로 구축한 그래프의 실패 항목 중 비교할 변경 문장이 있는 수다. 그래프 재사용은 중복 집계하지 않는다.
  실제 오류 원인과 주입 기록에 명시된 영향 대상은 다를 수 있다. import 오류로 연결을 보류한 경우에도
  대상 문장이 있다면 검색 실패로 계산한다.
- `linked_ranked`는 `ranked` 중 PRD 문장 후보가 실제로 있는 수다. `linked_hit@K`는 이 항목들만
  분모로 사용한다. 인터페이스만 연결된 경우는 제외한다. 검색을 보류한 경우도 포함하는 `hit@K`와 함께 본다.
- K가 1·3·5일 때 `hit@K`는 관련 변경 문장이 하나라도 검색된 비율, `precision@K`는 일치 수를 K로 나눈 값,
  `recall@K`는 일치 수를 해당 항목의 변경 문장 수로 나눈 값이다. `mrr`은 저장된 순위에서 최초 일치 순위 역수의 평균이다.
  미검색은 0이다. `deleted_only`와 `no_target`은 별도 집계하고 검색 평균에서 제외한다. 비교 대상이 없으면 평균은 `null`이다.
- `conflict_candidates`는 그래프별 중복을 뺀 충돌 후보 쌍의 누적 수다. `flagged_targets`는 후보 쌍에
  주입 대상 문장이 포함된 항목 수다. 실제 충돌 여부의 판정 정확도는 별도 정답 쌍이 있어야 측정할 수 있다.
- `item_repair_rate`는 평가를 실제로 실행한 수정 후보에서 직전 실패 항목이 통과로 바뀐 비율이다.
  최고점 복구 전 후보 기준이며 PG의 인과 효과를 직접 의미하지 않는다.

### 피드백 없이 최초 코드만 평가: level 0

`--feedback-level 0`은 테스트에 실패해도 수정을 요청하지 않는다. 유효 범위의
`--max-repairs`를 함께 지정해도 **실제 수정 예산은 0**으로 고정하며 실행 계획·manifest·run.json에
0을 기록한다. 최초 응답이 빈 응답이나 파일 블록 형식 오류이면 기존
`--max-response-retries`만큼 추가 요청한다. 기본값 3에서는 코드 응답을 최대 4회 요청한다.

- 유효한 코드 응답: 단위 테스트 1회 실행 → 결과 저장 → 해당 독립 실험 종료.
- 빈 응답·형식 오류가 한도까지 반복: 테스트 미실행, 점수 `null`, `response_retry_limit`로 종료 후 다음 독립 실험 진행.
- 문법/import/기능 오류가 있는 유효 파일 응답: 실제 평가 결과를 저장하고 종료. 이를 형식 오류로 취급해 재요청하지 않는다.
- 잘린 응답·프로토콜 오류 등은 기존 응답 처리 정책을 유지하며, 0인 수정 예산으로 추가 코드 수정을 요청하지 않는다. API·평가기 자체의 오류에 대한 배치 중단 정책도 유지한다.

`modeling`의 도메인 모델 생성은 코드 요청 전에 1회만 수행한다. 코드 형식 재요청 때문에
도메인 모델을 다시 만들지 않는다. `--iters 3`은 seed 42·43·44의 독립 실험 3회이며,
각각 모델 재로드와 별도 결과 저장을 유지한다. 따라서 level 0은 **테스트 기반 수정이 없는 조건**이고,
형식 재요청을 포함해 모델을 정확히 한 번만 호출하는 조건은 아니다.
추가 코드 응답도 원하지 않으면 `--max-response-retries 0`을 함께 지정한다.

모든 항목을 통과하면 `passed`, 평가했지만 미통과하면 기존 상태값 `repair_limit`을 사용한다.
후자의 `max_repairs=0`, `repairs_used=0`은 수정 없이 평가를 끝냈다는 뜻이다.
`LatestValidation`에는 `feedback_enabled: false`, `RepairHistory`에는 빈 목록을 넣는다.
연구자용 평가 로그·요청 수·토큰 사용량은 재요청까지 포함해 기존처럼 저장한다.

2026-11-27 수정 이력 확장 전에는 1·2번에서 이력을 제외했다. 이전 실행과 새 실행은 입력 조건이
다르므로 같은 피드백 번호만으로 동일 조건으로 취급하지 않는다. 배치의 `manifest.json`에 기록된
커밋과 회차별 `prompt.txt`·`context.json`으로 구분한다. 변경 사항은 새 실험에서 적용한다.

수정 요청은 변경할 파일의 **전체 내용**을 `<file path="src/...">...</file>`로 받아 적용한다.
도메인 모델, 요구사항, 제공 데이터, 채점 테스트는 수정하지 않는다.
`empty_response`와 `format_error`는 수정 예산을 소비하지 않고 현재 코드를 유지한다.
`--max-response-retries 3`은 최초 생성/각 수정 단계에서 **최대 3회 추가 요청**을 뜻한다.
즉 한 단계의 응답 요청은 최대 4회이며 모두 거부되면 `response_retry_limit`로 해당 실험을
끝내고 다음 독립 실험으로 넘어간다. 잘린 응답·프로토콜 오류·도구 호출·동일 코드 응답은
기존대로 예산을 소비한다. 이 별도 응답 재요청과 HTTP 통신 재시도는 서로 다른 개념이다.

`<file>` 내부의 명백한 unified diff/patch (`@@`, `diff --git`, `*** Begin Patch`,
`---`/`+++` 파일 헤더)는 `format_error`로 거부한다. Python 문자열·주석 안의 정상적인
패치 예시는 보존한다. 실행기가 패치를 적용하거나 프로그램을 임의로 고치지는 않는다.
일반 문법 오류를 적용 전에 거부하는 기능은 추가하지 않았다.

새 후보의 점수가 이전 최고점보다 **엄격하게 낮으면** 검증된 최고점 코드로 복구한다.
점수가 같으면 새 후보를 유지한다. 실패한 후보 코드와 평가 결과는 해당 요청 폴더에
그대로 보존하고, 복구본은 그 아래 `restored/src/`에도 기록한다. 복구할 최고점 스냅샷의
해시가 맞지 않으면 무결성 오류로 중단한다. 복구 자체는 새로운 모델 요청·평가가 아니다.
다음 요청의 `CurrentCode`와 `LatestValidation`은 항상 복구 후 활성 상태를 가리킨다.
1·2·3·4 피드백 수준의 이력에 후보 점수, 복구 여부와 활성 점수를 구분해 전달하며,
level 1에는 테스트 함수·오류 상세를 추가하지 않는다.

이 정책은 `best-rollback-response-retries-v1`으로 manifest/run/summary에 기록한다.
기존 실험은 다시 쓰지 않으며, 이전 정책의 결과와 같은 실험 조건으로 간주하지 않는다.

완결된 응답에는 **두 모델에 동일한 자동 태그 정리**를 적용한다. Python 문자열 밖의
독립된 `</parameter>`·`</invoke>` 줄을 제거하고, 닫히지 않은 파일 블록이 동일 경로로
재출력된 경우 마지막 완결 내용을 사용한다. `documented-tags-v2`는 마지막 Python 파일 블록
뒤에 남은 독립된 여분 `</file>` 줄도 제거한다. 파일·문자열 경계가 명확할 때만 적용하며,
파일 사이의 태그나 다른 형식·경로 오류는 기존대로 거부한다.
태그 정리 자체는 프로그램 로직을 대신 고치거나 추가 LLM 호출을 하지 않는다.
원본 응답, 정리한 응답, 실제 적용 여부를 회차별로 남긴다. 자세한 범위는
[태그 정리 규칙](eval/README.md)에 설명했다.

LM Studio가 생성 출력을 파싱하지 못한 경우에는 `protocol_error`로 기록하고,
도구 호출 없이 최종 답변에 파일 블록을 반환하도록 다음 요청에 피드백한다.
이는 응답 본문에 정확한 `peg-native format` 오류가 있거나, 해당 요청 중 새로 기록된
같은 모델 식별자의 서버 오류 로그로 확인된 HTTP 400/500에만 적용한다.
빈 최종 답변은 `empty_response`, 제공하지 않은 도구 호출은 `unsupported_tool_call`로
구분한다. `usage.json`의 `response_diagnostics`에는 최종 답변 길이와 추론 필드 이름·길이를
기록한다. 추론이나 도구 호출 내용을 실행할 코드로 바꾸지 않는다. 빈 응답과 형식 오류는
위의 공개된 별도 재요청 한도를 사용하며, 모든 요청의 입력·응답·시간·사용량을 남긴다.
기본값에서 코드 요청의 이론상 상한은 `(1+10)×(1+3)=44회`이고,
modeling은 도메인 모델 요청 1회가 별도다. 실제로는 통과 또는 연속 응답 거부로 일찍 끝날 수 있다.
서버가 사용량을 제공하지 않으면 정확한 총계는 `null`로 유지하고,
확인된 부분 합계와 미상 요청 수를 별도로 제공한다. 확인되지 않은 API 오류는
기존 정책에 따라 재시도 또는 배치 중단하며, 모든 HTTP 400을 무시하지 않는다.

각 독립 실험을 시작할 때 **새 식별자·새 인스턴스**로 모델을 로드하고, 종료 시 해당 인스턴스를 해제한다.
프로젝트·direct/modeling·독립 반복 중 하나가 바뀌면 새로 로드하므로, 기본 36개 실험 사이에는
로드된 모델을 공유하지 않는다. 한 실험의 도메인 모델 생성·최초 코드 생성·최대 10회 수정·API 재시도는
같은 인스턴스를 사용한다. 초기화는 학습 완료 가중치를 다시 로드하는 뜻이며 가중치를 무작위로
만들거나 재학습하지 않는다. LM Studio 서버 재시작이나 OS 파일 캐시 삭제도 수행하지 않는다.

배치의 `manifest.json`에는 `model_reload_policy: "per_trial"`, `tag_cleanup_policy`,
`output_contract`(시스템 메시지와 정책)을 기록한다.
`status.json`의 `completed_jobs`는 독립 실험별로 모델·프로젝트·방식·`iter`·seed를 기록하고,
`runtime[모델][프로젝트][방식][반복 번호]`에는 실제 로드 설정·식별자·인스턴스 참조를 보관한다.
정상 종료, 수정 한도 종료, 오류 및 중단 시에도 소유한 모델의 해제를 시도하며,
실행 오류나 해제 오류가 나면 다음 실험으로 진행하지 않는다.

## 6. 실행 옵션

| 옵션 | 기본값 | 의미 |
|---|---|---|
| `--models MODEL ...` | `Qwen3-Coder-30B gpt-oss-20b` | 선택한 모델만 지정 순서대로 실행 |
| `--projects ID ...` | `37 44 29` | 선택한 프로젝트만 지정 순서대로 실행. 중복 지정 불가 |
| `--pipeline direct\|modeling\|both` | `both` | 도메인 모델 없이 / 경유 / 두 방식 모두 |
| `--prd NAME` | `vanilla` | `vanilla`, `unambiguous_defect`, `complete_defect`, `consistent_defect` 중 하나 |
| `--iters N` | `3` | 모델·프로젝트·방식별 독립 실험 횟수. 1 이상 |
| `--max-repairs N` | `10` | 최초 생성 이후 수정 요청 횟수. 0~30. feedback-level 0에서는 실제 값 0으로 고정 |
| `--max-response-retries N` | `3` | 빈 응답·형식 오류일 때 같은 초기/수정 단계의 추가 요청 한도. 0~10 |
| `--feedback-level N` | `1` | 0: 최초 코드만 평가, 형식 재요청 유지 / 1: 통과 수 / 2: 항목별 결과 추가 / 3: 항목별 결과와 PG 근거 / 4: 상세 오류 추가 |
| `--initial-from` | 자동 선택 | LM Studio Level 3에서 `auto`, `fresh` 또는 Level 2 배치 이름 목록 |
| `--seed-base N` | `42` | 독립 반복의 시작 seed. 반복마다 1 증가하며 모델·프로젝트·방식 간 같은 반복 번호에 같은 값 사용 |
| `--run-name NAME` | 자동 생성 | 새 결과 폴더 이름. 같은 이름의 결과가 있으면 중단 |
| `--dry-run` | 꺼짐 | 실행 계획만 출력. 모델 호출·로드·결과 파일 생성 없음 |

`--run-name`은 영문·숫자로 시작하는 100자 이내 이름이며 영문·숫자·`_`·`-`·`.`을 사용할 수 있다.
자동 이름에는 한국 시간과 임의 문자열이 포함된다. `--help`로 CLI 도움말을 볼 수 있다.

```bash
./run_lmstudio.sh                                        # 기본: 두 방식 × 3회, 피드백 1, 총 36개
./run_lmstudio.sh --feedback-level 0                     # 수정 없이 최초 코드 평가, 형식 재요청 최대 3회, 총 36개
./run_lmstudio.sh --feedback-level 0 --max-response-retries 0 # 코드 응답 추가 요청도 사용하지 않음
./run_lmstudio.sh --pipeline direct --iters 1             # direct만 1회, 총 6개
./run_lmstudio.sh --pipeline modeling                     # modeling만 3회, 총 18개
./run_lmstudio.sh --pipeline both --max-repairs 10 --iters 1  # 12개 실험
./run_lmstudio.sh --max-repairs 0                         # 최초 생성만 평가
./run_lmstudio.sh --pipeline both --iters 3               # 36개 독립 실험
./run_lmstudio.sh --run-name baseline-01                  # 사용하지 않은 이름
./run_lmstudio.sh --models gpt-oss-20b --projects 44 29    # gpt-oss 44부터 새로 실행, 29로 진행
./run_lmstudio.sh --prd unambiguous_defect --pipeline both --dry-run # 실행 계획 확인
./run_lmstudio.sh --prd unambiguous_defect --pipeline both # 두 모델 × 세 프로젝트 × 두 방식
./run_lmstudio.sh --prd complete_defect --run-name complete-01
./run_lmstudio.sh --prd consistent_defect --run-name consistent-01

# 같은 조건을 3회 또는 5회 독립 반복
./run_lmstudio.sh --feedback-level 1 --iters 3 --run-name feedback1-three
./run_lmstudio.sh --feedback-level 2 --iters 5 --run-name feedback2-five
./run_lmstudio.sh --feedback-level 3 --iters 5 --initial-from feedback2-five --run-name feedback3-five
./run_lmstudio.sh --feedback-level 4 --iters 5 --run-name feedback4-five

# 100, 101, 102, 103, 104를 사용하는 계획 확인
./run_lmstudio.sh --iters 5 --seed-base 100 --dry-run
```

위 기본값은 배치 진입점 `run_lmstudio.sh` 기준이다. 수동 `generate.py`는 반복 횟수를
위치 인자로 지정하고 `--modeling` 유무로 방식을 선택한다. 피드백 기본값 1은 양쪽에 적용된다.

10회는 시간 제한이 아니다. 프로젝트별 실행 시간 상한이나 `--unlimited` 옵션은 없다.
모델·프로젝트 선택 옵션을 생략하면 기존처럼 두 모델을 각각 37·44·29 순서로 실행한다.
선택 실행도 새 결과 폴더에서 최초 생성부터 시작하며, 이전 회차를 이어받는 기능은 아니다.

**독립 반복과 코드 수정은 다르다.** `--iters 5`는 최초 생성부터 시작하는 실험 5개이며
기본 조건에서는 각 실험 안에서 최대 10회 수정하고, level 0에서는 수정하지 않는다. 기본 seed는 다음과 같다.

| 독립 반복 | 저장된 `iter` | seed |
|---|---|---|
| 1회차 | 0 | 42 |
| 2회차 | 1 | 43 |
| 3회차 | 2 | 44 |
| 4회차 | 3 | 45 |
| 5회차 | 4 | 46 |

한 독립 반복의 도메인 모델 생성·최초 코드 생성·수정·API 재시도는 같은 seed를 유지한다.
각 모델·프로젝트·파이프라인·피드백 조건에서 이 순서를 다시 사용한다. 같은 seed가 서로
다른 모델에서 같은 결과를 뜻하지는 않는다. 피드백 수준은 배치당 하나를 선택하며,
서로 다른 수준을 비교하려면 위처럼 새 실행 이름으로 각각 시작한다. 기본 `both`에서
3회 반복은 수준당 36개, 5회 반복은 수준당 60개 독립 실험이다.
1·2·3·4 수준을 모두 3회씩 실행하면 PRD 한 종류당 총 144개, level 0까지 포함하면 총 180개다. `--pipeline direct` 또는 `modeling`만
선택하면 3회 반복은 수준당 18개, 5회 반복은 수준당 30개다.

시작 seed와 마지막 seed가 허용 범위 `0`~`4294967294`를 벗어나면 모델 로드 전에 거절한다.
백엔드가 무작위 seed로 처리하는 예약값 `4294967295`도 사용하지 않는다.
수동 `generate.py`에도 두 옵션을 사용할 수 있다. `--seed-base`는 LM Studio 전용이며
Claude에 명시하면 거절한다. Claude 결과의 `seed`는 미지정(`null`)으로 기록한다.

한 배치에는 PRD 유형 하나를 선택하며, 선택한 모든 프로젝트에 같은 유형을 적용한다.
`--dry-run`도 선택한 모든 PRD가 존재하고 UTF-8로 읽히며 빈 내용이 아닌지 확인한다.
누락·읽기 오류·빈 PRD는 모델 로드·결과 폴더 생성 전에 중단하며 `vanilla`로 대체하지 않는다.
유형별 비교는 새 배치로 각각 실행한다.
모델에는 선택된 PRD를 전달하고, 결함 위치·대상 지표를 적은 `*_defect_log.json`은 전달하지 않는다.
단위 테스트와 인터페이스는 유형에 따라 바꾸지 않는다. 결함 정의는
[DEFECTS.md](benchmark/DEFECTS.md)를 참고한다.

### 소요 시간 계획: 이전 실측과 새 조건의 추정

아래는 2026-11-26~27의 이전 `direct` 실험 기록이다. Qwen은 컨텍스트 32,768,
gpt-oss는 **65,536 / reasoning high**를 사용했다. 현재의 **32,768 / medium / 피드백 1**과
`modeling`을 합친 실행 시간은 아직 측정하지 않았다.

| 모델 | 프로젝트 | 코드 요청 수 | 당시 경과 시간 | 종료 상태 |
|---|---|---|---|---|
| Qwen | 37 | 31 | 약 73분 | 수정 예산 소진 |
| Qwen | 44 | 31 | 약 98분 | 수정 예산 소진 |
| Qwen | 29 | 31 | 약 75분 | 수정 예산 소진 |
| gpt-oss | 37 | 6 | 약 46분 | 통과 |
| gpt-oss | 44 | 11 | 약 145분 | 통과 |
| gpt-oss | 29 | 종료된 요청 7 + 진행 중 중단 1 | 약 146분에서 중단 | 완료 소요 시간은 미측정 |

코드 요청 수에는 최초 생성, 수정, 형식 오류·빈 응답도 포함된다. 기록 출처는
`lmstudio_20261126-222745_bc0e33a8`와 `gptoss_retry_20261127-114044_e586ab99`의
개별 `run.json`이며, gpt-oss 44·29는 두 번째 실행을 사용했다.

위 기록은 최대 30회 수정하던 이전 실험의 실측이다. 현재 기본값은 **최초 생성 1회 +
최대 수정 10회**이므로, 이전에 제시한 전체 3~5일 추정은 현재 기본 배치의 예상 시간으로
사용하지 않는다. 현재 설정의 소요 시간은 새 실행에서 측정하며, 수정 한도를 줄여도
요청별 생성 길이와 조기 통과 여부가 달라질 수 있어 시간을 단순 비례로 계산하지 않는다.

기본 배치가 중단 없이 모두 진행되면 코드 생성·수정 요청은 최소 36회, 최대 396회이며
도메인 모델 생성 18회가 추가된다. 전송 재시도는 별도다. 새 추론 강도, 피드백 정보량, 수정 성공 시점에 따라
시간은 달라진다. 실제 진행 중에는 각 `run.json`과 `rounds/*/record.json`의 시간을 확인한다.
위 실측은 CPU/GPU 배치 조정 전의 기록이다. 새 배치의 짧은 속도 측정만으로
전체 소요 시간을 일정 비율 줄여 계산하지 않는다. 생성 길이와 수정 횟수도 달라질 수 있다.

### 단일 모델·프로젝트만 수동 실행하기

배치를 실행하지 않고 모델이 비어 있을 때만 아래 흐름을 사용한다.

```bash
export PRDBENCH_PYTHON="${PRDBENCH_PYTHON:-/home/kg/.venvs/prdbench/bin/python}"
"$PRDBENCH_PYTHON" generate/prepare_lmstudio.py Qwen3-Coder-30B
"$PRDBENCH_PYTHON" generate/generate.py Qwen3-Coder-30B 37 vanilla 1 qwen-37-manual --max-repairs 10
"$PRDBENCH_PYTHON" eval/evaluate.py Qwen3-Coder-30B qwen-37-manual
lms unload qus-prdbench-qwen
```

`generate.py`에 `--modeling`을 붙이면 도메인 모델을 경유한다. gpt-oss는 모델 선택 이름을
`gpt-oss-20b`로, 마지막 해제 식별자를 `qus-prdbench-gptoss`로 바꾼다.
수동 준비는 같은 식별자의 모델을 검증 후 재사용할 수 있고, 자동 해제하지 않는다.
따라서 독립 실험별 재로드 조건을 자동으로 맞추려면 `run_lmstudio.sh`를 사용한다.
수동 `generate.py` 자체는 모델을 로드·해제하지 않으므로, 수동 실행에서는 독립 실험마다
위 해제·준비 과정을 거쳐야 한다.

배치는 내부적으로 `generate.py ... 3 <실행 이름> --iteration-index 0`처럼 한 반복만 선택해 실행한다.
`--iteration-index`는 0부터 `iters - 1` 사이의 번호이며, `2`를 선택하면 `iter-2` 폴더와
`seed-base + 2`를 그대로 사용한다. 이를 생략한 수동 호출은 기존처럼 지정한 모든 반복을 실행한다.
이 선택 옵션은 `generate.py`용이며 `run_lmstudio.sh`에는 필요하지 않다.

## 7. 결과는 어디서 보는가

시작 시 터미널에 `BATCH_DIR=...`가 출력된다.

```text
output/
├─ batches/<실행 이름>/
│  ├─ run.log                         전체 진행 로그
│  ├─ status.json                     현재 배치 단계·완료 작업·오류
│  ├─ manifest.json                   PRD·피드백 수준·seed 순서·프로필·커밋·재로드 정책
│  ├─ qwen-37-direct-iter-0-runtime.json  독립 실험별 실제 모델 로드 설정
│  ├─ logs/                           생성·평가 명령별 로그
│  └─ summary.csv / summary.json      모델별 집계를 합친 결과
└─ <모델 선택 이름>/<실행 이름>/
   ├─ gen.config                      독립 실험 시작 시 설정·선택 반복 번호·커밋
   ├─ summary.csv / summary.json      해당 모델 집계
   └─ 37-vanilla-direct-iter-0/
      ├─ run.json                     상태·수정 횟수·최초/최고/최종 점수
      ├─ result.json                  유효한 최신 단위 테스트 결과
      ├─ src/                         최신 생성 코드
      ├─ inputs.json                  고정 입력
      ├─ codegen_response.txt         최초 코드 응답
      └─ rounds/000/, 001/, ...        최초 생성과 수정 회차별 기록
```

`rounds/000`, `001`, ...은 **코드 요청 시도 번호**다. Level 2 최초 코드를 재사용한 경우에는 `000`이 입력 코드의 재채점이며 `001`부터 수정 요청이 시작된다. 빈 응답·형식 오류도 별도 폴더에
남으므로 이제 폴더 번호와 수정 횟수는 다를 수 있다. `record.json`의 `budget_round`가
0이면 초기 생성 단계, 1~10이면 해당 수정 단계이며 `response_retry`가 추가 요청 번호다.
`counts_as_repair`는 수정 예산 차감 여부다. 각 요청에서 다음을 확인할 수 있다.

| 파일 | 용도 |
|---|---|
| `prompt.txt` / `response.txt` | 실제 사용자 메시지 / 받은 최종 코드 응답. 고정 시스템 메시지는 아래 설정에 저장 |
| `cleaned_response.txt` | 자동 정리로 달라진 응답만 저장. 원본은 유지 |
| `tag_cleanup.json` / `tag_cleanup.txt` | 파일별 정리 내역·원본 줄 번호·전후 해시·실제 반영 여부 |
| `src/` | 해당 회차 코드 스냅샷 |
| `usage.json` | 토큰 수, 요청 설정, HTTP 시도·재시도 횟수, 종료 이유, 응답 채널 길이. `settings.output_contract`에 시스템 메시지·정책 저장 |
| `context.json` | 입력 토큰 예산, 피드백 수준, 실제 이력 모드·오류 발췌 길이·생략 정보, Level 3의 `kg_limit` |
| `kg.json` | Level 3 수정 요청의 전체 근거 후보와 원본 평가 회차. 최초 생성 때는 없음 |
| `record.json` | 형식 오류, 변경 파일, 검증 재사용 회차, 생성·평가 시간 |
| `validation.json` | 지표별 판정과 실패 테스트 로그 경로 |
| 명령별 하위 폴더 | 실제 검증 시 `stdout.log`, `stderr.log`, `junit.xml`, `case.json` |

Level 2 재사용 시 `modeling.txt`에는 고정 도메인 모델을 저장하며 모델링을 요청하지 않는다. 새로 생성하는
`modeling` 방식에는 루트에 `modeling-prompt.txt`, `modeling.txt`, `modeling-usage.json` 등이 추가된다.
결함 PRD를 선택하면 예시의 `37-vanilla-direct-iter-0`에서 `vanilla`가 선택한 이름으로 바뀐다.
`manifest.json`, 개별 `run.json`의 `identity.prd`, 집계의 `prd`에도 선택값을 기록한다.
`modeling.json`은 응답에서 JSON을 파싱할 수 있을 때 저장한다. 중단된 회차는 완료한 단계의
파일만 존재할 수 있다. 유효한 검증이 없으면 `result.json`도 없고 점수는 `null`이다.

전체 `summary`는 모델 하나의 작업이 모두 끝나 집계하거나 배치가 종료·중단될 때 생성된다.
실행 중에는 먼저 `run.log`, 개별 `run.json`과 `result.json`을 본다.
집계의 `passed`는 **최종 활성 코드의 점수**다. 새 정책의 정상 종료에서는 최고점보다
낮은 후보를 복구하므로 `best_passed`와 같다. 과거 정책의 최종 점수는 최고점과 다를 수 있다.
CSV의 빈 점수 칸은 미측정이다.
서버가 제공하지 않은 토큰 통계도 0으로 추정하지 않고 `null`로 기록한다.
개별 `run.json`의 `identity`, `result.json`, `summary.csv/json`에 `feedback_level`과 실제
`seed`를 기록한다. 요청별 `usage.json`의 `settings`에도 `feedback_level`과 실제
sampling seed가 남으며, 도메인 모델 생성 요청과 실패한 API 요청도 동일하게 기록한다.
수준이 다른 결과를 콘솔 평균에 합치지 않는다. 예전 결과에 기록이 없던 조건은 미상으로
유지하며, 다른 수준·seed의 완료 결과를 새 요청의 결과로 건너뛰어 재사용하지 않는다.

| 실험 상태 | 의미와 다음 동작 |
|---|---|
| `running` | 생성·수정·검증 중 |
| `passed` | 현재 채점 대상 명령 전체 통과. 다음 작업 진행 |
| `repair_limit` | 수정 예산 소진, 미통과. 결과 저장 후 다음 작업 진행 |
| `response_retry_limit` | 같은 초기/수정 단계의 빈 응답·형식 오류 재요청 한도 소진. 현재 결과를 저장하고 다음 작업 진행 |
| `context_limit`, `api_error`, `modeling_error`, `validation_error`, `integrity_error` | 입력·API·모델링·평가기·무결성 문제. 배치 중단 |
| `interrupted` | 종료 신호로 중단 |

배치의 `completed`는 모든 작업을 처리했다는 뜻이며, 모든 프로젝트의 `passed`를 의미하지 않는다.
skip, 테스트 수집 0건, import/수집 오류, timeout, 비정상 종료는 통과로 인정하지 않는다.

새 `run.json`, `result.json`, `summary.csv/json`의 계측 필드는 다음과 같다.

| 필드 | 의미 |
|---|---|
| `repairs_used` | 예산을 차감한 수정 단계 수. 최초 생성과 빈 응답·형식 오류 재요청 제외 |
| `code_request_count` / `modeling_request_count` / `model_request_count` | 코드 요청 / 도메인 모델 요청 / 두 요청의 합계. HTTP 통신 재시도는 `http_attempts`로 별도 기록 |
| `response_rejection_count` / `response_retry_count` | 적용하지 못한 응답 수 / 같은 단계의 추가 응답 요청 수 |
| `code_change_count` | 후보 파일 내용이 실제 달라진 요청 수. 이후 복구한 후보도 포함; 복구 자체는 제외 |
| `evaluation_count` / `rollback_count` | 실제 평가 실행 시도 수 / 최고점 복구 수. 같은 코드 결과 재사용은 평가로 세지 않음 |
| `last_attempt` / `final_round` / `best_round` | 마지막 요청 번호 / 최종 활성 코드의 평가 요청 번호 / 최고점 요청 번호 |
| `failure_counts` | 최종 활성 코드의 실패 원인별 채점 항목 수 |
| `evaluation_failure_counts` | 실제 평가를 실행한 후보들의 실패 원인별 항목 수 누적. 복구·결과 재사용 중복 제외 |
| `input_tokens`, `output_tokens`, `reasoning_tokens` | 모든 요청의 해당 사용량이 알려진 경우에만 정확한 합계. 하나라도 미상이면 `null` |
| `*_tokens_known` / `*_tokens_missing_requests` | 확인된 부분 합계 / 해당 사용량 미상 요청 수. `null`을 0으로 합산하지 않음 |
| `token_usage_complete` / `token_usage_missing_requests` / `usage_request_count` | 모든 입력·출력 사용량이 알려졌는지 / 입력·출력 중 하나라도 미상인 요청 수 / 사용량 집계 대상 요청 수 |

`failure_counts`는 개별 pytest 실행 수가 아닌 **채점 항목 수** 기준이며, 실패 항목마다
대표 원인 하나를 부여한다. 우선순위는 timeout → syntax_error → import_error →
collection_error → runtime_error → assertion_failure → skipped → test_error → other_failure다.
분류는 로그의 오류 문자열에 근거한 진단용이며 채점 결과를 바꾸지 않는다. 상세 원인은
각 `validation.json`과 stdout/stderr에서 확인한다. 이 연구자용 집계가 level 1/2 프롬프트에
추가되는 것은 아니다. 원인별 사전은 CSV에서 JSON 문자열로 제공한다.

추론 토큰은 출력 토큰의 부분집합이므로 둘을 더하지 않는다. 토큰의 부분 합계는 실제 총량의
하한이며, 도메인 모델 생성·거부된 코드 응답도 포함한다. 구버전 결과에 없는 새 필드는
미상으로 유지하며, 구버전 원본 결과 파일을 새 정책으로 덮어쓰지 않는다.

## 8. 환경 변수와 문제 확인

| 변수 | 기본값·용도 |
|---|---|
| `PRDBENCH_PYTHON` | `/home/kg/.venvs/prdbench/bin/python`. 셸에서 export |
| `LMSTUDIO_API_BASE` | `http://127.0.0.1:1234/v1` |
| `LMSTUDIO_API_KEY` | 서버에서 인증을 켰을 때 지정. HTTP와 SDK에 함께 사용 |
| `LMSTUDIO_SDK_PATH` | 앞서 설명한 SDK `dist/index.mjs` 경로 |
| `LMSTUDIO_SERVER_LOG_DIR` | `~/.lmstudio/server-logs`. 로컬 API의 불명확한 출력 파싱 오류를 확인할 로그 위치 |
| `LMSTUDIO_QWEN_MODEL_ID` | 수동 실행 기본 `qus-prdbench-qwen` |
| `LMSTUDIO_GPTOSS_MODEL_ID` | 수동 실행 기본 `qus-prdbench-gptoss` |

`LMSTUDIO_*`는 셸 또는 루트 `.env`에서 지정할 수 있다. 배치는 독립 실험마다 모델 식별자를
자동 생성하므로 마지막 두 변수는 수동 실행에 사용한다. 인증 키는 커밋하지 않는다.
서버 로그 확인은 localhost·127.0.0.1·::1 API에서만 사용한다. 원격 API이거나 로그를
읽을 수 없으면 응답 본문에서 확인된 파싱 오류만 복구한다. 오래된 로그나 다른 모델의
오류는 복구 근거로 사용하지 않는다. 근거는 회차 `usage.json`의 `api_error`에 저장한다.

| 현상 | 확인할 내용 |
|---|---|
| 모델이 이미 로드돼 있다는 오류 | `lms ps --json`. 다른 실험이 사용 중이면 종료 후 시작 |
| SDK helper 오류 | `node` 설치, SDK 경로, LM Studio 서버와 인증 설정 |
| runtime mismatch | 모델 키·양자화·로드 설정이 프로필과 일치하는지 확인 |
| `format_error` 반복 | `response.txt`, `record.json`. 중복 파일, 남는 파일 태그, 미완성 블록 등 확인 |
| `protocol_error`, `unsupported_tool_call` 반복 | 회차 `usage.json`의 `response_feedback`·`api_error` 확인. 수정 예산을 소모함 |
| `empty_response`, `format_error` 반복 | 수정 횟수는 차감하지 않지만 단계별 추가 요청 한도에 도달하면 `response_retry_limit`로 종료 |
| 점수가 계속 같음 | 실패 지표와 실제 코드 변경을 확인. 동일 코드·형식 오류는 이전 검증을 유지할 수 있음 |
| `context_limit` | `run.json`의 `error`와 회차 `record.json` 확인. `context.json`은 입력 구성에 성공한 회차에만 존재할 수 있음. 설정 변경은 실험 종료 후 새 실행으로 비교 |
| `repair_limit` | 실행기 장애가 아니라 정해진 수정 예산 내 미통과 결과 |

중단은 실행 터미널의 `Ctrl+C`로 요청한다. 자식 실행을 중단하고 배치가 소유한 모델의
정리를 시도한다. 로드·해제 중에는 해당 단계가 끝날 때까지 기다릴 수 있다.
강제 종료에는 정리가 보장되지 않는다. 자동 재개는 지원하지 않으며 새 실행 이름으로 시작한다.

## 9. 개발 검증과 재현 기록

```bash
"${PRDBENCH_PYTHON:-/home/kg/.venvs/prdbench/bin/python}" -m pytest -q
```

이 검증은 `tests/`의 실행기 회귀 테스트이며 실제 모델을 호출하지 않는다.
소규모 생성 코드와 로컬 HTTP/SDK 대역으로 수정 루프·평가·정리 동작을 확인한다.
`benchmark/`의 채점 테스트는 생성 코드가 필요하므로 실험 중 평가기가 따로 실행한다.

실험을 재현하려면 코드 커밋, 프로필, 모델 키·양자화, 실제 로드 설정, 서버의 CPU 스레드,
SDK·LM Studio 런타임, 실행 옵션을 함께 남긴다. 가능하면 커밋 후 새 배치를 시작한다.
실행 중 코드를 변경하면 다음 프로젝트가 변경된 코드를 읽을 수 있다.

Git에는 실행기·테스트·모델 프로필·문서를 공유한다. `output/`, `.env`, 가상환경,
별도 SDK 설치 폴더, Python/pytest 캐시, 배치 잠금, `.superpowers/`의 로컬 백업·진단 기록은
제외한다. 결과가 필요하면 Git push와 별개로 `output/`의 해당 실행 폴더를 보관한다.
`docs/superpowers/`는 과거 설계·구현 기록이며, 현재 실행 방법은 이 문서와 실제 코드가 기준이다.

## 10. 2026-11-27 PRDBench 업데이트와 이전 결과

`origin/prdbench`의 `df23b1c`까지 반영했다. 29번 테스트 3개의 시나리오 수정,
37·44·29번 인터페이스 설명 축소, 프로젝트별 결함 PRD 3종과 주입 로그,
인터페이스 근거 목록을 포함한다. 테스트 변경은 [PROVENANCE](benchmark/PROVENANCE.md),
남겨 둔 인터페이스는 [interface_contracts.csv](benchmark/interface_contracts.csv)에서 확인한다.
Claude Sonnet 등록과 Claude 전용 프롬프트 캐시도 반영했으며 LM Studio 요청에 캐시 필드를 보내지 않는다.

PRDBench 통합 당시에는 모델 설정을 유지했다. 이후 같은 날 요청에 따라 두 모델의
컨텍스트를 32,768로 고정하고 gpt-oss 추론 강도를 medium으로 변경했으며,
피드백 수준 선택과 반복별 seed 변경을 추가했다. 최신 상태 기반 입력을 유지하며,
2026-11-28 요청에 따라 기본 수정 한도를 20회에서 **10회**로 줄였다. 명시적 `--max-repairs` 범위는 0~30이다.
2026-11-28에는 프로젝트별 재로드를 **독립 실험별 재로드**로 확장했다. 이전 `per_project` 실행과
새 `per_trial` 실행은 모델 수명 주기가 다르므로 `manifest.json`의 정책·커밋을 함께 확인한다.
새 태그 정리·시스템 메시지 정책과 업데이트된 테스트·인터페이스 때문에 **이전 실행과 새 실행은 실험 조건이 다르다**.
같은 조건으로 비교하려면 두 모델 모두 새 버전에서 실행하고 커밋과 정책을 함께 기록한다.

현재 서버의 업데이트 이전 벤치마크·실행기와 결과 파일 해시 목록은 다음 위치에 보관했다.

```text
output/archives/pre_prdbench_sync_20261127-180026/
  benchmark/         당시 벤치마크
  runner/            당시 실행기
  manifest.json      기존 결과 파일의 해시와 당시 커밋
```

기존 결과 폴더는 그대로 유지한다. 새 벤치마크로 이전 `run.json`을 재집계하면
입력 해시가 달라 무결성 오류가 날 수 있다. 이전 결과는 저장된 `summary`·`result.json`을
읽거나, 별도 작업 폴더에 당시 실행기·벤치마크·결과 복사본을 함께 구성해 검증한다.
새 버전에 맞추려고 원본 결과의 해시를 고치거나 `result.json`을 삭제하지 않는다.
