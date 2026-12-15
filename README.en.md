# ctx-index

English · [한국어](README.md)

**A Claude Code hook that lets the model find the original text of earlier requests and answers right after the conversation is compacted.**

## Measured results

| Measure | Result |
| --- | --- |
| Correct answers (A/B evaluation, 504 questions) | hook off 503 → hook on 504. **Accuracy stays the same** |
| Tool calls per question | **40–42% fewer** |
| Time per question | **44–46% less** |
| Lookup cost per question | **35–37% lower** (token usage priced at API rates) |
| Errors in real use | 2 Windows PCs, about 3 weeks, 4,119 hook calls (evaluation included): **0** |
| Compactions the hook missed | **0** of 179 (132 in real use, 47 in the evaluation) |
| Sessions that re-read turn files after a compaction | 7 of the 45 real sessions on PC 1 |

The A/B evaluation filled the same conversation up to an automatic compaction once with the hook off and once with it on, then asked about details of logs pasted before the compaction (Windows 11, Claude Code 2.1.332, `claude-opus-5-5`, 21 pairs). In all 21 pairs the hook-on side used fewer tool calls, less time and less money (sign test p ≤ 0.002). The evaluation covers one kind of conversation ("paste logs, get them acknowledged"), and **both the evaluation and the real use were Korean sessions** with the hook's Korean output; English mode (below) has not been measured yet. Conditions and limits are under [Effect](#effect).

In a long session, automatic compaction turns earlier conversation into a summary. When the summary drops a detail of a long task brief you pasted, or a number from an earlier answer, the model greps through the multi-megabyte session transcript (JSONL) or answers from memory. `ctx-index` saves each turn's request and final answer to a small file, and right after a compaction it adds an **index** of those files once. The model reads the index and opens only the turn files it needs.

- **Install it and you are done.** The hook records everything itself; neither the model nor you have anything to do.
- **Nothing goes into the context normally.** Only right after a compaction does an index of at most 6,000 characters go in.
- **It stays on your PC.** Python standard library only, no network; records go only to `~/.claude/ctx-index/`.
- **It never blocks your work.** Whatever goes wrong inside the hook, it logs the error and exits normally.

