#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ctx-index usage measurement - how often the model went back to the stored turns.

    python tools/ctx_index_measure.py                 everything under ~/.claude
    python tools/ctx_index_measure.py --days 14       tool calls of the last 14 days only
    python tools/ctx_index_measure.py --json          machine-readable
    python tools/ctx_index_measure.py --out report.txt   write the report as UTF-8 (use this on Windows
                                                          instead of redirecting with ">")
    python tools/ctx_index_measure.py --exclude "lab-*"  leave out directories named like this (quote
                                                          the pattern in bash; repeatable)

What is counted. Every tool call (a `tool_use` block of an assistant entry) in the session
transcripts under ~/.claude/projects is examined: Read, Grep, Glob, Bash, PowerShell, Agent,
MCP tools - any tool. All string values of the call's input are searched, with "/" and "\\"
both accepted as path separators (also doubled, as in shell-escaped Windows paths). One tool
call counts once per category, however many paths it names:

  turns        the input names a path under a `ctx-index` directory and a `turns` path
               segment, e.g. Read ...\\ctx-index\\<session>\\turns\\0003.md, Grep with
               path=.../ctx-index/<session> and glob=turns/*.md, or a shell command doing
               `cd .../ctx-index/<session> && cat turns/0003.md`. Also counted: a recursive or
               bare *.md wildcard next to a ctx-index path (Grep glob=**/*.md, rg -g "*.md",
               --include=*.md, -Filter *.md; not <dir>/*.md, which is index.md there), and a Grep
               whose path is the ctx-index directory or a session directory right under it with
               no glob or type. Calls counted by these two rules alone are shown on their own line.
  transcript   the input names `.claude/projects` and a `.jsonl` file, e.g. grep ... over
               ~/.claude/projects/<project>/*.jsonl (raw transcripts, the expensive way)
  ctx_other    a `ctx-index` path that is neither turns nor agents (meta.json, index.md, ...);
               informational
  agents       a `ctx-index` path with an `agents` segment: the first-instruction files the hook
               keeps for compacted subagents (ctx-index/<session>/agents/agent-<id>.md). Agent
               definitions under ~/.claude/agents, AGENTS.md and subagents/ do not count

Tool results, prompts and the injected index itself are not tool calls and are not counted.

Which files are read. Under a directory, each *.jsonl file is placed by its path, looked at
from the scanned directory's own name on (an ancestor named "subagents" changes nothing):
<session>/subagents/agent-*.jsonl is a subagent transcript, so is one under
<session>/subagents/workflows/<run>/ (a Workflow agent) or deeper; any other JSONL in a folder
under <session>/subagents/ (journal.jsonl of a Workflow run, ...) is not a transcript and is
only counted; everything else is a main transcript. A file named on the command line is read
as given (agent-*.jsonl under subagents/ as a subagent transcript, any other .jsonl as a main
one; a file that is not .jsonl is not read). Limit: when the subagents folder of a session is
itself the directory scanned, the files in it are read as main transcripts.

Subagent transcripts (and entries marked isSidechain) are counted too, in a column of their
own and attributed to the parent session: the main model may delegate the lookup, and that is
still a use of the index. --no-subagents leaves them out. Their compaction boundaries are the
agents' own compactions: they are counted in section [5], not in a main session's
"compaction (CLI)" column. A tool call or a compaction boundary that appears in several files
(a forked session copies its history) is counted once, by its tool_use id or uuid.

For file-writing tools (Write, Edit, MultiEdit, NotebookEdit) a path that appears only in
the text being written is reported as "<tool>(text)": that is editing a document which
mentions the path, not a lookup. A write whose target is under ctx-index is listed as a
warning, because the model is never supposed to write there.

The second half of the report comes from the hook's own files under ~/.claude/ctx-index:
turns, compactions, injections, fold stages, errors, the hook's processing time (also per
action), the calls slower than 100 ms with where their time went ("ph", hook 1.1.0 and later),
and the agents' own compactions (section [5]). A session directory holding only agents/
counts as a session there too.

--since and --until take YYYY-MM-DD, or YYYY-MM-DDTHH:MM[:SS[.ffffff]] with an optional Z or
+HH:MM; without a zone the time is local, and a date alone means 00:00 of that day.
--exclude PATTERN leaves out every directory whose name matches (fnmatch, case-insensitive),
the scanned directory itself included; the sessions of the main transcripts found in them are
left out of the hook records too, unless they were also read from somewhere else.

Standard library only; read-only (it never modifies transcripts or the index).
"""
import argparse
import datetime
import fnmatch
import json
import os
import re
import sys

# ----------------------------------------------------------------------------- matching
_CTX = re.compile(r"[\\/]ctx-index(?![\w.-])|(?<![\w.-])ctx-index[\\/]", re.I)
_TURNS = re.compile(r"(?<![\w.-])turns[\\/]|[\\/]turns(?![\w-])", re.I)
_TURN_FILE = re.compile(r"(?:^|[\\/\s\"'`=(,;:])(\d{4,})\.md(?![\w-])")
_PROJECTS = re.compile(r"\.claude[\\/]+projects(?![\w-])", re.I)
_JSONL = re.compile(r"\.jsonl(?!\w)", re.I)
_AGENTS = re.compile(r"(?<![\w.-])agents[\\/]|[\\/]agents(?![\w.-])", re.I)
_USER_AGENTS = re.compile(r"\.claude[\\/]+agents(?![\w.-])", re.I)      # ~/.claude/agents: agent definitions
# a recursive (**/...*.md) or bare (*.md as a filter argument) wildcard; <dir>/*.md is not one of them
_MD_WILD = re.compile(r"\*\*[\\/]+(?:[^\\/\s\"'`]+[\\/]+)*\*\.md(?![\w-])"
                      r"|(?:^|(?<=[\s\"'`=,;:({\[]))\\?\*\.md(?![\w-])", re.I)
_CTX_DIR_END = re.compile(r"(?:^|[\\/])ctx-index(?:[\\/]+[^\\/.]+)?[\\/]*$", re.I)    # ctx-index or ctx-index/<session>
_SUB_AREA = re.compile(r"^(?:.*/)?([^/]+)/subagents/((?:[^/]+/)+)?([^/]+)$", re.I | re.S)
_AGENT_JSONL = re.compile(r"agent-.+\.jsonl", re.I | re.S)
_AGENT_MD = re.compile(r"agent-[0-9A-Za-z_-]{1,128}\.md")
_CLI_TIME = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})(?:[T ]([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:\.([0-9]{1,6}))?)?"
                       r"(Z|[+-][0-9]{2}:?[0-9]{2})?)?", re.I)

WRITE_TOOLS = {"Write": ("file_path",), "Edit": ("file_path",), "MultiEdit": ("file_path",),
               "NotebookEdit": ("notebook_path",)}
CATEGORIES = ("turns", "transcript", "ctx_other", "agents")

# the hook's "ph" record of a slow call (hook 1.1.0): phases in ms, wait counters, sizes
SLOW_MS = 100.0
PHASES = (("lock", "잠금"), ("load", "읽기"), ("txr", "트랜스크립트"), ("write", "쓰기"), ("save", "저장"),
          ("render", "렌더링"), ("rel", "해제"))
COUNTERS = (("lk", "잠금 대기"), ("lkd", "잠금 생성 거부"), ("rr", "meta 읽기 재시도"), ("rp", "meta 교체 재시도"),
            ("rpf", "직접 쓰기"))
PH_NUMBERS = frozenset([k for k, _l in PHASES + COUNTERS] + ["mb", "tb", "cpu"])

