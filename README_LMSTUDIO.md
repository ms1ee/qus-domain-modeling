# LM Studio 실험 안내

이 문서는 `feat/lmstudio-kg` 브랜치에서 **Qwen3-Coder-30B-A3B-Instruct와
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
- 피드백 1·2·4 모두 **회차별 점수·변경 파일·동일 코드 반복 이력**을 전달한다.
  이력의 테스트 정보에도 선택한 피드백 수준을 적용한다.
- 기존 상세 오류 피드백은 **4**로 옮겼다. **3은 Level 2의 테스트 정보 + KG를 사용해 PRD를 수정하고 코드를 재생성**한다.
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

아래 코드 수정 흐름은 Level 1·2·4에 해당한다. Level 0은 최초 평가로 끝나며,
Level 3은 아래의 **KG 기반 PRD 수정** 절차를 사용한다.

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
| `3` | Level 2의 테스트 정보 + KG 경로를 PRD 수정 모델에 전달. 근거가 있는 PRD 변경 후 코드 재생성 |
| `4` | 기존 Level 3의 상세 피드백: 상세한 원래 상태, 실패 함수·명령·오류 로그와 그 안에 노출된 테스트 코드, 과거 회차별 실패 항목의 원래 상태 |

2026-12-10부터 기존 Level 3의 동작을 Level 4로 옮겼다. Level 0·1·2와 기본값 1은 유지한다.
이 변경 전 결과의 `feedback_level: 3`은 당시의 **상세 오류 조건**이며 KG 조건을 뜻하지 않는다.
새 KG 결과는 `feedback_policy=kg-prd-repair-v12`, `repair_target=prd`로 구분한다.
v12는 PRD 편집과 수정안 검증 입력에서 반복되는 원문과 경로를 참조로 묶는다.
v11부터 개별 후보를 끝내 판정할 수 없을 때 해당 후보를 미해결로 기록하고 다음 후보를 검토한다.
미해결 후보에 직접 걸린 요구사항의 수정은 보류한다. 이전 v10의 조건·값 미명시 표현,
오류 필드 안내, 직전 거부 응답을 포함한 형식 재요청은 유지한다.
단일 구절끼리는 기존의 간단한 응답 형식을 사용하고 실행기가 검토 범위를 기록한다.
대상 → 적용 조건 → 값 비교의 판정 순서와 내부 모순 보류는 유지한다. 이전 v1부터 v11까지 결과는
계속 읽을 수 있지만 새 조건의 완료 결과로 재사용하거나 같은 조건처럼 합산하지 않는다.
과거 파일의 번호는 바꾸지 않으며, 요약 평균과 완료 결과 재사용 검사에서도 두 조건을 구분한다.

### Level 3: KG 기반 PRD 수정

```text
선택 PRD → [modeling: 도메인 모델 생성] → 대표 코드 1개 → 단위 테스트
  ├─ 전체 통과 → 종료
  └─ 실패 → PRD·코드·테스트 KG → 의심 항목 순위 → 근거 있는 PRD 수정
             → 수정안 근거 검증 → 새 작업 폴더에서 도메인 모델·코드 재생성 → 테스트
```

| 항목 | Level 3 동작 |
|---|---|
| 사용 모델 | 현재 실험 모델이 의미 연결·PRD 수정·근거 검증까지 수행. 별도 모델/API 없음 |
| 표본 | PRD 버전마다 최초 유효 코드 1개. 낮은 점수 때문에 같은 PRD로 다시 생성하지 않음 |
| 수정 예산 | `--max-repairs 10`: 최초 생성 + 최대 10회 **PRD 수정 후 재생성**. 0이면 최초 평가까지만 |
| 도메인 모델 | `modeling`에서는 PRD가 바뀔 때 새로 생성. 동일 PRD의 코드 형식 재요청 동안은 고정 |
| 새 코드 생성 입력 | 현재 PRD·인터페이스·제공 데이터·해당 도메인 모델. 이전 코드·테스트 결과·수정 이력을 넘기지 않음 |
| PRD 수정 입력 | Level 2의 통과 수·항목별 pass/fail + KG 경로·의심 항목·충돌 쌍의 원문과 조건·구현 책임 판정 + 허용된 근거 + 같은 독립 실험의 PRD 수정 이력 |
| 점수 하락 | 최고점 **PRD·도메인 모델·코드 묶음**으로 복구. 동점이면 새 묶음을 유지 |
| 독립 실험 | 모델·프로젝트·방식·seed별로 상태 분리 및 모델 재로드. 한 독립 실험 안의 역할들은 같은 모델·seed 사용 |

Python AST가 코드 호출과 테스트의 구현 참조를 추출한다. 현재 모델은 제공된 요구사항 ID와
코드 함수 ID(선택적으로 도메인 모델 구절 ID)를 골라 의미 연결을 제안한다. 모델에게 원문을
다시 쓰게 하지 않고 실행기가 해당 ID의 정확한 원문·위치·해시를 붙인다. 공백이나 Markdown을
임의로 정규화하지 않는다. 정확한 출처가 의미 연결의 정확성을 보장하지 않으므로 관계는
`llm_inferred`로 표시한다. NetworkX 3.6.1로 저장하며 별도 그래프 서버는 필요 없다.