> **Current version 1.2.0** · about 3 weeks of real use on two Windows 11 PCs (1.0.0 and 1.1.0, 4,000+ hook calls, 0 errors) · Linux checked with the test suite and end-to-end runs of the real CLI · **not yet run on macOS.** The English mode added in 1.2.0 has not been used in a real session yet. Details are under [Verification](#verification).

## The index the model gets after a compaction

Real output of the hook in English mode after three turns (the directory path is shortened):

```text
Below is a list of the turns in this session. It is not a summary of their results and may be incomplete. If you need details, read the matching turn file in the directory below.
Directory: <home>/.claude/ctx-index/<session_id>/turns (3 turns)
Format: file size | request → answer
0001.md 19.2KB | [Goal] Analyze the retry logic of the payment module and check whethe… → The retry logic can send the same order to the gateway up to three times, because the gat…
0002.md 0.1KB | Run the tests too → Done. All 42 tests pass.
0003.md 10.7KB | Based on the analysis so far, write a step-by-step migration plan. It… → Start with a dual-write phase for the schema, then 2. backfill, 3. switch reads, 4. drop…
```

The index is not a summary but a list of which turns happened. The compaction summary stays as it is; the index only adds a way back to the original text next to it.

## Effect

### A/B evaluation

The same conversation was filled up to an automatic compaction in a session with the hook off (A) and one with it on (B), then the model was asked about details of logs pasted before the compaction ("At what time and with what value were evictions largest?", "How many ticket linked lines are there?"). Windows 11, Claude Code 2.1.332, `claude-opus-5-5`, 21 pairs, 504 questions. Figures are averages per question.

| Item | 1 compaction (10 pairs) A → B | 3 compactions (11 pairs) A → B |
| --- | --- | --- |
| Correct | 239 → 240 (of 240) | 264 → 264 (of 264) |
| Tool calls | 2.14 → 1.29 (40% fewer) | 2.37 → 1.38 (42% fewer) |
| Time | 22.3 s → 12.5 s (44% less) | 30.1 s → 16.4 s (46% less) |
| Lookup cost¹ | $0.101 → $0.066 (35% lower) | $0.109 → $0.068 (37% lower) |

¹ Token usage priced at API rates, minus the cache write of the first call that branching a session per question caused (the "adjusted cost" of the evaluation write-up). Not an actual bill.

- **Accuracy is the same.** Without the hook the model still finds the answer by digging through the session JSONL. The difference is how fast and with how few lookups. In all 21 pairs B used fewer tool calls, less time and less cost (sign test per run, p ≤ 0.002).
- **Without the hook the model writes its own search tools.** A used regexes and scripts to pick log lines out of the JSONL, and produced about twice B's output tokens. The only wrong answer of the 504 came from A's regex missing one line.
- **Limits:** one kind of conversation ("paste logs and get them acknowledged"), not real work mixed with tool results; one model and one CLI version; Korean sessions. Design, raw data and limits are in [`lab/ctxeval`](lab/ctxeval/README.md) (Korean).

### Real use

|  | PC 1 | PC 2 |
| --- | --- | --- |
| Period | 2026-11-26 – 12-10 | 2026-12-04 – 12-15 |
| Hook · Python | 1.0.0 (1.1.0 from 12-09) · 3.14 | 1.0.0 · 3.12 |
| Hook calls · errors | 3,584 (evaluation included) · 0 | 535 · 0 |
| Compactions (= index injections) | 83 in 45 real sessions, 47 in the evaluation | 49 in 15 sessions |
| Compactions the hook missed | none | none |
| Longest index | 3,673 chars | 5,439 chars |
| Hook processing time, median · max² | 5.5 ms · 264 ms | 12.8 ms · 121 ms |

² Processing time inside the hook, without the Python interpreter start-up. The real delay is longer by the start-up time.

- **It was used when earlier text was needed after a compaction.** 7 of the 45 real sessions on PC 1 re-read their own turn files after a compaction, mostly to see a long first request (a task brief) or an earlier answer again.
- **It cannot find what is not in a turn file.** 3 sessions compacted in the middle of a run of tool calls searched the JSONL; what they looked for was tool input or output, which turn files do not store.
- **Most sessions never looked back after a compaction.** In those, the index still takes up context once per compaction (at most 5,439 chars in the measurements above).

In short: when you need "that thing from earlier" again, it makes finding it faster and cheaper; when you don't, the cost is one index per compaction. The per-session analysis of the real use is in [the "real-use measurement" of `lab/ctxeval`](lab/ctxeval/README.md#실사용-측정-2026-11-30-12-0212-0712-10-재측정) (Korean).

## Installation

All you need is Python 3.8 or later (real use: 3.12 and 3.14) and Claude Code. There is no package to install.

```bash
git clone https://github.com/h102-log/ctx_index.git
cd ctx_index
python3 tools/install_hook.py --lang en --dry-run    # preview what changes (writes nothing)
python3 tools/install_hook.py --lang en              # install
```

On Windows, name the Python you use instead of `python3`, such as `py -3.12`. It applies to **Claude Code sessions started from then on**.

`--lang en` makes the index, the section names of turn files, the subagent pointer and the installer's messages English. Without it everything is Korean (the default). A later run without `--lang` keeps the language that is registered, and switching languages keeps reading the turn files already stored.

What the installer does:

- It **copies** the hook to `~/.claude/hooks/ctx_index.py` and registers the copy, so switching branches or moving the repository does not change the hook of running sessions.
- It **merges** the hook into `UserPromptSubmit`, `Stop` and `SessionStart` (matcher `compact`) in `~/.claude/settings.json`. Other hooks and settings stay as they are, a `settings.json.bak-<time>` backup is made before any change, and running it again does not register twice.
- It registers the interpreter by the **absolute path** of the Python that ran the installer (change it with `--python`). On Windows a bare `python` can resolve to the Microsoft Store stub.
- Before registering, it runs the command once against a temporary directory and checks that the turn file is written in the chosen language. If that fails, `settings.json` is left alone.

### Read permission rule (recommended)

Turn files are outside your project, so Claude Code asks for permission when the model reads one. Interactively you can allow it then, but headless runs (`-p`) and background or Workflow agents cannot ask and are denied. Add this rule to `~/.claude/settings.json` yourself (if `permissions.allow` exists, add one line to the array). The installer never touches permissions.

```json
{
  "permissions": {
    "allow": ["Read(~/.claude/ctx-index/**)"]
  }
}
```

### Check · update · remove

```bash
python3 tools/install_hook.py --status       # registration, output language, installed hook version, same as the repo's?
python3 tools/install_hook.py --uninstall    # unregister (records and the copy stay)
```

- **Update:** `git pull`, then run the installer again. Because a copy is installed, a new version applies only after that.
- **Install for one project only:** `--settings <project>/.claude/settings.json`
- **If the default form does not work:** run again with `--form powershell` or `--form bash` (Git Bash). These are fallbacks: the Windows test suite ran the hook through all three forms, but only the default form has been registered in a real Claude Code session.
- Uninstalling does not delete `~/.claude/hooks/ctx_index.py` or the records in `~/.claude/ctx-index/`. Delete them yourself if you no longer need them.

## Usage

There is nothing to do after installing. Use Claude Code as usual: turns are recorded, and right after a manual (`/compact`) or automatic compaction the index goes in once.

To check it the first time, send two or three prompts, run `/compact`, then ask "Find my first request in the turn files and show it verbatim". If the model reads `…/turns/0001.md` to answer, it works.

- **Where records go:** `~/.claude/ctx-index/<session id>/turns/`. The last index injected is in `index.md` in the same directory.
- **Checking for problems:** see whether an `errors.jsonl` appeared (in the session directory and directly under `~/.claude/ctx-index/`).
- **Marks in the index:** `(in progress)` is a turn still running at an automatic compaction, `(no answer/interrupted)` a turn that ended without an answer (Esc and the like), `(request not recorded)` a turn whose request is unknown.

## What is stored

- **Turn files hold the full request and the final answer in plain text.** Tokens or passwords pasted into a prompt stay there too.
- **Nothing is deleted automatically.** Delete session directories you no longer need yourself.
- **Tool input and output, text in the middle of an answer and pasted images are not stored.** An image leaves only a placeholder such as `[Image #1]`.
- `events.jsonl` is a diagnostic log with one line per hook call: event name, result, sizes and processing time, never prompt or answer text. To turn it off, set `EVENT_LOG = True` to `False` in the installed hook file.

```text
~/.claude/ctx-index/<session_id>/
├── turns/0001.md …       one file per turn: full request + original final answer
├── meta.json             turn numbers, times, states, previews, sizes
├── compactions.jsonl     last turn number and time at each compaction
├── index.md              the last index injected (for debugging)
├── agents/agent-<id>.md  the first instruction of a compacted subagent (only when that happened)
├── events.jsonl          diagnostic log of hook calls (no content)
└── errors.jsonl          exceptions inside the hook (only when there were any)
```

The path depends only on the session ID, so records stay in one place across branch switches, compactions, `--resume` and `--continue`. `/clear` and `--fork-session` get a new session ID, so the index starts over.

A turn file in English mode looks like this. A request typed while the model was working, and an answer that continues, are appended to the same file.

```text
<!-- ctx-index | turn 0002 | session <session_id> | prompt <prompt_id> -->

## ◇ Request · 2026-12-15T21:49:49+09:00 · 17B

Run the tests too

## ◇ Answer · 2026-12-15T21:49:49+09:00 · 24B

Done. All 42 tests pass.
```

## How it works

| When | Hook event | What it does |
| --- | --- | --- |
| A request is sent | `UserPromptSubmit` | opens a new turn and saves the full request to its turn file |
| A response ends | `Stop` | appends the original final answer to the same turn file |
| Right after a compaction | `SessionStart` (`compact`) | builds the turn index and injects it as `additionalContext` |
| Right after a subagent's compaction | the same `SessionStart`, with `agent_id` in its input | saves the instruction that agent first received to a file and injects one line with its path into that agent only (1.1.0) |

- **Turns are matched by `prompt_id`.** In the real CLI, `UserPromptSubmit` and `Stop` do not alternate one to one (input typed during work, bash mode, Esc, another Stop hook blocking, …). So answers are attached to their turn by `prompt_id`, not by order, and a turn that started without `UserPromptSubmit` gets its request back from the session transcript.
- **The index folds only when it overflows.** It is always 6,000 characters or less. When it would be longer it shrinks step by step: fold the newest turns since the previous compaction into one line, as many as needed → halve the preview length → fold small turns under 500 bytes, smallest first → fold further from the newest back. Folded runs keep their files and leave their range and size in the index. None of the 179 injections in real use and the evaluation (130 on PC 1, 49 on PC 2) was folded.
- **Subagents (1.1.0):** requests and answers of Agent tool, fork and Workflow agents are not recorded. But when a subagent itself is compacted, the hook takes the task instruction that agent first received from its transcript, saves it once to `agents/agent-<id>.md`, and gives only that agent one line (about 300 characters) with the path, size and a preview. It targets a real case where a compacted Workflow agent dug through megabytes of its own transcript to find its first instruction again. The main session's index and records do not change.

### Safety

- **Nothing is injected outside a compaction.** The handling of `UserPromptSubmit` and `Stop` is built so that it cannot write anything to standard output.
- **Always exit 0.** Whatever the input or exception, the hook logs to `errors.jsonl` and exits normally.
- **A missing hook file never blocks your prompt.** Registered as `python <hook>`, a missing file exits with status 2, and Claude Code treats status 2 from a `UserPromptSubmit` hook as "block the prompt". So the hook is registered as `python -I -c <launcher> <hook>`, which turns the same situation into an ordinary error (status 1). `-I` keeps files such as a `json.py` in the working directory from shadowing the standard library.
- **No compiling on every call (1.1.0).** The launcher loads the hook with `importlib` so the bytecode is cached in `__pycache__` next to the hook. If the cache cannot be used, the hook is compiled as before and behaves the same.
- **Per-session locking and atomic replacement** keep concurrent hook calls from corrupting the records. A damaged `meta.json` is rebuilt from the turn files.

## Verification

| Target | Status |
| --- | --- |
| Windows 11 | real use on 2 PCs (Python 3.12 and 3.14, table above). On 2026-12-15 the full test suite passed on PC 2's Python 3.12 (2 POSIX-only tests and 1 symlink test skipped), including the checks that run the hook through all three registered forms (default, PowerShell, Git Bash) and the bytecode-cache checks |
| Linux | test suite, end-to-end runs of the real Claude Code CLI (2.1.332, 2.1.337) driven by a local mock API |
| macOS | **not verified** |
| Claude Code versions | hook input schema measured on 2.1.332, the subagent path on 2.1.337. Real use on PC 2 ran 2.1.336 – 2.1.347 (on 2.1.346 the injection was confirmed in the session transcript) |
| Subagent instruction pointer (1.1.0) | the pointer went in at 6 agent compactions in real use; 1 agent read the instruction file afterwards. Small sample |
| English mode (1.2.0) | only the test suite (Windows PC 2) and installer runs against temporary settings files (the self-test passed in all three forms). **Not yet used in a real Claude Code session**, and its effect has not been measured in English sessions |
| One hook run (process start-up included) | median with the registered form: Linux 26–30 ms, Windows (PC 2) 125 ms. The earlier launcher without bytecode cache: Linux 39–43 ms, Windows 143 ms |

If a new CLI version changes the hook input, every path the hook is not sure about is treated as "not found" and nothing is injected. The evidence per version and every unverified item are in [report ④ §4–5](docs/phase4-report.md#4-검증-방법과-결과), [report ⑤ §7, §9, §13](docs/phase5-report.md#9-미검증-항목) and [report ⑥](docs/phase6-report.md) (Korean).

## Known limits

- **Only requests and final answers are stored.** Content lost to a compaction in the middle of a long turn, such as tool input and output or a design drafted mid-answer, cannot be recovered (seen in real use).
- **Without the read permission rule** the model asks for permission every time it reads a turn file, and headless runs and background agents are denied.
- **The effect was measured in Korean sessions only.** English mode (`--lang en`) changes only the wording; whether English conversations get the same effect has not been measured yet.
- **The index takes up context at every compaction** (at most 6,000 characters, 5,439 at most in real use).
- **On Windows a hook run takes a little over 0.1 s** (median 125 ms on PC 2 including process start-up). It runs once when you send a request and once when an answer ends, and most of it is Python start-up.
- For subagents only the first instruction is stored, not intermediate results the agent produced.
- The session transcript JSONL is an undocumented format, so it is read only when an answer is missing from the hook input and to recover the request of a turn that started without `UserPromptSubmit`.
- If nothing under the storage path is writable, there is nowhere to log the error either, and the hook ends silently.

The full lists are in [report ④ §5](docs/phase4-report.md#5-별도-표기-항목) and [report ⑤ §8](docs/phase5-report.md#8-한계) (Korean).

## Measure the effect on your PC

After a week or two you can count how often the model actually looked up turn files. It is read-only.

```bash
python3 tools/ctx_index_measure.py --days 14 --lang en --out ctx-index-report.txt
```

It counts references to turn files, agent instruction files and session JSONL in every tool call input of the session transcripts under `~/.claude/projects` (subagent transcripts in their own column), and summarises compactions, injections, folding stages, errors and processing times from the hook's records. If `compactions (hook)` and `compactions (CLI)` differ in the per-session table, the hook missed a compaction. Options: `--since`, `--until`, `--session`, `--exclude`, `--json` (on Windows, use `--out` instead of `>` to save as UTF-8).

## Development

No build, no dependencies. The tests use the standard library's `unittest` and never touch the real home directory.

```bash
python3 -m unittest discover -s tests       # the full suite: about 1.5 min on Linux, about 4.5 min on Windows
python3 tests/bench_hook.py                 # time of one hook run (not a test)
python3 lab/proto/sim_replay.py -q          # 37 replay checks of real hook input against the prototype
```

On a Korean Windows console (cp949) `sim_replay.py` stops while printing; run it in UTF-8 mode, e.g. `py -3.12 -X utf8 lab/proto/sim_replay.py -q`.

To feed events to the hook by hand, point `CTX_INDEX_DIR` at a temporary directory; otherwise it writes to the real `~/.claude/ctx-index/`. Arguments after the hook path choose the language.

```bash
export CTX_INDEX_DIR="$(mktemp -d)"
echo '{"hook_event_name":"UserPromptSubmit","session_id":"demo","prompt_id":"p1","prompt":"question"}' | python3 hooks/ctx_index.py --lang=en
echo '{"hook_event_name":"Stop","session_id":"demo","prompt_id":"p1","last_assistant_message":"answer"}' | python3 hooks/ctx_index.py --lang=en
echo '{"hook_event_name":"SessionStart","session_id":"demo","source":"compact"}' | python3 hooks/ctx_index.py --lang=en
```

| Path | Contents |
| --- | --- |
| [`hooks/ctx_index.py`](hooks/ctx_index.py) | the hook (one file, standard library only) |
| [`tools/install_hook.py`](tools/install_hook.py) | installer — merged registration, backup, status, removal |
| [`tools/ctx_index_measure.py`](tools/ctx_index_measure.py) | real-use measurement script |
| `tests/` | test suite and real hook input captured from Claude Code 2.1.332 |
| [`docs/`](docs/) | design and results reports ③–⑥ (Korean) |
| [`lab/`](lab/README.md) | design verification material — prototype, hook input captured from the real CLI, capture tools (Korean) |
| [`lab/ctxeval/`](lab/ctxeval/README.md) | records of the A/B evaluation and the real-use measurement on Windows (Korean) |
| [`CLAUDE.md`](CLAUDE.md) | guidance for Claude Code working in this repository (invariants, architecture; Korean) |

The hook input format is based not on guesses but on input captured by running the real CLI in isolation against a local mock API. The capture and end-to-end procedures are in [`lab/README.md`](lab/README.md) (Linux/macOS only, Korean).

## License

[MIT](LICENSE)
