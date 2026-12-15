# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트와 현재 상태

`ctx-index`는 Claude Code 훅입니다. 턴마다 요청 · 답변 원문을 훅이 `~/.claude/ctx-index/<session_id>/`에 자동으로 저장하고, 컨텍스트 압축 직후에 그 **목차만** 주입해서 과거 턴의 존재와 원문 세부를 싼 비용으로 되찾게 합니다.

작업 절차 ① 스키마 확인 → ② 구현 계획 → ③ lab 사전 시뮬레이션 → [승인 게이트] → ④ 구현을 마쳤고, 실사용 측정(`lab/ctxeval/`) 뒤 ⑤ 1단계 개선(측정 스크립트 보정, 서브에이전트 압축 때 처음 받은 지시 안내, 느린 호출의 구간 기록 — 훅 1.1.0)까지 끝났고, 이어서 ⑤ 보고서 10절 1번의 제안대로 설치 도우미가 등록하는 명령이 바이트코드 캐시를 쓰게 했습니다. 공개 뒤에는 ⑥ 영어 모드(등록 명령의 `--lang=en`, 훅 1.2.0)를 넣었습니다. **남은 것은 영어 모드를 실제 Claude Code 세션에서 써 보는 일, 1.1.0 이후 버전의 실사용 측정, macOS 확인입니다.**

- 산출물은 `hooks/ctx_index.py`(훅 본체), `tools/install_hook.py`(설치 도우미), `tools/ctx_index_measure.py`(측정 스크립트), `tests/`(테스트 스위트)입니다.
- `docs/phase3-report.md`는 설계의 기준 문서입니다: 과제 명세와 보완 필수 사항(0절), 실측 이벤트 스키마(2절 · 부록 A), 역제안 A1~A7 · B항(6절). A1~A7과 B항은 모두 승인되어 적용했습니다(A3는 "같은 구간 안에서 필요한 만큼만").
- `docs/phase4-report.md`는 ④의 결과입니다: 명세에 없어 정한 것(2절), 명세 항목과 테스트의 대응 표(3절), 검증 결과(4절), 미검증 항목(5절), 구현하지 않고 남긴 역제안(6절).
- `docs/phase5-report.md`는 ⑤의 결과입니다: 사용자 답변 원문과 승인된 계획에서 달라진 점(1절), 보완 필수 사항 2의 변경과 두 번째 고정 문구(2절), 설계(4절), 실제 CLI 2.1.337의 lab 근거(5절), 명세 항목과 테스트의 대응 표(6절), 검증 결과(7절), 미검증 항목(9절), 구현하지 않고 남긴 역제안(10절), 그 가운데 승인되어 적용한 바이트코드 캐시(13절).
- `docs/phase6-report.md`는 ⑥의 결과입니다: 요청 · 질문 · 답변 원문(1절), 승인된 영어 고정 문구 두 개(2절), 설계(3절), 명세 항목과 테스트의 대응 표(4절), 검증 결과(5절), 미검증 항목(6절), 구현하지 않고 남긴 것(7절).
- `lab/`은 검증 자료이지 산출물이 아닙니다. `lab/proto/ctx_proto.py`는 설계 검증용 프로토타입이며 고치지 않습니다(테스트가 최종 훅과 결과를 비교합니다). `lab/captures/`는 근거 자료이므로 내용을 바꾸지 않습니다.
- `lab/ctxeval/`은 Windows PC에서 한 A/B 평가(훅 끔 · 켬)의 기록을 그 PC의 폴더 그대로 옮긴 것입니다. 사용자 이름과, 공개하면서 실제 업무 프로젝트 · 시스템 이름(`proj-a`~`proj-d`, `<시스템>`, `<도구>`. 그 README 머리의 안내)만 가렸고, 나머지는 `.gitattributes`로 줄바꿈 변환을 꺼서 바이트 그대로 두었습니다. 근거 자료이므로 고치지 않습니다. 그 README가 저장소에 커밋하지 않는다고 적은 `out/` · `runs/` · `results-*.md`는 요청에 따라 함께 넣었고 금지 표현 검사를 통과했으므로 지우지 않습니다.
- 명세(③ 보고서 0절, ⑤ 보고서 2.2절의 변경), 승인된 A1~A7, B항, ⑤에서 승인된 계획 밖에서 동작이나 범위를 바꾸는 변경은 구현하지 않고 제안으로 남깁니다.

## 명령