# The text report in English (--lang en): the English of each Korean report string. T() looks a string up here.
REPORT_LANG = "ko"                       # render_text() sets it for one call
EN = {
    "없음": "none",
    "ctx-index 실사용 측정": "ctx-index real-use measurement",
    "대상: 트랜스크립트 %s": "Scope: transcripts %s",
    "      훅 기록 %s%s": "       hook records %s%s",
    " (없음)": " (missing)",
    "기간: %s ~ %s": "Period: %s ~ %s",
    "처음": "start",
    "지금": "now",
    "서브에이전트 트랜스크립트 %d개(Workflow 에이전트 %d개 포함)": "%d subagent transcripts (%d of them Workflow agents)",
    "서브에이전트 트랜스크립트 %d개 (제외함)": "%d subagent transcripts (left out)",
    "읽은 파일: 메인 트랜스크립트 %d개, %s, 그 밖의 JSONL %d개(읽지 않음) · 세션 %d개":
        "Files read: %d main transcripts, %s, %d other JSONL files (not read) · %d sessions",
    "제외: 이름이 %s인 디렉터리 %d개 · 그 안의 메인 트랜스크립트 %d개 · 훅 기록에서 뺀 세션 %d개":
        "Excluded: %s — %d directories · %d main transcripts in them · %d sessions taken out of the hook records",
    "[1] 도구 호출의 참조 횟수 (도구 호출 1건을 1회로 셈)": "[1] References in tool calls (one tool call counts once)",
    "메인": "main",
    "서브에이전트": "subagent",
    "합계": "total",
    "턴 파일 (ctx-index/…/turns/)": "turn files (ctx-index/…/turns/)",
    "트랜스크립트 (.claude/projects/….jsonl)": "transcripts (.claude/projects/….jsonl)",
    "ctx-index 기타 (meta.json 등)": "other ctx-index (meta.json etc.)",
    "에이전트 지시 파일 (ctx-index/…/agents/)": "agent instruction files (ctx-index/…/agents/)",
    "전체 도구 호출": "all tool calls",
    "  턴 파일 중 경로에 turns가 없는 호출(**/*.md 같은 와일드카드, ctx-index 폴더를 대상으로 한 Grep): %d회 (메인 %d · 서브에이전트 %d)":
        "  turn-file calls without turns in the path (wildcards such as **/*.md, Grep over the ctx-index folder): %d (main %d · subagent %d)",
    "  주입이 있었던 세션 %d개 중 턴 파일을 참조한 세션: %d개": "  sessions that referred to turn files, of the %d sessions with an injection: %d",
    "[2] 도구별 참조 횟수 (메인 + 서브에이전트)": "[2] References per tool (main + subagent)",
    "도구": "tool",
    "턴 파일": "turn files",
    "트랜스크립트": "transcripts",
    "ctx-index 기타": "other ctx-index",
    "에이전트 지시 파일": "agent instruction files",
    "  (text): 쓰기 도구가 기록하는 본문에만 경로가 나온 호출입니다(문서 편집 등). 조회가 아닙니다.":
        "  (text): calls where the path appears only in the text a write tool records (editing a document etc.). Not lookups.",
    "  참조한 도구 호출이 없습니다.": "  no tool call referred to them.",
    "[3] 세션별": "[3] Per session",
    "세션": "session",
    "턴": "turns",
    "압축(훅)": "compactions (hook)",
    "압축(CLI)": "compactions (CLI)",
    "주입": "injections",
    "턴 파일 참조": "turn-file refs",
    "참조한 턴 파일": "turn files named",
    "트랜스크립트 참조": "transcript refs",
    "오류": "errors",
    "  압축(훅)은 훅이 기록한 압축 수, 압축(CLI)은 트랜스크립트의 압축 경계 수입니다. 둘이 다르면 훅이 압축을 놓친 것입니다.":
        "  compactions (hook) is what the hook recorded, compactions (CLI) the compaction boundaries in the transcript. "
        "If they differ, the hook missed a compaction.",
    "  해당하는 세션이 없습니다.": "  no such session.",
    "[4] 훅 기록 (%s)": "[4] Hook records (%s)",
    "  디렉터리가 없습니다. 훅이 등록되어 실행된 적이 있는지 확인하세요.":
        "  the directory does not exist. Check that the hook is registered and has run.",
    "  세션 %d개 · 턴 %d개(파일 %d개) · 저장 원문 %s · 답변 없는 턴 %d개":
        "  %d sessions · %d turns (%d files) · stored text %s · %d turns without an answer",
    "  턴 종류: %s": "  turn kinds: %s",
    "  압축 %d회 · 주입 %d회 · 접기 단계: %s · 접힌 턴 합계 %d개":
        "  %d compactions · %d injections · folding stages: %s · %d turns folded in all",
    "  가장 긴 주입문: %d자 (UTF-16 %d단위, 상한 6,000)": "  longest injection: %d chars (%d UTF-16 units, cap 6,000)",
    "  오류(errors.jsonl): %d건%s": "  errors (errors.jsonl): %d%s",
    "  훅 호출(events.jsonl): %s": "  hook calls (events.jsonl): %s",
    "  처리 내용: %s": "  actions: %s",
    "  답변 출처: %s": "  answer sources: %s",
    "  agent_id가 있던 훅 입력: %d건": "  hook inputs with an agent_id: %d",
    "  훅 처리 시간(인터프리터 기동 제외): 중앙값 %.1fms · 95%% %.1fms · 최대 %.1fms (%d회)":
        "  hook processing time (interpreter start-up excluded): median %.1fms · p95 %.1fms · max %.1fms (%d calls)",
    "  처리 내용별(호출이 많은 4개): ": "  per action (the 4 most frequent): ",
    "%s 중앙값 %.1fms 최대 %.1fms (%d회)": "%s median %.1fms max %.1fms (%d calls)",
    "  훅 버전: %s (세션 %d개)": "  hook version: %s (%d sessions)",
    "경고: 쓰기 도구가 ctx-index 아래를 대상으로 한 호출 %d건 (모델은 여기에 쓰지 않아야 합니다)":
        "Warning: %d write-tool calls targeted a path under ctx-index (the model should never write there)",
    "  - %s %s (세션 %s)": "  - %s %s (session %s)",
    "여러 파일에 중복으로 들어 있던 도구 호출 %d건은 한 번만 셌습니다(fork한 세션 등).":
        "%d tool calls found in more than one file were counted once (forked sessions etc.).",
    "읽지 못한 줄: 트랜스크립트 %d줄, 훅 기록 %d줄 (건너뜀)": "Unreadable lines: %d in transcripts, %d in hook records (skipped)",
    "열지 못한 파일: %s": "Could not open: %s",
    "트랜스크립트를 찾지 못했습니다. --projects 로 위치를 지정하세요.": "No transcripts found. Give their location with --projects.",
    "트랜스크립트가 아닌 JSONL %d개(Workflow 진행 기록 journal.jsonl 등)는 읽지 않았습니다.":
        "%d JSONL files that are not transcripts (Workflow progress logs such as journal.jsonl) were not read.",
    "--exclude: 이름이 %s인 디렉터리가 없습니다.": "--exclude: no directory is named %s.",
    "[참고]": "[Notes]",
    "  %gms를 넘은 훅 호출: 없음": "  hook calls over %gms: none",
    "  %gms를 넘은 훅 호출 %d회 · 구간 기록이 있는 호출 %d회(그중 %s)": "  hook calls over %gms: %d · with a phase record: %d (of them %s)",
    "%s %d회": "%s %d",
    "  가장 느린 호출:": "  slowest calls:",
    "시각 없음": "no time",
    "구간 기록 없음(훅 1.0.0)": "no phase record (hook 1.0.0)",
    "구간 기록 없음": "no phase record",
    "기타 %.1f": "other %.1f",
    "턴 파일 %s": "turn file %s",
    "원인: ": "cause: ",
    "[5] 에이전트 압축 (서브에이전트 · Workflow 에이전트, 부모 세션별)": "[5] Agent compactions (subagents · Workflow agents, per parent session)",
    "  해당하는 세션이 없습니다.%s": "  no such session.%s",
    " (--no-subagents: 에이전트 기록은 읽지 않았습니다)": " (--no-subagents: agent transcripts were not read)",
    "압축된 에이전트": "agents compacted",
    "지시 파일 주입": "instruction-file injections",
    "지시 파일": "instruction files",
    "지시 파일 참조": "instruction-file refs",
    "  훅의 처리: %s": "  hook actions: %s",
    "  지시 파일: %s (new 새로 만듦 · existing 있던 파일을 다시 씀 · repaired 손상되어 다시 만듦 · bad 손상되었고 다시 만들지 못함)":
        "  instruction files: %s (new created · existing reused · repaired damaged and rebuilt · bad damaged and not rebuilt)",
    "  주입하지 못한 이유: %s": "  why nothing was injected: %s",
    "  압축(훅)은 훅이 기록한 에이전트 압축 수, 압축(CLI)은 에이전트 기록(JSONL)의 압축 경계 수입니다. 둘이 다르면 훅이 압축을 놓친 것입니다.":
        "  compactions (hook) is the agent compactions the hook recorded, compactions (CLI) the compaction boundaries in the "
        "agent transcripts (JSONL). If they differ, the hook missed a compaction.",
    "  참조 열은 서브에이전트 쪽 도구 호출만 셉니다.": "  the ref columns count only the subagents' own tool calls.",
    "  훅 1.0.0이 기록만 하고 건너뛴 에이전트 압축(skip_agent): %d회 — 1.1.0부터 지시 파일을 주입합니다.":
        "  agent compactions hook 1.0.0 only logged and skipped (skip_agent): %d — from 1.1.0 the instruction file is injected.",
    "  --no-subagents: 에이전트 기록을 읽지 않았으므로 압축(CLI) · 압축된 에이전트 · 참조 열은 셀 수 없습니다(-).":
        "  --no-subagents: agent transcripts were not read, so compactions (CLI), agents compacted and the ref columns cannot be counted (-).",
    "  훅 기록 디렉터리가 없어 훅 쪽 열은 셀 수 없습니다(-).": "  there is no hook record directory, so the hook columns cannot be counted (-).",
    # PHASES and COUNTERS labels, and the cause names built from them
    "잠금": "lock", "읽기": "read", "쓰기": "write", "저장": "save", "렌더링": "render", "해제": "release",
    "잠금 대기": "lock waits", "잠금 생성 거부": "lock create refused", "meta 읽기 재시도": "meta read retries",
    "meta 교체 재시도": "meta replace retries", "직접 쓰기": "direct writes",
    "%s 구간": "%s phase", "구간 밖(기타)": "outside the phases (other)",
}


