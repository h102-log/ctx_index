# ⑤ 보고: 1단계 개선 — 측정 보정 · 에이전트 최초 지시 안내 · 지연 구간 기록

> **상태**: 승인된 계획(v4)의 세 항목을 모두 구현했습니다. 에이전트 최초 지시 안내(P1)는 lab 게이트를 통과한 뒤 구현했습니다. 이어서 10절 1번 제안(등록 명령의 바이트코드 캐시)을 승인받아 설치 도우미에 적용했습니다(13절). Windows 11 실기 검증은 하지 못했습니다(9절 · 12절 · 13.5절).
> **기준**: 2026-12-07, Claude Code 2.1.337(Linux 컨테이너), Python 3.13.18 · 3.12.3(13절은 3.14.5, 실행기 단독 확인은 3.11.18도), 훅 버전 1.1.0. 대상 환경은 Windows 11 · Python 3.12 · Claude Code 2.1.33x입니다(사용 중인 PC의 훅은 Python 3.14.0으로 실행 중).
> **앞 단계**: 과제 명세 · 실측 스키마 · 승인된 역제안은 [③ 보고서](phase3-report.md), 구현과 검증은 [④ 보고서](phase4-report.md), 이번 작업의 출발점이 된 실사용 측정은 [lab/ctxeval/README.md](../lab/ctxeval/README.md)의 "실사용 측정"에 있습니다. 이 문서의 "명세"는 ③ 보고서 0절입니다.

## 0. 요약

- **출발점**: 12-07 실사용 재측정에서 압축 뒤 앞선 내용을 다시 찾은 15건 중 턴 파일로 해결된 것은 7건이었습니다. 남은 8건 중 5건은 Workflow 에이전트가 자기 기록 JSONL을 다시 읽은 것이고(3건은 처음 받은 지시 원문을 찾음), 훅은 에이전트 압축 43회를 모두 건너뛰었습니다(`skip_agent`). 측정 스크립트는 Workflow 에이전트 기록과 `journal.jsonl`을 메인 트랜스크립트로 세고 있었고, 12-07의 `append_request` 지연(40 → 141 → 264ms)은 원인을 가릴 기록이 없었습니다.
- **P1 — 에이전트 최초 지시 안내**: 실제 CLI(2.1.337)에서 서브에이전트가 자동 압축될 때 SessionStart 훅의 출력이 **그 에이전트의 다음 요청에만** 들어가고 메인 요청에는 들어가지 않음을 먼저 확인했습니다(5.1, 게이트 통과). 그래서 에이전트가 압축되면 훅이 그 에이전트의 기록에서 처음 받은 지시를 꺼내 `agents/agent-<agent_id>.md`에 원문 그대로 한 번 저장하고, 고정 문구와 그 파일의 경로 · 크기 · 미리보기 한 줄(약 300자)만 주입하게 했습니다. 메인 세션의 턴 · `meta.json` · 압축 경계 · 목차는 바뀌지 않습니다.
- **지연 구간 기록**: 100ms를 넘은 훅 호출의 `events.jsonl` 줄에만 `ph`(구간별 ms, 대기 · 재시도 횟수, 파일 크기, 시작 시각, CPU 시간)를 덧붙입니다. 훅의 동작은 바뀌지 않습니다.
- **측정 스크립트 보정**: 파일 역할(메인 / 서브에이전트 · Workflow 에이전트 / 그 밖의 JSONL), 에이전트 압축과 메인 압축의 분리, 새 범주 `agents`, `**/*.md` 와일드카드와 ctx-index 폴더 대상 Grep을 턴 파일 조회로 세기, `--since`/`--until` 엄격 해석, `--exclude`, 새 [5] 에이전트 압축 절, 100ms 초과 호출 요약을 넣었습니다.
- **검증**: 테스트 289개(훅 214 · 측정 46 · 설치 29)가 Python 3.13과 3.12에서 통과합니다(건너뜀 2개). 실제 CLI 종단 실행에서 일반 서브에이전트 · fork · Workflow 에이전트 세 경우 모두 검사 20개가 통과했습니다. lab 시뮬레이션 두 종과 금지 표현 검사도 통과합니다. 13절을 적용한 뒤에는 302개(설치 42)가 Python 3.13 · 3.12 · 3.14에서 통과합니다.
- **알아 두실 것**: (1) 훅 1회 실행이 1.0.0보다 중앙값 4~5ms 늘었습니다. 훅 파일이 커졌고(44.9KB → 64.7KB) 등록 형식이 호출마다 소스를 컴파일하기 때문입니다(7.5절, 줄이는 방법은 10절 1번 제안). → 그 제안을 승인받아 적용했습니다(13절). 등록 형식의 중앙값이 이전 실행기보다 11~17ms 줄었고, 번갈아 실행하면 이전 실행기로 돌던 1.0.0보다도 8~11ms 빠릅니다(Linux, Windows는 미검증). (2) 사용 중인 PC에 1.1.0을 적용하려면 설치 도우미를 다시 실행해야 합니다. (3) 에이전트가 지시 파일을 읽으려면 기존의 읽기 허용 규칙 `Read(~/.claude/ctx-index/**)`가 사실상 필요합니다(8절).

## 1. 승인 내역

### 1.1 질문과 답변 (2026-12-07, 원문)

| 질문 | 고른 답 | 고른 답의 설명 |
|---|---|---|
| "P1(서브에이전트·Workflow 에이전트가 압축될 때 처음 받은 지시 원문 안내)은 명세 '보완 필수 사항 2'의 'agent_id가 있으면 기록·주입 없이 종료' 문구를 바꾸는 변경이라 CLAUDE.md상 승인이 필요합니다. CLI 바이너리(2.1.337) 분석으로는 에이전트 압축 때도 SessionStart 훅 출력이 에이전트 문맥에 들어가는 구조임을 확인했습니다. 이번 1단계에서 P1을 어떻게 할까요?" | "검증 후 구현 (권장)" | "lab에서 실제 CLI로 에이전트 압축 때 주입문이 에이전트의 다음 요청에 실제로 들어가는지 먼저 확인하고, 확인되면 구현합니다. 들어가지 않으면 구현하지 않고 결과만 보고합니다." |
| "P1을 구현한다면 에이전트 압축 때 무엇을 넣을까요? 실사용에서 압축 뒤 자기 기록을 뒤진 에이전트 5개 중 3개는 처음 받은 지시 원문을, 2개는 앞서 정리한 목록·지적 원문을 찾았습니다." | "지시 원문 파일 + 경로 1줄 (권장)" | "훅이 에이전트 기록(JSONL)에서 첫 지시를 꺼내 ctx-index/<세션>/agents/<agent_id>.md에 원문 그대로 저장하고, 고정 문구와 그 파일의 경로·크기·미리보기 70자 한 줄만 주입합니다(약 250~300자). 3개 사례를 직접 해결합니다." |
| "P3의 지연 스파이크 관찰(12-07 append_request 40→141→264ms)도 이번에 넣을까요? 코드상 원인 후보는 세션 잠금 대기(20ms 단위 대기)와 Windows의 meta.json 교체 재시도(20·40·60ms… 누적 대기)로, 둘 다 20ms 배수로 늘어납니다." | "포함 (권장)" | "훅 호출이 100ms를 넘을 때만 events.jsonl에 잠금 대기·읽기·쓰기·교체 구간별 ms, 교체 재시도 횟수, meta.json·턴 파일 크기를 덧붙이고, 측정 스크립트가 100ms 초과 호출을 요약합니다. 훅 동작 자체는 바뀌지 않습니다." |

그 밖의 범위는 처음 요청에서 정해졌습니다: 이번 단계에서 P2(메인 세션의 도구 입력 · 결과 안내), 도구 입출력 보관, 세션 간 검색, 접기 변경은 하지 않습니다.

### 1.2 계획 승인과 선택지 설명에서 달라진 점

위 답으로 세운 계획(v4)을 같은 날 승인받았습니다. 계획은 선택지 설명과 다음 네 가지가 달랐고, 계획 승인으로 함께 정해졌습니다.

| | 선택지 설명 | 승인된 계획 | 이유 |
|---|---|---|---|
| ① | `agents/<agent_id>.md` | `agents/agent-<agent_id>.md` | CLI의 기록 파일(`agent-<id>.jsonl`)과 같은 접두를 붙이면 Windows 예약 이름(`con`, `nul` 등)이 될 수 없고, 측정 스크립트가 사용자 에이전트 정의(`~/.claude/agents/`)와 구별할 수 있습니다 |
| ② | "고정 문구" | 새 고정 문구 `AGENT_HEADER`(2.1절의 문장) | 메인 목차의 `HEADER`는 그대로 두고, 에이전트용 두 번째 고정 문구를 둡니다 |
| ③ | "첫 지시" | 에이전트가 처음에 지시 줄을 여러 개 받은 경우(Workflow의 사용자 요청 전달 줄 · 공유 머리 · 과제) 줄마다 "요청" 구간 하나씩 저장하고, 미리보기는 마지막 줄(과제)에서 만듦 | 어느 줄이 실제 과제인지는 실행마다 다르고, CLI 자신도 이 묶음 전체를 처음 받은 입력으로 다룹니다 |
| ④ | 구간별 ms, 교체 재시도 횟수, 크기 | 여기에 잠금 대기 · 잠금 생성 거부 · `meta.json` 읽기 재시도 횟수, 시작 시각(ms 단위), CPU 시간을 더함(모두 숫자, 100ms 초과 호출에만) | 40 → 141 → 264ms 같은 급등이 잠금 경합인지, 파일을 잡은 다른 프로그램 때문인지, 스케줄링인지를 가리려면 대기 횟수와 CPU 시간이 함께 있어야 합니다 |

P1의 승인 조건("확인되면 구현")은 5.1절의 게이트 결과로 충족되었습니다.

## 2. 명세 변경과 새 고정 문구

### 2.1 에이전트 고정 문구

**에이전트 고정 문구**: "아래 파일은 이 에이전트가 처음 받은 작업 지시의 원문만 담고 있습니다. 압축 요약에 없는 지시의 세부가 필요하면 전체 기록보다 이 파일을 먼저 읽으세요."

- 메인 목차의 고정 머리말(`HEADER`, ③ 보고서 0절)과 별개인 두 번째 고정 문구입니다(86자). `HEADER`는 바꾸지 않았습니다.
- CLI는 일반 서브에이전트와 Workflow 에이전트의 압축 요약 끝에 이미 "전체 기록(JSONL)을 읽으라"는 경로 안내를 붙입니다(5.2절 V5). 이 문구는 그 안내와 겹치지 않게 "지시만 담은 파일"임을 밝히고, 지시를 찾을 때는 수 MB짜리 기록보다 이 파일을 먼저 보라고만 말합니다. 읽기가 성공한다고 약속하지 않습니다(권한 규칙에 달림, 8절).
- 테스트가 훅의 상수와 이 문장이 같은지, 그리고 SHA-256 값을 고정해 확인합니다(`Principles.test_p1_agent_header_is_the_fixed_sentence_of_phase5`).

### 2.2 보완 필수 사항 2의 변경 (게이트 통과로 적용)

| | 문장 |
|---|---|
| 기존(③ 보고서 0절) | "입력에 `agent_id`가 있으면 기록 · 주입 없이 exit 0." |
| 변경 | "입력에 `agent_id`가 있으면 기록 · 주입 없이 exit 0. 단 SessionStart(`source`가 `compact`)는 그 에이전트가 처음 받은 지시의 원문을 `agents/agent-<agent_id>.md`에 한 번 저장하고(있으면 다시 씀) 고정 문구와 그 파일의 경로 · 크기 · 미리보기 한 줄만 주입한다." |

③ 보고서 본문은 고치지 않았습니다. 이 절이 그 문장의 변경 기록입니다.

### 2.3 불변식과의 관계

| 불변식 | 에이전트 압축 처리에서 |
|---|---|
| 1. 모델 쓰기 금지 | 지시 파일도 훅이 씁니다. 모델에게 쓰라는 지시나 도구는 없습니다 |
| 2. 압축 시점 외 주입 금지 | 출력은 여전히 `SessionStart`의 `source`가 `compact`일 때뿐입니다. 에이전트의 UserPromptSubmit · Stop · 다른 `source`는 출력하지 않고, 에이전트 주입은 압축된 그 에이전트의 다음 요청에만 들어갑니다(5.1 · 5.3) |
| 3. 금지 표현 | 고정 문구에는 없습니다(테스트). 미리보기는 지시를 쓴 사람(또는 Workflow 스크립트)의 글이므로, 메인 목차의 미리보기와 마찬가지로 그 안의 낱말을 훅이 고르지 않습니다 |
| 4. 세션 ID로 고정된 경로 | `~/.claude/ctx-index/<session_id>/agents/agent-<agent_id>.md` — 세션 ID와 에이전트 ID로만 정해집니다. 브랜치 · cwd는 들어가지 않습니다 |
| 5. 원문 무손실 저장, 주입은 목차만 | 지시의 텍스트 부분을 바이트 그대로 저장합니다(예외는 4.1절 끝). 에이전트에게 주입하는 것은 목차가 아니라 고정 문구와 파일 한 줄이며, 2.2절의 명세 변경으로 승인된 형태입니다 |
| 6. 항상 exit 0 | 같은 `handle()` / `main()` 경로를 탑니다. 쓰기 실패는 `errors.jsonl`에 남기고 출력하지 않습니다 |
| 7. 주입문 6,000자 이하 | 넘으면 미리보기를 빼고, 그래도 넘으면 출력하지 않습니다(경로는 자르지 않음) |
| 8. 고정 머리말 | `HEADER`는 그대로이고, `AGENT_HEADER`는 별도의 두 번째 고정 문구입니다 |

## 3. 수행 내용

| 산출물 | 내용 |
|---|---|
| [`hooks/ctx_index.py`](../hooks/ctx_index.py) (1.1.0) | 에이전트 압축 처리(`on_agent_compact`)와 지연 구간 기록(`ph`). 메인 세션의 기록 · 목차 렌더링 · 접기는 그대로입니다 |
| [`tests/test_ctx_index.py`](../tests/test_ctx_index.py) | 훅 테스트 214개(+42): `AgentCompaction` 29개, `Latency` 11개, 원칙 테스트 2개를 더했고 기존 테스트 여럿을 새 규칙에 맞게 넓혔습니다 |
| [`tests/support.py`](../tests/support.py) | 에이전트 기록 줄을 만드는 도우미, 실제로 기다리지 않는 가짜 시계(`FakeClock`) |
| [`tools/ctx_index_measure.py`](../tools/ctx_index_measure.py) · [테스트 46개](../tests/test_ctx_index_measure.py)(+16) | 4.3절의 보정 |
| [`lab/probe/`](../lab/probe) | `mock_api.py`(에이전트 압축 · fork · Workflow 응답 규칙), `run_cli.sh`(환경 변수 두 개 전달), 새 시나리오 `scen_agent.py` · `scen_fork.py` · `scen_workflow.py`, 판정 스크립트 `check_agent.py` |
| 문서 | 이 보고서, README, `CLAUDE.md`, `lab/README.md` |

설치 도우미(13절의 바이트코드 캐시 적용 전까지), `lab/captures/`, `lab/ctxeval/`, 프로토타입(`lab/proto/ctx_proto.py`)과 커밋된 시뮬레이션 출력(`lab/proto/*.out`)은 바꾸지 않았습니다.

