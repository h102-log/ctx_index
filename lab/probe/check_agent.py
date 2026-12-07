#!/usr/bin/env python3
"""Agent compaction check: judge one scen_agent / scen_workflow run from the mock request log, the ctx-index
directory of the fake HOME and (optionally) the v1 probe payloads. Exits 1 if a check fails.
Lab tooling; not part of the deliverable.

  python3 check_agent.py .run/out/agent/requests.jsonl .run/home/.claude/ctx-index [.run/out/agent/payloads.jsonl]

G1 and G2 are the gate for the agent pointer: the v1 probe hook's SessionStart output must reach the compacted
agent's next request (G1) and must not reach the main thread (G2). The hook module is imported from hooks/ (the
installed copy must match it). A hook without AGENT_HEADER (1.0.0) is the negative control: then the pointer
checks are replaced by N1 (no pointer anywhere) and N2 (the hook skipped the agent's SessionStart).
"""
import glob, json, os, re, sys

sys.dont_write_bytecode = True                 # importing the hook must not leave __pycache__ in hooks/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "hooks"))
import ctx_index as H                          # nothing runs at import

AGENT_HEADER = getattr(H, "AGENT_HEADER", None)
SUB_MARK = "[[SUBBIG]]"                        # mock_api.py is not imported: it reads sys.argv at import time
FORK_MARK = "<fork-boilerplate>"               # a fork gets its task in a message that starts with this
AGENT_TAG = "[agent]: the user asked"          # mock summary of an agent compaction
PROBE_COMPACT = "PROBE-INJECT-MARKER source=compact"
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
HOOK_CTX = "hook additional context:"          # how the CLI renders a hook's additionalContext
FILE_RE = re.compile(r"파일: (\S[^\n]*?[/\\]agents[/\\]agent-([0-9A-Za-z_-]{1,128})\.md) \(")
SECTION = re.compile("\n## ◇ (\\S+) · ([^\n]*) · (\\d+)B\n\n".encode("utf-8"))
FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if detail == "" else "  -- %s" % (detail,)))
    if not ok:
        FAILED.append(name.split()[0])


def parts(content, kind):
    """Texts of the text blocks (kind "text") or of the tool results (kind "tool_result") of one message."""
    if isinstance(content, str):
        return [content] if kind == "text" else []
    out = []
    for b in content if isinstance(content, list) else []:
        if isinstance(b, dict) and b.get("type") == kind:
            c = b.get("text", "") if kind == "text" else b.get("content")
            out.append(c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict)))
    return out


def typed(r):
    """Text of the user messages without the CLI's <system-reminder> blocks (CLAUDE.md, git status, hook context)."""
    return "\n".join(REMINDER.sub("", t) for m in r.get("messages") or [] if m.get("role") == "user"
                     for t in parts(m.get("content"), "text"))


def hook_text(r):
    """The blocks of user and system messages that carry hook output (2.1.337 sends it as system messages)."""
    return "\n".join(t for m in r.get("messages") or [] if m.get("role") in ("user", "system")
                     for t in parts(m.get("content"), "text") if HOOK_CTX in t)


def opening(r):
    """Typed text of the user messages before the first assistant message: what an agent started from."""
    out = []
    for m in r.get("messages") or []:
        if m.get("role") == "assistant":
            break
        if m.get("role") == "user":
            out += [REMINDER.sub("", t) for t in parts(m.get("content"), "text")]
    return "\n".join(out)


def reply_text(r):
    return "".join(b.get("text", "") for b in r.get("reply") or [] if b.get("type") == "text")


def reply_tools(r):
    return [b.get("name") for b in r.get("reply") or [] if b.get("type") == "tool_use"]


def is_agent(r):
    t = typed(r)
    return SUB_MARK in opening(r) or AGENT_TAG in t or (FORK_MARK in t and SUB_MARK in t)


def denumber(s):
    """Read returns numbered lines; take the numbers off again."""
    return "\n".join(re.sub(r"^\s*\d+(?:\t|→)", "", ln) for ln in s.split("\n"))


def framed(text):
    """A Workflow task as the agent's first row carries it: a "[Workflow harness ..." line, then the
    task text with every line indented by two spaces. This is the indented part."""
    return "\n".join("  " + line for line in text.split("\n"))