구현 연결 제안(`kg_link`)은 전체 현재 PRD를 입력으로 유지한다. 그 뒤 다음 검토를 수행한다.

1. **충돌 후보 검색:** PRD 본문 항목의 TF-IDF 단어 유사도로 항목마다 이웃 2개를 찾고
   양방향 중복을 제거한다. 숫자는 검색 토큰에서 제외하지만 판정 입력의 원문에는 보존한다.
   가까운 상위 제목의 검색 가중치는 0.25다. 이 규칙은 테스트 결과나 결함 종류를 사용하지 않는다.
2. **충돌 개별 판정(`kg_conflict`):** 한 요청에 후보 한 쌍과 두 문장·상위 제목·상위 목록 문맥을 제공한다.
   코드·도메인 모델·테스트·결함 종류·알려진 정답 쌍은 넣지 않는다. 두 규칙의 대상·속성·조건·값,
   같은 대상/속성 여부, 적용 조건의 겹침, 값의 양립 가능성을 구조화해 받는다.
   세미콜론과 명확한 속성 나열은 원문 위치가 보존된 구절로 나누며 원문 전체도 함께 준다.
   각 구절은 비교 또는 `no_counterpart`/`uncertain` 목록에 반드시 포함해야 한다.
   누락·중복·외부 구절 ID는 형식 오류다. 어느 비교라도 충돌이면 그 쌍은 충돌이며,
   충돌은 없지만 미판정 구절이 남으면 불확실로 보류한다. 구절 분리는 문법적 보조이며
   문장의 모든 의미를 자동 분석하거나 모델의 `no_counterpart` 판단을 증명하는 기능은 아니다.
   실행기는 같은 대상/속성 + 겹치는 조건 + 양립 불가능한 값이 모두 확인된 경우만 `conflict`로
   판정한다. 비충돌·불확실도 저장한다. 단일 수치 구간은 양 끝의 포함/제외 여부를 기록하며,
   대상·속성이 다르거나 적용 조건이 겹치지 않으면 값이 달라도 비충돌이다. 이때 값 비교는
   사용하지 않으며 모델은 `values_compatible=not_applicable`로 표현할 수 있다. 대상이나
   적용 조건을 확인하지 못했다면 값이 같다는 답만으로 비충돌을 확정하지 않는다.
   추출한 수치 구간이 분리됐는데 겹친다고 답하거나, 조건 설명을 동일하게 적어 놓고
   겹치지 않는다고 답하면 `scope_guard`에 기록하고 `uncertain`으로 보류한다. 단, 수치 구간이
   명확하게 분리된 경우는 비충돌로 유지한다. 숫자 구간이
   같아도 평일/주말처럼 다른 조건이 있으면 이를 무시하지 않는다. 공유 상황에서 필요한
   값 비교가 빠지면 `assessment_guard`로 보류한다. `decision_basis`, `value_comparison_used`로
   판정 근거와 값 비교 사용 여부를 남긴다. 점 예시를 이웃 구간으로 확대하지 않도록 안내한다.
   조건이나 요구되는 행동·값을 원문과 상위 문맥에서 확인하지 못하면 `not_specified`로 표시한다.
   `value`는 숫자뿐 아니라 “예외 처리 제공” 같은 요구 행동도 표현한다. 대상·속성이 달라
   비교하지 않는 조건·값 또는 적용 조건이 명확히 분리돼 비교할 필요가 없는 값은
   `not_applicable`로 표시할 수 있다. 필요한 조건·값이 미명시라면 판정은 `uncertain`이다.
   두 미명시 표시가 같다는 이유로 조건의 겹침이나 값의 양립 가능성을 확정하지 않는다.
   빈 문자열·공백·null은 자동으로 보정하지 않고 형식 오류로 기록한다.
   의미 답변이 마음에 들지 않는다고 재요청하지 않는다. 이는 추출 결과의 일관성 검사이며,
   모델이 추출한 조건 자체가 정확하다는 보장은 아니다.
   빈 배열·필수 필드 누락·다른 후보 ID는 형식 오류다. 후보가 없으면 호출하지 않는다.
   `conflict`만 그래프에 연결한다.
3. **코드 연결 후보 확장:** 처음 제안된 코드 연결을 모두 후보로 남기고, 연결된 요구사항의
   검색 이웃도 같은 코드 심볼의 후보로 추가한다. 제목에 연결된 경우 그 제목 아래 본문도
   검토한다. 제목이 있는 같은 절의 앞뒤 본문 2개도 후보로 추가하며 `local_context_of`로 구분한다.
   한 단계만 확장하며, 코드마다 단어 유사도 상위 6개로 자르는 방식은 사용하지 않는다.
   충돌 판정이 비충돌·불확실이어도 코드 연결 후보에는 포함할 수 있다.