## 4. 설계

### 4.1 에이전트 압축 처리 (P1)

**분기.** `dispatch()`는 지금처럼 `agent_id`를 맨 먼저 봅니다. `agent_id`가 있는 입력 가운데 `SessionStart`이면서 `source`가 `compact`인 것만 `on_agent_compact()`로 보내고, 나머지(UserPromptSubmit · Stop · 다른 `source`)는 지금처럼 `skip_agent`로 끝냅니다. UserPromptSubmit · Stop의 반환값을 버리는 구조도 그대로입니다.

**처리 순서.** `on_agent_compact()`는 메인 세션의 잠금 · `meta.json` · `compactions.jsonl` · `index.md`를 열지도 쓰지도 않습니다. 그래서 메인 목차와 그 접기 구간은 에이전트 압축과 무관합니다.

1. `agent_id`가 `[A-Za-z0-9_-]{1,128}`에 전부 맞지 않으면(끝 개행 하나도 허용하지 않음) `agent_bad_id`로 끝냅니다. 파일 경로는 `~/.claude/ctx-index/<session_id>/agents/agent-<agent_id>.md`입니다.
2. 그 파일이 있고 온전하면 그대로 다시 씁니다(`afile=existing`, 기록 파일은 읽지 않음). 온전하다는 것은 머리줄이 같은 `agent_id`의 것이고, "요청" 구간만 있으며, 구간마다 머리말의 바이트 수와 본문이 맞고, 파일이 마지막 구간에서 정확히 끝난다는 뜻입니다. 잘린 파일, 다른 에이전트의 파일, 손으로 고친 파일, 16MiB를 넘는 파일은 다시 만듭니다(`afile=repaired`).
3. 에이전트 기록(JSONL)을 찾습니다. 순서: 페이로드의 `agent_transcript_path`(2.1.337에는 없음. 파일 이름이 `agent-<id>.jsonl`일 때만, `layout=payload`) → `transcript_path` 자체(이름이 그와 같을 때, `tp`) → `<메인 트랜스크립트에서 .jsonl을 뗀 경로>/subagents/agent-<id>.jsonl`(`flat`) → 그 아래 `workflows/<실행>/agent-<id>.jsonl`(`workflow`; 항목 4,000개까지 보고, 디렉터리 링크로는 들어가지 않음). `transcript_path`가 비었거나 절대 경로의 `.jsonl`이 아니면 찾지 않습니다. 빈 값을 그대로 쓰면 작업 디렉터리 상대의 `subagents`를 뒤지게 되기 때문입니다. 못 찾으면 `agent_no_transcript`입니다. Windows에서 248자 이상의 절대 경로는 `\\?\` 접두를 붙여 엽니다(미검증).
4. 처음 받은 지시를 고릅니다. CLI가 에이전트의 과제를 읽는 방식과 같게, 그 에이전트 자신의 user 줄 가운데 첫 줄부터 바로 이어지는 `isMeta`가 아닌 user 줄까지를 한 묶음으로 봅니다.
   - 묶음 앞의 다른 줄(fork의 `fork-context-ref`, 복사된 부모 대화, attachment)은 건너뜁니다.
   - fork는 `<fork-boilerplate>`로 시작하는 마지막 자기 user 줄 하나가 지시입니다(부모 대화 사본 뒤에 지시 줄이 오는, 서브에이전트에서 만든 fork도 같음).
   - 자기 줄 = `agentId`가 같은 줄, 또는 `agentId` 없이 `isSidechain`이 참인 줄. 압축 요약 줄(`isCompactSummary`)은 제외합니다.
   - 줄의 텍스트는 문자열 내용이거나, 블록 목록이면 text 블록들을 줄바꿈으로 이은 것입니다. 텍스트가 없는 줄은 구간을 만들지 않습니다.
   - 읽기는 줄 단위로 합계 8MiB까지이고, 아직 쓰는 중인 마지막 줄(개행 없음)이나 지시 뒤의 첫 압축 경계에서 멈춥니다(fork의 지시 줄을 아직 찾지 못했으면 계속 찾음). 지시 줄 하나가 그 예산을 넘으면 잘라 저장하지 않고 포기합니다(`too_big`). 고르지 못하면 `agent_no_instruction`입니다.
5. 파일에 씁니다. 첫 줄 `<!-- ctx-index | agent <agent_id> | session <session_id> | type <agent_type> -->` 다음에 지시 줄마다 턴 파일과 같은 형식의 구간 `## ◇ 요청 · <시각> · <바이트 수>B`를 둡니다. `agent_type`은 영숫자와 `_.:@+-` 밖의 글자를 `_`로 바꾸고 80자로 자르므로 머리줄이나 구간 머리말을 위조할 수 없습니다. 쓰기는 임시 파일 + `os.replace`이며, `meta.json` 저장과 같은 함수(Windows에서 교체가 거부되면 10회 재시도 뒤 직접 쓰기)를 씁니다.
6. 주입문은 고정 문구와 한 줄 `파일: <경로> (<크기>) | <미리보기>`입니다. 미리보기는 마지막 지시 줄에서 CLI가 씌운 틀을 벗긴 뒤(fork는 `Your directive: ` 뒤만, Workflow 과제는 `[Workflow harness`로 시작하는 머리줄을 뺌) 요청 미리보기와 같은 규칙(개행 · 마크다운 제거)으로 70자까지 만듭니다. 6,000 UTF-16 단위를 넘으면 미리보기를 빼고, 그래도 넘으면 출력하지 않습니다(`agent_too_long`). 경로는 자르지 않습니다. 잘린 경로는 아무 데도 가리키지 않기 때문입니다. 파일을 다 쓴 뒤에만 출력하므로 없는 파일을 가리키는 일은 없습니다. 출력 JSON은 메인 목차와 같은 `hookSpecificOutput.additionalContext` 형태입니다.
7. `events.jsonl`에 `act=agent_inject`와 `aid` · `atype` · `afile`(`new` / `existing` / `repaired`) · `layout`을 남깁니다. 실패한 처리에는 `why`가 붙고, 손상된 파일을 다시 만들지 못했으면 `afile=bad`입니다. 지시 텍스트 · 미리보기 · 경로는 남기지 않습니다.

lab에서 실제로 주입된 모양은 다음과 같습니다(경로의 앞부분만 줄였습니다). lab 경로 기준 301자, 일반적인 Windows 사용자 경로라면 약 275자입니다.

```text
아래 파일은 이 에이전트가 처음 받은 작업 지시의 원문만 담고 있습니다. 압축 요약에 없는 지시의 세부가 필요하면 전체 기록보다 이 파일을 먼저 읽으세요.
파일: <홈>/.claude/ctx-index/f69010c3-4647-4abf-8b92-4e57df6f1240/agents/agent-aad96dfc08c9af7ca.md (0.3KB) | 에이전트 작업 지시: 결제 모듈의 재시도 로직을 점검하세요. 타임아웃 값은 30초로 유지합니다. 재시도는 최대 3회, 간격은…
```

저장된 파일은 다음과 같습니다(lab의 모의 지시).

```text
<!-- ctx-index | agent aad96dfc08c9af7ca | session f69010c3-4647-4abf-8b92-4e57df6f1240 | type general-purpose -->

## ◇ 요청 · 2026-12-07T11:05:14+00:00 · 329B

에이전트 작업 지시: 결제 모듈의 재시도 로직을 점검하세요.
1. 타임아웃 값은 30초로 유지합니다.
…
```

**처리 결과(`act`)와 이유(`why`)**

| act | 뜻 | why |
|---|---|---|
| `agent_inject` | 출력했음 | — |
| `agent_no_transcript` | 에이전트 기록을 찾지 못함 | `no_path`(transcript_path 없음 · 빈 값), `bad_path`(절대 경로 `.jsonl`이 아님), `not_found`, `capped`(workflows 항목 상한), `error`(그 밖의 OS 오류) |
| `agent_no_instruction` | 기록은 있으나 지시를 고르지 못함 | `unreadable`, `empty`, `too_big` |
| `agent_too_long` | 미리보기를 빼도 6,000 UTF-16을 넘음 | `cap` |
| `agent_bad_id` | `agent_id`가 파일 이름으로 쓸 수 없는 값 | — |
| `skip_agent` | 에이전트의 다른 입력(1.0.0에서는 에이전트 압축도 이것) | — |

**원문 그대로가 아닌 경우.** (1) 짝이 없는 서로게이트(`\udXXX`)는 U+FFFD로 바뀝니다(턴 파일과 같음). (2) 블록 목록에서는 text 블록만 저장하고 tool_result · 이미지 · 문서 블록은 저장하지 않습니다. fork의 지시 줄은 [tool_result, text]이므로 text 부분만 저장됩니다. (3) fork의 지시는 boilerplate를 포함한 줄 전체를 저장하고, 미리보기만 `Your directive: ` 뒤에서 만듭니다.

**동시 실행.** 같은 에이전트의 압축이 겹쳐도 같은 내용을 쓰므로 무해합니다(임시 파일 이름에 프로세스 번호가 들어감). 여러 에이전트의 압축과 메인의 UserPromptSubmit · Stop이 동시에 돌아도 메인의 턴은 잃지 않습니다(`AgentCompaction.test_parallel_agent_compactions_and_main_hooks`). 에이전트만 압축되고 메인 턴은 아직 없는 세션 디렉터리(`agents/`만 있음)에서도 이후 메인 압축의 출력은 `agents/`가 없을 때와 같습니다.

### 4.2 지연 구간 기록

- 기록되는 `ms`(소수 1자리로 반올림한 값)가 100을 넘을 때만(`SLOW_MS`) 그 줄에 `ph`를 붙입니다. 그 밖의 줄은 1.0.0과 같은 형식입니다.
- 재는 방법은 `time.perf_counter()`와 `try/finally`뿐입니다. 새 예외 처리 경로, 새 import, 추가 파일 입출력이 없고, `ph`는 `events.jsonl`에만 들어갑니다(턴 파일 · `meta.json` · `index.md` · `compactions.jsonl`에는 들어가지 않음). 0인 값은 적지 않고, 숫자는 소수 1자리, 모두 ASCII입니다.
- `ms`는 지금처럼 `dispatch()` 구간만 잽니다. 인터프리터 기동, stdin 읽기, 진단 기록 자체는 들어가지 않습니다.

| 키 | 뜻 |
|---|---|
| `t0` | 호출 시작 시각(밀리초까지, 지역 시간대의 ISO 형식) |
| `cpu` | 이 호출의 CPU 시간(ms) |
| `lock` | 세션 디렉터리 만들기와 잠금 획득(ms) |
| `rel` | 잠금 해제(ms) |
| `load` | `meta.json` 읽기 · 해석 · 재구성(ms). 에이전트 압축에서는 지시 파일 읽기 |
| `txr` | 트랜스크립트 읽기: 크기 확인, 답변 폴백의 끝부분 읽기, 요청 복원, 에이전트 기록 찾기 · 읽기(ms) |
| `write` | 턴 파일 만들기 · 덧붙이기, 압축 때의 `index.md` · `compactions.jsonl`, 에이전트 지시 파일(ms) |
| `save` | `meta.json` 저장: 임시 쓰기, 교체, 재시도, 직접 쓰기(ms) |
| `render` | 목차 렌더링(ms) |
| `lk` | 다른 호출이 잠금을 쥐고 있어 기다린 횟수(한 번에 20ms) |
| `lkd` | 잠금 파일 만들기가 다른 OS 오류로 거부된 횟수 |
| `rr` | `meta.json` 읽기의 PermissionError 재시도 횟수 |
| `rp` | `meta.json` 또는 지시 파일 교체의 PermissionError 재시도 횟수 |
| `rpf` | 교체를 포기하고 직접 쓴 경우 1 |
| `mb` | 저장한 `meta.json`의 바이트 수 |
| `tb` | 덧붙인 뒤 턴 본문의 바이트 수 |

읽는 법은 11절에 있습니다.

### 4.3 측정 스크립트 보정

| 항목 | 전 | 후 |
|---|---|---|
| 파일 역할 | `<세션>/subagents/agent-*.jsonl`만 서브에이전트. Workflow 에이전트 기록(`subagents/workflows/<실행>/agent-*.jsonl`)과 `journal.jsonl`은 메인으로 읽음 | 경로로 역할을 정함: 메인 / 서브에이전트(`subagents/` 바로 아래, `workflows/<실행>/` 아래, 그보다 깊은 곳) / 그 밖의 JSONL(`journal.jsonl` 등, 읽지 않고 개수만). 머리줄에 "Workflow 에이전트 K개 포함"과 "그 밖의 JSONL L개" |
| 압축 경계 | 모든 경계를 그 파일 세션의 메인 압축(CLI)으로 셈 → 에이전트 압축만큼 부풂 | 서브에이전트 파일이나 `isSidechain` 줄의 경계는 에이전트 압축으로 [5]에서 셈. 경계도 `uuid`로 한 번만 셈(fork 사본) |
| 범주 | turns · transcript · ctx_other | `agents` 추가: ctx-index 경로에 `agents` 세그먼트(`~/.claude/agents`, `AGENTS.md`, `subagents/`는 해당 없음). 범주는 서로 독립이며 [1]의 새 행, [2]의 마지막 열, [3]의 행 고르기에 반영 |
| 턴 파일 조회 | ctx-index 경로와 `turns` 세그먼트가 함께 있을 때만 | 여기에 더해, ctx-index 경로와 함께 재귀 `**/*.md` 또는 맨 `*.md` 필터 인자(`Grep glob=**/*.md`, `rg -g "*.md"`, `--include=*.md`, `-Filter *.md`)가 있을 때, 그리고 Grep의 `path`가 ctx-index 폴더나 그 바로 아래 세션 폴더이고 glob · type이 없을 때. `<폴더>/*.md`(세션 폴더에서는 `index.md`뿐), `!*.md`, `*.mdx`는 제외. **완료 기준 c의 세는 규칙이 바뀐 것이므로**, 이 두 규칙으로만 센 호출은 [1]에 따로 한 줄로 보여 11-30 · 12-02 · 12-07 수치와 비교할 수 있게 했습니다 |
| `--since` / `--until` | `fromisoformat`에 맡김: 초가 없으면 날짜만 읽는 등 | 직접 해석: `YYYY-MM-DD` 또는 `YYYY-MM-DDTHH:MM[:SS[.ffffff]]`와 선택적 `Z` · `+HH:MM`. 시간대가 없으면 지역 시각, 날짜만이면 그날 00:00. `T13`, `+09`, `+09:75`, `24:00`, 소수 7자리 등은 거부(종료 코드 2, 옵션 이름 포함) |
| `--exclude PATTERN` | 없음 | 이름이 맞는 디렉터리(대소문자 무시, 훑는 디렉터리 자신 포함)를 건너뜀. 그 안의 메인 트랜스크립트 세션은 훅 기록 쪽에서도 뺌(다른 곳에서도 읽힌 세션은 남김). 명령줄로 넘긴 파일은 항상 읽음. bash에서는 패턴을 따옴표로 감쌈 |
| [4] 훅 기록 | 처리 시간의 중앙값 · 95% · 최대 | 처리 내용(act)별 시간, 100ms를 넘은 호출의 수와 원인 요약, 가장 느린 5개의 구간 내역(11절) |
| [5] 에이전트 압축 | 없음 | 부모 세션별: 압축(훅) · 압축(CLI) · 압축된 에이전트 · 지시 파일 주입 · 지시 파일 · 지시 파일 참조 · 트랜스크립트 참조. 처리 결과와 이유별 수, 1.0.0 기록(`skip_agent`) 수 |