def T(s):
    """A report string in the language of the report being rendered."""
    return EN.get(s, s) if REPORT_LANG == "en" else s



def strings_of(value, out=None, depth=0):
    """Every string inside a tool input (nested dicts and lists included)."""
    if out is None:
        out = []
    if isinstance(value, str):
        out.append(value)
    elif depth < 12:
        if isinstance(value, dict):
            for v in value.values():
                strings_of(v, out, depth + 1)
        elif isinstance(value, (list, tuple)):
            for v in value:
                strings_of(v, out, depth + 1)
    return out


def _classify(text, grep_over_ctx_dir=False):
    """(categories, how a turns reference was recognised: "path", "wildcard", "grep" or None)."""
    has_ctx = bool(_CTX.search(text))
    agents = has_ctx and bool(_AGENTS.search(_USER_AGENTS.sub(" ", text)))
    via = None
    if has_ctx:
        if _TURNS.search(text):
            via = "path"
        elif not agents and _MD_WILD.search(text):
            via = "wildcard"
        elif grep_over_ctx_dir:
            via = "grep"
    turns = via is not None
    return ({"turns": turns, "transcript": bool(_PROJECTS.search(text)) and bool(_JSONL.search(text)),
             "ctx_other": has_ctx and not turns and not agents, "agents": agents}, via)


def classify_text(text):
    """Which categories one tool call's input text falls into."""
    return _classify(text)[0]


def _grep_over_ctx_dir(name, tool_input):
    """A Grep over the ctx-index directory, or a session directory right under it, with no glob
    and no type: what it searches is the turn files."""
    if name != "Grep" or not isinstance(tool_input, dict):
        return False
    path = tool_input.get("path")
    return (isinstance(path, str) and bool(_CTX_DIR_END.search(path.strip()))
            and not tool_input.get("glob") and not tool_input.get("type"))


def classify_detail(name, tool_input):
    """classify_call() plus how a turns reference was recognised ("path", "wildcard", "grep", None)."""
    text = "\n".join(strings_of(tool_input))
    cats, via = _classify(text, _grep_over_ctx_dir(name, tool_input))
    label = name
    writes_there = False
    if name in WRITE_TOOLS and isinstance(tool_input, dict):
        target = "\n".join(str(tool_input.get(k) or "") for k in WRITE_TOOLS[name])
        if _CTX.search(target):                         # whatever the category: nothing may be written there
            writes_there = True
        elif any(cats.values()) and not classify_text(target)["transcript"]:
            label = name + "(text)"
    files = sorted(set(_TURN_FILE.findall(text))) if cats["turns"] else []
    return cats, label, files, writes_there, via


def classify_call(name, tool_input):
    """(categories, label, turn files named, write-target-under-ctx-index?) for one tool call."""
    return classify_detail(name, tool_input)[:4]


# ----------------------------------------------------------------------------- transcripts
def parse_time(value):
    """Aware datetime from an ISO-8601 string (as in transcripts and in the hook's files), or None."""
    if not isinstance(value, str) or len(value) < 10:
        return None
    v = value.strip()
    if v.endswith("Z") or v.endswith("z"):
        v = v[:-1] + "+00:00"
    m = re.match(r"^(\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d)(\.\d+)?([+-]\d\d:?\d\d)?$", v)
    try:
        if m:
            frac = (m.group(2) or "")[:7]
            tz = m.group(3) or ""
            if tz and ":" not in tz:
                tz = tz[:3] + ":" + tz[3:]
            dt = datetime.datetime.fromisoformat(m.group(1).replace(" ", "T") + frac + tz)
        else:
            dt = datetime.datetime.fromisoformat(v[:10])
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def parse_cli_time(value):
    """--since / --until: YYYY-MM-DD, or YYYY-MM-DD[T ]HH:MM[:SS[.ffffff]] with an optional Z or
    +HH:MM (+HHMM). None for anything else - also for what datetime.fromisoformat() would take
    or bend (an hour alone, +09, +09:75). Without a zone the time is local."""
    m = _CLI_TIME.fullmatch(value.strip()) if isinstance(value, str) else None
    if not m:
        return None
    y, mo, d, hh, mi, ss, frac, tz = m.groups()
    try:
        zone = None
        if tz and tz.upper() == "Z":
            zone = datetime.timezone.utc
        elif tz:
            digits = tz[1:].replace(":", "")
            th, tm = int(digits[:2]), int(digits[2:])
            if th > 23 or tm > 59:
                return None
            off = datetime.timedelta(hours=th, minutes=tm)
            zone = datetime.timezone(off if tz[0] == "+" else -off)
        dt = datetime.datetime(int(y), int(mo), int(d), int(hh or 0), int(mi or 0), int(ss or 0),
                               int((frac or "").ljust(6, "0")), tzinfo=zone)
        return dt if dt.tzinfo is not None else dt.astimezone()
    except (ValueError, OverflowError, OSError):
        return None


def _parts(path):
    return [p for p in re.split(r"[\\/]+", path) if p]


def transcript_role(path, root=None):
    """What a JSONL file is, from its place alone: ("main", None, None), ("sub", parent session id,
    "flat" | "workflow" | "nested"), or ("other", parent session id, None) for a JSONL file in a
    folder under <session>/subagents/ that is not an agent transcript (journal.jsonl of a Workflow
    run, ...): counted, never read. A file found by walking `root` is judged by its path from the
    root's own name on, so that an ancestor folder named subagents changes nothing; a file named
    on the command line (root None) by its whole path, and there any .jsonl file that is not an
    agent transcript is a main one (anything else is "other": not read)."""
    full = _parts(path)
    if root is None:
        if not (full and full[-1].lower().endswith(".jsonl")):
            return "other", None, None
        rel = full
    else:
        rootparts = _parts(root)
        rel = full[len(rootparts) - 1:] if rootparts else full
    m = _SUB_AREA.match("/".join(rel))
    if not m:
        return "main", None, None
    parent, mid, name = m.group(1), m.group(2), m.group(3)
    if _AGENT_JSONL.fullmatch(name):
        if not mid:
            return "sub", parent, "flat"
        return "sub", parent, ("workflow" if mid.lower().startswith("workflows/") else "nested")
    if not mid or root is None:
        return "main", None, None                        # e.g. a project folder that happens to be named subagents
    return "other", parent, None


