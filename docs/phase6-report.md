# ⑥ 보고: 영어 모드 (훅 1.2.0)

> **상태**: 승인된 범위(영어 모드, 영어 고정 문구 두 개, 영어 README, PR)를 모두 구현했습니다. 한국어가 기본값이고 한국어 출력은 바이트 단위로 이전과 같습니다. 영어 모드를 실제 Claude Code 세션에 등록해 써 보지는 않았습니다(6절).
> **기준**: 2026-12-15, Windows 11(PC 2) · Python 3.12.10, 훅 버전 1.2.0. 이번 작업에서는 Linux · macOS에서 아무것도 실행하지 않았습니다.
> **앞 단계**: 과제 명세와 승인된 역제안은 [③ 보고서](phase3-report.md), 1.0.0 구현은 [④ 보고서](phase4-report.md), 1.1.0 개선은 [⑤ 보고서](phase5-report.md)에 있습니다.

## 0. 요약

- **출발점**: 공개를 준비하면서 영어권에도 알리자는 이야기가 나왔습니다. 그런데 사용자가 보게 되는 출력(목차, 턴 파일의 섹션 이름, 설치 도우미 · 측정 스크립트 메시지)이 모두 한국어였고, 영어 대화에 한국어 목차가 끼어들면 첫인상이 나쁠 것으로 보았습니다.
- **바꾼 것**: 등록 명령의 훅 경로 뒤에 `--lang=en` 인자를 붙이면 훅이 목차, 새로 쓰는 턴 파일의 섹션 이름, 서브에이전트 안내를 영어로 씁니다. 설치 도우미는 `--lang {ko,en}`으로 그 인자를 넣거나 빼고, 메시지도 그 언어로 냅니다. 측정 스크립트는 `--lang en`으로 영어 보고서를 냅니다.
- **바꾸지 않은 것**: 인자가 없거나 모르는 값이면 한국어이고, 한국어 출력과 한국어 등록 명령은 1.1.0과 같습니다. 저장 위치, 파일 구조, 파일 머리줄, 접기 규칙, 6,000자 상한은 그대로입니다. lab 프로토타입과 캡처도 그대로입니다.
- **언어를 바꿔도 이어집니다**: 훅은 두 언어의 섹션 이름을 모두 읽습니다. 그래서 등록 언어를 바꿔도 이미 쌓인 턴 파일과 에이전트 지시 파일을 그대로 읽고, `meta.json`도 두 언어가 섞인 턴 파일들에서 다시 만듭니다.
- **README**: 사용자 요청에 따라 한국어 README 맨 위에 실제로 잰 결과 표를 두었고, 같은 구성의 `README.en.md`를 만들었습니다. 두 README 모두 "효과는 한국어 세션에서만 쟀다"고 밝힙니다.
- **검증**: 테스트 324개(훅 227 · 측정 48 · 설치 49)가 Windows PC 2의 Python 3.12에서 통과합니다(건너뜀 3개). 그 가운데 영어 모드 테스트는 22개입니다. lab 재생 시뮬레이션과 금지 표현 검사도 통과합니다(5절).

## 1. 승인 내역

### 1.1 요청과 답변 (2026-12-15, 원문)

| 순서 | 내용 |
|---|---|
| 사용자 요청 | "영어버전도 만들어서 영어권에도 작성하는게 좋지 않을까?" |
| 제안 | 영어 README만 붙여 올리기보다 영어 모드(1.2.0)를 먼저 넣자고 제안했습니다. 설치할 때 `--lang en`을 주면 목차 · 턴 파일 · 설치 도우미 · 측정 보고서가 영어로 나오고, 기본값은 한국어이며 한국어 출력은 바이트 단위로 그대로 두고, 영어 모드의 훅이 한국어로 저장된 기존 턴 파일도 읽게 한다는 내용입니다. 이것이 불변식 8(고정 머리말)을 바꾸는 일이므로 영어 고정 문구 두 개(2절)의 승인을 함께 요청했습니다. |
| 질문 | "영어 모드(1.2.0)를 위 번역 문구로 구현하고, 이어서 `README.en.md`까지 만들어 PR로 올릴까요?" |
| 답변 | "ㅇㅇ" |
| 작업 중 추가 요청 | "readme에 실제로 테스트한 결과를 눈에띄게 박아두는게 좋지 않음? 그게 제일 중요하지 않을까?" |