빌드 · 린터 · 패키지 의존성이 없습니다(Python 표준 라이브러리만 사용). 테스트는 `unittest`입니다.

```bash
python3 -m unittest discover -s tests                 # 전체 324개, Linux에서 약 1분 30초
python3 -m unittest discover -s tests -k Folding      # 이름으로 고르기(클래스나 메서드 이름의 일부)
python3 -m unittest tests.test_ctx_index.Folding.test_a7_header_lines   # 테스트 하나
python3.12 -m unittest discover -s tests              # 대상 버전인 3.12로도 돌립니다
python3 tests/bench_hook.py                           # 훅 1회 실행 시간(테스트 아님)
```

lab 시뮬레이션은 프로토타입을 대상으로 하며 그대로 통과해야 합니다. 실패하면 0이 아닌 코드로 끝납니다.

```bash
python3 lab/proto/sim_replay.py      # 실측 페이로드 재생, 검사 37개, 1초 미만 (-q: 검사 목록만 출력)
python3 -u lab/proto/sim_fold.py     # 합성 장기 세션의 접기 · 상한, 약 30초
```

- 커밋된 `lab/proto/*.out`은 위 두 명령의 stdout이고 ③ 보고서 수치의 근거입니다. 프로토타입을 바꾸지 않는 한 `sim_replay.out`은 바이트 단위로 같고, `sim_fold.out`은 ms 시간 값만 달라집니다.
- `tests/fixtures/captures/`는 `lab/captures/v2/`의 사본입니다(테스트가 둘이 같은지 확인합니다). 재생 테스트는 `sim_replay.py`와 같은 방식으로 각 이벤트를 `tx_size`로 자른 트랜스크립트 사본에 대해 실행합니다.

훅에 이벤트를 직접 넣어 볼 때는 **`CTX_INDEX_DIR`을 반드시 임시 디렉터리로 지정**합니다. 지정하지 않으면 실제 `~/.claude/ctx-index/`에 기록합니다(테스트는 스스로 임시 디렉터리와 가짜 HOME을 씁니다).

```bash
export CTX_INDEX_DIR="$(mktemp -d)"
echo '{"hook_event_name":"UserPromptSubmit","session_id":"demo","prompt_id":"p1","prompt":"질문"}' | python3 hooks/ctx_index.py
echo '{"hook_event_name":"Stop","session_id":"demo","prompt_id":"p1","last_assistant_message":"답변"}' | python3 hooks/ctx_index.py
echo '{"hook_event_name":"SessionStart","session_id":"demo","source":"compact"}' | python3 hooks/ctx_index.py
```

설치 도우미와 측정 스크립트도 실제 `~/.claude`를 건드리지 않게 경로를 지정해서 시험합니다.

```bash
python3 tools/install_hook.py --settings "$(mktemp -d)/settings.json" --dry-run
python3 tools/ctx_index_measure.py --projects <트랜스크립트 디렉터리> --ctx-dir "$CTX_INDEX_DIR"
```

금지 표현 검사(아래 불변식 3)입니다. 일치하는 줄이 없으면 exit 0, 있으면 그 줄을 출력하고 exit 1입니다. 테스트 스위트에도 같은 검사가 들어 있습니다.

```bash
python3 -c "import subprocess,sys; w=chr(0xC815)+chr(0xBCF8); sys.exit(subprocess.run(['git','grep','-n','-I','--untracked','-e',w]).returncode != 1)"
```

실제 CLI로 훅 페이로드를 다시 채집하거나 최종 훅을 실제 CLI에 등록해 종단 실행하는 절차는 `lab/README.md`에 있습니다(`claude` CLI 필요, pty · bash를 쓰므로 Linux/macOS 전용).

## 깨면 안 되는 불변식

③ 보고서 0절의 핵심 원칙과 완료 기준입니다. 바꾸자고 제안할 수는 있지만 임의로 어기지 않습니다. 각 항목을 확인하는 테스트는 ④ 보고서 3절에 있고, ⑤에서 바뀐 항목은 ⑤ 보고서 6절에 있습니다.