def find_transcripts(paths, subagents=True, exclude=(), skipped=None):
    """[(file, parent session id or None, role)]: main transcripts, then subagent transcripts, then
    other JSONL files (counted, never opened), each group oldest first. role is "main", the
    subagent layout ("flat", "workflow", "nested") or "other".

    A directory whose name matches an `exclude` pattern (case-insensitive; the scanned directory
    itself included, its ancestors not) is not entered: it is only walked to note, in `skipped`,
    how many such directories there were and the session ids of the main transcripts in them,
    without opening any file. A file named in `paths` is always taken."""
    groups = {"main": [], "sub": [], "other": []}
    pats = [p.lower() for p in exclude]

    def excluded(name):
        return any(fnmatch.fnmatchcase(name.lower(), p) for p in pats)

    def take(f, role):
        kind, parent, layout = role
        if kind == "main":
            groups["main"].append((f, None, "main"))
        elif kind == "other":
            groups["other"].append((f, parent, "other"))
        elif subagents:
            groups["sub"].append((f, parent, layout))

    def leave_out(d, root):
        if skipped is None:
            return
        skipped["dirs"] = skipped.get("dirs", 0) + 1
        for dd, _dirs, names in os.walk(d):
            for n in names:
                if n.lower().endswith(".jsonl") and transcript_role(os.path.join(dd, n), root)[0] == "main":
                    skipped["main_files"] = skipped.get("main_files", 0) + 1
                    skipped.setdefault("sessions", set()).add(os.path.splitext(n)[0])

    for root in paths:
        if os.path.isfile(root):
            take(root, transcript_role(root))
            continue
        if pats and os.path.isdir(root) and excluded(os.path.basename(os.path.normpath(root))):
            leave_out(root, root)
            continue
        for d, dirs, names in os.walk(root):
            if pats:
                kept = []
                for x in dirs:
                    if excluded(x):
                        leave_out(os.path.join(d, x), root)
                    else:
                        kept.append(x)
                dirs[:] = kept
            for n in names:
                if n.lower().endswith(".jsonl"):
                    f = os.path.join(d, n)
                    take(f, transcript_role(f, root))

    def mtime(item):
        try:
            return os.path.getmtime(item[0])
        except OSError:
            return 0
    return sorted(groups["main"], key=mtime) + sorted(groups["sub"], key=mtime) + sorted(groups["other"], key=mtime)


def new_session(sid):
    return {"session": sid, "tool_calls": {"main": 0, "sub": 0}, "compact_boundaries": 0, "agent_compact_boundaries": 0,
            "agents_compacted": set(), "calls": dict((c, {"main": 0, "sub": 0}) for c in CATEGORIES), "turn_files": {},
            "first": None, "last": None}


def scan_transcripts(files, since=None, until=None, subagents=True, only_session=None):
    """Count tool-call references and compaction boundaries in the files find_transcripts() gave
    ((path, parent, role); a (path, parent) pair is taken as main or flat). "other" files are only
    counted, never opened."""
    res = {"files": {"main": 0, "sub": 0}, "files_workflow": 0, "files_other": 0, "other_examples": [],
           "bad_lines": 0, "duplicates": 0, "unreadable": [], "sessions": {}, "by_tool": {}, "writes": [],
           "with_transcript": set(), "turns_by_wildcard": {"main": 0, "sub": 0},
           "agent_compact_boundaries": 0 if subagents else None}
    seen, seen_boundaries = set(), set()
    for item in files:
        path, parent = item[0], item[1]
        role = item[2] if len(item) > 2 else ("main" if parent is None else "flat")
        if role == "other":
            res["files_other"] += 1
            if len(res["other_examples"]) < 5:
                res["other_examples"].append(path)
            continue
        is_sub_file = role != "main"
        base_sid = parent or os.path.splitext(os.path.basename(path))[0]
        fname = os.path.basename(path)
        file_agent = fname[6:-6] if is_sub_file and _AGENT_JSONL.fullmatch(fname) else None
        try:
            fh = open(path, "rb")
        except OSError as e:
            res["unreadable"].append("%s: %s" % (path, e))
            continue
        res["files"]["sub" if is_sub_file else "main"] += 1
        if role == "workflow":
            res["files_workflow"] += 1
        if not is_sub_file:
            res["with_transcript"].add(base_sid)         # a transcript exists, even if nothing in it is counted
        with fh:
            for line in fh:
                if b'"tool_use"' not in line and b'"compact_boundary"' not in line:
                    continue
                try:
                    e = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    res["bad_lines"] += 1
                    continue
                if not isinstance(e, dict):
                    continue
                kind = e.get("type")
                if kind not in ("assistant", "system"):
                    continue
                when = parse_time(e.get("timestamp"))
                sid = parent or (e.get("sessionId") if isinstance(e.get("sessionId"), str) and e.get("sessionId") else base_sid)
                wanted = not (when is not None and ((since and when < since) or (until and when >= until))) \
                    and not (only_session and sid != only_session)
                if kind == "system":
                    if e.get("subtype") != "compact_boundary":
                        continue
                    uid = e.get("uuid")
                    if isinstance(uid, str) and uid:         # a fork's copy of an older boundary is no new compaction
                        if uid in seen_boundaries:
                            continue
                        seen_boundaries.add(uid)
                    agent = is_sub_file or e.get("isSidechain") is True
                    if not wanted or (agent and not subagents):
                        continue
                    s = res["sessions"].setdefault(sid, new_session(sid))
                    if agent:                                # the agent's own compaction: section [5]
                        aid = e.get("agentId")
                        s["agent_compact_boundaries"] += 1
                        s["agents_compacted"].add(file_agent or (aid if isinstance(aid, str) and aid else "?"))
                        res["agent_compact_boundaries"] += 1
                    else:
                        s["compact_boundaries"] += 1
                    continue
                msg = e.get("message")
                content = msg.get("content") if isinstance(msg, dict) else None
                if not isinstance(content, list):
                    continue
                side = "sub" if (is_sub_file or e.get("isSidechain")) else "main"
                if side == "sub" and not subagents:
                    wanted = False
                for b in content:
                    if not isinstance(b, dict) or b.get("type") != "tool_use" or not isinstance(b.get("name"), str) or not b["name"]:
                        continue
                    tid = b.get("id")
                    if isinstance(tid, str) and tid:
                        # A call is counted where it first appears, whatever the filters: a fork's copy of
                        # an older call must not turn into a new call of the fork.
                        if tid in seen:
                            if wanted:
                                res["duplicates"] += 1
                            continue
                        seen.add(tid)
                    if not wanted:
                        continue
                    s = res["sessions"].setdefault(sid, new_session(sid))
                    s["tool_calls"][side] += 1
                    if when is not None:
                        stamp = when.isoformat()
                        s["first"] = stamp if s["first"] is None or stamp < s["first"] else s["first"]
                        s["last"] = stamp if s["last"] is None or stamp > s["last"] else s["last"]
                    name = b["name"]
                    cats, label, turn_files, writes_there, via = classify_detail(name, b.get("input"))
                    if writes_there:
                        res["writes"].append({"session": sid, "tool": name, "side": side,
                                              "target": str((b.get("input") or {}).get(WRITE_TOOLS[name][0]))[:300]})
                    if via in ("wildcard", "grep"):
                        res["turns_by_wildcard"][side] += 1
                    for c in CATEGORIES:
                        if cats[c]:
                            s["calls"][c][side] += 1
                            t = res["by_tool"].setdefault(label, dict((x, {"main": 0, "sub": 0}) for x in CATEGORIES))
                            t[c][side] += 1
                    for name_ in turn_files:
                        s["turn_files"][name_] = s["turn_files"].get(name_, 0) + 1
    return res


# ----------------------------------------------------------------------------- the hook's own records
def read_jsonl(path):
    out, bad = [], 0
    try:
        with open(path, "rb") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    o = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    bad += 1
                    continue
                if isinstance(o, dict):
                    out.append(o)
                else:
                    bad += 1
    except OSError:
        pass
    return out, bad


def in_range(rec, since, until):
    when = parse_time(rec.get("ts"))
    return when is None or not ((since and when < since) or (until and when >= until))


def percentile(sorted_values, q):
    if not sorted_values:
        return None
    i = min(len(sorted_values) - 1, max(0, int(round(q * (len(sorted_values) - 1)))))
    return sorted_values[i]