4. **코드 연결 개별 판정(`kg_link`):** 후보마다 요구사항과 코드 심볼을 하나씩 제시해
   요구사항과 코드의 작업 종류(`compute`, `transform`, `select` 등)와 입력·출력 데이터 역할을
   분리해 받는다. 작업 관계와 데이터 관계가 모두 `same`/`partial`이면 `related`다.
   수식·좌표 기준·상수·알고리즘이 달라도 작업과 데이터 역할이 같을 수 있으며,
   이 차이는 `value_alignment`와 설명에 기록한다. 작업 또는 데이터 역할이 다르면 `unrelated`다.
   같은 작업 종류를 써 놓고 작업이 다르다고 답하면 불확실로 보류한다.
   `related`만 그래프에 연결한다.
   이 의미 판정 역시 모델의 추정이며 틀릴 수 있다.

검색 후보·출처·긍정/부정/불확실 판정을 모두 저장한다. 후보에 들지 않은 요구사항은
`unreviewed_requirements`로 기록하며, 무관하거나 결함이 없는 것으로 간주하지 않는다.
전체 문장쌍·코드 연결의 정밀도나 재현율을 보장하지 않는다. 충돌 발견만으로 올바른 규칙을
선택하지 않으며, PRD 수정의 원본 근거 검증은 그대로 유지한다.

v6까지의 2026-12-12 새 사례 검증 입력·결과·제약은
[검증 보고서](docs/superpowers/reviews/2026-12-12-kg-applicability-validation.md)에 기록했다.
개별 판정, 자동 후보 검색, 정적 추적 범위를 구분하며 전체 테스트 통과만으로 KG 의미 정확도를 보증하지 않는다.
구절 검토·연결 재요청 보완과 v9 검증 상태는
[구절 검토·연결 복구 보고서](docs/superpowers/reviews/2026-12-12-kg-coverage-validation.md)에 기록한다.
v9의 44번 실제 실행에서 드러난 짧은 요구사항의 형식 실패와 v10 보완 검증은
[미명시 표현·판정 재요청 보고서](docs/superpowers/reviews/2026-12-12-kg-description-recovery.md)에 기록한다.
v10 중단 후보의 원본 응답 재검사와 v11에서 새로 받은 응답 네 건은
[후보별 형식 오류와 편집 보류 검증](docs/superpowers/reviews/2026-12-13-kg-partial-review.md)에 정리했다.

개별 충돌·코드 연결 판정의 형식 재요청에는 오류 필드 경로, 수정 안내, 직전 거부 응답,
재요청 번호를 포함한다. 직전 응답은 최대 8,000자만 전달하고 잘림 여부를 표시하며,
원본 응답 전체는 `calls/.../response.txt`에 보존한다. 필수 원문·근거는 잘라내지 않는다.
직전 응답은 수정 대상이지 새로운 근거가 아니다. 기존 모델 설정·seed와 재요청 예산은 유지한다.
구절을 비교한 뒤 같은 구절을 `unmatched_left` 또는 `unmatched_right`에 중복 기재하면
겹친 구절 ID와 오류 위치를 알려준다. 동일한 KG 요청의 재시도 중 빈 문자열을 제외하고
직전 또는 이전 응답을 그대로 반복하면 최초 요청 ID를 기록하고 수정 안내를 바꾼다.

v11부터 `kg_link`와 `kg_conflict`의 완결된 응답만 JSON 끝의 닫는 괄호를 검사한다.
문자열 내부는 보존하고, 열린 괄호로 순서가 확정될 때 기존 닫는 괄호를 재배열하거나
여분 한 개를 제거한다. 누락된 괄호·값·근거를 채우거나 모순된 판정을 고치지 않는다.
복구 후에도 중복 키, 잘못된 ID·필드와 구절 중복은 거절한다. 복구 시도는 요청 폴더의
`recovery-N.json`에 수정된 JSON·채택 여부·원본 요청 ID와 함께 남긴다.
PRD 수정안과 검증 응답에는 괄호 복구를 적용하지 않는다.

| 개별 후보의 검토 결과 | 처리 |
|---|---|
| `conflict` 또는 `related` | 검증된 출처와 함께 그래프에 연결 |
| `not_conflict` 또는 `unrelated` | 부정 판정을 기록하고 연결 생성 생략 |
| `uncertain` | 형식이 유효한 보류 판정으로 집계하고 연결 생성 생략 |
| `unresolved` | 응답 형식 재요청이 소진된 후보로 기록하고 다음 후보 검토. 해당 후보의 연결 생성과 직접 관련된 요구사항의 편집 보류 |

`diagnosis_status`는 후보 검토가 끝나면 `complete` 또는 `partial`이다.
`partial`에는 미해결 후보가 하나 이상 있다. `complete`여도 불확실 판정과 검색에서 빠진
요구사항이 있을 수 있다. 후보별 형식 검사가 의미적 정확도나 모든 가능한 연결의 검토를 보장하지 않는다.
진단이 필요 없으면 `not_needed`, 진단 중이거나 완성 전에 중단되면 `incomplete`다.