1. **모델 쓰기 금지.** 모든 기록은 훅이 자동으로 합니다. 모델에게 기록을 시키는 지시나 도구를 넣지 않습니다.
2. **압축 시점 외 주입 금지.** `UserPromptSubmit`과 `Stop` 처리에서는 stdout에 아무것도 쓰지 않습니다(`UserPromptSubmit` · `SessionStart`의 일반 stdout은 컨텍스트에 추가됩니다). 출력은 `SessionStart`의 `source`가 `compact`일 때뿐입니다(메인 세션은 목차, 서브에이전트는 지시 파일 안내). `dispatch()`가 두 이벤트의 반환값을 버리므로 구조적으로도 출력할 수 없습니다.
3. **금지 표현.** U+C815 U+BCF8 두 글자로 된 한국어 낱말은 코드 · 문서 · 훅 출력 · 커밋 메시지 · PR 본문 어디에도 적지 않습니다(이 문서도 코드 포인트로만 가리킵니다). 다른 낱말 안에 두 글자가 이어져 나와도 검사에 걸리므로 피하고, 한국어 문서를 고친 뒤에는 위 검사 명령을 돌립니다.
4. **세션 ID로 고정된 경로.** 저장 위치는 `~/.claude/ctx-index/<session_id>/`뿐이며(에이전트 지시 파일은 그 아래 `agents/`에 에이전트 ID로) 브랜치명이나 cwd를 경로에 넣지 않습니다.
5. **원문 무손실 저장, 주입은 목차만.** 턴 파일에는 요청 전문과 최종 답변 원문을, 에이전트 지시 파일에는 지시의 텍스트 부분을 바이트 그대로 남깁니다.
6. **항상 exit 0.** 어떤 입력 · 예외에서도 훅은 예외를 `errors.jsonl`에 남기고 정상 종료합니다. 스크립트는 `os._exit(0)`으로 끝납니다.
7. **주입문 6,000자 이하.** `additionalContext`는 항상 상수(6,000자) 이하입니다. 더 엄격한 UTF-16 단위로 잽니다(CLI는 10,000 UTF-16 단위를 넘으면 파일로 빼고 미리보기로 대체).
8. **고정 머리말.** 목차의 머리말(`HEADER`)은 명세에 고정된 문구이므로 바꾸지 않습니다. 에이전트 안내의 `AGENT_HEADER`는 ⑤에서 승인된 두 번째 고정 문구이며 원문은 ⑤ 보고서 2.1절에 있습니다(테스트가 두 문구의 sha256을 고정합니다). 영어 모드의 `HEADER_EN` · `AGENT_HEADER_EN`은 ⑥에서 승인된 영어판 고정 문구이며 원문은 ⑥ 보고서 2절에 있고, 역시 sha256이 고정되어 있습니다. 이 문서에는 네 문구 모두 원문을 적지 않습니다(아래 검증 파이프라인의 lab 주의).

대상 환경은 **Windows 11 · Python 3.12 · Claude Code 2.1.33x**인데 검증은 Linux 컨테이너(2.1.332, ⑤의 에이전트 경로는 2.1.337)에서만 했습니다. 그래서 훅과 도구는 표준 라이브러리만 쓰고, stdin은 `sys.stdin.buffer`로 바이트를 읽어 UTF-8로 디코딩하며, 파일은 바이너리 모드로 쓰고(개행 변환 없음), stdout JSON은 ASCII 이스케이프로 냅니다. 테스트도 추가 설치 없이 Windows에서 돌도록 유지합니다(POSIX 전용 검사는 건너뛰게 표시). **Windows에서 직접 확인하지 못한 동작은 통과로 적지 않고 "미검증"으로 적습니다.**

## 아키텍처

### 훅 (`hooks/ctx_index.py`)

`main()`이 stdin을 읽어 `handle()`로 넘기고, `dispatch()`가 이벤트별로 `on_prompt`(UserPromptSubmit) / `on_stop`(Stop) / `on_session_start`(SessionStart)를 부릅니다. `agent_id`가 있는 입력(서브에이전트 · fork · Workflow 에이전트)은 맨 먼저 갈라져 기록 · 주입 없이 끝나고(`skip_agent`), 그중 `SessionStart`(source `compact`)만 `on_agent_compact`로 갑니다(아래 에이전트 압축). 상태는 `Store`가 세션 디렉터리에 둡니다(세션별 잠금 파일, `meta.json` 원자적 교체).