추가 요청은 같은 PR에 넣기로 하고, 한국어 README와 영어 README 모두 소개 바로 밑에 결과 표를 두었습니다.

### 1.2 제안에서 정한 것

제안은 "설치할 때 `--lang en`"까지만 정했습니다. 언어를 훅에 전하는 방법, 언어를 바꿨을 때의 동작, 설치 도우미의 실행 점검 범위는 이번에 정했고 3절에 근거를 적었습니다. 동작 범위는 제안을 넘지 않습니다.

## 2. 영어 고정 문구 (불변식 8의 변경)

한국어 고정 문구 두 개(`HEADER`, `AGENT_HEADER`)는 바꾸지 않았습니다. 영어 모드에서만 아래 두 문구를 씁니다. 원문은 제안에 적은 번역 초안 그대로이며, 테스트가 이 문서에서 두 문구를 찾고 sha256을 고정합니다(`EnglishMode.test_e_english_fixed_texts_are_pinned_and_quoted_in_the_report`).

- **영어 고정 머리말**: "Below is a list of the turns in this session. It is not a summary of their results and may be incomplete. If you need details, read the matching turn file in the directory below."
- **영어 에이전트 고정 문구**: "The file below holds only the original text of the task instructions this agent first received. If you need details of the instructions that the compaction summary lacks, read this file before the full transcript."

`CLAUDE.md`에는 이 원문을 적지 않습니다. lab의 CLI가 그 문서를 모든 요청에 싣기 때문입니다(⑤ 보고서와 같은 이유).

## 3. 설계

### 3.1 언어를 훅에 전하는 방법

등록 명령의 훅 경로 바로 뒤에 인자 하나(`--lang=en`)를 붙입니다. 실행기는 `sys.argv[1]`만 훅 경로로 쓰므로 그 뒤의 인자는 훅의 `sys.argv`로 그대로 넘어갑니다. `main()`이 `lang_from_argv()`로 첫 `--lang=<코드>`를 읽어 `handle(payload, lang)`으로 넘기고, `handle()`이 `info["lang"]`에 넣어 각 핸들러가 씁니다.

- **인자로 한 이유**: 등록 명령이 곧 설정이라 `settings.json`만 보면 언어가 보이고, 설치 도우미가 기존 등록에서 언어를 읽어 유지할 수 있습니다. 훅이 따로 설정 파일을 읽지 않으므로 호출마다 드는 시간도 늘지 않습니다. 환경 변수는 `settings.json`의 `env`로 넣어야 해서 Claude Code의 다른 훅과 도구에도 퍼지므로 쓰지 않았습니다.
- **값**: `en`과 `ko`만 알아듣고 대소문자는 가리지 않습니다. 인자가 없거나 모르는 값(`--lang=fr`, `--lang en`처럼 등호가 없는 형태)이면 한국어입니다. 훅은 어떤 인자로도 실패하지 않습니다(불변식 6).
- **한국어 등록 명령**: `--lang=ko`도 붙이지 않습니다. 그래서 한국어로 설치한 `settings.json`은 1.1.0이 쓴 것과 같습니다.

### 3.2 영어로 바뀌는 것