def _finite(v):
    """A plain finite number: not bool, not Infinity or NaN (json.loads accepts both)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v - v == 0


def clean_ph(ph):
    """The usable part of a "ph" record: known keys with finite numbers >= 0, and t0 (<= 40 chars)."""
    out = {}
    if isinstance(ph, dict):
        for k, v in ph.items():
            if k == "t0":
                if isinstance(v, str) and 0 < len(v) <= 40:
                    out[k] = v
            elif k in PH_NUMBERS and _finite(v) and v >= 0:
                out[k] = v
    return out


def scan_ctx_dir(ctx_dir, since=None, until=None, only_session=None, skip_sessions=()):
    """What the hook recorded: turns, compactions, injections, fold stages, errors, timings, slow
    calls and the agents' own compactions. Sessions in `skip_sessions` are left out (--exclude)."""
    skip = set(skip_sessions)
    res = {"dir": ctx_dir, "exists": os.path.isdir(ctx_dir), "sessions": {}, "root_errors": 0, "error_where": {},
           "bad_lines": 0, "ms": [], "ms_by_act": {}, "slow": []}
    if not res["exists"]:
        return res
    root_errors, bad = read_jsonl(os.path.join(ctx_dir, "errors.jsonl"))
    root_errors = [e for e in root_errors if in_range(e, since, until)
                   and (not only_session or e.get("session") == only_session)
                   and not (isinstance(e.get("session"), str) and e["session"] in skip)]
    res["root_errors"] = len(root_errors)
    res["bad_lines"] += bad
    for e in root_errors:
        w = str(e.get("where"))
        res["error_where"][w] = res["error_where"].get(w, 0) + 1
    try:
        names = sorted(os.listdir(ctx_dir))
    except OSError:
        names = []
    for name in names:
        d = os.path.join(ctx_dir, name)
        if not os.path.isdir(d) or (only_session and name != only_session) or name in skip:
            continue
        s = {"session": name, "turns": 0, "turn_files": 0, "bytes": 0, "kinds": {}, "unanswered": 0,
             "compactions": 0, "injections": 0, "stages": {}, "folded": 0, "max_chars": 0, "max_utf16": 0,
             "errors": 0, "events": {}, "actions": {}, "agent_inputs": 0, "answer_src": {}, "hook": None,
             "agent": {"compactions": 0, "acts": {}, "afile": {}, "why": {}, "layout": {}, "files": 0}}
        try:
            s["turn_files"] = len([n for n in os.listdir(os.path.join(d, "turns")) if re.match(r"^\d{4,}\.md$", n)])
        except OSError:
            pass
        try:                                              # the current state, whatever the time window
            s["agent"]["files"] = len([n for n in os.listdir(os.path.join(d, "agents")) if _AGENT_MD.fullmatch(n)])
        except OSError:
            pass
        try:
            with open(os.path.join(d, "meta.json"), "rb") as f:
                meta = json.loads(f.read().decode("utf-8", "replace"))
            turns = meta.get("turns") if isinstance(meta, dict) else None
            for t in turns if isinstance(turns, list) else []:
                if not isinstance(t, dict):
                    continue
                s["turns"] += 1
                s["bytes"] += t.get("bytes") if isinstance(t.get("bytes"), int) else 0
                k = str(t.get("kind") or "?")
                s["kinds"][k] = s["kinds"].get(k, 0) + 1
                if not t.get("nans"):
                    s["unanswered"] += 1
            if isinstance(meta, dict) and isinstance(meta.get("hook"), dict):
                s["hook"] = meta["hook"]
        except (OSError, ValueError):
            pass
        comps, bad = read_jsonl(os.path.join(d, "compactions.jsonl"))
        res["bad_lines"] += bad
        for c in comps:
            if not in_range(c, since, until):
                continue
            s["compactions"] += 1
            chars = c.get("chars") if isinstance(c.get("chars"), int) else 0
            if chars > 0:
                s["injections"] += 1
            st = str(c.get("stage"))
            s["stages"][st] = s["stages"].get(st, 0) + 1
            s["folded"] += c.get("folded") if isinstance(c.get("folded"), int) else 0
            s["max_chars"] = max(s["max_chars"], chars)
            s["max_utf16"] = max(s["max_utf16"], c.get("utf16") if isinstance(c.get("utf16"), int) else chars)
        errs, bad = read_jsonl(os.path.join(d, "errors.jsonl"))
        res["bad_lines"] += bad
        for e in errs:
            if not in_range(e, since, until):
                continue
            s["errors"] += 1
            w = str(e.get("where"))
            res["error_where"][w] = res["error_where"].get(w, 0) + 1
        events, bad = read_jsonl(os.path.join(d, "events.jsonl"))
        res["bad_lines"] += bad
        for e in events:
            if not in_range(e, since, until):
                continue
            ev, act = str(e.get("ev")), str(e.get("act"))
            s["events"][ev] = s["events"].get(ev, 0) + 1
            s["actions"][act] = s["actions"].get(act, 0) + 1
            if e.get("agent"):
                s["agent_inputs"] += 1
            if ev == "Stop" and e.get("src"):
                s["answer_src"][str(e["src"])] = s["answer_src"].get(str(e["src"]), 0) + 1
            if ev == "SessionStart" and e.get("agent") is True and e.get("source") in ("compact", None):
                a = s["agent"]                            # an agent's own compaction (hook 1.0.0: skip_agent, no source)
                a["compactions"] += 1
                a["acts"][act] = a["acts"].get(act, 0) + 1
                for k in ("afile", "why", "layout"):
                    if isinstance(e.get(k), str):
                        a[k][e[k]] = a[k].get(e[k], 0) + 1
            ms = e.get("ms")
            if _finite(ms):
                ms = float(ms)
                res["ms"].append(ms)
                res["ms_by_act"].setdefault(act, []).append(ms)
                if ms > SLOW_MS:                          # the recorded value is the hook's rounded one, as for "ph"
                    res["slow"].append({"ms": ms, "ts": e.get("ts") if isinstance(e.get("ts"), str) else None,
                                        "session": name, "ev": ev, "act": act,
                                        "v": e.get("v") if isinstance(e.get("v"), str) else None,
                                        "ph": clean_ph(e.get("ph"))})
        res["sessions"][name] = s
    res["ms"].sort()
    return res


# ----------------------------------------------------------------------------- report
def add(a, b):
    for k, v in b.items():
        a[k] = a.get(k, 0) + v
    return a


def build_report(tx, ctx, meta):
    """Plain dict with everything; --json prints it, the text report is rendered from it."""
    totals = dict((c, {"main": 0, "sub": 0}) for c in CATEGORIES)
    tool_calls = {"main": 0, "sub": 0}
    for s in tx["sessions"].values():
        for c in CATEGORIES:
            for side in ("main", "sub"):
                totals[c][side] += s["calls"][c][side]
        for side in ("main", "sub"):
            tool_calls[side] += s["tool_calls"][side]
    sessions = []
    for sid in sorted(set(tx["sessions"]) | set(ctx["sessions"])):
        t, h = tx["sessions"].get(sid), ctx["sessions"].get(sid)
        row = {"session": sid, "in_transcripts": t is not None or sid in tx["with_transcript"], "in_ctx_index": h is not None}
        row["tool_calls"] = sum(t["tool_calls"].values()) if t else 0
        for c in CATEGORIES:
            row["ref_" + c] = sum(t["calls"][c].values()) if t else 0
        row["turn_files_named"] = len(t["turn_files"]) if t else 0
        row["compact_boundaries"] = t["compact_boundaries"] if t else 0
        for k in ("turns", "compactions", "injections", "errors"):
            row[k] = h[k] if h else 0
        row["first"], row["last"] = (t["first"], t["last"]) if t else (None, None)
        sessions.append(row)
    agents = agent_report(tx, ctx, meta.get("subagents", True))
    stages, kinds, events, actions, answer_src = {}, {}, {}, {}, {}
    hook_versions = {}
    agg = {"sessions": len(ctx["sessions"]), "turns": 0, "turn_files": 0, "bytes": 0, "unanswered": 0, "compactions": 0,
           "injections": 0, "folded": 0, "max_chars": 0, "max_utf16": 0, "errors": ctx["root_errors"], "agent_inputs": 0}
    for s in ctx["sessions"].values():
        for k in ("turns", "turn_files", "bytes", "unanswered", "compactions", "injections", "folded", "errors", "agent_inputs"):
            agg[k] += s[k]
        agg["max_chars"] = max(agg["max_chars"], s["max_chars"])
        agg["max_utf16"] = max(agg["max_utf16"], s["max_utf16"])
        add(stages, s["stages"])
        add(kinds, s["kinds"])
        add(events, s["events"])
        add(actions, s["actions"])
        add(answer_src, s["answer_src"])
        if s["hook"]:
            key = "%s / Python %s / %s" % (s["hook"].get("version"), s["hook"].get("python"), s["hook"].get("platform"))
            hook_versions[key] = hook_versions.get(key, 0) + 1
    ms = ctx["ms"]
    injected = [r for r in sessions if r["injections"] > 0]
    ms_by_act = {}
    for act, values in ctx.get("ms_by_act", {}).items():
        values = sorted(values)
        ms_by_act[act] = {"n": len(values), "median": percentile(values, 0.5), "max": values[-1]}
    return {
        "meta": meta,
        "transcripts": {"files": tx["files"], "files_workflow": tx.get("files_workflow", 0),
                        "files_other": tx.get("files_other", 0), "files_other_examples": tx.get("other_examples", []),
                        "bad_lines": tx["bad_lines"], "duplicates": tx["duplicates"],
                        "unreadable": tx["unreadable"], "sessions": len(tx["sessions"]), "tool_calls": tool_calls,
                        "agent_compact_boundaries": tx.get("agent_compact_boundaries")},
        "references": totals,
        "references_detail": {"turns_by_wildcard": tx.get("turns_by_wildcard", {"main": 0, "sub": 0})},
        "by_tool": tx["by_tool"],
        "writes_under_ctx_index": tx["writes"],
        "sessions": sessions,
        "sessions_with_injection": len(injected),
        "sessions_with_injection_and_turns_reference": len([r for r in injected if r["ref_turns"] > 0]),
        "hook": dict(agg, exists=ctx["exists"], dir=ctx["dir"], stages=stages, kinds=kinds, events=events, actions=actions,
                     answer_src=answer_src, error_where=ctx["error_where"], bad_lines=ctx["bad_lines"], versions=hook_versions,
                     ms={"n": len(ms), "median": percentile(ms, 0.5), "p95": percentile(ms, 0.95), "max": ms[-1] if ms else None},
                     ms_by_act=ms_by_act, slow=slow_report(ctx.get("slow", []))),
        "agents": agents,
    }