**출력 언어**(⑥)는 등록 명령의 훅 경로 뒤 인자 `--lang=en`으로 정합니다. `main()`이 `lang_from_argv()`로 읽어 `handle(payload, lang)`에 넘기고, 핸들러는 `info["lang"]`을 씁니다. 사용자에게 보이는 문구는 모두 `TEXTS` 표에 있고 `text_of(lang, key)`로 꺼냅니다. 인자가 없거나 모르는 값이면 한국어이며, 한국어 출력은 1.1.0과 바이트 단위로 같아야 합니다(`PrototypeParity` · `LabReplay`). `parse_turn_file()`은 두 언어의 섹션 이름을 모두 읽고 한국어 정식 이름(`요청` / `추가 요청` / `답변`)으로 돌려주므로, 언어를 바꿔도 기존 파일을 그대로 읽습니다. 영어 기록의 `events.jsonl` 줄에만 `"lang": "en"`이 붙습니다.

| 파일 | 역할 |
|---|---|
| `turns/NNNN.md` | 턴 원문. 작업 중 추가 요청과 이어진 답변은 같은 파일에 덧붙임 |
| `meta.json` | 턴별 상태 · 미리보기 · 크기. 목차는 여기서 만들며, 손상되면 턴 파일에서 재구성 |
| `compactions.jsonl` | 압축 경계(그 시점의 마지막 턴 번호). 다음 압축의 1차 접기 구간을 정함 |
| `index.md` | 마지막 주입문 스냅샷(디버깅용) |
| `agents/agent-<agent_id>.md` | 서브에이전트가 처음 받은 지시의 원문(텍스트 부분). 그 에이전트의 첫 압축 때 만들고 다음 압축부터 재사용. 머리줄 한 줄과 `요청` 구간만 담음 |
| `events.jsonl` | 훅 호출마다 한 줄인 진단 기록. 키 이름 · 크기 · 처리 결과만 담고 프롬프트 · 답변 · 지시 내용은 담지 않음. 반올림한 `ms`가 `SLOW_MS`(100)를 넘은 호출에만 구간별 ms · 대기 횟수 · 크기(`ph`)를 덧붙임. `EVENT_LOG` 상수로 끔 |
| `errors.jsonl` | 예외 기록. 세션 디렉터리에 쓸 수 없으면 `~/.claude/ctx-index/errors.jsonl`에 남김 |

**턴 귀속은 `prompt_id`로 판정합니다**(A1). 실제 CLI에서는 `UserPromptSubmit`과 `Stop`이 1:1로 번갈아 오지 않아서, open/done 순서만으로는 답변이 엉뚱한 턴에 붙습니다. 이 부분을 고칠 때는 다음 실측 순서를 염두에 둡니다(③ 보고서 2절 · 부록 A.2).

- 작업 중 입력(대기열): 입력 즉시 *진행 중 턴의* `prompt_id`로 `UserPromptSubmit`이 오고, 나중에 별도 턴으로 실행되면 `UserPromptSubmit` 없이 새 `prompt_id`의 `Stop`만 옵니다.
- bash 모드(`!cmd`)는 `Stop`만 옵니다. Esc 중단은 `Stop`이 오지 않습니다. 다른 Stop 훅이 막으면 같은 `prompt_id`로 `Stop`이 두 번 옵니다.
- 자동 압축은 `UserPromptSubmit → SessionStart(compact) → Stop` 순서라서 압축 시점에 현재 턴이 아직 열려 있습니다.
- 내장 명령(`/clear`, `/compact`, `/help`, `/status`, `/cost`, `/exit`)은 `UserPromptSubmit`이 오지 않고, 커스텀 슬래시 명령은 입력 원문 그대로 옵니다.

그래서 `UserPromptSubmit` 없이 시작된 턴은 `Stop`(또는 다음 `UserPromptSubmit`) 시점에 새 턴으로 만들고 요청을 트랜스크립트에서 복원합니다. `meta.json`의 `kind`가 턴의 출처를 나타냅니다(`user` / `auto` / `recovered` / `orphan` / `rebuilt`). 트랜스크립트 JSONL은 비공식 포맷이므로 이런 폴백 경로에서만 읽고, 읽기 실패는 모두 "찾지 못함"으로 처리합니다.

**목차 렌더링**(`render_index`)은 상한을 넘을 때만 단계적으로 접습니다: `full` → `1`(직전 압축 이후 구간의 최신 턴부터 필요한 만큼 한 줄로, 첫 압축이면 최근 5턴 안에서) → `2a`(미리보기 70/90자 → 35/45자) → `2b`(500B 미만 턴을 작은 것부터) → `2c`(최신 턴부터 과거로 더 접기) → `cut`(강제 절단). `STAGE1_MINIMAL = True`가 승인된 A3이고, `False`로 두면 명세 문구 그대로 구간 전체를 접습니다.