| 위치 | 한국어(그대로) | 영어 모드 |
|---|---|---|
| 목차 머리말 | `HEADER` | `HEADER_EN`(2절) |
| 디렉터리 줄 | `디렉터리: <경로> (턴 N개)` | `Directory: <경로> (N turns)`, 한 턴이면 `(1 turn)` |
| 형식 줄 | `형식: 파일 크기 \| 요청 → 답변`(+ 접힘 안내) | `Format: file size \| request → answer`(+ `'folded' marks runs whose previews are left out; the files are still there`) |
| 접힌 줄 | `(접힘)`, `(N턴 접힘)` | `(folded)`, `(N turns folded)` |
| 상태 표시 | `(답변 없음/중단)`, `(진행 중)`, `(요청 미기록)`, `(빈 요청)`, `(텍스트 없음)` | `(no answer/interrupted)`, `(in progress)`, `(request not recorded)`, `(empty request)`, `(no text)` |
| 작업 알림 미리보기 | `[작업 알림] …` | `[task notification] …` |
| 턴 파일의 섹션 이름 | `요청`, `요청 (트랜스크립트에서 복원)`, `추가 요청 (작업 중 입력)`, `답변`, `답변 (이어짐 N)` | `Request`, `Request (recovered from the transcript)`, `Additional request (typed during work)`, `Answer`, `Answer (continued N)` |
| 에이전트 안내 | `AGENT_HEADER` + `파일: <경로> (<크기>) \| <미리보기>` | `AGENT_HEADER_EN` + `File: <경로> (<크기>) \| <미리보기>` |
| 에이전트 지시 파일의 섹션 이름 | `요청` | `Request` |
| `events.jsonl` | (키 없음) | `"lang": "en"` |

문구는 모두 훅의 `TEXTS` 표 한곳에 있고, `text_of(lang, key)`로 꺼냅니다. 두 언어의 키 집합과 서식 자리(`%s`, `%d`, `%04d`)가 같은지 테스트가 확인합니다. 줄 바꿈 위치와 접기 계산은 언어와 무관하며, 상한 6,000 UTF-16 단위 검사도 그대로 적용됩니다(영어 문구는 한국어보다 길지만 상한 안에서 접기가 먼저 일어납니다).

### 3.3 바뀌지 않는 것

- 저장 경로, 파일 이름, 파일 머리줄(`<!-- ctx-index | turn … -->`, `<!-- ctx-index | agent … -->`), 섹션 머리말의 형식(`## ◇ <이름> · <시각> · <바이트>B`), 원문 저장 방식.
- `meta.json`의 구조. 미리보기는 원문에서 만들므로 언어와 무관하지만, 작업 알림 미리보기의 표시만은 그 턴을 기록할 때의 언어로 저장됩니다(언어를 바꾼 뒤에도 앞선 턴은 앞 언어의 표시를 유지).
- 접기 단계와 수치, A3, 압축 경계 기록, 모델 쓰기 금지, 압축 시점 외 주입 금지.

### 3.4 두 언어를 함께 읽기

`parse_turn_file()`은 두 언어의 섹션 이름을 모두 알아보고, 항상 한국어 정식 이름(`요청`, `추가 요청`, `답변`)으로 돌려줍니다. 그래서 그 결과를 쓰는 곳(`meta.json` 재구성, `reconcile()`)은 바뀌지 않았습니다. 에이전트 지시 파일의 엄격 검사(`agent_sections`)는 섹션 이름으로 `요청`과 `Request`만 받습니다. 한 턴이 진행되는 동안 등록 언어가 바뀌면 한 파일 안에 두 언어의 섹션이 섞일 수 있고, 이것도 그대로 읽습니다.

### 3.5 설치 도우미

- `--lang {ko,en}`. 주지 않으면 기존 ctx-index 등록의 언어를 따르고, 등록이 없으면 한국어입니다. 그래서 업데이트할 때 `--lang`을 빼도 영어 등록이 한국어로 돌아가지 않습니다. 설치 · 상태 · 제거 메시지도 같은 규칙의 언어로 냅니다.
- 등록 명령: exec 형식은 `args` 끝에, bash · PowerShell 형식은 명령 문자열 끝에 `--lang=en`을 붙입니다. 이 글자들은 두 셸의 인용에서 바뀌지 않습니다. 등록을 알아보는 정규식(`hook_paths`)은 경로 뒤의 `--lang=<코드>`를 허용합니다.
- 실행 점검(`self_test`): 기존 검사(종료 코드 0, stdout 0바이트, 턴 파일에 원문 저장)에 더해, 턴 파일의 첫 섹션 이름이 고른 언어인지 확인합니다. 인자가 훅에 닿지 않았거나 1.2.0 이전 훅을 `--lang en`으로 등록하려 하면 실패하고 설정을 바꾸지 않습니다.
- `--status`는 등록된 출력 언어를 한 줄로 보여 줍니다.
- 기존 테스트가 쓰는 한국어 상수(`CACHE_STATES`, `WHY_NO_CACHE` 등)는 그대로 두고 영어판(`*_EN`)을 따로 두었습니다.