def agent_report(tx, ctx, subagents=True):
    """Section [5]: the agents' own compactions, per parent session. The transcript side (CLI
    boundaries, compacted agents, references from subagent tool calls) cannot be counted without
    the subagent transcripts: None there with --no-subagents."""
    rows = []
    acts, afile, why, layout = {}, {}, {}, {}
    for sid in sorted(set(tx["sessions"]) | set(ctx["sessions"])):
        t, h = tx["sessions"].get(sid), ctx["sessions"].get(sid)
        a = h["agent"] if h else None
        if a:
            add(acts, a["acts"])
            add(afile, a["afile"])
            add(why, a["why"])
            add(layout, a["layout"])
        side = lambda v: (v if t else 0) if subagents else None
        row = {"session": sid, "in_ctx_index": h is not None,
               "hook_compactions": a["compactions"] if a else 0,
               "cli_boundaries": side(t and t["agent_compact_boundaries"]),
               "agents_compacted": side(t and len(t["agents_compacted"])),
               "injections": a["acts"].get("agent_inject", 0) if a else 0,
               "files": a["files"] if a else 0,
               "ref_agents": side(t and t["calls"]["agents"]["sub"]),
               "ref_transcript": side(t and t["calls"]["transcript"]["sub"])}
        if row["hook_compactions"] or row["cli_boundaries"] or row["files"] or row["ref_agents"]:
            rows.append(row)
    return {"sessions": rows, "acts": acts, "afile": afile, "why": why, "layout": layout,
            "hook_compactions": sum(r["hook_compactions"] for r in rows),
            "injections": acts.get("agent_inject", 0), "skipped_v100": acts.get("skip_agent", 0),
            "files": sum(r["files"] for r in rows),
            "cli_boundaries": sum(r["cli_boundaries"] for r in rows) if subagents else None}


def slow_cause(ph, phases, other):
    """What most likely made a slow call slow: a wait counter if there is one - the one with the
    largest nominal wait (a lock attempt waits 20 ms; meta read and replace retries 20, 40, 60 ms
    and so on) - else the largest phase, or the time outside the phases."""
    waits = (("lk", 20 * ph.get("lk", 0)), ("lkd", 20 * ph.get("lkd", 0)),
             ("rr", 10 * ph.get("rr", 0) * (ph.get("rr", 0) + 1)), ("rp", 10 * ph.get("rp", 0) * (ph.get("rp", 0) + 1)))
    key, wait = max(waits, key=lambda kv: kv[1])
    if wait > 0:
        return key
    cands = list(phases.items()) + ([("other", other)] if other is not None else [])
    return max(cands, key=lambda kv: kv[1])[0] if cands else None


def slow_report(slow):
    """[4]: the calls over SLOW_MS - how many, how many carry "ph", which wait counters appear, and
    the slowest five in detail."""
    slow = sorted(slow, key=lambda r: (-r["ms"], r["ts"] or ""))
    causes = dict((k, 0) for k, _l in COUNTERS)
    for r in slow:
        for k, _l in COUNTERS:
            if r["ph"].get(k, 0) > 0:
                causes[k] += 1
    top = []
    for r in slow[:5]:
        ph = r["ph"]
        phases = dict((k, ph[k]) for k, _l in PHASES if ph.get(k, 0) > 0)
        other = round(r["ms"] - sum(phases.values()), 1)
        other = other if other >= 1 else None
        top.append({"ms": r["ms"], "ts": ph.get("t0") or r["ts"], "session": r["session"], "ev": r["ev"], "act": r["act"],
                    "v": r["v"], "has_ph": bool(ph), "phases": phases,
                    "counts": dict((k, ph[k]) for k, _l in COUNTERS if ph.get(k, 0) > 0),
                    "mb": ph.get("mb"), "tb": ph.get("tb"), "cpu": ph.get("cpu"), "other": other,
                    "cause": slow_cause(ph, phases, other) if ph else None})
    return {"threshold": SLOW_MS, "n": len(slow), "with_ph": len([r for r in slow if r["ph"]]), "causes": causes, "top": top}


def fmt_bytes(n):
    return "%.1fMB" % (n / 1048576.0) if n >= 1048576 else "%.1fKB" % (n / 1024.0)


def fmt_counts(d):
    return ", ".join("%s %d" % (k, v) for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))) or T("없음")