- JSON의 `transcripts.files`는 `{main, sub}` 그대로 두고 `files_workflow`, `files_other`, `agent_compact_boundaries`를 새 키로 더했습니다. `hook.ms_by_act`, `hook.slow`, `agents`, `references_detail.turns_by_wildcard`, `meta.exclude`도 새 키입니다.
- `agents/`만 있는 세션 디렉터리(에이전트만 압축된 세션)도 [4]의 세션 수에 들어갑니다.
- 한계: 세션의 `subagents` 폴더 자체를 훑을 디렉터리로 주면 그 안의 파일은 메인으로 읽힙니다. `.jsonl`이 아닌 파일 인자는 읽지 않습니다.

## 5. lab 근거 (실제 CLI 2.1.337)

모든 실행은 `lab/probe/run_cli.sh`의 격리(`env -i`, 가짜 HOME, 가짜 API 키, 로컬 모의 API)로 했고, 작업 중인 세션에는 훅을 등록하지 않았습니다. 훅은 설치 도우미를 가짜 HOME에 대고 실행해 등록했습니다. 요청 로그(`.run/`)는 CLI 시스템 프롬프트를 담고 있어 커밋하지 않고, 아래에 필요한 사실만 옮깁니다.

### 5.1 게이트 (12-07 10:14, 1.0.0 훅 + v1 프로브 훅)

설치된 1.0.0 훅과 함께, 모든 SessionStart에 표식(`source=<source>`)을 주입하는 v1 프로브 훅을 등록했습니다. 모의 API가 메인 스레드에 Agent 도구를 호출하게 하고, 그 서브에이전트가 두 번째 도구 호출에서 큰 사용량(172,000 토큰)을 보고하게 해 자동 압축을 일으켰습니다(`CLAUDE_CODE_AUTO_COMPACT_WINDOW=200000`). 이어서 메인에서 질문 하나, `/compact`, 압축 뒤 질문을 보냈습니다.

| 요청 | 스레드 | 표식 |
|---|---|---|
| 1 · 2 | 메인(2는 Agent 호출) | `startup` |
| 3 ~ 5 | 에이전트(압축 전) | 없음 |
| **6** | **에이전트(압축 뒤 첫 요청)** | **`compact`** |
| 7 ~ 9 | 메인(에이전트 압축 뒤) | `startup`만 |
| 10 | 메인(`/compact` 뒤) | `compact` |

- G1(압축된 에이전트의 다음 요청에 `compact` 표식) 통과: 요청 6.
- G2(메인의 `/compact` 이전 요청에 그 표식 없음) 통과: 요청 7~9에 없음.
- 1.0.0 훅은 그 압축을 `skip_agent`로 건너뛰었고, 에이전트 압축은 1회, 메인 압축도 1회였습니다.

→ 게이트를 통과해 P1을 구현했습니다.

### 5.2 확인한 사실

| | 내용 | 근거 |
|---|---|---|
| V1 | 일반 서브에이전트(`agent_type` `general-purpose`), fork(`fork`), Workflow 에이전트(`workflow-subagent`)가 자동 압축되면 `agent_id`가 든 SessionStart(`source` `compact`)가 옵니다. 각 실행에서 1건씩 | [실측 2.1.337 lab] |
| V2 | 그 페이로드의 키는 정확히 9개입니다: `agent_id`, `agent_type`, `cwd`, `hook_event_name`, `model`, `prompt_id`, `session_id`, `source`, `transcript_path`. `session_id`와 `transcript_path`는 부모(메인) 세션의 것이고 `agent_transcript_path`는 없습니다. UserPromptSubmit · Stop 페이로드에는 `agent_id`가 한 번도 없었습니다 | [실측 2.1.337 lab] |
| V3 | 훅 출력은 압축된 그 에이전트의 다음 요청에만 들어가고 메인 요청에는 들어가지 않습니다. 2.1.337은 그것을 `messages` 안의 role `system` 메시지 "SessionStart hook additional context: …"로 보냅니다(메인의 목차도 같은 형식. 2.1.332에서는 user 메시지 안이었음). 훅 둘의 출력은 줄바꿈으로 이어 한 메시지에 들어갑니다. 서버가 role `system`을 거부하면 system 턴 없이 다시 보내는 대체 경로가 바이너리에 있으나, 그때 훅 출력이 어떻게 들어가는지는 확인하지 않았습니다 | [실측 2.1.337 lab], 대체 경로는 [바이너리 2.1.337 · 미검증] |
| V4 | fork 기록의 앞쪽: `fork-context-ref` 줄, 복사된 부모 assistant 줄, user 줄 [tool_result, text "<fork-boilerplate>… Your directive: …"]. 헤드리스 실행에서 fork는 `CLAUDE_CODE_FORK_SUBAGENT=1`이 있을 때 `subagent_type: "fork"`로만 만들어졌습니다. fork의 압축 요약에는 CLI의 전체 기록 경로 안내가 없습니다 | [실측 2.1.337 lab] |
| V5 | 일반 서브에이전트 기록의 0번 줄은 지시 하나(문자열, `rowSource: "recorded"`), Workflow 에이전트 기록의 0번 줄은 틀을 씌운 과제 하나입니다: 머리줄 "[Workflow harness — computed task] The task text below was computed at runtime by a workflow script. …" 다음에 과제의 모든 줄이 2칸 들여쓰기로 옵니다. 둘 다 그 뒤는 attachment 줄입니다. 두 경우의 압축 요약 끝에는 CLI가 "read the full transcript at: <에이전트 기록 경로>"를 붙입니다 | [실측 2.1.337 lab], 이 컨테이너의 실제 Workflow 에이전트 기록 9개(0번 줄이 모두 이 모양, 압축된 6개의 요약 모두에 경로 안내) |
| V6 | 기록 위치: 일반 서브에이전트와 fork는 `<세션>/subagents/agent-<id>.jsonl`, Workflow 에이전트는 `<세션>/subagents/workflows/<wf_…>/agent-<id>.jsonl`(같은 폴더에 `journal.jsonl`). 압축 뒤에도 0번 줄은 그대로이고, 기록은 덧붙기만 합니다 | [실측 2.1.337 lab · 바이너리] |
| V7 | 에이전트의 자동 압축은 다음 모델 호출 직전에 검사하고, 가장 최근 한 라운드를 남긴 채 그 앞을 요약합니다. 그 앞에 assistant 메시지가 없으면 압축하지 않습니다. 그래서 모의 API는 작은 도구 호출을 먼저 하고 다음 호출에서 큰 사용량을 보고합니다 | [실측 2.1.337 lab · 바이너리] |
| V8 | 오프라인 실행에서는 창 크기의 출처가 `auto`이면 임계치 자동 압축이 꺼져 있어, lab은 `CLAUDE_CODE_AUTO_COMPACT_WINDOW`를 지정했습니다. 그 변수 없이 압축되는지는 대조 실행을 하지 않았습니다 | [바이너리 2.1.337 · 미검증] |
| V9 | 2.1.337의 Agent 도구는 기본으로 백그라운드에서 실행되어, 시나리오는 `run_in_background: false`를 주고 에이전트가 끝나기를 기다리는 단계를 둡니다. Workflow 도구는 오프라인 실행에서도 제공되었습니다(`permissions.allow`에 `Workflow` 필요) | [바이너리 2.1.337 · 실측 lab] |

### 5.3 종단 실행 (1.1.0, 12-07 11:05)

최종 훅(1.1.0)을 설치 도우미로 가짜 HOME에 설치하고, 같은 settings에 `Read(~/.claude/ctx-index/**)`(Workflow 실행은 `Workflow`도) 허용 규칙을 넣었습니다. v1 프로브 훅도 함께 돌려 전달을 대조했습니다. 모의 모델은 주입된 줄의 경로로 지시 파일을 한 번 `Read`합니다.

| 시나리오 | 에이전트 | 결과 |
|---|---|---|
| `scen_agent` | 일반 서브에이전트, `layout=flat` | 검사 20개 통과. 압축 뒤 첫 요청(6)에 고정 문구와 `agents/agent-<id>.md` 경로, 그 밖의 요청에는 없음. 에이전트가 파일을 읽어 지시 원문(329B)을 받음. 지시 파일 · 주입 각 1, `afile=new` |
| `scen_fork` | fork, `layout=flat` | 검사 20개 통과. 저장된 것은 boilerplate를 포함한 지시 줄 전체(1,298B), 미리보기는 `Your directive: ` 뒤의 지시 |
| `scen_workflow` | Workflow 에이전트, `layout=workflow` | 검사 20개 통과. 저장된 것은 틀을 씌운 과제 그대로(764B), 미리보기는 머리줄을 뺀 지시 |

- 세 실행 모두: 메인의 `/compact` 뒤 첫 요청에는 메인 목차가 있고 에이전트 문구는 없음(M2), `compactions.jsonl`에는 메인 압축 1줄뿐(E2), `events.jsonl`의 `agent_inject` 1건(v 1.1.0, 처리 시간 1.1~1.5ms), 주입문 301자, `errors.jsonl` 없음.
- 측정 스크립트로 같은 기록을 읽으면 [1]의 "에이전트 지시 파일" 행에 서브에이전트 1, [5]에 압축(훅) 1 = 압축(CLI) 1, 지시 파일 주입 1, 지시 파일 참조 1이 나옵니다. Workflow 실행은 머리줄이 "서브에이전트 트랜스크립트 1개(Workflow 에이전트 1개 포함), 그 밖의 JSONL 1개(읽지 않음)"입니다.
- 검사 목록(`lab/probe/check_agent.py`): C0 에이전트 시작 1회 · A1 에이전트 압축 1회 · G1 · G2(게이트) · A2 압축 뒤 첫 요청에 고정 문구와 경로 · A3 다른 스레드에 없음 · A5 압축 전에 없음 · A4 Read 결과에 지시 원문 · M1 · M2 메인 압축과 목차 · F1~F3 파일 위치 · 바이트 일치 · 개수 · E1 · E2 진단 기록과 압축 경계 · P1~P5 페이로드.

### 5.4 이 기능의 가치에 대해

CLI는 이미 일반 서브에이전트와 Workflow 에이전트의 압축 요약에 전체 기록 경로를 붙입니다(V5). 실사용에서 에이전트가 자기 기록을 다시 읽은 12회도 이 안내를 따른 것으로 보입니다. P1이 더하는 것은 (1) 수 MB짜리 JSON 이스케이프된 기록(실측 2.4MB, 지시는 그 안의 한 줄) 대신 지시만 담은 작은 원문 파일, (2) 그 안내가 없는 fork에게는 유일한 안내입니다. 실제 효과는 실사용 뒤 측정 [5]의 "지시 파일 참조"와 "트랜스크립트 참조"로 확인합니다.

## 6. 명세 항목과 확인 방법

테스트 이름은 `tests/test_ctx_index.py`의 `클래스.메서드`이고, 측정 스크립트는 `tests/test_ctx_index_measure.py`입니다. ④ 보고서 3절의 표는 그대로 유효하며, 아래는 이번에 바뀌거나 더해진 항목입니다.