`on_session_start`는 **직전 경계 읽기 → 렌더링 → `index.md` 저장 → 이번 경계 기록** 순서를 지켜야 합니다. 경계를 먼저 기록하면 1차 접기 구간이 비게 됩니다. 스냅샷이나 경계 기록이 실패해도(편집기가 파일을 잡고 있는 경우 등) 오류만 남기고 주입은 합니다.

**에이전트 압축**(`on_agent_compact`, ⑤ — 보완 필수 사항 2의 변경)은 메인 상태(`meta.json`, 턴 파일, `compactions.jsonl`, `index.md`)와 세션 잠금을 건드리지 않으므로 메인 목차와 접기 구간이 그대로입니다. `agent_id`가 `[A-Za-z0-9_-]{1,128}`에 맞을 때만 처리하고(`fullmatch`), 지시 파일이 온전하면(`read_agent_file`의 엄격 검사) 재사용하며, 아니면 에이전트 트랜스크립트를 찾아(`find_agent_transcript`: 페이로드의 `agent_transcript_path`나 `transcript_path` 자체가 그 에이전트의 기록이면 그것 → 메인 `transcript_path`에서 확장자를 뺀 폴더의 `subagents/agent-<id>.jsonl` → `subagents/workflows/*/` 아래) 첫 압축 경계 전의 앞쪽 자기 user 줄 묶음을 지시로 고릅니다(`first_instruction`, CLI 자신의 규칙과 같음; fork는 부모 문맥 사본 뒤의 지시 줄). 주입문은 `AGENT_HEADER`와 그 파일의 경로 · 크기 · 미리보기(70자) 한 줄이며(`agent_pointer`), 6,000 UTF-16을 넘으면 미리보기를 빼고 그래도 넘으면 출력하지 않습니다. 기록이나 지시를 찾지 못하면 `agent_no_transcript` / `agent_no_instruction`(`why`에 이유)으로 끝나고 아무것도 출력하거나 만들지 않습니다.

**지연 구간**(`ph`)은 `handle()`이 만든 `info["ph"]`에 `Store`와 핸들러가 `perf_counter` 구간(잠금 · 읽기 · 트랜스크립트 · 쓰기 · 저장 · 렌더링 · 해제)과 대기 · 재시도 횟수, 쓴 크기를 더하고, 반올림한 `ms`가 `SLOW_MS`를 넘을 때만 `log_event`가 붙입니다(`_ph_record`). `try/finally`로만 재고 새 입출력이나 예외 처리를 더하지 않습니다. `ms`는 `dispatch()`만 잰 값이라 인터프리터 기동 · stdin 읽기 · 기록 시간은 빠집니다.

프로토타입과 다른 점은 다음뿐이며, 나머지는 테스트(`PrototypeParity`)가 같음을 확인합니다.

- A3를 켰고(`STAGE1_MINIMAL`), `events.jsonl`을 추가했습니다(A6).
- ⑤의 에이전트 압축 처리와 지연 구간 기록이 있고, `Store.save`의 쓰기 부분을 `_replace_file`로 빼서 에이전트 파일과 함께 씁니다.
- 턴 파일의 섹션 머리말에 본문의 바이트 수를 적습니다(`## ◇ 답변 · <시각> · 123B`). 본문에 섹션 머리말처럼 보이는 줄이 있어도(다른 턴 파일을 인용한 답변) `parse_turn_file()`이 정확히 나눕니다.
- `meta.json`에 없는 턴 파일을 다시 넣는 `reconcile()`(압축 시점, 그리고 `Stop`이 제 턴을 찾지 못했을 때), 손상된 레코드를 고쳐 읽는 `norm_turn()`, 중복 없는 턴 번호를 보장하는 배타적 파일 생성이 있습니다.
- 한글 조사 앞뒤의 `*강조*`도 미리보기에서 벗깁니다(프로토타입은 ASCII가 아닌 글자가 붙으면 남겼습니다).
- ⑥의 영어 모드가 있습니다(한국어 출력은 같음).

### 설치 도우미 (`tools/install_hook.py`)

`settings.json`의 세 이벤트에 훅을 병합 등록합니다(백업, 기존 훅 보존, 재실행 시 변화 없음). 기억할 점은 다섯 가지입니다.