def read_jsonl(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def sections(data):
    """(label, size, body) of each section of an agent file, or None if the layout is broken."""
    nl = data.find(b"\n")
    if not data.startswith(b"<!-- ctx-index | agent ") or nl < 0 or not data[:nl].endswith(b" -->"):
        return None
    out, pos = [], nl + 1
    while pos < len(data):
        m = SECTION.match(data, pos)
        if not m:
            return None
        nb = int(m.group(3))
        body = data[m.end():m.end() + nb]
        if len(body) != nb or data[m.end() + nb:m.end() + nb + 1] != b"\n":
            return None
        out.append((m.group(1).decode("utf-8"), nb, body))
        pos = m.end() + nb + 1
    return out


def main(req_log, base, payload_log=None):
    reqs = [r for r in read_jsonl(req_log) if r.get("kind") == "messages"]
    print("hook %s, AGENT_HEADER %s" % (H.VERSION, "present" if AGENT_HEADER else "absent (negative control)"))
    print("requests (n, thread, stop, tools called, probe markers):")
    for r in reqs:
        marks = sorted(set(re.findall(r"PROBE-INJECT-MARKER source=(\w+)", hook_text(r))))
        print("  %3d %-5s %-8s %-24s %s" % (r["n"], "agent" if is_agent(r) else "main", r.get("stop"),
                                            ",".join(reply_tools(r)), ",".join(marks)))
    calls = [b for r in reqs if not is_agent(r) for b in r.get("reply") or []
             if b.get("type") == "tool_use" and b.get("name") in ("Agent", "Task", "Workflow")]
    check("C0 the main thread started one agent", len(calls) == 1, len(calls))
    if not calls:
        return
    inp = calls[0].get("input") or {}
    instr = inp.get("prompt") or (inp.get("args") or {}).get("prompt") or ""
    forked = inp.get("subagent_type") == "fork"
    print("  agent call: %s, subagent_type=%r (fork: %s), run_in_background=%r" % (
        calls[0]["name"], inp.get("subagent_type"), forked, inp.get("run_in_background")))
    comp = [r for r in reqs if "MOCK-COMPACT-SUMMARY" in reply_text(r)]
    acomp = [r for r in comp if "[agent]" in reply_text(r)]
    mcomp = [r for r in comp if "[agent]" not in reply_text(r)]
    check("A1 the agent compacted exactly once", len(acomp) == 1, "%d; requests opening with the marker: %s" % (
        len(acomp), [(r["n"], r.get("stop"), reply_tools(r)) for r in reqs if SUB_MARK in opening(r)]))
    if not acomp:
        return
    an = acomp[0]["n"]
    tag = "MOCK-COMPACT-SUMMARY #%d [agent]" % an
    post = [r for r in reqs if r["n"] > an and tag in typed(r)]
    first = hook_text(post[0]) if post else ""
    check("G1 the compacted agent's next request holds the SessionStart(compact) hook output", PROBE_COMPACT in first,
          "request %s" % (post[0]["n"] if post else "missing"))
    mend = mcomp[0]["n"] if mcomp else float("inf")
    mains = [r for r in reqs if not is_agent(r) and r["n"] <= mend]
    leaks = [r["n"] for r in mains if PROBE_COMPACT in hook_text(r)]
    after = [r["n"] for r in mains if r["n"] > an]
    check("G2 no main request up to the main compaction holds it", not leaks and bool(after),
          "leaks %s; main requests after the agent compaction: %s" % (leaks, after))
    ptr = FILE_RE.search(first)
    reads = [b for r in post for b in r.get("reply") or [] if b.get("type") == "tool_use" and b.get("name") == "Read"]
    got = ""
    for r in reqs:
        for m in r.get("messages") or []:
            for b in m.get("content") if isinstance(m.get("content"), list) else []:
                if isinstance(b, dict) and b.get("type") == "tool_result" and reads and b.get("tool_use_id") == reads[0]["id"]:
                    got = denumber(parts([b], "tool_result")[0])
    if AGENT_HEADER:
        carry = [r for r in reqs if AGENT_HEADER in hook_text(r)]
        check("A2 that request holds AGENT_HEADER and the agents/agent-<id>.md path", AGENT_HEADER in first and bool(ptr))
        check("A3 no other thread's request holds AGENT_HEADER", all(tag in typed(r) for r in carry),
              [r["n"] for r in carry if tag not in typed(r)])
        check("A5 nothing before the agent compaction holds it", all(r["n"] > an for r in carry))
        workflow = calls[0]["name"] == "Workflow"
        check("A4 the agent read the file and got the instruction back",
              bool(instr) and (instr in got or (workflow and "[Workflow harness" in got and framed(instr) in got)), got[:300])
    else:
        anyptr = [r["n"] for r in reqs if FILE_RE.search(hook_text(r))]
        check("N1 no request holds an agent pointer (hook without AGENT_HEADER)", not anyptr, anyptr)
    if mcomp:
        check("M1 the main thread compacted once (/compact)", len(mcomp) == 1, len(mcomp))
        mtag = "MOCK-COMPACT-SUMMARY #%d:" % mcomp[-1]["n"]
        mpost = [r for r in reqs if r["n"] > mcomp[-1]["n"] and mtag in typed(r)]
        mt = hook_text(mpost[0]) if mpost else ""
        check("M2 the main post-compact request holds the turn index and no agent pointer",
              H.HEADER in mt and not FILE_RE.search(mt) and (not AGENT_HEADER or AGENT_HEADER not in mt))
    else:
        check("M1 the main thread compacted once (/compact)", False, 0)
    sdirs = [d for d in glob.glob(os.path.join(base, "*")) if os.path.isdir(d)]
    print("  ctx-index session directories: %s" % [os.path.basename(d) for d in sdirs])
    for d in sdirs:
        epath = os.path.join(d, "events.jsonl")
        ev = read_jsonl(epath) if os.path.isfile(epath) else []
        print("  agent events in %s: %s" % (os.path.basename(d), [(e.get("ev"), e.get("act"), e.get("source"),
              e.get("v"), e.get("afile"), e.get("layout"), e.get("why")) for e in ev if e.get("agent")]))
    if AGENT_HEADER and ptr:
        path = ptr.group(1)
        sdir = os.path.dirname(os.path.dirname(path))
        check("F1 the file lies under the ctx-index base", os.path.realpath(path).startswith(os.path.realpath(base) + os.sep), path)
        data = open(path, "rb").read() if os.path.isfile(path) else b""
        secs = sections(data)
        want = instr.encode("utf-8")
        boxed = framed(instr).encode("utf-8")           # a Workflow task: compared without its frame line and indent
        check("F2 a section of the file holds the instruction byte for byte",
              bool(secs) and any(b == want or (forked and want in b)
                                 or (calls[0]["name"] == "Workflow" and b.startswith(b"[Workflow harness") and b.endswith(b"\n" + boxed))
                                 for _, _, b in secs),
              [(lab, nb) for lab, nb, _ in secs or []])
        check("F3 one agent file in this session", len(glob.glob(os.path.join(sdir, "agents", "*.md"))) == 1)
        epath, cpath = os.path.join(sdir, "events.jsonl"), os.path.join(sdir, "compactions.jsonl")
        ev = read_jsonl(epath) if os.path.isfile(epath) else []
        check("E1 events.jsonl has one agent_inject from this hook version",
              sum(1 for e in ev if e.get("act") == "agent_inject" and e.get("v") == H.VERSION) == 1)
        nb = len(read_jsonl(cpath)) if os.path.isfile(cpath) else 0
        check("E2 the agent compaction added no main compaction boundary", nb == len(mcomp),
              "%d boundaries, %d main compactions" % (nb, len(mcomp)))
    elif not AGENT_HEADER:
        evs = [e for d in sdirs for e in (read_jsonl(os.path.join(d, "events.jsonl")) if os.path.isfile(os.path.join(d, "events.jsonl")) else [])]
        sk = [e for e in evs if e.get("agent") and e.get("ev") == "SessionStart"]
        check("N2 the hook skipped the agent's SessionStart", len(sk) == 1 and sk[0].get("act") == "skip_agent",
              [(e.get("act"), e.get("v")) for e in sk])
    if payload_log and os.path.isfile(payload_log):
        allrows = read_jsonl(payload_log)
        rows = [x for x in allrows if isinstance(x.get("payload"), dict) and x["payload"].get("agent_id")]
        print("  payloads with agent_id (tag, source/trigger, agent_type, keys):")
        for x in rows:
            p = x["payload"]
            print("    %-12s %-8s %-16s %s" % ((x.get("argv") or ["?"])[0], p.get("source") or p.get("trigger") or "",
                                             p.get("agent_type"), ",".join(sorted(p))))
        ss = [x["payload"] for x in rows if (x.get("argv") or [""])[0] == "SS-compact"]
        check("P1 one SessionStart(compact) carried agent_id", len(ss) == 1, len(ss))
        main_sid = {x["payload"].get("session_id") for x in allrows if isinstance(x.get("payload"), dict)
                    and (x.get("argv") or [""])[0] in ("UPS", "SS-other") and not x["payload"].get("agent_id")}
        bad = [x["payload"].get("hook_event_name") for x in allrows if isinstance(x.get("payload"), dict)
               and x["payload"].get("agent_id") and x["payload"].get("hook_event_name") in ("UserPromptSubmit", "Stop")]
        check("P5 no UserPromptSubmit or Stop payload carries agent_id", not bad, bad)
        if ss:
            p = ss[0]
            print("    agent SessionStart: session_id is the main one: %s, transcript_path %r, agent_id %r" % (
                p.get("session_id") in main_sid, p.get("transcript_path"), p.get("agent_id")))
            if AGENT_HEADER:
                check("P2 the pointer names this agent", bool(ptr) and ptr.group(2) == p.get("agent_id"))
            stops = [x["payload"]["agent_transcript_path"] for x in rows
                     if x["payload"].get("agent_id") == p.get("agent_id") and x["payload"].get("agent_transcript_path")]
            stem = os.path.splitext(p.get("transcript_path") or "")[0]
            if stops and stem:
                rel = os.path.relpath(os.path.dirname(stops[-1]), os.path.join(stem, "subagents"))
                check("P3 the agent transcript is in <stem>/subagents or one or two levels below",
                      not rel.startswith("..") and rel.count(os.sep) <= 1, stops[-1])
                check("P4 the agent transcript records a compact boundary",
                      os.path.isfile(stops[-1]) and "compact_boundary" in open(stops[-1], encoding="utf-8").read())
            else:
                print("    no SubagentStop with agent_transcript_path for this agent, or an empty transcript_path")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:4])
    print("FAILED: " + ", ".join(FAILED) if FAILED else "all checks passed")
    sys.exit(1 if FAILED else 0)