`ranking.json`과 `feedback.json`에 `conflict_evidence`와 `mapping_evidence`를 저장한다.
충돌한 두 요구사항·원문 출처·판정 조건과 설명, 구현 연결의 행동 관계를 PRD 편집 모델에
전달한다. `llm_inferred`, `diagnostic_only`로 구분하며 허용된 원본 근거를 대체하지 않는다.
단순히 충돌이라고 연결됐다는 이유로 한쪽 값을 정답으로 선택할 수 없다.

개별 후보 판정에 앞서 **전체 PRD에서 최초 연결 목록을 제안하는 단계**는 항목별로 검사한다.
오류가 있으면 정상 항목은 임시 보관하고 오류 번호·필드·이전 항목을
보여주며 해당 번호만 다시 요청한다. 재요청은 최초 응답 형식과 분리된 `repairs` 형식으로 안내한다.
정상 항목을 바꾸거나 잘못된 항목을 단순히 누락시켜 없앨 수 없다. 근거를 찾지 못한 미해결
연결 제안은 `entry:null`과 사유를 명시해 철회할 수 있고 `withdrawn`에 기록한다.
이는 미확인 연결이며 무관하다는 판정이 아니다. 전체 배열을 다시 보낸 경우에는 항목 수와
이미 승인된 항목 값이 정확히 유지되어야 한다. 승인된 연결의 의미를 자동으로 고치지 않는다.
이 최초 제안 목록을 재요청 한도까지 확정하지 못하면 검토할 후보 집합을 신뢰하기 어려워
`incomplete`로 기록하고 그래프·순위를 만들지 않는다.

현재 구현은 **정적 연결**을 사용한다. 실제 실행 커버리지나 PRD 결함의 확정 증거가 아니다.
채점 항목 단위로 연결을 합친 뒤 Ochiai 형태의 의심 점수를 계산한다. 프로젝트 44의 15개
테스트 명령을 15점으로 세지 않고 기존의 11개 채점 항목으로 집계한다.
해석 불가능한 호출, 테스트 시작 전 오류 등은 순위 계산에서 제외하고 사유를 기록한다.
하나의 채점 항목에 여러 테스트가 있으면 각 테스트의 연결이 확인되어야 한다.
일부 테스트의 연결이 불명확하면 해당 채점 항목 전체를 순위 계산에서 제외한다.
복잡한 객체 타입·외부 fixture는 아직 추적하지 못할 수 있다.
PRD 버전·seed가 다른 관측을 합쳐 여러 생성 표본인 것처럼 계산하지 않는다.

`--kg-top-k 3`은 세 번째 항목의 점수를 선택 경계로 삼는다(1~10, Level 3 전용).
**경계에서 같은 점수를 받은 항목은 모두 포함하므로 실제 선택 수가 3개를 넘을 수 있다.**
추가 포함된 동점 항목은 `included_ties`, 선택 규칙은 `selection_policy`에 기록한다.
v3 이후 `cutoff_ties`는 빈 배열이다. 동점 항목에 연결된 충돌 상대도 PRD 수정 후보에 포함하되
별도 점수를 만들지 않는다. 입력 예산을 넘으면 명시적으로 중단하며 동점을 몰래 잘라내지 않는다.
v11부터 실패 항목에서 코드와 연결된 요구사항을 순위로 선정한 뒤 편집 가능 여부를 확인한다.
미해결 충돌 쌍의 두 요구사항과 미해결 코드 연결의 해당 요구사항은 제외한다.
확인된 충돌 관계를 통해서도 제외 대상을 편집 후보로 다시 넣지 않는다.
`ranking.json`에 원래 점수·순위와 `withheld_targets`의 보류 사유별 후보 ID를 남긴다.
하위 순위를 억지로 올리지 않으며, 모든 선택 대상이 보류되면 `no_supported_prd_repair`로
종료하고 `stop_reason=unresolved_edit_targets`를 남긴다.
원본 선택 PRD·고정 인터페이스·제공 데이터만 수정의 근거로 인정한다. 결함 입력의 vanilla
정답 PRD, 결함 주입 로그, 테스트 인자·assert·기대값·오류 로그는 모델 입력에 넣지 않는다.
생성 코드나 수정 PRD의 새 주장 자체를 원래 요구사항의 근거로 재사용할 수 없다.
PRD 편집 모델은 `root_authorities.excerpts`의 `evidence_id`와 변경 주장을 선택한다.
실행기가 해당 원본 구간의 정확한 인용·위치·해시를 붙이고 기존 출처 검사와 별도 의미 검증을
수행한다. 모델이 인용문 길이를 세거나 해시를 다시 작성할 필요가 없다. 알 수 없는 근거 ID나
인용문 덮어쓰기는 거절한다. 형식·출처 검사 실패 시 거절된 수정안과 구체적인 오류를 다음 요청에
전달하며, 회차 번호를 구분한다. PRD 문장을 실행기가 임의로 수정해 통과시키지는 않는다.
편집 입력의 큰 제공 데이터는 선택 항목과 단어가 일치하는 구간을 출처별 최대 6,000자로 추출하고 범위와
생략 여부를 기록한다. 공개된 근거가 부족하면 값을 추정해 채우지 않는다.