- 등록 명령은 `<python 절대 경로> -I -c <LAUNCHER> <훅 경로>`입니다. `python <훅 경로>` 형태는 훅 파일이 없을 때 종료 코드 2로 끝나고, Claude Code는 `UserPromptSubmit` 훅의 종료 코드 2를 프롬프트 차단으로 처리합니다(2.1.332 실측 · 바이너리 확인). `LAUNCHER`는 Windows 명령줄 인용에서 망가질 글자(큰따옴표, 역슬래시 등)를 쓰지 않습니다.
- `LAUNCHER`는 훅을 `importlib.machinery.SourceFileLoader`로 불러와, CPython이 바이트코드를 훅 옆 `__pycache__/ctx_index.<태그>.pyc`에 캐시하게 합니다. CPython은 원본의 수정 시각(초) · 크기로 캐시를 검증하고, 원본이 없으면 캐시를 쓰지 않습니다. 그 경로에서 예외가 나면 이전 실행기처럼 소스를 컴파일하며, 훅 파일이 없으면 여전히 종료 코드 1입니다. 두 줄짜리 try 문은 `chr(10)`으로 만들고 그 안에는 따옴표를 쓰지 않아, bash 형식의 따옴표 치환과 PowerShell 형식의 따옴표 이중화를 그대로 통과합니다. 이전 실행기는 `LEGACY_LAUNCHERS`에 있고, `--status`가 그것으로 된 등록을 알려 줍니다. 같은 초 안에 크기를 유지한 변경은 CPython이 알아채지 못하므로, 복사본을 갱신할 때 새 복사본의 수정 시각을 바뀌기 전 복사본보다 늦은 초로 맞추고(`replace_file`의 `later_than`, 파일 시스템이 허용하는 경우; 갱신과 겹친 호출이 늦게 쓴 캐시나 지우지 못한 캐시도 어긋나게 함) 그 훅의 캐시를 지웁니다(`clear_cache`). 실행 점검 뒤의 캐시 줄은 등록한 Python의 캐시만 보고, `--status`는 현재 실행기로 실행되는 훅 파일에만 캐시 줄을 붙입니다. 근거와 측정, 적대적 검토 결과는 ⑤ 보고서 13절에 있습니다.
- 기본은 훅을 `<settings 디렉터리>/hooks/ctx_index.py`로 복사해 그 복사본을 등록합니다. 저장소의 브랜치 전환이 실행 중인 세션의 훅을 바꾸지 않게 하기 위해서입니다. 그래서 훅을 고친 뒤에는 설치 도우미를 다시 실행해야 반영됩니다(`--status`가 설치된 훅의 버전, 저장소 훅과 같은지, 바이트코드 캐시의 상태를 보여 줍니다).
- 등록 전에 그 명령을 임시 디렉터리 상대로 한 번 실행하고(`self_test`), 실패하면 설정을 바꾸지 않습니다. 권한 설정(`permissions`)은 건드리지 않습니다.
- `--lang {ko,en}`(⑥): `en`이면 등록 명령의 훅 경로 뒤에 `--lang=en`을 붙이고(exec 형식은 `args` 끝, bash · PowerShell은 명령 끝), `ko`면 아무것도 붙이지 않아 1.1.0과 같은 등록을 씁니다. 주지 않으면 기존 등록의 언어(`registered_lang` / `lang_of`), 없으면 `ko`입니다. 메시지도 그 언어로 내며(`L(ko, en)`, `UI_LANG`), 기존 한국어 상수(`CACHE_STATES`, `WHY_NO_CACHE` 등)는 테스트가 쓰므로 그대로 두고 영어판은 `*_EN`에 있습니다. 실행 점검은 턴 파일의 첫 섹션 이름이 고른 언어인지도 확인합니다(`FIRST_SECTION`).

### 측정 스크립트 (`tools/ctx_index_measure.py`)

트랜스크립트의 모든 `tool_use` 입력에서 문자열을 모아 분류합니다(`classify_text` / `classify_detail`). 범주(`CATEGORIES`)는 서로 독립인 플래그 네 개입니다.

- `turns`: `ctx-index` 경로 세그먼트와 `turns` 세그먼트가 함께 있음. ctx-index 경로 옆의 재귀 · 맨 `*.md` 와일드카드(Grep glob `**/*.md`, `rg -g "*.md"`, `--include=*.md` 등; 세션 폴더에서 `index.md`뿐인 `<dir>/*.md`는 제외)와, ctx-index 폴더나 그 바로 아래 세션 폴더를 대상으로 glob · type 없이 한 Grep도 셉니다. 이 두 규칙으로만 센 호출은 보고서에 따로 표시합니다(⑤에서 완료 기준 c의 세는 규칙이 넓어짐).
- `agents`: ctx-index 경로에 `agents` 세그먼트가 있음(에이전트 지시 파일). `~/.claude/agents`의 사용자 에이전트 정의, `AGENTS.md`, `subagents/`는 해당하지 않습니다.
- `ctx_other`: ctx-index 경로이지만 위 둘이 아님. `transcript`: `.claude/projects`와 `.jsonl`이 함께 있음.