### 3.6 측정 스크립트

`--lang en`이면 텍스트 보고서를 영어로 냅니다. 한국어 문자열을 `T()`로 감싸고 영어 번역 표 `EN`에서 찾습니다. 기본은 한국어이고 한국어 보고서는 바이트 단위로 같습니다. JSON 출력(`--json`)은 언어와 무관합니다.

## 4. 명세 항목과 확인 방법

| 항목 | 확인하는 테스트 |
|---|---|
| 영어 고정 문구 두 개가 이 보고서의 원문과 같고 sha256이 고정됨, 두 언어의 문구 표가 같은 키 · 서식 자리를 가짐 | `EnglishMode.test_e_english_fixed_texts_are_pinned_and_quoted_in_the_report` |
| `--lang=` 인자 해석(대소문자, 모르는 값, 등호 없는 형태) | `EnglishMode.test_e_language_argument` |
| 영어 목차의 모양(머리말 · 디렉터리 · 형식 줄 · 턴 줄) | `EnglishMode.test_e_index_shape` |
| 한 턴, 상태 표시, 작업 알림, 요청 미기록 | `EnglishMode.test_e_one_turn_and_the_status_marks` |
| 영어 접힘 표시와 6,000 UTF-16 상한(무작위 300세션) | `EnglishMode.test_e_folding_marks_and_the_cap` |
| 한국어 출력이 이전과 같음(기본값 · `ko` · 모르는 값이 같은 바이트, 한국어 기록에는 `lang` 키 없음) | `EnglishMode.test_e_korean_output_is_what_it_was`, 그리고 기존 `PrototypeParity` · `LabReplay` 전체 |
| 영어 턴 파일의 섹션 이름(추가 요청, 이어진 답변 포함)과 파서가 돌려주는 한국어 정식 이름 | `EnglishMode.test_e_turn_file_sections` |
| 트랜스크립트에서 복원한 요청의 섹션 이름 | `EnglishMode.test_e_request_recovered_from_the_transcript` |
| 언어가 섞인 세션의 목차와 `meta.json` 재구성(두 언어 모두) | `EnglishMode.test_e_a_session_that_switched_language_reads_back_in_both` |
| 본문에 영어 · 한국어 섹션 머리말처럼 보이는 줄이 있어도 나누지 않음 | `EnglishMode.test_e_a_quoted_section_head_in_the_body_does_not_split_it` |
| 별도 프로세스에서 `--lang=en`: `UserPromptSubmit` · `Stop` stdout 0바이트, `SessionStart`는 ASCII 이스케이프 JSON과 영어 머리말 | `EnglishMode.test_e_prompt_and_stop_print_nothing_from_the_command_line` |
| 영어 에이전트 안내와 지시 파일, 메인 상태를 건드리지 않음 | `EnglishMode.test_e_agent_pointer_and_file` |
| 한 언어로 만든 에이전트 지시 파일을 다른 언어에서 재사용 | `EnglishMode.test_e_agent_files_are_reused_across_languages` |
| 설치 도우미 `--lang en`: 등록 명령, 영어 메시지, `--status` | `EnglishOption.test_i_lang_en_registers_the_argument_after_the_hook_path` |
| `--lang` 없이 다시 실행하면 언어 유지, `--lang ko`로 되돌리면 1.1.0과 같은 등록 | `EnglishOption.test_i_a_run_without_lang_keeps_the_registered_language` |
| 세 형식의 등록 명령과 등록 인식 | `EnglishOption.test_i_entries_per_form` |
| 영어로 등록한 명령을 Claude Code처럼 실행(exec · bash · PowerShell) | `EnglishOption.test_i_registered_english_command_*` |
| 언어를 모르는 훅을 영어로 등록하려 하면 실행 점검이 실패하고 설정을 바꾸지 않음 | `EnglishOption.test_i_self_test_fails_when_the_hook_ignores_the_language` |
| 측정 스크립트의 영어 보고서(한국어가 남지 않음, 한국어 보고서는 그대로) | `AgentRecords.test_c_english_report` |
| 보고서의 모든 한국어 문자열에 영어가 있고, 서식 자리가 같음, CLI `--lang en` | `AgentRecords.test_c_every_report_string_has_its_english` |