| 항목 | 확인 |
|---|---|
| 원칙 1 · 8: 고정 문구 | `Principles.test_p1_agent_header_is_the_fixed_sentence_of_phase5`(이 문서의 문장과 같음, SHA-256 고정, `HEADER`와 다름), `test_p1_header_is_the_fixed_sentence_of_the_spec`(그대로) |
| 원칙 2: 에이전트 입력은 자기 압축 때만 출력 | `Principles.test_p2_subagent_input_can_print_only_at_its_own_compaction`(처리 함수를 "LEAK" 반환으로 바꿔도 UserPromptSubmit · Stop · resume · startup · 대문자 COMPACT · SubagentStop은 출력 없음), `StateSync.test_s2_input_with_agent_id_is_neither_recorded_nor_injected`(바뀐 보완 필수 사항 2의 앞 문장), lab G1 · G2 · A3 · A5 |
| 원칙 3: 금지 표현 | `Principles.test_p3_forbidden_expression_is_absent_from_hook_output`(`AGENT_HEADER`와 에이전트 출력 포함), 저장소 전체 검사 |
| 원칙 4: 경로 | `AgentCompaction.test_agent_file_layout`, `test_unusable_agent_ids`(끝 개행, `/`, `\`, `..`, 129자, 문자열이 아닌 값 거부, 81자 · 128자 허용) |
| 원칙 5: 원문 그대로 | `AgentCompaction.test_text_is_stored_byte_for_byte`(CRLF, 이모지, 한자 · 가나, 탭, NUL, U+2028, 고립 서로게이트 → U+FFFD, 주입 줄의 크기), lab F2 · A4 |
| 원칙 6: exit 0 | `AgentCompaction.test_process_output_is_ascii_json_and_exits_zero`, `test_an_agents_directory_that_cannot_be_made_means_no_output`, `Robustness.test_a_wrong_types_everywhere`(유효한 `agent_id` + 이상한 `transcript_path`), `test_a_fuzzed_real_payloads_in_process`, `test_damaged_or_foreign_files_are_rebuilt`(디렉터리가 된 지시 파일) |
| 원칙 7: 6,000 이하 | `AgentCompaction.test_a_pointer_that_cannot_fit_is_not_printed`(긴 `CTX_INDEX_DIR`: 미리보기를 빼고, 그래도 넘으면 무출력 · 경로 미절단) |
| 보완 필수 사항 2(변경): 저장 · 다시 쓰기 | `test_flat_layout_injects_a_pointer_to_the_verbatim_instruction`, `test_later_compactions_reuse_the_file`(기록을 지워도 같은 주입), `test_damaged_or_foreign_files_are_rebuilt`(잘림 · 빈 파일 · 머리줄만 · 머리줄 없음 · 덧붙인 꼬리 · 바이트 수 불일치 · 다른 에이전트 · 다른 구간 이름 · BOM, 손상되었는데 기록도 없으면 `afile=bad`로 무출력), `test_an_agent_file_over_the_read_cap_is_rebuilt` |
| 기록 찾기 | `test_workflow_layout`, `test_payload_path_and_transcript_path_naming_the_agent`, `test_no_transcript_means_no_output_and_nothing_written`, `test_workflow_search_is_bounded`, `test_linked_directories_are_not_entered_linked_files_are_read`(POSIX만), `test_long_windows_paths_get_the_extended_prefix`(순수 함수), `test_unusable_transcript_paths`(빈 값이면 작업 디렉터리에 심어 둔 기록도 쓰지 않음) |
| 지시 고르기 | `test_plain_instruction_without_its_meta_note_and_later_rows`, `test_workflow_relay_shared_head_and_framed_task`, `test_fork_started_from_the_main_thread`, `test_fork_started_from_a_subagent`, `test_forked_skill_and_rows_before_the_first_user_row`, `test_rows_that_are_not_the_agents_own_user_rows`, `test_scan_limits_and_lines_still_being_written`, `test_instruction_too_big_is_not_cut_and_nothing_is_written` |
| 머리줄 위조 방지 | `test_agent_type_cannot_forge_the_header_or_a_section` |
| 메인 세션 불변 | `test_main_session_state_is_untouched_and_its_next_index_identical`(meta · 턴 · 경계 · `index.md` 불변, 이후 메인 압축 출력이 대조군과 바이트 동일), `test_a_session_directory_with_only_agent_files_serves_the_main_session`, lab M2 · E2 |
| 동시 실행 | `test_parallel_agent_compactions_and_main_hooks`(별도 프로세스: 에이전트 여럿 + 같은 에이전트 둘 + 메인 UserPromptSubmit · Stop) |
| 진단 기록 | `EventLog.test_a6_one_line_per_call_with_what_was_done`(에이전트 줄의 act · afile · layout · why · aid · atype · source · keys), `test_a6_no_prompt_or_answer_text_is_logged`, `test_a6_diagnostics_never_create_a_session_directory`(기록 없는 에이전트 압축도 디렉터리를 만들지 않음) |
| 지연 구간 기록 | `Latency` 11개(가짜 시계, 실제 대기 없음): 빠른 호출에는 `ph` 없음, 잠금 경합(`lk`), 잠금 생성 거부(`lkd`), 잠금 시간 초과, `meta.json` 읽기 재시도(`rr`), 교체 재시도와 직접 쓰기(`rp` · `rpf`, 이전에는 실행된 적 없던 경로), 느린 쓰기, 트랜스크립트 읽기(`txr`), 경계값(100.0은 없음 · 100.1은 있음), 계측이 다른 결과를 바꾸지 않음, 별도 프로세스. 기존 `Robustness.test_a_lock_held_by_someone_else`에 `ph.lk` · `ph.lock` 단언 추가 |
| 완료 기준 c: 측정 | `Rules` 6개(와일드카드 · Grep 규칙, `agents` 범주와 근접 오탐, 지시 파일 쓰기 경고, 엄격한 시각 32개 입력, 파일 역할 21개 경우), `AgentLayout` 4개(flat · workflows · `journal.jsonl` · `meta.json` · `before-cleanup` 사본 · fork 사본 경계 · 사이드체인 경계, 시간 창 · `--session` · `--no-subagents`, [5] 출력), `Exclusion` 3개, `AgentRecords` 3개(실제 1.1.0 훅 기록 + 합성 1.0.0 · 느린 호출 · 이상한 값). 기존 고정 수치(`Counting.test_c_reference_counts_match_the_known_values`)는 `agents` 열을 더한 것 외에는 그대로 |

## 7. 검증 방법과 결과

### 7.1 테스트 스위트

| 실행 | 결과 |
|---|---|
| `python3 -m unittest discover -s tests` (Python 3.13.18) | 289개 통과, 건너뜀 2개 |
| `python3.12 -m unittest discover -s tests` (Python 3.12.3) | 289개 통과, 건너뜀 2개 |

- 건너뛴 것은 ④와 같습니다: `Robustness.test_a_read_only_storage`(root에서는 권한 비트가 적용되지 않음), `RegisteredCommand.test_i_powershell_form_runs_the_hook`(PowerShell 없음).
- 파일별: 훅 214(④ 172), 측정 46(④ 30), 설치 29(그대로).

### 7.2 lab 시뮬레이션과 금지 표현

| 실행 | 결과 |
|---|---|
| `python3 lab/proto/sim_replay.py` | 37/37 통과, 출력이 커밋된 `sim_replay.out`과 바이트 단위로 같음 |
| `python3 -u lab/proto/sim_fold.py` | 통과, 출력이 `sim_fold.out`과 시간 값만 다름 |
| `CLAUDE.md`의 금지 표현 검사 | 일치 없음(exit 0) |

### 7.3 실제 CLI 종단 실행

5.1절(게이트, 1.0.0)과 5.3절(1.1.0, 일반 · fork · Workflow)의 결과입니다. 훅을 마지막으로 고친 뒤의 최종 파일로 세 시나리오를 다시 돌려 모두 통과했습니다. lab의 CLI는 저장소의 `CLAUDE.md`를 모든 요청에 싣기 때문에, 그 문서를 고친 뒤 일반 서브에이전트 시나리오를 한 번 더 돌려 검사 20개가 모두 통과함을 확인했습니다(12-07 11:30).

### 7.4 실제 기록으로 측정 스크립트 확인

이 컨테이너의 실제 기록(이 작업을 한 세션: 메인 1개, 이 세션이 돌린 Workflow 에이전트 기록과 `journal.jsonl`)에 훅 기록 디렉터리 없이 읽기 전용으로 돌렸습니다(12-07 11:07 기준).

| | 이전 스크립트 | 고친 스크립트 |
|---|---|---|
| 읽은 파일 | 메인 11개, 서브에이전트 0개 | 메인 1개, 서브에이전트 9개(모두 Workflow 에이전트), 그 밖의 JSONL 1개(`journal.jsonl`, 읽지 않음) |
| 메인 세션의 압축(CLI) | 12 | 6 |
| 에이전트 압축 | — | [5]에 6회(에이전트 6개) |

이전 스크립트의 12는 메인 압축 6회와 에이전트 압축 6회를 더한 것이었습니다. 이 세션은 ctx-index 자체를 개발한 세션이라 참조 횟수(턴 파일 10, 지시 파일 23 등)는 설계 · 시험 중의 경로 언급이며, 효용 수치로 읽으면 안 됩니다.

### 7.5 훅 1회 실행 시간

`tests/bench_hook.py`(이벤트마다 별도 프로세스 40회, 턴 30개가 쌓인 세션)와, 1.0.0과 1.1.0을 번갈아 실행한 비교(UserPromptSubmit + Stop 각 60회, 설치 도우미의 등록 형식)입니다. Linux 컨테이너 기준입니다.

| | Python 3.13 | Python 3.12 |
|---|---|---|
| `bench_hook.py`: 1.1.0 세 이벤트 전체 중앙값 | 40.4ms | 45.9ms |
| 같은 실행의 프로토타입 | 43.2ms | 44.0ms |
| 같은 실행의 인터프리터 기동만 | 11.3ms | 12.7ms |
| 번갈아 실행: 1.0.0 → 1.1.0 중앙값 | 36.5 → 41.5ms | 38.7 → 42.8ms |
| 훅 소스 컴파일 시간: 1.0.0 → 1.1.0 | 9.7 → 13.9ms | 7.2 → 14.0ms |

- **1.1.0은 1.0.0보다 호출당 중앙값 4~5ms 느립니다.** 설치 도우미가 등록하는 실행기는 호출마다 훅 소스를 읽어 컴파일하는데(`exec(compile(...))`), 훅 파일이 44.9KB에서 64.7KB로 커져 컴파일 시간이 그만큼 늘었습니다. 주석 · docstring을 빼도 컴파일 시간은 거의 같아(코드 양이 결정), 같은 파일 안에서 줄일 방법은 마땅치 않습니다. 컴파일 결과를 캐시하면 이 시간 전체(약 14ms)를 덜 수 있으나 등록 형식을 바꾸는 일이라 제안으로 남깁니다(10절 1번).
- 계획의 검증 항목 "`bench_hook.py` 이전 대비 회귀 없음"은 이 점에서 **충족하지 못했습니다.** 턴 하나(UserPromptSubmit + Stop)에 약 10ms가 더해지는 셈입니다.
- **이후**: 10절 1번의 바이트코드 캐시를 적용해 등록 형식에서 이 컴파일 시간이 빠졌고, 같은 방식으로 번갈아 실행하면 1.1.0이 1.0.0보다 중앙값 8~11ms 빠릅니다(13.3절). 위 표와 두 항목은 적용 전의 기록입니다.
- 훅 내부 처리 시간(인터프리터 기동 제외)은 lab 종단 실행의 `events.jsonl`에서 중앙값 1.2~1.5ms, 에이전트 압축 처리 1.1~1.5ms였습니다. Windows에서의 시간은 재지 못했습니다.

## 8. 한계

- **읽기 허용 규칙이 사실상 필요합니다.** 지시 파일은 턴 파일과 같은 `~/.claude/ctx-index/` 아래에 있어 프로젝트 밖입니다. lab에서는 `Read(~/.claude/ctx-index/**)` 규칙으로 읽혔습니다. 규칙이 없으면 백그라운드 에이전트나 Workflow 에이전트는 권한을 물을 수 없어 거부될 수 있습니다(규칙 없는 실행은 확인하지 않음). README의 "턴 파일 읽기 권한"의 규칙 하나가 `agents/`까지 덮습니다.
- **CLI 쪽에서 빠질 수 있습니다.** 훅 실행이 중단되거나, 반응형 압축이 실패해 대체 경로로 가거나(`hookResults`가 빈 경우), bare · 기록 꺼짐 모드처럼 훅이 꺼진 실행에서는 주입이 없습니다. `agent_inject`는 "훅이 출력했다"는 뜻이지 에이전트가 받았다는 뜻이 아닙니다.
- **"원문"은 텍스트 부분입니다**(4.1절 끝의 예외).
- **지시는 평문으로 저장됩니다.** 턴 파일과 마찬가지로 자동으로 지워지지 않습니다.
- **`ms`는 인터프리터 기동 · stdin 읽기 · 진단 기록을 뺀 값입니다.** 사용자가 체감하는 훅 지연은 이보다 큽니다(7.5절).
- **같은 지시 파일은 다시 만들지 않습니다.** 압축 때마다 같은 파일을 가리키므로, 매우 큰 지시(실측 290KB짜리 Workflow 과제 등)를 에이전트가 통째로 읽으려 하면 문맥을 다시 채울 수 있습니다(10절 2번).
- **에이전트의 중간 결과는 대상이 아닙니다.** 실사용 5개 중 2개가 찾던 "앞서 정리한 목록 · 지적 원문"은 이 기능으로 해결되지 않습니다(P2와 함께 판단, 10절).

## 9. 미검증 항목

| 항목 | 무엇이 막는가 | 둔 폴백 |
|---|---|---|
| Windows 11 실기 동작 전부(긴 경로의 `\\?\` 접두, 예약 이름, 대소문자 무시 파일 시스템, 백신 아래 `os.replace`, CLI가 쓰는 중인 기록 읽기, 역슬래시 경로의 읽기 허용 규칙, 여러 프로세스의 `events.jsonl` 덧붙이기) | 검증 환경이 Linux | 모든 실패는 조용히 `agent_no_transcript` / `agent_no_instruction` / 무출력. 교체 거부는 10회 재시도 뒤 직접 쓰기 |
| Python 3.14(사용 중인 PC) | 1~12절 작업 때는 찾지 못함(Google Cloud SDK에 든 3.14.5가 PATH에 없었음). 그 사본으로 Linux에서 테스트 스위트가 통과했고(13.3절), Windows의 3.14는 실기가 없어 여전히 미검증 | 표준 라이브러리만 사용. 3.13부터 Windows의 `os.path.isabs`가 `/`로 시작하는 경로를 절대 경로로 보지 않지만, CLI가 주는 실제 경로(드라이브 문자)에는 영향 없음 |
| Workflow의 사용자 요청 전달 줄 · 공유 머리가 있는 실행 | lab Workflow는 과제 줄 하나만 만듦 | 앞쪽 묶음 규칙으로 줄마다 저장(테스트로만 확인). 전달 줄과 과제 사이에 다른 줄이 끼면 전달 줄만 저장될 수 있음 |
| 읽기 허용 규칙이 없을 때 에이전트(전경 · 백그라운드 · Workflow)의 행동 | 실행하지 않음 | 주입은 그대로 되고 읽기만 실패 |
| 300KB 이상의 큰 지시를 에이전트가 읽는 방식(나눠 읽기 여부, 재압축) | 실행하지 않음 | 파일 크기를 주입문에 표시 |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW` 없이 에이전트가 압축되는지 | 대조 실행 안 함 | 실사용에서는 에이전트 압축이 일어나고 있음(12-07 측정 43회) |
| 중첩 에이전트(서브에이전트가 시작한 에이전트), 대화형 fork 기본값, in-process teammate의 기록 위치 | 실행하지 않음 | 기록을 못 찾으면 무출력 |
| 폴더 이동이 실패한 재배치, 재개된 Workflow 에이전트가 평면 파일에 이어 쓰는 경우, `fork-context-ref`의 비동기 기록 순서, worktree 격리 Workflow 에이전트 | 실행하지 않음 | 같음 |
| role `system`을 거부당했을 때 대체 경로의 훅 출력 모양 | 바이너리로만 확인 | 없음(CLI 쪽) |
| 지연 구간 기록의 해석(11절) | 실데이터 없음 | 측정 스크립트가 원인 후보를 규칙으로만 고름 |
| 2.1.337 외의 버전 | 설치된 버전이 하나 | 불확실한 경로는 모두 폴백. `events.jsonl`이 페이로드 키 이름을 남김 |

## 10. 역제안 (구현하지 않고 남김)

승인된 범위 밖이어서 구현하지 않았습니다(1번은 이후 승인받아 13절에서 적용).

1. **훅 컴파일 결과 캐시.** → **승인받아 적용했습니다(13절).** 7.5절의 회귀 원인입니다. 설치 도우미의 실행기가 훅을 모듈로 불러오면(`importlib`의 소스 파일 로더) CPython이 바이트코드를 `~/.claude/hooks/__pycache__/`에 캐시해, 호출마다 약 14ms인 컴파일이 사라집니다(1.0.0보다도 빨라짐). 등록 형식과 Windows 명령줄 인용을 다시 검증해야 하는 변경이라 따로 결정이 필요했습니다.
2. **주입 줄에 줄 수 표시.** 큰 지시 파일이면 `(283.1KB, 1,387줄)`처럼 줄 수를 함께 적어 에이전트가 `offset` / `limit`로 나눠 읽게 합니다. 고정 문구는 그대로 두고 파일 줄의 형식만 바뀝니다.
3. **지연 기록 문턱.** 30ms로 낮추거나, 대기 횟수(`lk` · `rr` · `rp` · `rpf`)가 0보다 크면 100ms 미만이어도 기록합니다. 12-07의 40ms 같은 값은 지금 기준으로는 남지 않습니다. 선택지가 100ms였으므로 그대로 두었고 `SLOW_MS` 상수로 바꿀 수 있습니다.
4. **직접 쓰기 폴백에 오류 기록 추가.** 지금은 교체를 포기하고 직접 썼다는 사실이 100ms 초과 호출의 `rpf`에만 남습니다. `errors.jsonl`에도 남기면 드물게 생기는 비원자적 쓰기를 실사용에서 셀 수 있습니다(동작 변경).
5. **에이전트 중간 결과 안내.** 실사용 5개 중 2개가 찾던 것(앞서 정리한 목록 · 지적 원문)은 에이전트 기록의 중간에 있습니다. 메인 세션의 P2(도구 입력 · 결과 안내)와 함께 판단하는 것을 제안합니다.
6. **그 밖의 방어.** 알 수 없는 하위 폴더를 위한 깊이 2의 일반 탐색, `agent_id == session_id`이면 메인 경로로 보는 방어(lab에서 메인 압축에 `agent_id`가 없음을 확인해 넣지 않음), 이미지 · 문서 블록의 저장, 페이로드 `agent_transcript_path` · 이름 일치 `transcript_path` 탐색의 정리(2.1.337에는 없는 키이나 다음 버전 대비로 남김).
7. **PowerShell 형식의 굽은 작은따옴표 처리**(13.6절의 검토에서 발견, 이번 변경 전부터 있던 문제). `powershell_quote`가 ASCII `'`와 함께 `‘` `’` `‚` `‛`도 겹치게 하고, `hook_paths`의 PowerShell 분기도 같은 규칙으로 되돌리며, `O’Brien` 같은 경로의 테스트를 더합니다. 기본인 exec 형식에는 영향이 없습니다(Windows 미검증).
8. **캐시 줄이 등록한 Python의 시작 설정을 직접 확인**(13.7절의 검토에서 나온 대안). `check_python`의 탐침이 `-I`에서 본 `sys.dont_write_bytecode` · `sys.pycache_prefix`도 출력하게 해, 실행 점검 뒤의 캐시 줄이 원인을 하나로 짚고 접두 폴더이면 그곳의 캐시를 보여 주게 합니다. 지금은 두 원인(쓸 수 없는 위치, 시작 설정)을 함께 적습니다. 접두 폴더가 설정된 Python을 같은 버전의 맞는 캐시가 이미 있는 곳에 등록하면 실행 점검 뒤의 줄이 그 Python이 읽지 않는 파일을 `(훅 파일과 맞음)`으로 보여 주는 것(13.8절)도 이것으로 고칠 수 있습니다. 실행 점검 뒤에 같은 방식의 탐침으로 등록한 Python이 그 캐시의 본문까지 읽게 하면, 설치 도우미를 등록한 것과 다른 버전의 Python으로 실행했을 때(`--python`) 실행 점검 뒤의 줄이 본문의 손상을 보지 못하는 것(13.9절)도 고칠 수 있습니다. 탐침이 등록한 Python의 실제 캐시 이름(`importlib.util.cache_from_source`의 결과로, 최적화 단계와 접두 폴더가 반영됨)을 알려 주게 하면, `-O`를 붙여 실행하는 래퍼를 `--python`으로 주거나 등록 명령에 `-O`를 손으로 더한 경우(그때는 등록된 명령이 최적화 실행용 캐시를 읽고 쓰므로 `--status`의 최적화 실행용 캐시 문구와 실행 점검 뒤의 `없음` 줄이 맞지 않음, 13.10절)도 다룰 수 있습니다. 드문 경우라 탐침과 문구 분기를 늘리지 않았습니다.

## 11. 지연 기록 읽는 법

측정 스크립트의 [4]는 100ms를 넘은 호출의 수, 구간 기록이 있는 호출의 대기 · 재시도 횟수 합계, 가장 느린 5개를 보여 줍니다. 가장 느린 호출마다 구간별 ms, 횟수, 파일 크기, "기타"(`ms` − 구간 합, 1ms 이상일 때), CPU 시간, 원인 후보가 나옵니다. 원인 후보는 대기 횟수가 있으면 명목 대기 시간(잠금 20ms × `lk`, 잠금 생성 거부 20ms × `lkd`, 읽기 재시도 10ms × `rr`(`rr`+1), 교체 재시도 10ms × `rp`(`rp`+1))이 가장 큰 것, 없으면 가장 긴 구간입니다. 1.0.0의 기록은 "구간 기록 없음(훅 1.0.0)"으로 나옵니다.

해석은 실데이터로 확인하기 전까지는 가설입니다.

| 보이는 것 | 뜻 |
|---|---|
| `lk`가 있고, 같은 세션의 다른 호출이 그 시각(`t0`)에 겹침 | 잠금 경합: 다른 훅 호출(병렬 에이전트, 연달아 온 이벤트)이 잠금을 쥐고 있었음 |
| `rp` · `rr` · `lkd` | 백신 · 색인기 · 편집기가 파일을 잡고 있었음 |
| 카운터 없이 한 구간(`write` · `save` · `load`)이 길고 `cpu`가 작음 | 입출력 지연(디스크, 백신 검사) |
| 카운터 없이 "기타"가 크고 `cpu`가 작음 | 스케줄링(프로세스가 CPU를 기다림) |
| `cpu`가 `ms`에 가까움 | 계산 자체가 오래 걸림(큰 `meta.json`의 해석, 렌더링) — `mb` · `tb`를 함께 봄 |

12-07의 141ms · 264ms가 다시 생기면 이 기록으로 잠금 대기(`lk` 6회 · 12회)인지 교체 재시도(`rp`)인지, 아니면 어느 쪽도 아닌지 가릴 수 있습니다.

## 12. 적용과 Windows PC에서 할 일

훅은 복사본으로 설치되므로 **설치 도우미를 다시 실행해야** 1.1.0이 적용됩니다. 훅의 바이트코드를 캐시하는 실행기(13절)도 이때 등록됩니다. 새로 시작하는 세션부터 쓰입니다.

| 순서 | 명령 | 확인할 것 |
|---|---|---|
| 1 | `py -3.12 -m unittest discover -s tests`(그리고 훅을 실행하는 `py -3.14`로도) | 마지막 줄 `OK (skipped=…)`. 실패가 있으면 출력 전체 |
| 2 | `py -3.12 tests/bench_hook.py`(그리고 `py -3.14`로도) | 훅 1회 실행 중앙값. 등록 형식의 세 줄(`installed (bytecode cache)` · `installed, writes the cache` · `installed, previous launcher`)을 13.3절과 비교 |
| 3 | `py -3.12 tools/install_hook.py --dry-run` 후 `py -3.12 tools/install_hook.py`. 설치 도우미는 자기를 실행한 Python을 등록하므로, 지금처럼 3.14로 훅을 돌리려면 `C:\Python314\python.exe tools\install_hook.py`로 실행(또는 `--python`으로 지정) | `훅 파일: … (버전 1.1.0)`, `실행 점검: 통과`, 그다음 줄 `바이트코드 캐시: ctx_index.cpython-314.pyc (훅 파일과 맞음)`(등록한 Python에 따라 태그가 다름. `(훅 파일과 맞음)`이 아니면 그 줄 전체), 미리보기의 Python 경로. 설치 뒤 `--status`에 `<launcher>`(이전 형식이 아님)와 캐시 줄(`--status`도 훅에 등록된 Python으로 실행해야 캐시 본문의 손상까지 확인) |
| 4 | 긴 Workflow 실행이나 서브에이전트 작업이 자동 압축되기를 기다림 | `%USERPROFILE%\.claude\ctx-index\<세션>\agents\agent-<id>.md` 생성, `events.jsonl`의 `agent_inject`, 에이전트가 그 파일을 읽는지(권한 프롬프트 여부) |
| 5 | `py -3.12 tools/ctx_index_measure.py --days 14 --exclude "lab-*"`(실험 폴더 이름에 맞게) | 머리줄의 메인 · 서브에이전트 · 그 밖의 JSONL 수, [5]의 압축(훅) = 압축(CLI), 지시 파일 참조, 100ms 초과 호출 |

설치 전에 읽기 전용으로 해 볼 수 있는 것: `claude --version`, 기존 `events.jsonl`에서 `agent`가 참인 SessionStart 줄의 `keys`와 `agent_type`(2.1.337 lab의 9개 키와 같은지), 그리고 세션 `e0c6be90`의 12-07 07:44:30~07:48:00 `events.jsonl` 줄(같은 세션에서 겹친 느린 호출이 있었는지 — 잠금을 쥔 쪽 찾기).

## 13. 바이트코드 캐시 (10절 1번)

> **승인**: 10절 1번 제안에 대해 2026-12-07에 "바이트코드 캐시 진행하고 PR도 만들어 주세요"라는 답을 받았고, 그에 따라 세운 계획(실행기 변경, 설치 도우미의 캐시 정리와 상태 표시, 테스트, 벤치, 문서)을 승인받아 적용했습니다. 훅 본체(1.1.0)는 바뀌지 않았습니다.

### 13.1 바뀐 것

| 대상 | 내용 |
|---|---|
| 등록 명령의 실행기(`tools/install_hook.py`의 `LAUNCHER`) | 훅을 `importlib.machinery.SourceFileLoader`로 불러와, CPython이 컴파일 결과를 훅 옆 `__pycache__/ctx_index.<태그>.pyc`(예: `cpython-312`)에 캐시하게 합니다. 그 경로에서 예외가 나면 이전 실행기처럼 소스를 컴파일합니다 |
| 설치 도우미 | 복사본을 갱신할 때 새 복사본의 수정 시각을 바뀌기 전 복사본보다 늦은 초로 맞추고(`replace_file`의 `later_than`, 13.6절의 검토에서 더함) 그 훅의 캐시 파일을 지웁니다(`clear_cache`). 실행 점검 뒤에는 등록한 Python의 캐시를, `--status`에는 현재 실행기로 실행되는 훅 파일마다 그 옆의 캐시를 한 줄로 보여 주고(`cache_state`. 등록된 명령이 쓰지 않는 최적화 실행(`-O`)용 캐시는 이름과 그 사실만, 13.9절), 이전 실행기로 된 등록을 `--status`에서 알립니다(`<launcher(이전 형식)>`, `LEGACY_LAUNCHERS`). 제거 안내에 `__pycache__`가 남는다는 말을 더했습니다 |
| 테스트 | 설치 도우미 테스트 29 → 42개(새 `BytecodeCache` 12개 — 그중 3개는 13.6절, 2개는 13.7절의 검토에서 더함 —, 형식 구별 1개). 기존 테스트 3개와, exec · bash · PowerShell 형식 테스트가 함께 쓰는 실행 도우미 `check_form`에 캐시 단언을, 기존 테스트 2개(`test_i_entry_shapes`, `test_i_launcher_has_nothing_a_windows_command_line_would_mangle`)에 새 실행기의 인용 · 표시 단언을 더했습니다. `--in-place` 테스트는 저장소의 훅 대신 임시 폴더의 사본을 등록하고 그 옆에 캐시가 생기는지 확인합니다(13.7절) |
| `tests/bench_hook.py` | 실행기를 설치 도우미에서 가져오고, 훅 사본을 임시 디렉터리에 두어 잽니다. 등록 형식을 캐시가 있을 때 · 캐시를 새로 만드는 실행 · 이전 실행기로 나눠 잽니다 |

실행기 원문(243자)입니다.

```
import sys;p=sys.argv[1];n,r,x='__main__','rb','exec';exec(chr(10).join(('try:from importlib.machinery import SourceFileLoader as L;c=L(n,p).get_code(n)','except Exception:c=compile(open(p,r).read(),p,x)')));exec(c,{'__name__':n,'__file__':p})
```

- 한 줄짜리 `-c` 코드에는 `try` 문을 넣을 수 없어 `chr(10)`으로 두 줄을 만들어 실행합니다. Windows 명령줄 인용을 그대로 통과하도록 쓰는 글자를 이전 실행기와 같은 범위로 골랐습니다. 문장 부호는 이전 실행기와 똑같고 영문자 · 숫자(`0EFLShju`)만 늘었으며, 큰따옴표 · 역슬래시 · 개행 · `%` · `$`가 없습니다. Windows에서 실제로 통과하는지는 미검증입니다(13.5절). 안쪽 두 줄에는 따옴표가 아예 없어(`n` · `r` · `x` 변수로 대신함), bash 형식의 따옴표 치환(Linux의 bash로 실행해 확인)과 PowerShell 형식의 따옴표 이중화(문자열로만 확인)를 거쳐도 그대로입니다.
- 훅이 받는 전역 변수는 이전과 같이 `__name__`(`__main__`)과 `__file__`뿐이고, 코드 객체의 파일 이름도 훅 경로로 같습니다. 이전 실행기, 첫 실행, 캐시 사용, 손상된 캐시의 대체 경로, 캐시 폴더를 만들 수 없는 경우의 다섯 경로를 테스트가 비교합니다.

### 13.2 상황별 동작

근거 표기: [CPython] = 3.12 · 3.13 · 3.14의 `importlib/_bootstrap_external.py` 소스, [문서] = Python 명령줄 · `site` 모듈 문서, [실측] = 이 컨테이너에서 실행한 결과(테스트 스위트는 3.12 · 3.13 · 3.14, 실행기 단독 확인은 3.11 · 3.12 · 3.13 · 3.14, 실제 CLI 2.1.337의 lab 재실행은 3.13).

| 상황 | 동작 | 근거 |
|---|---|---|
| 캐시 없음(설치 직후, 훅을 바꾼 뒤) | 컴파일하고, 캐시를 임시 파일에 쓴 뒤 교체합니다 | [CPython] [실측] |
| 캐시의 머리(magic, 원본의 수정 시각(초), 원본 크기)가 훅 파일과 맞음 | 캐시를 불러옵니다(컴파일 없음) | [CPython] [실측] 표지 코드를 심은 캐시가 실행됨 |
| 머리가 어긋남(훅 파일이 바뀜), 머리가 잘림, 다른 magic | 다시 컴파일해 캐시를 새로 씁니다 | [CPython] [실측] |
| 머리는 맞는데 본문이 손상됨 | 실행기가 예외를 받아 소스를 컴파일합니다. 캐시 파일은 그대로 남아 그동안 매번 이 경로를 탑니다. `--status`나 설치 도우미를 훅에 등록된 것과 같은 Python으로 실행하면 "손상됨"으로 보여 줍니다(설치 도우미는 자기를 실행한 Python과 다른 버전의 캐시를 머리만 비교하므로 "훅 파일과 맞음"으로 나옴. `--python`으로 다른 버전을 등록하면 실행 점검 뒤의 줄도 그렇습니다, 13.9절) | [CPython] [실측] |
| `__pycache__`를 만들 수 없음(같은 이름의 파일, 쓰기 권한 없음) | CPython이 쓰기만 건너뛰고 매번 컴파일합니다 | [CPython], [실측]은 같은 이름의 파일인 경우 |
| 훅 파일이 없음 | 캐시가 있어도 쓰지 않고 종료 코드 1로 끝납니다(이전과 같음, 프롬프트 차단 아님) | [CPython] [실측] |
| 여러 프로세스가 동시에 첫 실행 | 각자 임시 파일을 만들어 교체하고, 실패한 쪽은 쓰기만 건너뜁니다 | [CPython] [실측] 8개를 동시에 실행한 뒤 캐시 1개, 남은 임시 파일 없음 |
| 설치 도우미가 복사본을 갱신함(같은 초 · 같은 크기여도) | 새 복사본은 바뀌기 전 복사본보다 늦은 초의 수정 시각을 받습니다(파일 시스템이 수정 시각을 맞추게 해 주는 경우. 아니면 캐시 삭제만 합니다, 13.5절). 그래서 갱신 전에 만들어진 캐시도, 갱신과 겹쳐 이전 복사본을 컴파일하던 호출이 늦게 쓴 캐시도 머리가 어긋나 다시 컴파일됩니다 | [CPython] [실측] 테스트(같은 초의 경우는 13.7절에서 더한 단위 테스트)와 경합 재현(13.3절) |
| `PYTHONDONTWRITEBYTECODE` · `PYTHONPYCACHEPREFIX` · `PYTHONOPTIMIZE` 설정 | `-I`(`-E`를 포함)가 이 변수들을 무시하므로 위치와 동작이 같습니다. 다만 등록한 Python이 시작할 때 실행하는 코드(표준 라이브러리 폴더나 site-packages의 `sitecustomize`, site-packages에 있는 `.pth` 파일의 `import` 줄)는 `-I`에서도 실행되므로, 그것이 `sys.dont_write_bytecode` · `sys.pycache_prefix`를 바꾸면 그것을 따릅니다(캐시 파일을 새로 만들지 않되 이미 있는 맞는 캐시는 불러오거나, 캐시를 접두 폴더에 둠). 그때 훅 옆에 그 버전의 캐시가 없으면(처음 설치한 경우나 복사본을 갱신하며 캐시를 지운 경우) 실행 점검 뒤의 캐시 줄은 `없음 — …`으로 나오고 원인 후보로 이 경우를 함께 적습니다. 같은 버전의 Python이 전에 남긴 캐시가 그대로 있으면 그 캐시의 상태(예: `(훅 파일과 맞음)`, `(훅 파일과 다름 — 실행 점검 뒤에도 …)`)가 나오고, 접두 폴더가 설정된 Python이면 그 `맞음`은 그 Python이 읽지 않는 파일에 대한 것입니다(그 Python의 캐시는 접두 폴더에 있음, 10절 8번). `--status`의 어긋남 · 손상 문구와 폴더가 아닌 `__pycache__`의 문구도 이 경우를 조건으로 적습니다(13.8절) | [문서] [실측] 세 변수를 설정한 실행(테스트). 시작 코드의 경우는 [CPython] [문서]와 [실측](Linux, `.pth`가 두 값 중 하나를 바꾸는 Python 3.12 가상 환경 두 개를 등록해 확인. 이미 있는 캐시를 불러오는 것과 그때의 캐시 줄은 13.8절의 검토에서 재현) |

### 13.3 검증

| 실행 | 결과 |
|---|---|
| `python3 -m unittest discover -s tests` (Python 3.13.18) | 302개 통과, 건너뜀 2개(7.1절과 같은 이유) |
| `python3.12 -m unittest discover -s tests` (Python 3.12.3) | 302개 통과, 건너뜀 2개 |
| 같은 명령을 Python 3.14.5로(Google Cloud SDK에 들어 있는 인터프리터의 사본) | 302개 통과, 건너뜀 2개 |
| 설치 테스트를 커밋할 파일만 담은 사본에서 `-B` · `PYTHONDONTWRITEBYTECODE=1` · `PYTHONPYCACHEPREFIX` · `PYTHONOPTIMIZE=1` · `-O`로(3.13), `PYTHONPYCACHEPREFIX`로(3.12 · 3.14) | 모두 통과(42개, 건너뜀 1개). `-B` · `PYTHONDONTWRITEBYTECODE` · 접두 폴더로 돌리면 사본에 아무것도 생기지 않고(접두 폴더에는 테스트 프로세스가 불러온 모듈의 캐시만 생김), `-O` · `PYTHONOPTIMIZE`로 돌리면 테스트 프로세스가 불러온 모듈의 `.opt-1.pyc`만 생깁니다. 임시 폴더에 남은 것도 없습니다. 13.6절의 수정까지는 `--in-place` 테스트의 실행 점검이 사본의 `hooks/__pycache__`에 캐시를 남겼습니다(13.7절). 13.8 ~ 13.10절의 수정 뒤에 다시 돌려도 같습니다 |
| 변이 확인(설치 도우미의 사본을 고쳐 설치 테스트 42개를 돌림, 13.10절의 수정 뒤) | 실행기를 이전 것으로 되돌리면 18개가 실패합니다. 통과하는 것은 실행기를 쓰지 않는 캐시 상태 판정 · 수정 시각 조정 테스트, 이전 실행기도 종료 코드 1로 끝나는 훅 파일 없음 테스트와 캐시와 무관한 테스트들이고, PowerShell 형식은 이 컨테이너에서 건너뜁니다. 대체 경로를 빼면 3개, 복사 때 캐시 삭제를 빼면 1개, 갱신 때 수정 시각 조정을 빼면 1개, 같은 초일 때만 조정하면 2개가 실패합니다. 13.6절에서 고친 표시 · 판정(훅 파일별 캐시 줄, 폴더가 아닌 `__pycache__`, 등록한 Python의 캐시만 보기)을 하나씩 되돌리면 1 · 1 · 2개가, 13.6절에서 단언만 더한 기존 판정(수정 시각의 32비트 처리, 남은 임시 파일 제외)을 하나씩 빼면 각각 1개가 실패합니다. 13.7절의 검토가 테스트를 빠져나간다고 짚은 변이와 그 비슷한 것 12개(수정 시각 비교를 `<` · 소수 비교 · 내림으로 바꾸기, `os.utime` 오류를 밖으로 내보내기, `replace_file`이 `later_than`을 무시하기, `check_python`이 설치 도우미 자신의 태그를 돌려주거나 `None`을 문자열로 두기, 설치가 자신의 태그로 캐시 줄을 만들기, 실행 점검 뒤의 어긋난 캐시에 다시 만든다고 약속하기, 캐시 줄 세 곳을 13.7절 전의 문구로 되돌리기)도 하나씩 넣으면 각각 1개 이상이 실패합니다. 13.8절의 검토가 짚은 변이와 그 비슷한 것 6개(임시 파일의 수정 시각을 교체 뒤에 맞추기, 다시 만든다는 문구의 조건을 그곳에 쓸 수 있는지만으로 줄이기, 어긋남 · 손상 · 폴더가 아닌 `__pycache__`의 문구를 13.8절 전의 것으로 되돌리기, 실행 점검 뒤의 줄에서 어긋남이 아닌 상태를 모두 어긋남 문구로 보여 주기)도 각각 1개 이상이 실패합니다. 13.9절의 검토에 따라 넣은 변이 5개(최적화 실행용 캐시를 다른 캐시처럼 상태와 함께 보여 주기, 폴더가 아닌 `__pycache__`의 문구를 캐시가 없는 폴더에도 보여 주기, 실행 점검 뒤의 줄에서 형식을 확인할 수 없는 캐시를 어긋남 문구로 보여 주기, 그 어긋남 문구에서 다른 훅 호출이 남긴 경우의 문장 빼기, `--status`에 첫 캐시만 보여 주기)도 각각 1개 이상이 실패합니다. 13.10절의 검토에 따라 넣은 변이 4개(실행 점검 뒤의 줄이 등록한 버전의 최적화 실행용 캐시도 고르기, 최적화 실행용 캐시 문구를 설치 도우미와 같은 버전의 것에만 붙이기, `.opt-1`만 최적화 실행용 캐시로 보기, 교체를 다시 시도할 때 임시 파일의 수정 시각을 바꾸기)도 각각 1개 이상이 실패합니다. 모두 37개입니다 |
| 갱신과 겹친 캐시 쓰기의 경합 재현(13.6절의 검토 에이전트가 만든 스크립트를 수정 전후의 설치 도우미에 대고 실행) | 갱신 단계만 재현: 3.12 · 3.13 · 3.14에서 각 19회 모두 새 코드가 실행됨(수정 전에는 7 · 7 · 9회가 이전 코드). 설치 도우미의 `main()`을 거친 종단 경합: 3.12에서 26회 모두 새 코드(수정 전에는 10회가 이전 코드였고, 설치 도우미를 다시 실행해도 그대로였음). 지우지 못한 캐시(Windows의 공유 위반을 흉내 냄): 3개 버전 모두 새 코드(수정 전에는 모두 이전 코드) |
| `sim_replay.py` · `sim_fold.py` · 금지 표현 검사 | `sim_replay.py` 검사 37개 통과(출력이 커밋된 `sim_replay.out`과 바이트 단위로 같음), `sim_fold.py` 통과(`sim_fold.out`과 ms 시간 값만 다름), 금지 표현 검사 통과 |
| lab 재실행(실제 CLI 2.1.337, 일반 서브에이전트 시나리오, 설치 도우미로 등록. `perf:` 커밋 때와 13.6 ~ 13.9절의 수정 뒤에 한 번씩) | 다섯 번 모두 같은 결과: 검사 20개 모두 통과. 설치 도우미가 `바이트코드 캐시: ctx_index.cpython-313.pyc (훅 파일과 맞음)`을 출력했고, 실행 점검이 만든 그 캐시는 이후 CLI의 훅 호출 10회 뒤에도 덮어쓰이지 않았습니다(수정 시각이 실행 점검 때 그대로이고 머리가 복사본과 맞음. 머리가 맞는 캐시는 CPython이 그대로 불러오고, 맞지 않으면 새로 만듭니다). `errors.jsonl` 없음 |

훅 1회 실행 시간의 중앙값입니다(Linux 컨테이너). 위 여섯 줄은 `tests/bench_hook.py`(이벤트마다 별도 프로세스 40회, 턴 30개가 쌓인 세션, 세 이벤트 전체)이고, 아래 세 줄은 7.5절과 같은 방식으로 세 구성을 번갈아 실행한 비교(UserPromptSubmit + Stop 각 60회, 매 회 순서를 바꿈, 실행기는 설치 도우미의 것)입니다.

| | Python 3.13 | Python 3.12 | Python 3.14 |
|---|---|---|---|
| `bench_hook.py`: 인터프리터 기동만(`python -I -c pass`) | 11.7ms | 11.1ms | 13.6ms |
| `bench_hook.py`: `python <훅>`(참고, 등록 형식 아님, 매번 컴파일) | 37.4ms | 38.0ms | 45.6ms |
| `bench_hook.py`: 등록 형식, 이전 실행기 | 38.8ms | 38.8ms | 42.9ms |
| `bench_hook.py`: 등록 형식, 캐시가 있을 때 | **27.9ms** | **25.8ms** | **29.9ms** |
| `bench_hook.py`: 등록 형식, 캐시를 새로 만드는 실행(실행마다 캐시를 지움) | 43.4ms | 37.3ms | 47.0ms |
| `bench_hook.py`: 같은 실행의 프로토타입 | 36.8ms | 39.6ms | 65.3ms |
| 번갈아 실행: 1.0.0 + 이전 실행기 | 33.4ms | 36.2ms | 38.9ms |
| 번갈아 실행: 1.1.0 + 이전 실행기 | 37.8ms | 44.4ms | 43.8ms |
| 번갈아 실행: 1.1.0 + 새 실행기(캐시) | **25.5ms** | **27.5ms** | **28.2ms** |

- 캐시가 있으면 등록 형식의 중앙값이 이전 실행기보다 11~13ms(`bench_hook.py`), 12~17ms(번갈아 실행) 줄었습니다. 7.5절에서 잰 1.1.0의 컴파일 시간(약 14ms)과 대체로 맞습니다. 번갈아 실행에서는 이전 실행기로 돌던 1.0.0보다도 8~11ms 빨라, 7.5절에서 충족하지 못한 "이전 대비 회귀 없음"을 등록 형식 기준으로 충족합니다.
- 캐시를 새로 만드는 실행은 이전 실행기와 비슷하거나 최대 5ms 느립니다(캐시 파일을 쓰는 시간). 설치 도우미의 실행 점검이 캐시를 미리 만들어 두므로, 실제로 이 경우가 되는 것은 훅 파일이 바뀐 뒤의 첫 호출뿐입니다. 캐시를 쓸 수 없는 위치이면 쓰기를 건너뛰고 매번 컴파일합니다(13.2절).
- 3.14 열의 프로토타입 줄이 높은 것은 부하 때문이 아닙니다. 두 파일을 번갈아 다시 재어도 프로토타입 70.8ms, 최종 훅 47.9ms(`python <파일>` 형식)로 같은 차이가 났습니다. 프로토타입은 산출물이 아니어서 원인은 찾지 않았습니다.
- 절대값은 컨테이너 부하에 따라 수 ms씩 달라집니다(7.5절 표와도 다름). 같은 실행 안의 줄끼리 비교해 주세요.

### 13.4 한계

- **같은 초 안에 크기를 유지한 변경은 CPython이 알아채지 못합니다.** 이것은 CPython의 검증 규칙(수정 시각은 초 단위)입니다. 설치 도우미는 복사본을 갱신할 때 새 복사본에 바뀌기 전 복사본보다 늦은 초의 수정 시각을 주고(파일 시스템이 허용하는 경우, 13.5절), 그 훅의 캐시를 지웁니다. 그래서 지우지 못한 캐시나, 갱신과 겹쳐 이전 복사본을 컴파일하던 호출이 늦게 쓴 캐시가 새 복사본과 맞는 일이 없습니다(13.3절의 경합 재현). 갱신이 1초 안에 거듭되면 새 복사본의 수정 시각이 실제 시각보다 앞설 수 있습니다. 설치된 훅 파일을 손으로 고치는 경우(예: `EVENT_LOG`)는 수정 시각이 바뀌므로 해당하지 않습니다. 고친 내용이 반영되지 않는 것 같으면 설치된 훅 옆의 `__pycache__`를 지우면 됩니다(복사본이 저장소의 훅과 같으면 설치 도우미를 다시 실행해도 캐시를 지우지 않습니다).
- **본문이 손상된 캐시는 저절로 고쳐지지 않습니다.** 훅 파일이 바뀌거나, 설치 도우미가 복사본을 갱신하거나, 그 파일을 지울 때까지 호출마다 컴파일합니다(이전 실행기와 같은 속도). 머리가 맞으면서 본문만 손상되는 경우는 드뭅니다. CPython은 캐시를 임시 파일에 쓴 뒤 교체합니다. 설치 도우미는 자기를 실행한 Python과 같은 버전의 캐시만 본문까지 확인하므로, `--python`으로 다른 버전을 등록하면 실행 점검 뒤의 줄은 이 손상을 보여 주지 못합니다(13.2 · 13.9절).
- `--uninstall`은 복사본과 함께 캐시도 남깁니다.
- 캐시는 등록된 인터프리터 버전마다 따로 생깁니다(예: 3.12와 3.14를 번갈아 등록하면 두 파일).
- **설치 도우미를 다시 실행해야 적용됩니다.** 이전 실행기로 등록된 상태이면 `--status`가 알려 줍니다.

### 13.5 미검증 (Windows)

| 항목 | 둔 폴백 |
|---|---|
| exec 형식의 새 실행기가 CLI(Node)의 프로세스 시작과 Windows 명령줄 인용을 거쳐 그대로 전달되는지 | 쓰는 글자가 이전 실행기와 같은 범위입니다. 전달이 깨지면 실행 점검이 실패하므로 설정은 바뀌지 않습니다 |
| PowerShell · Git Bash 형식의 새 실행기 | 같음(Linux의 bash 형식은 테스트로 확인) |
| 백신 아래의 캐시 쓰기 · 교체, 다른 프로세스가 읽고 있는 캐시의 교체 · 삭제 | CPython은 쓰기 실패를 건너뛰고, 설치 도우미는 지우지 못한 파일을 건너뜁니다. 갱신한 복사본은 바뀌기 전 복사본보다 늦은 초의 수정 시각을 받으므로(파일 시스템이 허용하는 경우, 다음 행) 남은 캐시가 새 복사본에 쓰이지 않습니다(Linux에서 지우기 실패를 흉내 내어 확인) |
| 설치 도우미가 임시 파일에 맞춘 수정 시각이 교체(`os.replace`) 뒤에도 남는지, 수정 시각을 2초 단위로 기록하는 파일 시스템(FAT 등) | 맞추지 못하면 캐시 삭제만으로 동작합니다(검토 전과 같음) |
| Windows의 Python 3.14(사용 중인 PC)에서의 동작과 시간 | Linux의 3.14.5에서 실행기와 테스트 스위트를 확인했습니다(13.3절) |
| 한글 사용자 이름이 든 경로의 `__pycache__` | 경로를 유니코드로 다루는 것은 이전 실행기와 같습니다(Linux에서는 한글 · 공백이 든 경로를 테스트로 확인) |

### 13.6 적대적 검토

`perf:` 커밋 뒤에 검토 에이전트 4개를 관점 하나씩 맡겨 돌렸습니다. 관점은 실행기의 의미 · 대체 경로 · 동시성, Windows 명령줄과 세 형식의 인용, 설치 도우미와 테스트, 문서의 수치 · 근거 표기입니다. 관점마다 그 지적을 반박하려는 검증 에이전트를 하나씩 두었습니다. 에이전트에게는 저장소를 읽기만 하고 실험은 임시 폴더에서 하도록 맡겼습니다.

지적 22건 가운데 확인된 것이 18건(두 관점이 같은 문제를 짚은 것 포함), 반박된 것이 3건, 판정 보류가 1건이었습니다. 확인된 것 중 범위 안의 16건은 모두 고쳤습니다(`fix:` 커밋).

| 확인된 지적 | 고친 것 |
|---|---|
| 복사본 갱신과 겹친 훅 호출이 이전 복사본의 캐시를 `clear_cache` 뒤에 쓰거나 지우지 못한 캐시가 남으면, 같은 초 · 같은 크기의 새 복사본에 이전 코드가 실행됨. 설치 도우미를 다시 실행해도 복사본이 같아 고쳐지지 않음 | 새 복사본의 수정 시각을 바뀌기 전 복사본보다 늦은 초로 맞춤(13.2 · 13.4절, 13.3절의 경합 재현) |
| 테스트가 캐시 경로를 `importlib.util.cache_from_source`로 계산해, `PYTHONPYCACHEPREFIX`나 `-O`(`PYTHONOPTIMIZE`)를 설정한 환경에서는 테스트만 실패하고, 접두 폴더를 설정한 경우에는 심은 캐시 파일을 임시 폴더 밖(접두 폴더)에 남김(설치 도우미와 실행기는 정상) | 등록 명령과 같은 규칙으로 계산(`-I`이므로 훅 옆 `__pycache__`) |
| `--status`가 등록 전체를 보고 캐시 줄을 붙여, 이전 실행기나 `python <훅>`으로만 실행되는 훅 파일에도 "처음 실행될 때 만들어집니다"라고 보여 줌 | 훅 파일마다 판단 |
| 실행 점검 뒤의 캐시 줄이 다른 버전의 Python이 남긴 캐시를 등록한 Python의 것처럼 보여 줄 수 있음. 다른 버전의 어긋난 캐시에도 "다음 실행 때 다시 만듭니다", `__pycache__`가 파일이어도 "처음 실행될 때 만들어집니다"라고 함 | 등록한 Python의 캐시 태그로 확인하고, 지킬 수 없는 약속을 문구에서 뺌(실행 점검 뒤의 어긋난 캐시에 남아 있던 약속은 13.7절에서 뺌) |
| 테스트가 잡지 못하던 변이: 수정 시각의 32비트 처리(1970년 전이나 2106년 뒤의 수정 시각에서 오류), 중단된 쓰기가 남긴 파일을 캐시로 보여 주기 | 단언 추가. PyPy 태그 · 대소문자 · 삭제 순서의 변이는 실제 영향이 없어 검증 에이전트의 권고대로 두었습니다 |
| 문서: 확장한 테스트의 수, 변이 결과의 과장, `--status`의 손상 판정 조건, 환경 변수 행의 근거 표기, 9절의 3.14, Windows 인용을 확인한 것처럼 쓴 문장, 남은 캐시가 언제나 안전하다는 문장(13.5절과 `clear_cache`의 docstring), 10절 1번의 현재형, README의 `--status` 설명 | 이 문서 · README · CLAUDE.md · docstring을 고침 |

고치지 않은 것입니다.

- **PowerShell 형식의 굽은 작은따옴표**(확인됨, 범위 밖): PowerShell은 `‘` `’` `‚` `‛`(U+2018~U+201B)도 작은따옴표로 읽는데, `powershell_quote`는 ASCII `'`만 겹칩니다. 그래서 경로에 이런 글자(예: `O’Brien`)가 있으면 PowerShell 형식의 명령이 해석되지 않습니다. 근거는 PowerShell 소스 · 문서와, 그 토크나이저를 옮긴 모의 실행이며 실제 PowerShell에서는 확인하지 못했습니다. 이번 변경 전부터 있던 문제입니다. 기본인 exec 형식과 bash 형식은 해당하지 않고, 그런 경로에서는 실행 점검이 실패해 설정이 바뀌지 않습니다. → 역제안(10절 7번).
- **벤치의 "캐시를 새로 만드는 실행" 줄**(판정 보류): 매 회 캐시를 지운 뒤 재지만, 지워졌는지는 확인하지 않습니다. Linux에서는 매번 지워져 줄 이름대로 쟀음을 확인했습니다. Windows에서 지우기가 실패하면 기존 캐시를 불러온 실행의 값이 섞일 수 있습니다. 중앙값이라 가끔의 실패는 영향이 작습니다.
- **반박된 것**:
  - 해시 기반 캐시를 "형식을 확인할 수 없음"으로 보여 주는 것: 설치 도우미와 실행기는 그런 캐시를 만들지 않습니다.
  - README · docstring의 컴파일 시간 "12~16ms": 기록과 맞는 근사치입니다.
  - `--no-selftest`로 설치하면 캐시가 미리 만들어지지 않는다는 지적: 그때의 첫 호출도 문장대로 "훅 파일이 바뀐 뒤의 첫 호출"입니다.
- 검토 중 저장소 루트에 생긴 빈 폴더(`x/`, 파일 없음. 저장소를 작업 폴더로 한 접두 폴더 실험이 남긴 것으로 보임)는 지웠습니다.

### 13.7 두 번째 검토

13.6절의 수정(`fix:` 커밋) 뒤에 그 변경만 다시 검토했습니다. 관점은 코드 · 테스트와 문서 · PR 본문의 두 가지이고, 관점마다 검토 에이전트 하나와 그 지적을 모두 반박하려는 검증 에이전트 하나를 두었습니다. 에이전트에게는 13.6절과 같이 저장소를 읽기만 하고 실험은 임시 폴더에서 하도록 맡겼습니다.

지적 18건(코드 · 테스트 5건, 문서 13건) 가운데 17건이 확인되고 1건이 반박되었습니다. 확인된 것은 모두 범위 안이어서 두 번째 `fix:` 커밋에서 고쳤습니다. 다만 그중 `--status`의 어긋남 문구는 그곳에 쓸 수 없는 경우만 조건으로 적어서, 13.8절에서 마저 고쳤습니다.

| 확인된 지적 | 고친 것 |
|---|---|
| 갱신 테스트가 바뀌기 전 복사본을 1,000초 뒤의 시각으로 두어, 수정이 겨냥한 같은 초의 경우를 확인하지 않음. 수정 시각 비교를 `<`나 소수 비교로 바꾸거나 `os.utime`의 오류를 밖으로 내보내는 변이가 설치 테스트를 모두 통과하고, 앞의 둘은 경합 재현에서 이전 코드를 다시 실행함 | `move_past`의 단위 테스트(같은 초의 두 순서, 이미 늦은 초, 앞선 초, 1970년 전의 시각, 시각을 맞출 수 없는 경우)와 `replace_file`의 `later_than` 확인을 더함 |
| 모든 테스트가 설치 도우미를 실행한 Python을 등록해, 실행 점검 뒤의 캐시 줄이 등록한 Python의 태그를 쓰는지 확인하지 못함. 설치 도우미 자신의 태그를 쓰는 변이에서 13.6절의 잘못된 표시가 되살아남 | `check_python`의 출력 해석(CRLF, `None`)과, 다른 태그를 돌려주게 한 설치를 실제 실행 점검과 함께 프로세스 안에서 돌리는 테스트를 더함 |
| 등록한 Python의 시작 설정(`sitecustomize`, `.pth`)은 `-I`에서도 실행되어 캐시를 끄거나 접두 폴더로 옮길 수 있는데, `없음` 줄은 "쓸 수 없는 위치"만 원인으로 들고, 접두 폴더이면 "호출마다 컴파일"이라는 결과도 틀림 | 두 원인을 함께 적고, 캐시를 다른 곳에 두는 경우에는 컴파일하지 않을 수 있다고 씀(`WHY_NO_CACHE`). 13.2절의 환경 행도 같은 범위로 넓힘 |
| 실행 점검 직후에도 등록한 Python의 캐시가 어긋나 있으면 "다음에 훅을 실행할 때 다시 만듭니다"라고 함. 방금의 실행 점검이 그 실행이었으므로 쓸 수 없는 경우에는 지켜지지 않는 약속. README는 `없음 —`으로 시작하는 줄만 알려 달라고 함 | 그 경우의 문구를 따로 둠(설치 중에 실행된 다른 훅 호출이 남긴 것이면 다음 호출에서 다시 만들어지고, 그 뒤에도 어긋나면 원인 후보). `--status`의 어긋남 문구에는 "(그곳에 쓸 수 있으면)"을 붙임(시작 설정의 경우가 빠져 13.8절에서 고침). README와 12절은 `(훅 파일과 맞음)`이 아니면 알려 달라고 고침 |
| `--in-place` 테스트가 저장소의 훅을 그대로 등록해, 실행 점검이 저장소의 `hooks/__pycache__`에 캐시를 씀(`-B`나 `PYTHONPYCACHEPREFIX`로 테스트를 돌려도). 13.3절의 "임시 폴더 밖에 남지 않음"과 어긋남 | 임시 폴더의 사본을 `--in-place`로 등록하고 그 옆에 캐시가 생기는지 확인 |
| 문서 · 주석: PR 본문의 테스트 수가 `main`이 아니라 `feat:` 커밋 기준, 13.3절 lab 행의 "다시 쓰이지 않았습니다"가 "재사용되지 않음"으로 읽힘, 변이 행이 기존 판정을 13.6절에서 고친 것처럼 씀, 13.6절의 "저장소를 읽기만"과 `x/` 폴더 문장, 9절의 3.14 문구, 13.6절에서 `-O`도 파일을 남긴 것처럼 쓴 행, 13.1절의 "기존 테스트 5개", 13.2절 환경 행의 좁은 범위, 코드 주석의 단정(캐시 위치, 늦은 초, Windows 인용), PR 본문에서 두 뜻으로 읽히는 "쓰다"와 PowerShell 문제의 미검증 표기 | 이 문서 · README · CLAUDE.md · 코드 주석 · PR 본문을 고침 |

- **반박된 것**: 13.4절 등이 늦은 초를 보장된 것처럼 쓴다는 지적. 설계를 설명하는 문장이고 한계는 13.5절에 적혀 있다는 판정이었습니다. 다만 13.2 · 13.4절의 해당 문장과 README · 코드 주석에 "파일 시스템이 허용하는 경우"를 붙이고 "앞서게 됩니다"를 "앞설 수 있습니다"로 다듬었습니다(CLAUDE.md와 13.5절의 같은 문장에는 13.8절에서 붙임).
- **고치지 않은 것**: 등록한 Python의 시작 설정을 탐침으로 직접 읽어 원인을 하나로 짚는 방법(검토가 제안한 더 정확한 대안)은, 드문 설정인 데 비해 탐침과 문구의 분기가 늘어 하지 않았습니다(10절 8번).
- **수정 뒤 확인**: 테스트 302개(설치 42)가 Python 3.13 · 3.12 · 3.14에서 통과하고, 설치 도우미의 변이 22개(이번에 넣은 12개 포함)가 모두 테스트에 걸립니다. 설치 테스트를 `-B` · `PYTHONDONTWRITEBYTECODE` · 접두 폴더로 돌려도 저장소 사본에 아무것도 생기지 않고(수정 전의 사본에서는 `hooks/__pycache__`에 캐시가 생김), lab 재실행(실제 CLI 2.1.337)도 검사 20개가 모두 통과했습니다(13.3절).
- **검토의 추론 하나를 바로잡습니다**: 검토는 전체 스위트를 `-B`로 돌렸을 때 저장소에 생기는 캐시가 `--in-place` 테스트에서만 온다고 보았지만, 그 테스트를 고친 뒤에도 같은 파일(`hooks/__pycache__/ctx_index.cpython-313.pyc`)이 생겼습니다. 원인은 ④부터 있던 훅 테스트 두 개(`test_a_exception_inside_a_handler_is_recorded_with_traceback`, `test_a_exit_code_is_zero_even_for_system_exit_and_keyboard_interrupt`)의 탐침 스크립트로, 자식 프로세스에서 훅을 모듈로 불러옵니다. `main`에서도 같고, 그 두 탐침이 바이트코드를 쓰지 않게 한 사본에서는 전체 스위트가 사본에 아무것도 남기지 않았습니다. 이번 변경과 무관하고 .gitignore 대상이라 고치지 않았습니다.

### 13.8 세 번째 검토

13.7절의 수정(두 번째 `fix:` 커밋) 뒤에 그 변경만 다시 검토했습니다. 13.7절과 같이 관점은 코드 · 테스트와 문서 · PR 본문의 두 가지이고, 관점마다 검토 에이전트 하나와 그 지적을 반박하려는 검증 에이전트 하나를 두었으며, 실험은 임시 폴더에서 하도록 맡겼습니다.

지적 7건(코드 · 테스트 2건, 문서 5건)이 모두 확인되었습니다. 모두 범위 안의 문구 · 테스트 · 문서 문제여서 세 번째 `fix:` 커밋에서 고쳤고, 설치와 실행의 동작(`install()`, 실행기, `move_past`, `replace_file`)은 바꾸지 않았습니다.

| 확인된 지적 | 고친 것 |
|---|---|
| `--status`의 어긋남 문구가 다시 만들어지는 조건으로 "그곳에 쓸 수 있으면"만 들어, 등록한 Python의 시작 설정이 캐시 기록을 끈 경우(폴더는 쓸 수 있음)에도 다시 만든다고 함. 손상 문구("지우면 다음 실행 때 다시 만듭니다")도 같고, 폴더가 아닌 `__pycache__`의 문구는 접두 폴더가 설정되어 그곳의 캐시를 불러오는 경우에도 "호출마다 컴파일"이라고 함 | 다시 만든다는 문구에 두 조건을 함께 적음(`REBUILT_IF`: 그곳에 쓸 수 있고, 시작 설정이 캐시를 끄거나 다른 곳에 두게 하지 않았으면). 손상 문구는 "이 파일을 읽는 Python은 호출마다 컴파일합니다"로 시작하게, 폴더가 아닌 경우는 "훅을 실행하는 Python의 시작 설정(sitecustomize · .pth)이 캐시를 다른 곳에 두게 한 경우가 아니면 호출마다 컴파일합니다"로 고침. 세 문구와 실행 점검 뒤의 손상 줄을 테스트가 글자 그대로 확인 |
| `replace_file`의 `later_than` 확인이 최종 수정 시각만 봐서, 수정 시각을 교체 뒤에 맞추는 변이가 설치 테스트를 모두 통과함. 그 변이에서는 교체와 조정 사이에 같은 초 · 같은 크기의 새 복사본이 이전 복사본의 캐시와 맞는 순간이 생김(검증 에이전트가 그 순간의 훅 호출로 재현. 조정 뒤의 호출은 캐시를 지우기 전에도 늦은 초의 수정 시각 때문에 새 코드) | 바뀌기 전 파일이 있는 자리에 교체하게 하고, 교체되는 순간의 새 파일이 이미 늦은 초의 수정 시각을 가졌는지 확인 |
| 13.2절 환경 행이 시작 설정의 경우 캐시 줄이 늘 `없음 — …`으로 나온다고 씀. 같은 버전의 캐시가 이미 훅 옆에 있으면 그 캐시의 상태가 나오고, 접두 폴더가 설정된 Python이면 그 `(훅 파일과 맞음)`은 그 Python이 읽지 않는 파일에 대한 것 | 그 조건과 다른 경우를 적음 |
| 같은 행의 "캐시를 쓰지 않거나"가 "캐시를 불러오지 않음"으로도 읽힘. `sys.dont_write_bytecode`는 쓰기만 막고, 이미 있는 맞는 캐시는 불러옴 | "캐시 파일을 새로 만들지 않되 이미 있는 맞는 캐시는 불러오거나"로 고침 |
| 13.7절이 반박된 지적의 문장들에 조건을 "붙이고"라고 썼지만 CLAUDE.md와 13.5절의 문장에는 붙이지 않았음. 같은 절의 "모두 범위 안이어서 고쳤습니다"도 `--status` 문구(이 표의 첫째 행)에서는 맞지 않음 | 13.7절의 두 문장을 실제로 한 만큼으로 고치고, CLAUDE.md와 13.5절의 문장에도 조건을 붙임 |
| 13.1절이 `--in-place` 테스트에 더한 캐시 단언을 빠뜨림 | 13.1절에 더함 |

- **고치지 않은 것**: 셋째 행의 경우(접두 폴더가 설정된 Python을 같은 버전의 맞는 캐시가 있는 곳에 등록하면 실행 점검 뒤의 줄이 그 Python이 읽지 않는 캐시를 `(훅 파일과 맞음)`으로 보여 줌)를 표시에서 바로잡는 것은 10절 8번 제안(탐침이 시작 설정을 읽음)에 더했습니다. 그 경우에도 훅은 그대로 동작하고 접두 폴더의 캐시를 불러옵니다.
- **검토가 함께 짚은 빈틈**: 실행 점검 뒤의 줄에서 손상 등 어긋남이 아닌 상태도 모두 어긋남 문구로 보여 주는 변이가 테스트를 통과했습니다(실행 점검 뒤의 손상 줄을 확인하는 테스트가 없었음). 첫째 행의 테스트가 그 줄을 확인하므로 이 변이도 이제 잡힙니다.
- **수정 뒤 확인**: 테스트 302개(설치 42, 개수는 그대로)가 Python 3.13 · 3.12 · 3.14에서 통과하고, 설치 도우미의 변이 28개(이번에 넣은 6개 포함)가 모두 테스트에 걸립니다(13.3절). 설치 테스트를 `-B` · `PYTHONDONTWRITEBYTECODE` · 접두 폴더 · `PYTHONOPTIMIZE` · `-O`로 돌린 결과도 13.3절과 같고, lab 재실행(실제 CLI 2.1.337)도 검사 20개가 모두 통과했습니다. `sim_replay.py` · `sim_fold.py`와 금지 표현 검사도 통과합니다.

### 13.9 네 번째 검토

13.8절의 수정(세 번째 `fix:` 커밋) 뒤에 그 변경만 다시 검토했습니다. 방식은 13.8절과 같습니다: 관점은 코드 · 테스트와 문서 · PR 본문의 두 가지이고, 관점마다 검토 에이전트 하나와 그 지적을 반박하려는 검증 에이전트 하나를 두었으며, 실험은 임시 폴더에서 하도록 맡겼습니다.

지적 11건(코드 · 테스트 5건, 문서 6건) 가운데 8건이 확인되고 3건이 반박되었습니다. 확인된 8건은 모두 범위 안이어서 네 번째 `fix:` 커밋에서 다뤘습니다. 그중 1건(아래 표의 다섯째 행)은 바로잡으려면 동작을 바꿔야 해서 문서에 적기만 하고, 고치는 방법은 10절 8번 제안에 더했습니다. 설치와 실행의 동작(`install()`, 실행기, `move_past`, `replace_file`)은 바꾸지 않았고, 코드의 변경은 `--status`의 표시 한 가지입니다.

| 확인된 지적 | 고친 것 |
|---|---|
| 13.8절에서 더한 교체 순서 테스트가 `os.replace`의 호출 횟수까지 고정함. `replace_file`은 Windows에서 다른 프로세스가 파일을 잡고 있으면(백신 · 색인기 등) 교체를 다시 시도하므로, 그런 일이 이 테스트에서 생기면 코드가 옳게 동작해도 테스트가 실패함(Windows에서 실제로 생기는지는 미검증) | 모든 시도(다시 시도한 것 포함)가 늦은 초의 수정 시각을 가졌는지만 확인. 교체를 한 번 실패시킨 실행에서도 통과하고, 수정 시각을 교체 뒤에 맞추는 변이는 여전히 잡힘 |
| `--status`가 최적화 실행(`-O`)용 캐시(`ctx_index.<태그>.opt-1.pyc`)에도 다른 캐시와 같은 상태 문구를 붙여, 어긋난 것이면 "다음에 훅을 실행할 때 다시 만듭니다(…)"라고 함. 등록된 명령은 `-O` 없이 실행되고 `-I`가 `PYTHONOPTIMIZE`를 무시하므로 그 파일을 읽거나 쓰지 않아, 두 조건이 모두 맞아도 지켜지지 않는 약속. `--in-place`로 등록한 저장소에서 테스트를 `-O`로 돌린 뒤 훅이 바뀌면 나타남(`perf:` 커밋 때부터 있던 문구) | 그런 파일은 이름과 "최적화 실행(-O)용 캐시 — 등록된 명령은 이 파일을 읽거나 쓰지 않습니다"만 보여 줌(`OPT_CACHE`, `OPT_NOTE`). 테스트가 그 줄을 글자 그대로 확인 |
| 폴더가 아닌 `__pycache__` 문구의 조건 가운데 "폴더가 아님"을 확인하는 테스트가 없어, 캐시가 없는 폴더(`--no-selftest`로 갱신한 뒤의 빈 `__pycache__` 등)에도 "폴더가 아니어서 만들 수 없습니다"라고 하는 변이가 설치 테스트를 모두 통과함 | 빈 `__pycache__`에서도 `없음 (등록된 명령이 실행되면 …)`이 나오는지 확인 |
| 그 밖에 설치 테스트를 모두 통과하는 변이 3개: 실행 점검 뒤의 줄에서 형식을 확인할 수 없는 캐시(해시 기반 머리 등)를 어긋남 문구로 보여 주기, 그 어긋남 문구에서 다른 훅 호출이 남긴 경우의 문장 빼기, `--status`에 첫 캐시만 보여 주기 | 해시 기반 머리의 캐시가 실행 점검 뒤에 `(형식을 확인할 수 없음)`으로 나오는지, 실행 점검 뒤의 어긋남 문구 전체, 캐시 셋(다른 버전, 최적화 실행용, 등록한 버전)이 `--status`의 한 줄에 모두 나오는지 확인 |
| 설치 도우미는 자기를 실행한 Python과 같은 버전의 캐시만 본문까지 확인하므로, 설치 도우미와 다른 버전의 Python을 `--python`으로 등록하면 실행 점검 뒤의 줄이 본문이 손상된 캐시를 `(훅 파일과 맞음)`으로 보여 줌(그 Python은 호출마다 컴파일로 넘어감). README는 그 줄을 캐시가 동작한다는 표시로 안내함. 머리가 맞으면서 본문만 손상되는 일은 드물고, 영향은 속도뿐 | 13.2절의 손상 행과 README에 적음. 등록한 Python으로 본문을 확인하게 하는 것은 동작 변경이라 10절 8번 제안에 더함 |
| 13.8절 둘째 행의 괄호가, 수정 시각을 교체 뒤에 맞추는 변이에서 조정 뒤의 호출이 새 코드를 실행하는 이유를 캐시 삭제로 적음. 그 변이에서도 수정 시각 조정이 캐시 삭제보다 먼저이므로, 이유는 늦은 초의 수정 시각 | 이유를 고침 |
| 10절 8번과 13.8절의 "고치지 않은 것"이 그 경우의 조건을 "같은 버전의 캐시가 있는 곳"으로 적음. `(훅 파일과 맞음)`이 나오려면 맞는 캐시여야 함(어긋난 캐시이면 실행 점검 뒤의 어긋남 문구가 나옴) | "같은 버전의 맞는 캐시"로 고침 |
| PR 본문이 에이전트 압축 때 "그 파일을 가리키는 한 줄만" 주입한다고 씀. 실제 주입문은 고정 문구(`AGENT_HEADER`)와 그 한 줄 | PR 본문과, 같은 뜻으로 쓴 README의 두 문장을 "고정 문구와 …"로 고침 |

- **반박된 것**: 13.8절 첫째 행이 손상 문구를 "…로 시작하게" 고쳤다고 쓴 것과 폴더가 아닌 경우를 줄여 인용한 것이 부정확하다는 지적, 다섯째 행의 "(첫째 행)"이 어느 표의 행인지 모호하다는 지적, 13.7절의 "쓸 수 없는"과 13.3절의 "쓸 수 있는지만으로"가 두 뜻으로 읽힌다는 지적. 검증 에이전트는 모두 문맥상 오해가 생기지 않는다고 판정했지만, 그 권고대로 인용을 원문 그대로 바꾸고 "(이 표의 첫째 행)", "그곳에 쓸 수 …"로 다듬었습니다.
- **수정 뒤 확인**: 테스트 302개(설치 42, 개수는 그대로)가 Python 3.13 · 3.12 · 3.14에서 통과하고, 설치 도우미의 변이 33개(이번에 넣은 5개 포함)가 모두 테스트에 걸립니다(13.3절). 교체 순서 테스트는 `os.replace`를 한 번 실패시킨 실행에서도 통과합니다. 설치 테스트를 `-B` · `PYTHONDONTWRITEBYTECODE` · 접두 폴더 · `PYTHONOPTIMIZE` · `-O`로 돌린 결과도 13.3절과 같고, lab 재실행(실제 CLI 2.1.337)도 검사 20개가 모두 통과했습니다. `sim_replay.py` · `sim_fold.py`와 금지 표현 검사도 통과합니다.

### 13.10 다섯 번째 검토

13.9절의 수정(네 번째 `fix:` 커밋) 뒤에 그 변경만 다시 검토했습니다. 방식은 13.8 · 13.9절과 같습니다: 관점은 코드 · 테스트와 문서 · PR 본문의 두 가지이고, 관점마다 검토 에이전트 하나와 그 지적을 반박하려는 검증 에이전트 하나를 두었으며, 실험은 임시 폴더에서 하도록 맡겼습니다. 이번 검토는 PR을 연 뒤에 했고, 에이전트에게는 GitHub에 접근하지 않도록 맡겼습니다.

지적 9건(코드 · 테스트 4건, 문서 5건) 가운데 4건이 확인되고 5건이 반박되었습니다. 확인된 4건은 모두 테스트와 문서의 빈틈이어서 이 절의 커밋에서 고쳤고, 설치 도우미와 훅의 코드는 바꾸지 않았습니다.

| 확인된 지적 | 고친 것 |
|---|---|
| 13.9절에서 더한 최적화 실행용 캐시의 확인이 등록한 버전의 `.opt-1` 하나를 `--status`에서만 봄. 그래서 실행 점검 뒤의 줄이 등록한 버전의 최적화 실행용 캐시도 고르는 변이, 최적화 실행용 캐시 문구를 설치 도우미와 같은 버전의 것에만 붙이는 변이, `.opt-1`만 최적화 실행용 캐시로 보는 변이(`-OO`의 `.opt-2`가 상태 문구를 받음)가 설치 테스트를 모두 통과함 | 다른 버전의 `.opt-2` 캐시를 더해 캐시 넷이 `--status`의 한 줄에 나오는 것을 글자 그대로 확인하고, 등록한 버전의 `.opt-1`이 있어도 실행 점검 뒤의 줄이 그 버전의 캐시(`.pyc`)를 보는지 확인 |
| 13.9절에서 고친 교체 순서 테스트가 다시 시도하는 교체를 받아들이기만 하고 일으키지는 않음(재시도는 테스트 밖의 확인으로만 해 봄). 그래서 다시 시도할 때 임시 파일의 수정 시각을 바꾸는 변이가 통과함 | 테스트가 첫 교체를 `PermissionError`로 한 번 실패시키고, 시도가 둘 이상이며 모두 늦은 초의 수정 시각을 가졌는지 확인 |
| PR 본문이 "설치 도우미와 다른 버전의 Python을 `--python`으로 등록하면 실행 점검 뒤의 줄이 캐시 본문의 손상을 보여 주지 못한다"는 문장을 "캐시의 한계(13.4절)" 아래에 두었는데, 13.4절에는 그 내용이 없음 | 13.4절의 손상 항목에 그 문장을 더함 |
| 13.9절의 "반박된 것"이 13.7절의 문장을 "쓸 수 있는"으로 인용함(실제로는 "쓸 수 없는") | 두 절의 문장을 각각 그대로 인용 |

- **반박된 것**:
  - `-O`를 붙여 실행하는 래퍼를 `--python`으로 주면 등록된 명령이 최적화 실행용 캐시를 읽고 써서 `--status`의 새 문구가 틀린다는 지적: 설치 도우미가 등록하는 것은 Python 인터프리터이고, 실제 인터프리터에서는(`sys.flags`를 일부러 바꾸는 시작 설정을 빼면) 문구가 맞습니다. 래퍼에서는 실행 점검 뒤의 `없음` 줄도 이미 맞지 않아 문구를 고쳐도 그 설정을 바로잡지 못한다는 판정입니다. 탐침이 등록한 Python의 실제 캐시 이름을 알려 주게 하는 방법을 10절 8번 제안에 더했습니다.
  - 최적화 실행용 캐시만 있으면 `--status`가 `없음 (…)` 진단 대신 그 캐시만 보여 준다는 지적: 그 줄은 사실이고 README의 설명(훅 옆의 캐시 전부)과 맞으며, 그 진단은 설치 때 실행 점검 뒤의 줄에 나온다는 판정입니다. 제안된 표시 변경은 하지 않았습니다.
  - README와 보고서의 "훅을 등록한 Python"이 설치 도우미를 실행한 Python으로 읽힐 수 있다는 지적, 12절 3단계에 `--python`의 경우를 더하지 않았다는 지적(그 단계는 복사본을 갱신하므로 실행 점검이 새 캐시를 만듦), 10절 8번의 "드문 설정이라"가 새로 더한 경우까지 덮는다는 지적. 검증 에이전트의 권고대로 "훅에 등록된 Python", "자기를 실행한 Python과 같은 버전", "드문 경우라", "실행 점검 뒤에 같은 방식의 탐침으로"로 다듬었습니다.
- **수정 뒤 확인**: 테스트 302개(설치 42, 개수는 그대로)가 Python 3.13 · 3.12 · 3.14에서 통과하고, 설치 도우미의 변이 37개(이번에 넣은 4개 포함)가 모두 테스트에 걸립니다(13.3절). 설치 테스트를 `-B` · `PYTHONDONTWRITEBYTECODE` · 접두 폴더 · `PYTHONOPTIMIZE` · `-O`로 돌린 결과도 13.3절과 같습니다. 설치 도우미와 훅의 코드는 바뀌지 않아 lab은 다시 돌리지 않았습니다. `sim_replay.py` · `sim_fold.py`와 금지 표현 검사도 통과합니다.