**v12의 입력 크기 관리** — 순위와 편집 대상은 먼저 확정하고, `kg/feedback.json`에 변환 전
근거를 저장한다. 편집 요청에서는 `current_prd`를 원문 조각과 항목 ID의 순서로 나타낸다.
ID 자리에 `selected_items[ID].text`를 넣으면 현재 PRD가 복원된다. 초기 PRD와 현재 PRD가
완전히 같을 때만 초기 원문을 `current_prd`로 참조한다. 테스트·코드 경로 등 요구사항 ID를
제외한 모든 값이 같은 경로는 한 묶음에 대상 ID를 모두 기록한다. 의미 검증에서도 출처·해시·구간과
문자열이 모두 맞는 인용만 원문 위치로 참조한다. 실제 요청은 `calls/.../prompt.txt`에서 확인한다.

수정 요청마다 기존 표현과 새 표현을 모델 토크나이저로 측정한다. 입력 예산은 두 모델 모두
23,552토큰이다. 새 표현이 커도 기존처럼 오래된 PRD 수정 이력부터 제외할 수 있다.
필수 근거나 동점 대상을 빼지 않고는 담을 수 없으면 입력 크기를 기록하고 배치를 중단한다.
이 방식은 토큰을 절약하지만 모든 프로젝트에서 예산을 충족하거나 모델의 판단이 같다고 보장하지 않는다.

수정안은 항목 교체/삽입 JSON으로 받는다. 대상·문서 해시·인용 구간을 검사하고,
같은 모델의 **별도 근거 검증 요청**에서 모든 변경이 `supported`일 때만 적용한다.
Markdown의 중첩 목록은 들여쓰기도 원문에 포함된다. v12는 교체하거나 바로 뒤에 삽입하는
블록의 첫 줄이 대상과 같은 들여쓰기를 유지해야 한다. 실행기가 공백을 자동으로 추가하거나
제거하지 않으며, 다른 들여쓰기나 끝 공백·개행은 거절한다.
검증 모델에는 원래 선택한 PRD·인터페이스 전체와 인용 데이터의 주변 문맥도 제공한다.
일부 문맥만 제공된 데이터에서 의미를 확정할 수 없으면 `uncertain`으로 판단하도록 한다.
각 인용에 뒷받침하는 주장, 각 판정에 이유와 변경 유형을 기록한다. 실질적인 명확화·정정·보충이
없는 재진술은 거부하며, 일반 문장의 공백만 바꾸거나 이전 PRD의 같은 문장으로 돌아가는
변경도 거부한다. 코드 블록·인용 문자열 등의 의미 있는 공백은 보존한다.
이 의미 검증도 틀릴 수 있으므로 원문·수정안·판정을 모두 보존한다.
수정안 요청은 한 단계에 최초 1회 + `--max-response-retries`회로 제한하며, 거부된 근거도
이 요청 한도를 소비한다. 처음 구현 연결 제안은 코드 청크별, 충돌·코드 연결 개별 판정은
후보별로 각각 최초 1회 + 같은 재요청 한도를 사용한다. 의미가 마음에 들지 않는다고
재요청하지 않는다. 근거 검증의 JSON 형식 재요청도 같은 한도를 사용한다.
코드의 빈 응답·형식 오류 재요청은 기존 규칙을 유지한다. 따라서 총 LLM 요청 수는 11회보다 많을 수 있다.
v3 이후 후보별로 호출하며 v4는 구조화된 근거도 출력하므로 진단 시간·토큰이 늘어날 수 있다. 모두 기존
`kg_link_request_count` / `kg_conflict_request_count`와 시간·토큰 집계에 포함한다.

근거가 없거나, 추적 가능한 실패 항목이 없거나, 이미 생성한 PRD를 다시 제안하면
수정을 강제하지 않는다. `no_supported_prd_repair`는 미통과 결과를 보관한 정상 종료이며
다음 독립 실험으로 진행한다. API·컨텍스트·평가기·KG 내부·무결성 오류는 배치를 중단한다.
Level 2와 비교하면 KG뿐 아니라 **수정 대상과 재생성 전략도 다르다**. KG만의 효과로 해석하지 않는다.

이전 v2 검증(2026-12-11)에서는 Qwen·44번·consistent_defect 산출물에서 구현 연결 25개를
얻었지만 기본요금 범위의 충돌 쌍은 찾지 못했다. 별도 진단에서는 묶음 판정의 오판과
후보 제한에 따른 누락을 확인하여 v3를 추가했다. **KG 생성 성공과 결함 진단 성공은 구분해야 한다.**
실제 PRD 수정·재생성 루프의 성능 향상까지 검증한 것은 아니다.
이전 결과는 [v2 검증 보고서](docs/superpowers/reviews/2026-12-11-kg-link-reliability.md)를 참고한다.