## 5. 검증 방법과 결과

- **테스트 스위트**: Windows 11(PC 2), Python 3.12.10에서 `py -3.12 -m unittest discover -s tests` — 324개 통과, 건너뜀 3개(POSIX 전용 2개, 심볼릭 링크 1개). 1.1.0의 302개에 영어 모드 22개를 더했습니다.
- **lab 재생 시뮬레이션**: `py -3.12 -X utf8 lab/proto/sim_replay.py -q` — 검사 37개 통과. 프로토타입은 바꾸지 않았습니다.
- **설치 도우미 수동 실행**: 임시 `settings.json`을 대상으로 `--lang en`을 exec · bash · PowerShell 세 형식으로 설치해 세 형식 모두 영어 실행 점검이 통과했고, `--lang` 없이 다시 실행하면 "Nothing changed.", `--lang ko`로 되돌리면 등록이 갱신되고 한국어 메시지가 나왔습니다.
- **측정 스크립트 수동 실행**: 이 PC의 실제 기록을 대상으로 `--lang en` 보고서를 읽기 전용으로 만들어 한국어가 든 줄이 없음을 확인했습니다(세션 ID 같은 자료 값만 있음).
- **금지 표현 검사**: CLAUDE.md의 명령으로 저장소 전체를 검사해 통과했습니다. 커밋 메시지와 PR 본문도 같은 검사를 거칩니다.

## 6. 미검증 항목

- **실제 Claude Code 세션의 영어 모드**: 영어로 등록한 명령을 실제 CLI가 실행해 압축 뒤 영어 목차가 모델에게 들어가는 것은 확인하지 않았습니다. 설치 도우미 테스트는 등록된 명령을 Claude Code와 같은 방식(`command_line`)으로 실행해 본 것입니다. exec 형식에서 `args`에 인자 하나가 늘어나는 것은 1.1.0의 등록과 같은 구조라 영향이 없을 것으로 보지만 실측하지 않았습니다.
- **영어 세션에서의 효과**: A/B 평가와 실사용 측정은 모두 한국어 대화와 한국어 목차였습니다. 영어 대화에서 모델이 영어 목차를 보고 턴 파일을 같은 빈도로 찾아 읽는지는 재지 않았습니다.
- **Linux · macOS**: 이번 작업에서는 실행하지 않았습니다. 테스트는 표준 라이브러리만 쓰고 POSIX 전용 검사는 건너뛰도록 표시하는 기존 방식을 따랐습니다.
- **이슈 양식**: 한국어 · 영어 병기로 바꾼 두 양식이 GitHub에서 제대로 보이는지는 확인하지 않았습니다(이 PC에 YAML 검사 도구가 없고, 구조는 이전 양식과 같습니다).

## 7. 구현하지 않고 남긴 것

- **대화 언어 자동 감지**: 요청의 언어를 보고 목차 언어를 고르는 방식은 넣지 않았습니다. 한 세션 안에서 목차 언어가 바뀌면 모델에게 혼란을 줄 수 있고, 승인된 범위는 설치할 때 고르는 방식이었습니다.
- **기존 턴 파일의 언어 변환**: 이미 쌓인 턴 파일은 그대로 둡니다. 두 언어를 모두 읽으므로 변환할 필요가 없고, 원문 무손실 원칙(불변식 5)에도 맞습니다.
- **lab 문서와 설계 보고서의 영어판**: `docs/`와 `lab/`은 한국어로 둡니다. 영어 README에서 그 문서들을 가리킬 때 "(Korean)"이라고 표시했습니다.
