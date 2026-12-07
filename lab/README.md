# lab — ③ 사전 검증 자료

`ctx-index` 훅을 구현하기 전에 실제 Claude Code의 훅 이벤트 스키마를 확인하고 설계를 미리 시험해 본 자료입니다. 보고서는 [`docs/phase3-report.md`](../docs/phase3-report.md)에 있습니다.

**이 디렉터리는 최종 산출물이 아닙니다.** `proto/ctx_proto.py`는 설계 검증용 프로토타입입니다. 승인 후(④)에 작성한 훅 본체 · 테스트 스위트 · 측정 스크립트는 저장소 루트의 [`hooks/`](../hooks), [`tests/`](../tests), [`tools/`](../tools)에 있고, 그 결과는 [`docs/phase4-report.md`](../docs/phase4-report.md)에 있습니다. 테스트 스위트는 이 디렉터리의 캡처 사본(`tests/fixtures/captures/`)을 최종 훅에 재생하고, 최종 훅과 프로토타입의 결과가 같은지 비교합니다.

⑤(1단계 개선)에서는 서브에이전트의 자동 압축을 실제 CLI(2.1.337)로 재현하는 시나리오와 판정 스크립트를 더했습니다. 절차는 아래 [서브에이전트 압축 확인](#서브에이전트-압축-확인-claude-code-cli-필요-linuxmacos)에, 결과는 [`docs/phase5-report.md`](../docs/phase5-report.md) 5절에 있습니다.

## 구성

| 경로 | 내용 |
|---|---|
| `proto/ctx_proto.py` | 프로토타입 훅(턴 귀속 상태 기계, 목차 렌더링, 접기) |
| `proto/sim_replay.py` · `sim_replay.out` | 실측 페이로드 재생 시뮬레이션과 그 결과(37/37) |
| `proto/sim_fold.py` · `sim_fold.out` | 합성 장기 세션의 접기 · 상한 시뮬레이션과 그 결과 |
| `captures/v1/` | 전체 훅 이벤트 캡처(스키마 근거). `probe_hook.py`로 채집 |
| `captures/v2/` | 등록 대상 3개 이벤트 캡처 + 훅 실행 시점의 트랜스크립트 크기. `probe_hook2.py`로 채집. 재생 시뮬레이션의 입력 |
| `captures/v2/transcripts/` | 위 캡처가 참조하는 세션 트랜스크립트의 슬림본 |
| `probe/` | 캡처 도구: 모의 Messages API, CLI 격리 실행기, 헤드리스 · TUI 드라이버, 시나리오, 프로브 훅 |
| `probe/scen_agent.py` · `scen_fork.py` · `scen_workflow.py` | ⑤ 서브에이전트(Agent 도구) · fork · Workflow 에이전트가 자기 루프에서 자동 압축되는 시나리오 |
| `probe/check_agent.py` | 위 시나리오의 판정: 모의 API 요청 로그 · 가짜 HOME의 ctx-index 디렉터리 · v1 프로브 페이로드 |

캡처와 시나리오의 대응은 다음과 같습니다(Claude Code 2.1.332에서 채집).

| 캡처 | 시나리오 | 내용 |
|---|---|---|
| a | `drive.py scen_a` | 일반 / 도구 / 서브에이전트 / 커스텀 슬래시 / 브랜치 전환 / `/compact` / 내장 명령 / 빈 답변 / `/clear` |
| b | `drive.py scen_b` | 자동 압축(모의 사용량 `MOCK_BIG_TOKENS`)과 수동 압축 |
| c | `scen_c.sh` | Stop 훅 차단으로 Stop 2회, `--resume`, `--continue`, `--fork-session` |
| d | `tui_drive.py scen_tui` | TUI: 내장 명령, Esc 중단, bash 모드, `/compact`, `/clear`, `/exit` |
| e | `tui_drive.py scen_tui2` | TUI: 작업 중 입력(대기열) — 별도 턴 / 진행 중 턴에 흡수 |
| stacked (v2) | `tui_drive.py scen_tui3` | TUI: 중첩 대기열, 유휴 상태의 일반 · 커스텀 슬래시 |
| headless (v2) | `drive.py scen_g` | 일반 / 커스텀 슬래시 / 백그라운드 서브에이전트 알림 |
| f (v1) | `probe-settings-exec.json` | `command` + `args`(셸 없는 실행) 형식 훅 |

## 시뮬레이션 실행 (Python 표준 라이브러리만 필요)

```bash
python3 lab/proto/sim_replay.py
```

```bash
python3 -u lab/proto/sim_fold.py
```

두 스크립트 모두 실패가 있으면 0이 아닌 코드로 끝납니다. `sim_fold.py`는 30초가량 걸립니다.

## 실측 재캡처 (Claude Code CLI 필요, Linux/macOS)

CLI 버전이 바뀌면 스키마를 다시 확인할 때 씁니다. 실제 CLI를 빈 HOME · 가짜 API 키 · 로컬 모의 API로 격리 실행하므로 계정과 비용이 들지 않습니다.

```bash
cd lab/probe && python3 setup_lab.py --fresh
```

```bash
MOCK_BIG_TOKENS=990000 MOCK_SLOW_SECS=8 python3 mock_api.py 8765 .run/out/requests.jsonl &
```

```bash
mkdir -p .run/out/headless && PROBE_SETTINGS=probe-settings2.json PROBE_OUT=$PWD/.run/out/headless/payloads.jsonl python3 drive.py scen_g
```

```bash
mkdir -p .run/out/stacked && PROBE_OUT=$PWD/.run/out/stacked/payloads.jsonl python3 tui_drive.py scen_tui3
```

```bash
PROBE_OUT=$PWD/.run/out/c/payloads.jsonl ./scen_c.sh
```

프로토타입을 실제 훅으로 등록해 종단 실행을 보려면 다음과 같이 합니다.

```bash
CTX_INDEX_DIR=$PWD/.run/out/e2e-ctx PROBE_SETTINGS=proto-settings.json python3 drive.py scen_e2e
```

최종 훅(`hooks/ctx_index.py`)의 종단 실행은 설정 템플릿 대신 **설치 도우미를 가짜 HOME에 대고 실행해** 등록합니다. 훅과 기록이 모두 `.run/home/.claude/` 아래에 생기므로 실제 계정과 설정에는 영향이 없습니다.

```bash
HOME=$PWD/.run/home python3 ../../tools/install_hook.py
```

```bash
echo '{}' > .run/settings/empty.json && PROBE_SETTINGS=empty.json python3 drive.py scen_e2e
```

```bash
PROBE_SETTINGS=empty.json python3 drive.py scen_read
```

```bash
HOME=$PWD/.run/home python3 ../../tools/ctx_index_measure.py
```

- `scen_read`의 `[[READTURN]]` 프롬프트에서 모의 API는 주입된 목차의 "디렉터리:" 줄을 찾아 첫 턴 파일을 `Read`합니다. 턴 파일은 프로젝트 밖에 있어서, `.run/home/.claude/settings.json`의 `permissions.allow`에 `Read(~/.claude/ctx-index/**)`가 없으면 헤드리스 실행에서는 권한이 거부됩니다.
- 목차가 어느 요청에 들어갔는지는 모의 API 요청 로그(`.run/out/requests.jsonl`)에서 고정 머리말을 찾아 확인합니다.
- TUI 시나리오도 같은 방식으로 돌립니다: `PROBE_SETTINGS=empty.json python3 tui_drive.py scen_tui3`.

채집한 캡처를 커밋할 수 있는 형태로 정리합니다.

```bash
python3 pack_captures.py .run/out ../captures/v2 --map "$PWD/.run=/lab/probe" --map "$PWD=/lab/probe" --map "$(dirname "$PWD")=/lab"
```

- 시나리오마다 `PROBE_OUT`을 `<이름>/payloads.jsonl`로 나눠 두어야 `pack_captures.py`가 캡처별로 묶습니다.
- 전체 이벤트를 보려면 `PROBE_SETTINGS=probe-settings.json`(v1 프로브)을 씁니다.
- 브랜치 전환 시나리오(`scen_a`)는 테스트 프로젝트에 브랜치를 만들므로, 다시 돌리기 전에 `setup_lab.py --fresh`로 초기화합니다.
- `sim_replay.py`의 stacked 검사 한 건은 모의 API의 답변 일련번호("답변 9", "답변 10")에 묶여 있어, 새로 채집한 캡처에서는 번호가 달라질 수 있습니다.
- 캡처를 새로 만들어 `captures/v2`를 바꾸면 `tests/fixtures/captures/`도 같은 내용으로 맞춥니다(테스트가 둘이 같은지 확인합니다).

## 서브에이전트 압축 확인 (Claude Code CLI 필요, Linux/macOS)

서브에이전트가 자기 루프에서 자동 압축될 때 훅의 출력이 그 에이전트의 다음 요청에 들어가는지, 그리고 최종 훅이 그 에이전트가 처음 받은 지시를 `agents/agent-<id>.md`에 저장하고 안내 한 줄을 주입하는지를 실제 CLI로 확인합니다(⑤, 2.1.337에서 확인).

| 시나리오 | 내용 |
|---|---|
| `drive.py scen_agent` | Agent 도구로 맡긴 서브에이전트(`general-purpose`)가 압축된 뒤 지시 파일을 한 번 읽음, 이어서 메인 `/compact` |
| `drive.py scen_fork` | 같은 지시를 fork(`subagent_type: "fork"`)에 맡김. 시나리오가 `CLAUDE_CODE_FORK_SUBAGENT=1`을 넘김 |
| `drive.py scen_workflow` | 같은 지시를 Workflow 도구의 에이전트 하나에 맡김. 설정에 `Workflow` 허용이 필요 |

모의 API는 프롬프트의 `[[AGENTCOMPACT]]`(Agent 도구) · `[[AGENTFORK]]`(fork) · `[[WORKFLOW]]`(Workflow 스크립트)를 보면 여러 줄짜리 한국어 지시(`AGENT_INSTRUCTION`, 숫자 · 경로 · 이모지 포함)를 에이전트 하나에 넘깁니다. 지시 끝의 `[[SUBBIG]]`를 받은 에이전트는 작은 도구 호출을 한 번 한 뒤 사용량이 큰(`MOCK_SUB_TOKENS`, 기본 172000) 도구 호출을 해서 자기 루프 안에서 압축되고, 압축 뒤 요청에 훅의 안내 줄이 있으면 그 파일을 한 번 `Read`합니다.

시나리오마다 아래 절차를 처음부터 따르고, 모의 서버도 새로 띄웁니다(서버가 "한 번만" 규칙의 상태를 기억하고, 판정은 ctx-index 디렉터리에 그 시나리오의 기록만 있다고 봅니다). 아래는 `scen_agent`이며, 다른 시나리오는 이름(`fork`, `workflow`)만 바꿉니다.

```bash
cd lab/probe && python3 setup_lab.py --fresh
```

```bash
unset CTX_INDEX_DIR CLAUDE_CONFIG_DIR
```

```bash
mkdir -p .run/out/agent && MOCK_SUB_TOKENS=172000 python3 mock_api.py 8765 .run/out/agent/requests.jsonl &
```

```bash
HOME=$PWD/.run/home python3 ../../tools/install_hook.py --settings "$PWD/.run/home/.claude/settings.json"
```

```bash
python3 -I -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p,encoding="utf-8")); a=s.setdefault("permissions",{}).setdefault("allow",[]); a+=[x for x in sys.argv[2:] if x not in a]; open(p,"w",encoding="utf-8").write(json.dumps(s,ensure_ascii=False,indent=1)+"\n")' "$PWD/.run/home/.claude/settings.json" 'Read(~/.claude/ctx-index/**)'
```

```bash
PROBE_SETTINGS=probe-settings.json PROBE_OUT=$PWD/.run/out/agent/payloads.jsonl python3 drive.py scen_agent
```

```bash
python3 check_agent.py .run/out/agent/requests.jsonl .run/home/.claude/ctx-index .run/out/agent/payloads.jsonl
```

```bash
HOME=$PWD/.run/home python3 ../../tools/ctx_index_measure.py --projects .run/home/.claude/projects --ctx-dir .run/home/.claude/ctx-index
```

- 설치 도우미는 `CLAUDE_CONFIG_DIR`을 HOME보다 먼저 보므로 비우고, `--settings`로 가짜 HOME의 설정 파일을 지정합니다. 이 실행에서는 설치된 최종 훅과 v1 프로브 훅(`probe-settings.json`: 모든 `SessionStart`에 표식을 주입하는 전달 대조군)이 함께 돕니다.
- 지시 파일도 프로젝트 밖에 있어 읽기 허용 규칙을 넣고 돌립니다(규칙 없이 돌렸을 때 에이전트의 `Read`가 어떻게 되는지는 확인하지 않았습니다. 턴 파일은 헤드리스 실행에서 거부됐습니다). `scen_workflow`는 위 명령 끝에 `'Workflow'`도 인자로 더합니다.
- 오프라인 CLI는 창 크기를 지정하지 않으면 임계치 자동 압축을 하지 않습니다. 그래서 시나리오가 `CLAUDE_CODE_AUTO_COMPACT_WINDOW=200000`을 넘기고(2.1.337 바이너리 기준으로 이때 자동 압축이 일어나는 사용량은 167,000~176,999 토큰이며 모의 API의 기본값 172000이 그 안에 있음), `run_cli.sh`는 이 변수와 `CLAUDE_CODE_FORK_SUBAGENT`를 설정됐을 때만 전달합니다(다른 시나리오는 그대로).
- 2.1.337의 Agent 도구는 기본이 백그라운드 실행입니다. 모의 API는 도구 스키마에 `run_in_background`가 있으면 `false`를 넣고, 시나리오는 압축된 에이전트가 답을 마칠 때까지 요청 로그를 보며 기다립니다(최대 120초, Workflow는 180초).
- 에이전트 압축이 일어나지 않으면(`A1` 실패) 훅의 실패가 아니라 재현 실패입니다. 창 크기 변수가 CLI에 전달됐는지, `MOCK_SUB_TOKENS`가 위 구간 안인지 확인합니다. CLI의 디버그 로그가 필요하면 `LAB_DEBUG_FILE=<경로>`를 주고 돌립니다(`scen_agent` · `scen_fork`만, 압축 판단은 `autocompact:` 줄).
- `check_agent.py`는 저장소의 `hooks/ctx_index.py`를 가져와 판정 방식을 정하므로, 설치한 훅과 저장소의 훅이 같아야 합니다. 그 훅에 `AGENT_HEADER`가 없으면(1.0.0) 음성 대조로 판정합니다: 안내 검사 대신 `N1`(어디에도 안내 없음)과 `N2`(훅이 에이전트의 `SessionStart`를 건너뜀). ⑤의 게이트는 이렇게 1.0.0 훅으로 먼저 돌려, 프로브 표식이 압축된 에이전트의 다음 요청에는 들어가고(`G1`) 메인의 `/compact` 이전 요청에는 없음(`G2`)을 확인한 것입니다.
- **CLI는 테스트 프로젝트 위의 모든 CLAUDE.md, 곧 저장소 루트의 `CLAUDE.md`를 모든 요청에 싣습니다.** 모의 API는 마커를 CLI의 `<system-reminder>` 밖에서만 읽지만, 안내 줄 · 압축 요약 표식 · 프로브 표식은 요청 전체에서 찾습니다. 그래서 루트 `CLAUDE.md`에는 위 마커, 에이전트 고정 문구 원문, 안내 줄 형식 그대로의 예를 적지 않습니다.

## 캡처 정리 규칙

커밋된 캡처는 원본을 `pack_captures.py`로 정리한 것입니다.

- **경로 · 모델 이름 정규화**: 채집한 기기의 절대 경로를 `/lab/probe/…`로 바꿨습니다(CLI가 프로젝트 디렉터리 이름으로 쓰는 대시 표기도 같이). CLI가 요청한 모델 이름은 `claude-mock`으로 바꿨습니다(모의 API는 모델을 구분하지 않습니다). 그 밖의 값(세션 ID, `prompt_id`, 시각, 프롬프트와 응답)은 그대로입니다.
- **트랜스크립트 슬림화**: `user` / `assistant` / `system` / `queue-operation` 줄만 남겼습니다. 원본에는 CLI 내부 프롬프트 스냅샷과 API 요청 본문이 들어 있어 그대로 커밋하지 않습니다(11개 합계 약 2.5MB → 약 0.2MB).
- **`tx_size` 재계산**: 훅 실행 시점의 트랜스크립트 크기를 슬림본 기준으로 다시 계산했습니다. 원본의 `tx_size`는 71건 모두 줄 경계였고, 프로토타입은 `user` / `assistant` 줄만 읽으므로 재생 결과는 원본과 같습니다. 원본으로 돌린 결과와 비교하면 작업 알림 턴의 크기 표기(경로 길이 차이)만 다릅니다.

## 주의

- `run_cli.sh`는 `env -i`로 환경을 비우고 실행합니다. 실제 계정이나 작업 중인 세션의 환경 변수를 물려받은 채로 CLI를 중첩 실행하지 마세요.
- `probe/.run/`은 커밋하지 않습니다(`.gitignore`에 있음). 모의 API 요청 로그에 CLI 시스템 프롬프트 전문이 남습니다.
- `sk-ant-mock-…` 값은 형식만 맞춘 자리 표시자이며 실제 자격 증명이 아닙니다.
- 캡처 도구는 pty와 bash를 쓰므로 Windows에서는 동작하지 않습니다. 시뮬레이션 두 개는 OS와 무관합니다(Windows 실행은 미검증).