v3 재검증(2026-12-11): Python 테스트 451개, 런타임 테스트 13개를 통과했다. 같은 Qwen·44번
산출물에서 기본요금·추가요금의 양쪽 문장이 코드 연결과 충돌 관계를 통해 PRD 수정 입력에
포함됨을 확인했다. 경계 동점을 포함한 입력은 16,623/23,552토큰으로 예산 안에 들어갔다.
다만 모델이 수치가 다른 구현을 무관하다고 판정하거나, 정확히 32km인 예시를 32km 초과
전체로 확대 해석한 오류도 남았다. 본 진단 220회와 비충돌 대조군 3회를 합쳐 약 19분이 걸렸다.
이는 KG 진단 검증이며 PRD 수정·재생성에 따른 성능 향상을 뜻하지 않는다.
변경 사항·비용·잔여 오류는 [v3 검증 보고서](docs/superpowers/reviews/2026-12-11-kg-pair-review.md)에 정리했다.

v4 검증(2026-12-12): Python 테스트 474개, 런타임 테스트 13개를 통과했다. 실제 두 모델에서
고정된 구현 책임 연결 사례 4개를 각각 올바르게 구분했고, 작은 합성 사례의 근거 있는 PRD 수정·
별도 근거 검증·코드 재생성·테스트까지 완료했다. 해결 근거 없는 값 선택은 두 모델 모두 거절했다.
다만 충돌 검증 5개에서는 Qwen 3개, gpt-oss 1개가 최종적으로 불확실로 남았다.
이는 전체 PRDBench 성능 검증이 아니며, 최초 실패 코드는 합성 검증용 고정 입력이다.
검증 조건·원응답과 최종 판정의 차이·한계는 [v4 검증 보고서](docs/superpowers/reviews/2026-12-12-kg-structured-evidence.md)에 정리했다.

실행 예:

```bash
./run_lmstudio.sh --feedback-level 3 --dry-run
# 작은 실제 실행: Qwen / 44 / direct / seed 42 / PRD 수정 최대 1회
./run_lmstudio.sh --models Qwen3-Coder-30B --projects 44 --pipeline direct \
  --iters 1 --feedback-level 3 --max-repairs 1
# 기본 36개 독립 실험. 결함 PRD는 --prd consistent_defect 등을 추가
./run_lmstudio.sh --feedback-level 3
```

**저장된 진단으로 편집 단계만 재검증하기**

최초 PRD 버전에서 KG 진단까지 마치고 종료된 v11·v12 실험을 사용한다. 원본 실험,
벤치마크, 코드와 평가 묶음을 검사하고, 저장된 의미 판정과 현재 정적 분석으로 그래프·순위·
편집 입력이 그대로 재구성되는지 확인한다. 실험 당시 모델·설정·seed를 사용하며 새 인스턴스를
로드한다. 원본 실험의 후속 회차를 추가하지 않으며 재검증 결과도 배치 통계에 편입하지 않는다.

```bash
cd /home/kg/qus-domain-modeling
SOURCE=output/Qwen3-Coder-30B/kg44_pilot_v11_20261213/44-consistent_defect-direct-iter-0
PYTHON=/home/kg/.venvs/prdbench/bin/python
# 토큰 측정만 수행. 로컬 모델 로드는 필요하며 생성 요청은 하지 않는다.
"$PYTHON" -B generate/replay_kg.py "$SOURCE" output/kg_checks/measure-44 --measure-only
# 편집을 실제로 요청한다. 수정안이 출처·의미 검증을 통과하면 코드 재생성과 채점까지 수행한다.
"$PYTHON" -B generate/replay_kg.py "$SOURCE" output/kg_checks/replay-44
```

출력은 매번 새 폴더를 지정한다. `replay.json`에서 `source_unchanged`, 원점수, 재생성 후보 점수,
보관 기준 점수와 이번에 추가된 요청·평가 비용을 확인한다. 근거가 부족해 수정하지 못하면
`candidate_passed`는 `null`이다. 최초 코드 생성·진단 비용은 원래 실험에만 남는다.

Level 3의 결과는 `output/<모델>/<실험명>/<프로젝트>-<PRD>-<방식>-iter-N/` 아래에서 본다.