경로 구분자는 `/`와 `\` 모두, 도구 호출 1건을 1회로 세고, 같은 `tool_use` id와 같은 압축 경계 `uuid`는 한 번만 셉니다(fork한 세션은 이력을 복사). 파일의 역할은 `transcript_role()`이 경로로 정합니다: `<세션>/subagents/agent-*.jsonl`(평면), `<세션>/subagents/workflows/<실행>/agent-*.jsonl`(Workflow 에이전트)과 더 깊은 `agent-*.jsonl`은 서브에이전트 트랜스크립트로 별도 열에 세어 부모 세션에 귀속하고, `subagents/` 아래의 그 밖의 JSONL(Workflow의 `journal.jsonl` 등)은 열지 않고 개수만 셉니다. 서브에이전트 쪽 압축 경계는 메인의 "압축(CLI)" 열이 아니라 [5] 에이전트 압축 표에서 훅의 `agent_*` 처리 수 · 지시 파일 수와 나란히 셉니다. [4]는 처리 내용별 시간과 100ms를 넘은 호출의 구간 기록을 요약합니다. `--since` / `--until`은 정해진 형식만 받고(날짜만이면 그날 00:00, 시간대가 없으면 지역 시각), `--exclude`는 이름이 맞는 디렉터리를 건너뛰며 그 안에서만 읽힌 세션을 훅 기록 쪽에서도 뺍니다. `agents/`만 있는 세션 디렉터리도 훅 기록의 세션으로 셉니다. `--lang en`은 텍스트 보고서를 영어로 냅니다(한국어 문자열을 `T()`로 감싸 `EN` 표에서 찾음, JSON은 언어 무관). 읽기 전용입니다.

### 검증 파이프라인 (`lab/`)

이벤트 스키마는 추측이 아니라 실제 CLI에서 채집한 페이로드에 근거합니다. 흐름은 다음과 같습니다.

1. `lab/probe/mock_api.py` — 로컬 모의 Messages API. 프롬프트 안의 마커(`[[TOOL]]`, `[[AGENT]]`, `[[BIG]]`, `[[SLOW]]`, `[[EMPTY]]`, `[[READTURN]]`)로 응답 형태를 고릅니다(`[[BIG]]`은 사용량을 부풀려 자동 압축을 유발, `[[READTURN]]`은 주입된 목차의 경로로 첫 턴 파일을 `Read`).
2. `lab/probe/run_cli.sh` — 실제 `claude` CLI를 `env -i`, 가짜 HOME, 가짜 API 키로 격리 실행합니다. `drive.py`(헤드리스 stream-json)와 `tui_drive.py`(pty)가 `scen_*` 시나리오를 구동합니다.
3. 프로브 훅이 페이로드를 `PROBE_OUT` 파일에 남깁니다(시나리오마다 `lab/probe/.run/out/<이름>/payloads.jsonl`로 지정). `probe_hook.py`(v1)는 전체 이벤트를, `probe_hook2.py`(v2)는 등록 대상 3개 이벤트와 그 시점의 트랜스크립트 크기(`tx_size`)를 기록합니다.
4. `pack_captures.py`가 경로 · 모델 이름 정규화, 트랜스크립트 슬림화, `tx_size` 재계산을 거쳐 `lab/captures/`로 옮깁니다.
5. `sim_replay.py`가 `captures/v2`의 이벤트를 `tx_size`로 자른 트랜스크립트 사본과 함께 프로토타입의 `handle()`에 재생합니다. `captures/v1`은 재생 입력이 아니라 스키마 근거입니다. 같은 재생을 최종 훅에 대해 하는 것이 `tests/test_ctx_index.py`의 `LabReplay`입니다.

- `lab/probe/settings/*.json`은 `__PROBE__` / `__PROTO__` 자리 표시자가 든 템플릿이고, `setup_lab.py`가 `.run/settings/`로 렌더링합니다. 최종 훅의 종단 실행은 템플릿 대신 설치 도우미를 가짜 HOME에 대고 실행해 등록합니다(`lab/README.md`).
- `lab/probe/.run/`은 커밋하지 않습니다(모의 API 요청 로그에 CLI 시스템 프롬프트 전문이 남습니다). 캡처는 `pack_captures.py`를 거친 것만 커밋합니다.
- 실험에서 CLI는 항상 `run_cli.sh`로 띄웁니다. 작업 중인 세션의 환경 변수를 물려받은 채 `claude`를 중첩 실행하지 않고, 작업 중인 세션에는 훅을 등록하지 않습니다.
- ⑤의 에이전트 압축은 `scen_agent.py`(Agent 도구) · `scen_fork.py`(fork) · `scen_workflow.py`(Workflow 도구)로 재현하고, `check_agent.py`가 모의 API 요청 로그 · 가짜 HOME의 ctx-index 디렉터리 · v1 프로브 페이로드로 판정합니다(실패하면 exit 1). 최종 훅을 설치 도우미로 가짜 HOME에 등록하고 v1 프로브 훅과 함께 돌립니다. 오프라인 CLI는 창 크기를 지정해야 자동 압축을 하므로 시나리오가 `CLAUDE_CODE_AUTO_COMPACT_WINDOW`를 넘기고(`run_cli.sh`는 이 변수와 fork용 `CLAUDE_CODE_FORK_SUBAGENT`를 설정됐을 때만 전달), 가짜 HOME 설정의 `permissions.allow`에 ctx-index 읽기 허용(Workflow 실행이면 `Workflow`도)을 더합니다. 절차는 `lab/README.md`에 있습니다.
- **lab의 CLI는 이 CLAUDE.md를 모든 요청에 싣습니다**(테스트 프로젝트가 저장소 아래에 있으므로). 모의 API와 `check_agent.py`는 요청 전체에서 프로브 훅의 주입 표식, 에이전트 안내 줄, 압축 요약 표식을 찾으므로, 이 문서에 그런 문자열(에이전트 고정 문구 원문, 안내 줄의 형식 그대로의 예, 모의 압축 요약의 문구, ⑤에서 더한 모의 마커)을 적으면 판정이 어긋납니다. 마커 목록은 `lab/probe/mock_api.py` 머리 주석과 `lab/README.md`에 둡니다.
- 스키마는 **2.1.332** 실측이고, 에이전트 압축 경로(⑤)는 **2.1.337** 실측입니다(2.1.337은 훅의 추가 문맥을 요청의 system 역할 메시지로 보냅니다). CLI 버전이 바뀌면 문서나 기억에 기대지 말고 재캡처로 확인하고, 보고서에 적는 사실에는 근거 구분([실측] / [바이너리] / [문서])과 미검증 여부를 표기합니다.

## 관례

- 문서(`README.md`, `docs/`, `lab/README.md`)는 한국어, 코드 주석과 docstring은 영어입니다. 도구가 사용자에게 보여 주는 메시지(설치 도우미, 측정 보고서)는 한국어입니다.
- 커밋 메시지는 영어 Conventional Commits 형식(`feat: …`, `docs: …`, `chore: …`), PR 본문은 한국어(요약 / 변경 사항 / 검증 / 참고)입니다.
- PR은 `main`에 스쿼시 병합됩니다. 병합된 뒤 같은 브랜치에서 작업을 이어갈 때는 최신 `main`에서 브랜치를 다시 시작합니다(이전 커밋이 `main` 이력에 없기 때문).
- `.gitattributes`가 줄바꿈을 LF로 고정합니다. 재생 픽스처는 바이트 오프셋으로 자르므로 CRLF로 바뀌면 안 됩니다.
- 테스트는 실제 홈 디렉터리를 쓰지 않습니다. `tests/support.py`가 테스트 프로세스의 `HOME` / `USERPROFILE`을 임시 디렉터리로 돌려놓으며, 새 테스트도 `Sandbox`나 명시적인 임시 경로만 씁니다. 에이전트 기록 줄은 같은 파일의 도우미(`ag_user`, `ag_row`, `agent_rows`)로 만들고, 지연 구간 테스트(`Latency`)는 `FakeClock`으로 시간을 흉내 내므로 실제로 기다리지 않습니다.
- 고정된 수치를 비교하는 접기 테스트는 `lab/proto/sim_fold.py`와 같은 합성 세션 생성기를 씁니다. 기대값은 승인된 동작(A3 켬) 기준으로 계산한 값이며, 렌더링을 바꾸면 ④ 보고서의 수치와 함께 다시 계산합니다.