def table(rows, right=()):
    widths = [max(display_width(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    out = []
    for r in rows:
        cells = []
        for i, cell in enumerate(r):
            pad = " " * (widths[i] - display_width(str(cell)))
            cells.append(pad + str(cell) if i in right else str(cell) + pad)
        out.append("  " + "  ".join(cells).rstrip())
    return out


def display_width(s):
    """Column width in a terminal: Hangul and other wide characters take two cells."""
    w = 0
    for ch in s:
        o = ord(ch)
        w += 2 if (0x1100 <= o <= 0x115F or 0x2E80 <= o <= 0xA4CF or 0xAC00 <= o <= 0xD7A3 or 0xF900 <= o <= 0xFAFF
                   or 0xFE30 <= o <= 0xFE4F or 0xFF00 <= o <= 0xFF60 or 0xFFE0 <= o <= 0xFFE6) else 1
    return w


def render_text(rep, lang="ko"):
    """The text report; lang "en" renders it in English (the JSON report has no language)."""
    global REPORT_LANG
    saved, REPORT_LANG = REPORT_LANG, lang
    try:
        return _render_text(rep)
    finally:
        REPORT_LANG = saved


def _render_text(rep):
    m, tr, ref, hook = rep["meta"], rep["transcripts"], rep["references"], rep["hook"]
    L = [T("ctx-index 실사용 측정"), ""]
    L.append(T("대상: 트랜스크립트 %s") % ", ".join(m["projects"]))
    L.append(T("      훅 기록 %s%s") % (hook["dir"], "" if hook["exists"] else T(" (없음)")))
    L.append(T("기간: %s ~ %s") % (m["since"] or T("처음"), m["until"] or T("지금")))
    if m["subagents"]:
        sub = T("서브에이전트 트랜스크립트 %d개(Workflow 에이전트 %d개 포함)") % (tr["files"]["sub"], tr["files_workflow"])
    else:
        sub = T("서브에이전트 트랜스크립트 %d개 (제외함)") % tr["files"]["sub"]
    L.append(T("읽은 파일: 메인 트랜스크립트 %d개, %s, 그 밖의 JSONL %d개(읽지 않음) · 세션 %d개")
             % (tr["files"]["main"], sub, tr["files_other"], tr["sessions"]))
    ex = m.get("exclude")
    if ex:
        L.append(T("제외: 이름이 %s인 디렉터리 %d개 · 그 안의 메인 트랜스크립트 %d개 · 훅 기록에서 뺀 세션 %d개")
                 % (", ".join(ex["patterns"]), ex["dirs"], ex["main_files"], ex["sessions"]))
    L += ["", T("[1] 도구 호출의 참조 횟수 (도구 호출 1건을 1회로 셈)")]
    rows = [("", T("메인"), T("서브에이전트"), T("합계"))]
    for label, key in ((T("턴 파일 (ctx-index/…/turns/)"), "turns"), (T("트랜스크립트 (.claude/projects/….jsonl)"), "transcript"),
                       (T("ctx-index 기타 (meta.json 등)"), "ctx_other"), (T("에이전트 지시 파일 (ctx-index/…/agents/)"), "agents")):
        rows.append((label, ref[key]["main"], ref[key]["sub"], ref[key]["main"] + ref[key]["sub"]))
    rows.append((T("전체 도구 호출"), tr["tool_calls"]["main"], tr["tool_calls"]["sub"], sum(tr["tool_calls"].values())))
    L += table(rows, right=(1, 2, 3))
    wild = rep["references_detail"]["turns_by_wildcard"]
    if wild["main"] or wild["sub"]:
        L.append(T("  턴 파일 중 경로에 turns가 없는 호출(**/*.md 같은 와일드카드, ctx-index 폴더를 대상으로 한 Grep): %d회"
                 " (메인 %d · 서브에이전트 %d)") % (wild["main"] + wild["sub"], wild["main"], wild["sub"]))
    L.append(T("  주입이 있었던 세션 %d개 중 턴 파일을 참조한 세션: %d개")
             % (rep["sessions_with_injection"], rep["sessions_with_injection_and_turns_reference"]))
    L += ["", T("[2] 도구별 참조 횟수 (메인 + 서브에이전트)")]
    if rep["by_tool"]:
        rows = [(T("도구"), T("턴 파일"), T("트랜스크립트"), T("ctx-index 기타"), T("에이전트 지시 파일"))]
        order = sorted(rep["by_tool"].items(), key=lambda kv: (-sum(sum(v.values()) for v in kv[1].values()), kv[0]))
        for name, t in order:
            rows.append((name,) + tuple(t[c]["main"] + t[c]["sub"] for c in CATEGORIES))
        L += table(rows, right=(1, 2, 3, 4))
        if any(name.endswith("(text)") for name in rep["by_tool"]):
            L.append(T("  (text): 쓰기 도구가 기록하는 본문에만 경로가 나온 호출입니다(문서 편집 등). 조회가 아닙니다."))
    else:
        L.append(T("  참조한 도구 호출이 없습니다."))
    L += ["", T("[3] 세션별")]
    shown = [r for r in rep["sessions"]
             if r["ref_turns"] or r["ref_transcript"] or r["ref_ctx_other"] or r["ref_agents"] or r["in_ctx_index"]]
    if shown:
        rows = [(T("세션"), T("턴"), T("압축(훅)"), T("압축(CLI)"), T("주입"), T("턴 파일 참조"), T("참조한 턴 파일"), T("트랜스크립트 참조"), T("오류"))]
        for r in shown:
            rows.append((r["session"][:36], r["turns"] if r["in_ctx_index"] else "-", r["compactions"] if r["in_ctx_index"] else "-",
                         r["compact_boundaries"] if r["in_transcripts"] else "-", r["injections"] if r["in_ctx_index"] else "-",
                         r["ref_turns"], r["turn_files_named"], r["ref_transcript"], r["errors"]))
        L += table(rows, right=(1, 2, 3, 4, 5, 6, 7, 8))
        L.append(T("  압축(훅)은 훅이 기록한 압축 수, 압축(CLI)은 트랜스크립트의 압축 경계 수입니다. 둘이 다르면 훅이 압축을 놓친 것입니다."))
    else:
        L.append(T("  해당하는 세션이 없습니다."))
    L += ["", T("[4] 훅 기록 (%s)") % hook["dir"]]
    if not hook["exists"]:
        L.append(T("  디렉터리가 없습니다. 훅이 등록되어 실행된 적이 있는지 확인하세요."))
    else:
        L.append(T("  세션 %d개 · 턴 %d개(파일 %d개) · 저장 원문 %s · 답변 없는 턴 %d개")
                 % (hook["sessions"], hook["turns"], hook["turn_files"], fmt_bytes(hook["bytes"]), hook["unanswered"]))
        L.append(T("  턴 종류: %s") % fmt_counts(hook["kinds"]))
        L.append(T("  압축 %d회 · 주입 %d회 · 접기 단계: %s · 접힌 턴 합계 %d개")
                 % (hook["compactions"], hook["injections"], fmt_counts(hook["stages"]), hook["folded"]))
        L.append(T("  가장 긴 주입문: %d자 (UTF-16 %d단위, 상한 6,000)") % (hook["max_chars"], hook["max_utf16"]))
        L.append(T("  오류(errors.jsonl): %d건%s") % (hook["errors"], " — " + fmt_counts(hook["error_where"]) if hook["errors"] else ""))
        L.append(T("  훅 호출(events.jsonl): %s") % fmt_counts(hook["events"]))
        L.append(T("  처리 내용: %s") % fmt_counts(hook["actions"]))
        if hook["answer_src"]:
            L.append(T("  답변 출처: %s") % fmt_counts(hook["answer_src"]))
        L.append(T("  agent_id가 있던 훅 입력: %d건") % hook["agent_inputs"])
        if hook["ms"]["n"]:
            L.append(T("  훅 처리 시간(인터프리터 기동 제외): 중앙값 %.1fms · 95%% %.1fms · 최대 %.1fms (%d회)")
                     % (hook["ms"]["median"], hook["ms"]["p95"], hook["ms"]["max"], hook["ms"]["n"]))
            top_acts = sorted(hook["ms_by_act"].items(), key=lambda kv: (-kv[1]["n"], kv[0]))[:4]
            L.append(T("  처리 내용별(호출이 많은 4개): ") + " · ".join(T("%s 중앙값 %.1fms 최대 %.1fms (%d회)")
                                                     % (act, v["median"], v["max"], v["n"]) for act, v in top_acts))
            L += render_slow(hook["slow"])
        for version, n in sorted(hook["versions"].items()):
            L.append(T("  훅 버전: %s (세션 %d개)") % (version, n))
    L += render_agents(rep)
    notes = []
    if rep["writes_under_ctx_index"]:
        notes.append(T("경고: 쓰기 도구가 ctx-index 아래를 대상으로 한 호출 %d건 (모델은 여기에 쓰지 않아야 합니다)") % len(rep["writes_under_ctx_index"]))
        for w in rep["writes_under_ctx_index"][:10]:
            notes.append(T("  - %s %s (세션 %s)") % (w["tool"], w["target"], w["session"][:8]))
    if tr["duplicates"]:
        notes.append(T("여러 파일에 중복으로 들어 있던 도구 호출 %d건은 한 번만 셌습니다(fork한 세션 등).") % tr["duplicates"])
    if tr["bad_lines"] or hook["bad_lines"]:
        notes.append(T("읽지 못한 줄: 트랜스크립트 %d줄, 훅 기록 %d줄 (건너뜀)") % (tr["bad_lines"], hook["bad_lines"]))
    for u in tr["unreadable"][:5]:
        notes.append(T("열지 못한 파일: %s") % u)
    if not tr["files"]["main"] and not tr["files"]["sub"]:
        notes.append(T("트랜스크립트를 찾지 못했습니다. --projects 로 위치를 지정하세요."))
    if tr["files_other"]:
        notes.append(T("트랜스크립트가 아닌 JSONL %d개(Workflow 진행 기록 journal.jsonl 등)는 읽지 않았습니다.") % tr["files_other"])
    if ex and not ex["dirs"]:
        notes.append(T("--exclude: 이름이 %s인 디렉터리가 없습니다.") % ", ".join(ex["patterns"]))
    if notes:
        L += ["", T("[참고]")] + ["  " + n for n in notes]
    return "\n".join(L) + "\n"


CAUSES = dict(COUNTERS[:4] + tuple((k, label + " 구간") for k, label in PHASES) + (("other", "구간 밖(기타)"),))


def cause_label(k):
    if REPORT_LANG != "en":
        return CAUSES.get(k, k)
    labels = dict(COUNTERS[:4] + PHASES)
    if k in labels:
        return T(labels[k]) if k in dict(COUNTERS[:4]) else T("%s 구간") % T(labels[k])
    return T("구간 밖(기타)") if k == "other" else k


def render_slow(sl):
    """[4]: the calls over SLOW_MS."""
    if not sl["n"]:
        return [T("  %gms를 넘은 훅 호출: 없음") % sl["threshold"]]
    c = sl["causes"]
    L = [T("  %gms를 넘은 훅 호출 %d회 · 구간 기록이 있는 호출 %d회(그중 %s)")
         % (sl["threshold"], sl["n"], sl["with_ph"], " · ".join(T("%s %d회") % (T(label), c[k]) for k, label in COUNTERS)),
         T("  가장 느린 호출:")]
    for d in sl["top"]:
        parts = ["%.1fms" % d["ms"], d["ts"] or T("시각 없음"), d["session"][:8], "%s/%s" % (d["ev"], d["act"])]
        if not d["has_ph"]:
            parts.append(T("구간 기록 없음(훅 1.0.0)") if d["v"] == "1.0.0" else T("구간 기록 없음"))
        else:
            parts += ["%s %.1f" % (T(label), d["phases"][k]) for k, label in PHASES if k in d["phases"]]
            if d["other"] is not None:
                parts.append(T("기타 %.1f") % d["other"])
            parts += [T("%s %d회") % (T(label), d["counts"][k]) for k, label in COUNTERS if k in d["counts"]]
            if d["mb"] is not None:
                parts.append("meta.json %s" % fmt_bytes(d["mb"]))
            if d["tb"] is not None:
                parts.append(T("턴 파일 %s") % fmt_bytes(d["tb"]))
            if d["cpu"] is not None:
                parts.append("cpu %.1fms" % d["cpu"])
            if d["cause"]:
                parts.append(T("원인: ") + cause_label(d["cause"]))
        L.append("    " + " · ".join(parts))
    return L


def render_agents(rep):
    """[5]: the agents' own compactions, per parent session."""
    ag, m, hook = rep["agents"], rep["meta"], rep["hook"]
    L = ["", T("[5] 에이전트 압축 (서브에이전트 · Workflow 에이전트, 부모 세션별)")]
    if not ag["sessions"]:
        L.append(T("  해당하는 세션이 없습니다.%s") % ("" if m["subagents"] else T(" (--no-subagents: 에이전트 기록은 읽지 않았습니다)")))
        return L
    dash = lambda v: "-" if v is None else v
    rows = [(T("세션"), T("압축(훅)"), T("압축(CLI)"), T("압축된 에이전트"), T("지시 파일 주입"), T("지시 파일"), T("지시 파일 참조"), T("트랜스크립트 참조"))]
    for r in ag["sessions"]:
        h = r["in_ctx_index"]
        rows.append((r["session"][:36], r["hook_compactions"] if h else "-", dash(r["cli_boundaries"]), dash(r["agents_compacted"]),
                     r["injections"] if h else "-", r["files"] if h else "-", dash(r["ref_agents"]), dash(r["ref_transcript"])))
    L += table(rows, right=(1, 2, 3, 4, 5, 6, 7))
    if ag["acts"]:
        L.append(T("  훅의 처리: %s") % fmt_counts(ag["acts"]))
    if ag["afile"]:
        L.append(T("  지시 파일: %s (new 새로 만듦 · existing 있던 파일을 다시 씀 · repaired 손상되어 다시 만듦 · bad 손상되었고 다시 만들지 못함)")
                 % fmt_counts(ag["afile"]))
    if ag["why"]:
        L.append(T("  주입하지 못한 이유: %s") % fmt_counts(ag["why"]))
    L.append(T("  압축(훅)은 훅이 기록한 에이전트 압축 수, 압축(CLI)은 에이전트 기록(JSONL)의 압축 경계 수입니다."
             " 둘이 다르면 훅이 압축을 놓친 것입니다."))
    L.append(T("  참조 열은 서브에이전트 쪽 도구 호출만 셉니다."))
    if ag["skipped_v100"]:
        L.append(T("  훅 1.0.0이 기록만 하고 건너뛴 에이전트 압축(skip_agent): %d회 — 1.1.0부터 지시 파일을 주입합니다.") % ag["skipped_v100"])
    if not m["subagents"]:
        L.append(T("  --no-subagents: 에이전트 기록을 읽지 않았으므로 압축(CLI) · 압축된 에이전트 · 참조 열은 셀 수 없습니다(-)."))
    if not hook["exists"]:
        L.append(T("  훅 기록 디렉터리가 없어 훅 쪽 열은 셀 수 없습니다(-)."))
    return L


# ----------------------------------------------------------------------------- command line
def main(argv=None):
    home = os.path.expanduser("~")
    ap = argparse.ArgumentParser(description="Count how often tool calls referred to ctx-index turn files and to raw transcripts.")
    ap.add_argument("paths", nargs="*", help="transcript files or directories to scan (default: --projects)")
    ap.add_argument("--projects", default=os.path.join(home, ".claude", "projects"), help="transcript root (default: ~/.claude/projects)")
    ap.add_argument("--ctx-dir", default=os.environ.get("CTX_INDEX_DIR") or os.path.join(home, ".claude", "ctx-index"),
                    help="the hook's storage root (default: ~/.claude/ctx-index, or $CTX_INDEX_DIR when set)")
    ap.add_argument("--days", type=float, help="only the last N days")
    ap.add_argument("--since", help="only from this date/time on: YYYY-MM-DD, or YYYY-MM-DDTHH:MM[:SS[.ffffff]] with an "
                                    "optional Z or +HH:MM (local time without one)")
    ap.add_argument("--until", help="only before this date/time (the same forms); a date alone means 00:00 of that day, "
                                    "so that day itself is not included")
    ap.add_argument("--session", help="only this session id")
    ap.add_argument("--exclude", action="append", default=[], metavar="PATTERN",
                    help="leave out directories whose name matches PATTERN (fnmatch, case-insensitive; repeatable), "
                         "and their sessions in the hook records; quote it in bash: --exclude 'lab-*'")
    ap.add_argument("--no-subagents", action="store_true", help="leave subagent transcripts out")
    ap.add_argument("--json", action="store_true", help="print JSON instead of the text report")
    ap.add_argument("--out", help="write the report to this file as UTF-8 instead of printing it")
    ap.add_argument("--lang", choices=("ko", "en"), default="ko", help="language of the text report (default: ko)")
    a = ap.parse_args(argv)

    for pat in a.exclude:
        if not pat or "/" in pat or "\\" in pat:
            ap.error("--exclude: %r is not a directory name pattern (it must be non-empty, without / or \\)" % pat)
    since = until = None
    if a.days is not None:
        since = datetime.datetime.now().astimezone() - datetime.timedelta(days=a.days)
    for opt, value in (("--since", a.since), ("--until", a.until)):
        if value is None:
            continue
        when = parse_cli_time(value)
        if when is None:
            ap.error("%s: cannot read %r as a date or time (YYYY-MM-DD, or YYYY-MM-DDTHH:MM[:SS] with an optional "
                     "Z or +HH:MM)" % (opt, value))
        if opt == "--since":
            since = when
        else:
            until = when
    roots = a.paths or [a.projects]
    skipped = {"dirs": 0, "main_files": 0, "sessions": set()}
    files = find_transcripts(roots, subagents=not a.no_subagents, exclude=a.exclude, skipped=skipped)
    read_main = set(os.path.splitext(os.path.basename(f))[0] for f, _parent, role in files if role == "main")
    skip = skipped["sessions"] - read_main          # a session also read from elsewhere stays in the hook records
    tx = scan_transcripts(files, since, until, subagents=not a.no_subagents, only_session=a.session)
    ctx = scan_ctx_dir(a.ctx_dir, since, until, only_session=a.session, skip_sessions=skip)
    meta = {"projects": [os.path.abspath(r) for r in roots], "since": since.isoformat(timespec="seconds") if since else None,
            "until": until.isoformat(timespec="seconds") if until else None, "subagents": not a.no_subagents,
            "session": a.session, "generated": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "exclude": {"patterns": a.exclude, "dirs": skipped["dirs"], "main_files": skipped["main_files"],
                        "sessions": len(skip)} if a.exclude else None}
    rep = build_report(tx, ctx, meta)
    text = json.dumps(rep, ensure_ascii=False, indent=1) + "\n" if a.json else render_text(rep, a.lang)
    if a.out:
        with open(a.out, "wb") as f:
            f.write(text.encode("utf-8"))
        return 0
    try:
        sys.stdout.reconfigure(errors="replace")       # a console code page must not be able to crash the report
    except Exception:
        pass
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