| 파일 | 확인할 내용 |
|---|---|
| `run.json`, `result.json` | PRD 수정 과정·최초/최고/최종 점수와 현재 유지된 코드의 평가 |
| `active.json` | 현재 PRD·도메인 모델·코드 묶음의 버전·경로·해시 |
| `revisions/NNN/PRD.md`, `requirements.json` | 해당 버전 요구사항과 항목별 출처 |
| `revisions/NNN/generation/src/` | 해당 PRD에서 새로 생성한 코드. 현재 코드는 `active.json`이 가리키는 버전 |
| `revisions/NNN/generation/rounds/` | 코드 응답·형식 재요청·테스트 로그 |
| `revisions/NNN/kg/` | `structure.json`, `graph.json`, `spectrum.json`, `ranking.json`, `feedback.json` 및 연결 요청 |
| `revisions/NNN/kg/link-requests/` | `status.json`의 검토 상태, `unresolved.json`의 미해결 후보 목록, 청크별 `selection.json`의 최초 제안 및 정정 기록 |
| 위 폴더의 `conflicts/`와 `pair-review/` | 충돌과 코드 연결 각각의 `progress.json` 진행 수, `assessments.json` 판정 목록, 후보별 응답·거절·복구 기록 |
| `repair_attempts/NNN/` | 수정안, 근거 검사, 의미 검증, `prd.diff`, 적용/거부 결정 |
| `repair_attempts/NNN/context-N.json` | 편집 입력의 변환 전·후 토큰 수(`original_tokens`, `rendered_tokens`), 허용량·적합 여부, 대상·경로·이력 수와 데이터 발췌 여부 |
| `calls/`, `requests.jsonl` | 역할별 요청·응답·사용량과 요청 시작/종료 기록 |

기존 점수·시간·부분 토큰 합계에 `prd_repairs_used`, `prd_revision_count`, `active_revision`,
`latest_candidate_passed`, `kg_request_count`, `prd_edit_request_count`, `prd_verify_request_count`,
각 단계의 시간과 `stage_usage`를 추가한다. `repairs_used`는 Level 3에서 PRD 수정 횟수다.
`kg_request_count`와 `kg_seconds`는 구현 연결과 충돌 점검을 합친 값이다.
`kg_link_request_count` / `kg_conflict_request_count`, `kg_link_seconds` /
`kg_conflict_seconds`로 나눠 볼 수 있고, `stage_usage`도 두 요청의 토큰 사용량을 별도로 보존한다.
`first_pass_round`는 최초 전체 통과한 **PRD 버전 번호**(0부터 시작)다.
최신 후보가 코드를 만들지 못해 미측정이면 `latest_candidate_passed=null`이며,
이전에 유지된 코드의 `final_passed`와 구분한다. 루트 `result.json`의 비용·정책은 독립 실험 전체 기준이고,
각 `generation/result.json`의 비용은 그 PRD 버전의 코드 생성·평가만 나타낸다.
코드·도메인 생성과 KG·편집·검증의 모든 요청을 고유 요청 ID로 한 번씩 집계하고,
사용량 미상 요청은 총량 `null`/확인된 부분 합계로 구분한다. 수정안이 거부돼도 비용에 포함한다.
요약을 읽을 때 요청 원장을 다시 집계하므로, 시작만 기록되고 중단된 요청도 사용량 미상으로 남는다.
결과 읽기는 실제 생성 입력, PRD 항목 인덱스, 도메인 모델, 코드, 평가, 버전 포인터와 부모 기록의
해시를 함께 확인한다. 서로 다른 버전이 섞였으면 점수를 유효한 결과로 인정하지 않는다.
`traceable_metric_count`는 정적 연결과 실행 결과를 사용할 수 있는 채점 항목 수이며 실행 커버리지가 아니다.
처음부터 통과하거나 수정 예산이 0이면 KG 요청은 없고 진단 지표는 미측정이다.

v11부터 추가된 지표는 독립 실험별 `run.json`과 배치 `summary.csv`에서 확인한다.
비율은 0부터 1까지이며, 분모가 없으면 `null`이다. PRD 버전별 후보를 합산할 때
최고점 복구로 재사용한 진단은 한 번만 센다.

| 필드 | 의미 |
|---|---|
| `diagnosis_status`, `diagnosis_revision` | 마지막 KG 진단 상태와 진단한 PRD 버전. 재생성 후 유지한 버전은 `active_revision`으로 확인 |
| `conflict_review_coverage`, `mapping_review_coverage` | 각 단계에서 형식 검사를 통과한 판정 수 ÷ 해당 단계의 후보 수. `uncertain`도 통과한 판정에 포함 |
| `conflict_uncertain_count`, `mapping_uncertain_count` | 각 단계에서 의미 판단을 보류한 후보 수 |
| `unresolved_count`, `unresolved_rate` | 개별 판정 한도를 소진한 후보 수와 전체 후보 대비 비율. `conflict_`, `mapping_` 접두사로 단계별 값도 확인. AST 해석 실패는 `unresolved_link_count`로 별도 집계 |
| `json_recovery_count`, `duplicate_response_count` | 괄호 복구 후 검사에 통과한 KG 응답 수와 동일 요청의 재시도 중 원문이 완전히 같은 응답 수 |
| `traceable_metric_ratio` | 마지막 진단의 `traceable_metric_count` ÷ 전체 채점 항목 수. 모든 항목이 PRD까지 연결됐다는 뜻은 아님 |
| `prd_repair_acceptance_rate` | 출처·의미 검증을 통과한 수정안 수 ÷ 형식이 유효한 `edit` 제안 수. 한 번의 제안에 여러 항목이 있어도 1건. `no_supported_edit`와 형식 오류 제외 |
| `pass_rate_improvement_pp`, `candidate_pass_rate_change_pp` | 최초 통과율 대비 각각 최종 보관 코드와 마지막 재생성 후보의 변화량(%p). 재생성 평가가 없으면 미측정 |

구현 설계와 검증 계획은 [KG PRD 수정 설계](docs/superpowers/specs/2026-12-11-kg-prd-repair-design.md)를 참고한다.

테스트 파일 전체를 추가로 읽어 모델에 제공하지 않는다. 테스트 코드가 오류 로그에 없으면
별도로 추출하지 않는다. **수정 이력도 같은 수준으로 제한한다.** 1번에는 과거 실패 항목을
넣지 않고, 2번에는 오류의 종류·메시지·테스트 함수·명령·테스트 코드를 넣지 않는다.
파일 블록 형식·프로토콜 오류 안내는 기록하며, 다음 요청이 허용되면 전달한다.
level 0도 빈 응답·형식 오류 재요청에는 응답 형식 안내를 제공하지만 테스트 결과는 제공하지 않는다.
연구자용 상세 평가 결과·오류 로그·이력·토큰 통계는 수준과 관계없이 모두 저장한다.
아직 유효한 검증 결과가 없을 때는 0점으로 만들지 않고 미측정으로 알린다.

`RepairHistory`는 1·2·4 수준에서 공통으로 회차, 점수, 변경 파일, 응답 상태,
동일 코드가 있었던 회차(`repeat_of_round`), 해당 점수를 얻은 테스트 회차(`validation_round`)를 전달한다.
형식 오류나 동일 코드 재제출로 테스트를 다시 실행하지 않은 경우에도 이전 점수의 출처를 알 수 있다.
처음부터 유효한 평가가 없으면 점수와 테스트 회차는 `null`이다. 모델·프로젝트·방식·독립 반복 간에는
이력을 공유하지 않는다. 이전 코드 전체·응답 원문·모델의 추론 내용을 누적하는 기능은 아니다.

1·2·4 수준 모두 최근 두 회차에는 코드 해시를 추가하고, 이전 회차는 구조화한 짧은 이력으로 전달한다.
입력이 크면 오래된 이력 → 최근 이력 → 오류 본문 순으로 줄인다. 오류 본문은 4번의 테스트 오류나
모든 수준의 응답 형식 안내를 뜻한다. 필수 입력도 들어가지 않으면
PRD·도메인 모델·코드를 자르지 않고 `context_limit`으로 중단한다.
`context.json`에 선택한 `feedback_level`, 실제 `history_mode`, `error_chars`, `omissions`를 기록한다.
충분한 입력 예산이 있으면 `history_mode=full`, 축소 시 `recent` 또는 `none`이다.
level 0은 정책상 `history_mode=none`이며, 컨텍스트 부족으로 이력을 생략했다는 뜻은 아니다.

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
1·2·4 피드백 수준의 이력에 후보 점수, 복구 여부와 활성 점수를 구분해 전달하며,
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
| `--max-repairs N` | `10` | 최초 생성 이후 수정 예산. 0~30. Level 0은 0으로 고정, Level 3은 PRD 수정·재생성 횟수 |
| `--max-response-retries N` | `3` | 빈 응답·형식 오류일 때 같은 초기/수정 단계의 추가 요청 한도. 0~10 |
| `--feedback-level N` | `1` | 0: 최초 평가 / 1: 통과 수 / 2: 항목별 결과 / 3: KG 기반 PRD 수정·재생성 / 4: 상세 오류 |
| `--kg-top-k N` | Level 3에서 `3` | 의심 PRD 항목 수, 1~10. 다른 수준과 함께 지정하면 모델 로드 전에 거절 |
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
1·2·4 수준을 모두 3회씩 실행하면 총 108개, level 0까지 포함하면 총 144개다. `--pipeline direct` 또는 `modeling`만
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

`rounds/000`, `001`, ...은 **코드 요청 시도 번호**다. 빈 응답·형식 오류도 별도 폴더에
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
| `context.json` | 입력 토큰 예산, 피드백 수준, 실제 이력 모드·오류 발췌 길이·생략 정보 |
| `record.json` | 형식 오류, 변경 파일, 검증 재사용 회차, 생성·평가 시간 |
| `validation.json` | 지표별 판정과 실패 테스트 로그 경로 |
| 명령별 하위 폴더 | 실제 검증 시 `stdout.log`, `stderr.log`, `junit.xml`, `case.json` |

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
| `no_supported_prd_repair` | Level 3에서 추적 가능한 후보나 근거 있는 새 PRD 수정이 없음. 현재 결과 저장 후 다음 작업 진행 |
| `context_limit`, `api_error`, `modeling_error`, `validation_error`, `kg_error`, `integrity_error` | 입력·API·모델링·평가기·KG 내부·무결성 문제. 배치 중단 |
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
