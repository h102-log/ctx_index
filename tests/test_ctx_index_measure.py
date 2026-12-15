# -*- coding: utf-8 -*-
"""Tests for tools/ctx_index_measure.py (completion criterion c).

Synthetic transcripts with a known number of references are scanned and the counts are
compared with the expected values, tool by tool and session by session. The phase 5 rules
(docs/phase5-report.md) have classes of their own: Rules, AgentLayout, Exclusion, AgentRecords.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # make `support` importable however the tests are started
import support as S  # noqa: E402
from support import ci, session_start, stop, ups  # noqa: E402

measure = S.load_module("ctx_index_measure", os.path.join(S.TOOLS, "ctx_index_measure.py"))
SCRIPT = os.path.join(S.TOOLS, "ctx_index_measure.py")

S1 = "aaaaaaaa-1111-4111-8111-111111111111"
S2 = "bbbbbbbb-2222-4222-8222-222222222222"
NIX = "/home/u/.claude/ctx-index/%s" % S1
WIN = "C:\\Users\\me\\.claude\\ctx-index\\%s" % S1

# (id, side, session, tool, input, expected categories, expected label, turn files named)
CASES = [
    ("t01", "main", S1, "Read", {"file_path": NIX + "/turns/0003.md"}, ["turns"], "Read", ["0003"]),
    ("t02", "main", S1, "Read", {"file_path": WIN + "\\turns\\0004.md"}, ["turns"], "Read", ["0004"]),
    ("t03", "main", S1, "Grep", {"pattern": "retry", "path": WIN.replace("\\", "\\\\") + "\\\\turns"}, ["turns"], "Grep", []),
    ("t04", "main", S1, "Grep", {"pattern": "x", "path": NIX, "glob": "turns/*.md"}, ["turns"], "Grep", []),
    ("t05", "main", S1, "Glob", {"pattern": "**/turns/*.md", "path": "/home/u/.claude/ctx-index"}, ["turns"], "Glob", []),
    ("t06", "main", S1, "Bash", {"command": "cd ~/.claude/ctx-index/%s && cat turns/0001.md turns/0002.md" % S1}, ["turns"], "Bash", ["0001", "0002"]),
    ("t07", "main", S1, "Bash", {"command": "cat ~/.claude/ctx-index/%s/meta.json | python -m json.tool" % S1}, ["ctx_other"], "Bash", []),
    ("t08", "main", S1, "Bash", {"command": 'grep -l "timeout" ~/.claude/projects/-w-proj/*.jsonl'}, ["transcript"], "Bash", []),
    ("t09", "main", S1, "Read", {"file_path": "C:\\Users\\me\\.claude\\projects\\C--work-proj\\%s.jsonl" % S1}, ["transcript"], "Read", []),
    ("t10", "main", S1, "Bash", {"command": "ls ~/.claude/projects/"}, [], "Bash", []),
    ("t11", "main", S1, "Bash", {"command": "grep turns README.md && ls turns/"}, [], "Bash", []),
    ("t12", "main", S1, "PowerShell", {"command": "Get-Content %s\\turns\\0003.md; Select-String -Path C:\\Users\\me\\.claude\\projects\\C--w\\*.jsonl -Pattern x" % WIN},
     ["turns", "transcript"], "PowerShell", ["0003"]),
    ("t13", "main", S1, "mcp__fs__read_files", {"args": {"paths": [NIX + "/turns/0007.md"], "opts": {"n": 1}}}, ["turns"], "mcp__fs__read_files", ["0007"]),
    ("t14", "main", S1, "Write", {"file_path": "/work/README.md", "content": "원문은 ~/.claude/ctx-index/<session_id>/turns/ 에 있습니다."},
     ["turns"], "Write(text)", []),
    ("t15", "main", S1, "Edit", {"file_path": NIX + "/turns/0003.md", "old_string": "a", "new_string": "b"}, ["turns"], "Edit", ["0003"]),
    ("t16", "main", S1, "Agent", {"description": "look up", "prompt": "Read %s/turns/0005.md and summarise it" % NIX}, ["turns"], "Agent", ["0005"]),
    ("t17", "main", S1, "Read", {"file_path": "/work/src/turns/0001.md"}, [], "Read", []),
    ("t18", "main", S1, "Read", {"file_path": "/work/ctx-index-notes/turns/x.md"}, [], "Read", []),
    ("t19", "main", S1, "Bash", {"command": "cat my-ctx-index/turns/a; echo ctx-index; python hooks/ctx_index.py"}, [], "Bash", []),
    ("t20", "main", S1, "Bash", {"command": "ls /c/Users/me/.claude/ctx-index/*/turns | head"}, ["turns"], "Bash", []),
    ("t21", "main", S1, "Read", {"file_path": "/mnt/c/Users/me/.claude/ctx-index/%s/index.md" % S1}, ["ctx_other"], "Read", []),
    ("t22", "main", S1, "Bash", {"command": "wc -l $HOME/.claude/projects/-w-proj/%s/subagents/agent-1.jsonl" % S1}, ["transcript"], "Bash", []),
    ("t23", "main", S1, "Write", {"file_path": "C:/Users/me/.claude/ctx-index/%s/notes.md" % S1, "content": "x"}, ["ctx_other"], "Write", []),
    ("t24", "main", S1, "Read", {"file_path": "%USERPROFILE%\\.CLAUDE\\CTX-INDEX\\" + S1 + "\\TURNS\\0009.md"}, ["turns"], "Read", ["0009"]),
    ("t25", "main", S1, "WeirdTool", "a plain string input: " + NIX + "/turns/0011.md", ["turns"], "WeirdTool", ["0011"]),
    ("t26", "main", S1, "WeirdTool", None, [], "WeirdTool", []),
    ("t27", "main", S1, "WeirdTool", [NIX + "\\turns", 5, None, {"deep": [{"er": "x"}]}], ["turns"], "WeirdTool", []),
    ("u01", "sub", S1, "Read", {"file_path": NIX + "/turns/0005.md"}, ["turns"], "Read", ["0005"]),
    ("u02", "sub", S1, "Bash", {"command": "tail -n 5 /home/u/.claude/projects/-w-proj/%s.jsonl" % S1}, ["transcript"], "Bash", []),
    ("u03", "sub", S1, "Bash", {"command": "echo done"}, [], "Bash", []),
    ("v01", "main", S2, "Read", {"file_path": "/home/u/.claude/ctx-index/%s/turns/0001.md" % S2}, ["turns"], "Read", ["0001"]),
    ("v02", "main", S2, "Bash", {"command": "git status"}, [], "Bash", []),
]


def assistant(sid, blocks, ts, **kw):
    e = {"parentUuid": "p", "isSidechain": False, "type": "assistant", "sessionId": sid, "timestamp": ts,
         "message": {"id": "msg_" + ts, "role": "assistant", "model": "claude-test", "content": blocks}}
    e.update(kw)
    return e


def tool_use(case):
    return {"type": "tool_use", "id": "toolu_" + case[0], "name": case[3], "input": case[4]}


def build_tree(root):
    """A ~/.claude/projects look-alike holding CASES plus entries that must not be counted."""
    proj = os.path.join(root, "projects", "-w-proj")
    os.makedirs(os.path.join(proj, S1, "subagents"))
    main1 = [c for c in CASES if c[1] == "main" and c[2] == S1]
    lines = [{"type": "user", "sessionId": S1, "promptId": "p1", "timestamp": "2026-11-20T01:00:00.000Z",
              "message": {"role": "user", "content": "read %s/turns/0001.md please" % NIX}},
             assistant(S1, [{"type": "text", "text": "I will read %s/turns/0001.md" % NIX}], "2026-11-20T01:00:01.000Z")]
    for i, c in enumerate(main1):
        ts = "2026-11-%02dT02:%02d:00.000Z" % (20 + i % 5, i)
        if i == 3:                                   # two tool calls in one entry
            continue
        blocks = [tool_use(c)] + ([tool_use(main1[3])] if i == 2 else [])
        lines.append(assistant(S1, blocks, ts))
        lines.append({"type": "user", "sessionId": S1, "timestamp": ts, "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_" + c[0], "content": "result mentions %s/turns/0099.md and ~/.claude/projects/x/y.jsonl" % NIX}]}})
    lines += [
        {"type": "system", "subtype": "compact_boundary", "sessionId": S1, "timestamp": "2026-11-21T00:00:00.000Z", "content": "Conversation compacted"},
        {"type": "system", "subtype": "compact_boundary", "sessionId": S1, "timestamp": "2026-11-23T00:00:00.000Z", "content": "Conversation compacted"},
        {"type": "system", "subtype": "stop_hook_summary", "sessionId": S1, "timestamp": "2026-11-23T00:00:01.000Z"},
        {"type": "attachment", "sessionId": S1, "attachment": {"type": "hook_additional_context", "content": [
            "SessionStart hook additional context: 디렉터리: %s/turns" % NIX, {"type": "tool_use", "id": "toolu_fake", "name": "Read", "input": {"file_path": NIX + "/turns/0001.md"}}]}},
        {"type": "api-request-blob", "sessionId": S1, "message": {"content": [{"type": "tool_use", "id": "toolu_blob", "name": "Read", "input": {"file_path": NIX + "/turns/0001.md"}}]}},
        assistant(S1, [tool_use(main1[0])], "2026-11-24T05:00:00.000Z"),            # the same tool call id again
        assistant(S1, "a string instead of blocks mentioning tool_use", "2026-11-24T05:00:01.000Z"),
        assistant(S1, [{"type": "tool_use"}, "junk", None, {"type": "thinking", "thinking": NIX + "/turns/0001.md tool_use"}], "2026-11-24T05:00:02.000Z"),
    ]
    with open(os.path.join(proj, S1 + ".jsonl"), "wb") as f:
        for e in lines:
            f.write(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
        f.write(b'{"type":"assistant","message":{"content":[{"type":"tool_use","id":"toolu_cut","name":"Read","input":{"file_pa\n')
        f.write(b'\xff\xfe not json but mentions "tool_use"\n\n')
        f.write(b'["tool_use"]\n"tool_use"\n')
    with open(os.path.join(proj, S1, "subagents", "agent-abc123.jsonl"), "wb") as f:
        for i, c in enumerate([c for c in CASES if c[1] == "sub"]):
            e = assistant(S1, [tool_use(c)], "2026-11-22T03:%02d:00.000Z" % i, isSidechain=True, agentId="abc123")
            f.write(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
    with open(os.path.join(proj, S1, "subagents", "agent-abc123.meta.json"), "wb") as f:
        f.write(b'{"agentType":"general-purpose"}')
    with open(os.path.join(proj, S2 + ".jsonl"), "wb") as f:                        # a fork: starts with a copy of S1's history
        copied = assistant(S2, [tool_use(main1[0]), tool_use(main1[1])], "2026-11-20T02:00:00.000Z")
        f.write(json.dumps(copied, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
        for i, c in enumerate([c for c in CASES if c[2] == S2]):
            e = assistant(S2, [tool_use(c)], "2026-11-25T04:%02d:00.000Z" % i)
            f.write(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
    os.utime(os.path.join(proj, S1 + ".jsonl"), (1000000000, 1000000000))            # the original is older than its fork
    with open(os.path.join(proj, "notes.txt"), "wb") as f:
        f.write(("not a transcript: " + NIX + "/turns/0001.md").encode("utf-8"))
    os.makedirs(os.path.join(root, "projects", "-empty-proj", "memory"))
    open(os.path.join(root, "projects", "-empty-proj", "empty.jsonl"), "wb").close()
    return os.path.join(root, "projects")


def expected(cases):
    total = dict((c, {"main": 0, "sub": 0}) for c in measure.CATEGORIES)
    by_tool = {}
    for _id, side, _sid, _tool, _inp, cats, label, _files in cases:
        for c in cats:
            total[c][side] += 1
            by_tool.setdefault(label, dict((x, {"main": 0, "sub": 0}) for x in measure.CATEGORIES))[c][side] += 1
    return total, by_tool


class Classification(unittest.TestCase):
    """The counting rule itself, one tool call at a time."""

    def test_c_every_case_is_classified_as_expected(self):
        for cid, _side, _sid, tool, inp, cats, label, files in CASES:
            got, got_label, got_files, _w = measure.classify_call(tool, inp)
            self.assertEqual(sorted(k for k, v in got.items() if v), sorted(cats), cid)
            self.assertEqual(got_label, label, cid)
            self.assertEqual(got_files, files, cid)

    def test_c_both_path_separators_and_their_mixtures_count(self):
        tail = ["ctx-index", S1, "turns", "0003.md"]
        heads = ["C:{s}Users{s}me{s}.claude", "{s}home{s}u{s}.claude", "~{s}.claude", "$HOME{s}.claude", "%USERPROFILE%{s}.claude",
                 "{s}c{s}Users{s}me{s}.claude", "{s}{s}server{s}share{s}.claude"]
        seps = ["/", "\\", "\\\\", "//", "\\/", "/\\"]
        n = 0
        for head in heads:
            for a in seps:
                for b in seps:
                    path = head.format(s=a) + a + b.join(tail)
                    for tool, inp in (("Read", {"file_path": path}), ("Bash", {"command": 'cat "%s" | head -3' % path}),
                                      ("Grep", {"pattern": "x", "path": path.rsplit(b, 1)[0]})):
                        cats = measure.classify_call(tool, inp)[0]
                        self.assertEqual((cats["turns"], cats["ctx_other"], cats["transcript"]), (True, False, False), (tool, path))
                        n += 1
                    tx = head.format(s=a) + a + b.join(["projects", "-w-proj", S1 + ".jsonl"])
                    cats = measure.classify_call("Read", {"file_path": tx})[0]
                    self.assertEqual((cats["turns"], cats["ctx_other"], cats["transcript"]), (False, False, True), tx)
        self.assertEqual(n, 7 * 6 * 6 * 3)

    def test_c_json_escaped_windows_paths_as_they_appear_in_a_transcript(self):
        """A transcript line stores "C:\\Users\\..." JSON-escaped; after parsing, the path has single backslashes."""
        line = json.dumps({"type": "tool_use", "id": "x", "name": "Read", "input": {"file_path": WIN + "\\turns\\0001.md"}})
        self.assertIn("\\\\turns\\\\0001.md", line)
        cats = measure.classify_call("Read", json.loads(line)["input"])[0]
        self.assertTrue(cats["turns"])

    def test_c_near_misses_are_not_counted(self):
        misses = ["ctx-index", "turns/0001.md", "/home/u/.claude/ctx_index/x/turns/0001.md", "/home/u/.claude/ctx-indexes/x/turns/1.md",
                  "/home/u/.claude/my-ctx-index/x/turns/1.md", "ctx-index and turns as plain words", "/x/ctx-index.bak/turns/",
                  "~/.claude/projects", "~/.claude/projects/-w/", "session.jsonl", "/tmp/data.jsonl and ~/.claude/settings.json",
                  "~/.claude/projects-old/a.jsonl", "~/.claude/projects/a.jsonlines", "~/.claude/project/a.jsonl"]
        for text in misses:
            cats = measure.classify_call("Bash", {"command": text})[0]
            self.assertEqual((cats["turns"], cats["transcript"]), (False, False), text)
        self.assertTrue(measure.classify_call("Bash", {"command": "ls ~/.claude/ctx-index"})[0]["ctx_other"])

    def test_c_write_targets_under_ctx_index_are_flagged(self):
        self.assertTrue(measure.classify_call("Write", {"file_path": NIX + "/turns/0001.md", "content": "x"})[3])
        self.assertTrue(measure.classify_call("NotebookEdit", {"notebook_path": WIN + "\\x.ipynb", "new_source": "x"})[3])
        self.assertFalse(measure.classify_call("Write", {"file_path": "/w/a.md", "content": NIX + "/turns/0001.md"})[3])
        self.assertFalse(measure.classify_call("Read", {"file_path": NIX + "/turns/0001.md"})[3])
        self.assertEqual(measure.classify_call("Edit", {"file_path": "/w/a.md", "old_string": "~/.claude/projects/x.jsonl", "new_string": ""})[1], "Edit(text)")
        self.assertEqual(measure.classify_call("Write", {"file_path": "/w/a.md", "content": "nothing"})[1], "Write")

    def test_c_strings_of_walks_nested_inputs(self):
        self.assertEqual(measure.strings_of({"a": ["x", {"b": "y", "c": [1, None, ("z",)]}], "d": 5}), ["x", "y", "z"])
        deep = "leaf"
        for _ in range(50):
            deep = [deep]
        self.assertEqual(measure.strings_of(deep), [])           # bounded depth, no recursion error

    def test_c_parse_time(self):
        utc = measure.parse_time("2026-11-26T00:49:59.491Z")
        self.assertEqual(utc.isoformat(), "2026-11-26T00:49:59.491000+00:00")
        self.assertEqual(measure.parse_time("2026-11-26T09:49:59+09:00"), measure.parse_time("2026-11-26T00:49:59Z"))
        self.assertEqual(measure.parse_time("2026-11-26T09:49:59+0900"), measure.parse_time("2026-11-26T00:49:59Z"))
        self.assertIsNotNone(measure.parse_time("2026-11-26").tzinfo)
        self.assertIsNotNone(measure.parse_time("2026-11-26 10:00:00").tzinfo)
        for bad in (None, 5, "", "yesterday", "2026-13-45", "2026-11-26T99:00:00Z"):
            self.assertIsNone(measure.parse_time(bad), bad)


class Counting(unittest.TestCase):
    """Whole transcripts with a known number of references."""

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="ctxidx-measure-")
        cls.projects = build_tree(cls.root)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def scan(self, **kw):
        subagents = kw.pop("subagents", True)
        files = measure.find_transcripts([self.projects], subagents=subagents)
        return measure.scan_transcripts(files, subagents=subagents, **kw)

    def totals(self, res):
        out = dict((c, {"main": 0, "sub": 0}) for c in measure.CATEGORIES)
        for s in res["sessions"].values():
            for c in measure.CATEGORIES:
                for side in ("main", "sub"):
                    out[c][side] += s["calls"][c][side]
        return out

    def test_c_reference_counts_match_the_known_values(self):
        res = self.scan()
        want_total, want_by_tool = expected(CASES)
        self.assertEqual(self.totals(res), want_total)
        # the same numbers written out, so that a mistake in the table above cannot hide a mistake in the script
        self.assertEqual(self.totals(res), {"turns": {"main": 16, "sub": 1}, "transcript": {"main": 4, "sub": 1},
                                            "ctx_other": {"main": 3, "sub": 0}, "agents": {"main": 0, "sub": 0}})
        self.assertEqual(res["by_tool"], want_by_tool)
        flat = dict((tool, tuple(v[c]["main"] + v[c]["sub"] for c in measure.CATEGORIES)) for tool, v in res["by_tool"].items())
        self.assertEqual(flat, {"Read": (5, 1, 1, 0), "Grep": (2, 0, 0, 0), "Glob": (1, 0, 0, 0), "Bash": (2, 3, 1, 0),
                                "PowerShell": (1, 1, 0, 0), "mcp__fs__read_files": (1, 0, 0, 0), "Write(text)": (1, 0, 0, 0),
                                "Edit": (1, 0, 0, 0), "Agent": (1, 0, 0, 0), "WeirdTool": (2, 0, 0, 0), "Write": (0, 0, 1, 0)})
        self.assertEqual(res["turns_by_wildcard"], {"main": 0, "sub": 0})
        self.assertEqual((res["files_workflow"], res["files_other"], res["agent_compact_boundaries"]), (0, 0, 0))

    def test_c_counts_per_session_and_tool_calls(self):
        res = self.scan()
        self.assertEqual(sorted(res["sessions"]), [S1, S2])
        s1, s2 = res["sessions"][S1], res["sessions"][S2]
        self.assertEqual(s1["tool_calls"], {"main": 27, "sub": 3})
        self.assertEqual(s2["tool_calls"], {"main": 2, "sub": 0})
        self.assertEqual((s1["calls"]["turns"], s2["calls"]["turns"]), ({"main": 15, "sub": 1}, {"main": 1, "sub": 0}))
        self.assertEqual(s1["calls"]["transcript"], {"main": 4, "sub": 1})
        self.assertEqual(s1["compact_boundaries"], 2)
        self.assertEqual(s2["compact_boundaries"], 0)
        self.assertEqual(sorted(s1["turn_files"]), ["0001", "0002", "0003", "0004", "0005", "0007", "0009", "0011"])
        self.assertEqual(s1["turn_files"]["0003"], 3)            # t01, t12, t15
        self.assertEqual(s1["turn_files"]["0005"], 2)            # t16 (main) and u01 (subagent)
        self.assertEqual(sorted(s2["turn_files"]), ["0001"])

    def test_c_duplicated_tool_calls_are_counted_once(self):
        res = self.scan()
        self.assertEqual(res["duplicates"], 3)                   # t01 repeated in S1, t01 + t02 copied into the fork

    def test_c_files_and_unparsable_lines(self):
        res = self.scan()
        self.assertEqual(res["files"], {"main": 3, "sub": 1})    # S1, S2, empty.jsonl + the agent file; notes.txt and *.meta.json ignored
        self.assertEqual(res["bad_lines"], 2)
        self.assertEqual(res["unreadable"], [])

    def test_c_write_under_ctx_index_is_reported(self):
        res = self.scan()
        self.assertEqual([(w["tool"], w["session"]) for w in res["writes"]], [("Edit", S1), ("Write", S1)])

    def test_c_subagent_transcripts_can_be_left_out(self):
        res = self.scan(subagents=False)
        self.assertEqual(res["files"], {"main": 3, "sub": 0})
        self.assertEqual(self.totals(res), {"turns": {"main": 16, "sub": 0}, "transcript": {"main": 4, "sub": 0},
                                            "ctx_other": {"main": 3, "sub": 0}, "agents": {"main": 0, "sub": 0}})
        self.assertIsNone(res["agent_compact_boundaries"])                 # cannot be counted without the agent files

    def test_c_sidechain_entries_inside_a_main_transcript_count_as_subagent(self):
        d = tempfile.mkdtemp(prefix="ctxidx-side-")
        try:
            with open(os.path.join(d, "s.jsonl"), "wb") as f:
                for i, side in enumerate((False, True, True)):
                    e = assistant("sess-x", [{"type": "tool_use", "id": "t%d" % i, "name": "Read", "input": {"file_path": NIX + "/turns/0001.md"}}],
                                  "2026-11-20T01:00:0%d.000Z" % i, isSidechain=side)
                    f.write(json.dumps(e).encode("utf-8") + b"\n")
            res = measure.scan_transcripts(measure.find_transcripts([d]))
            self.assertEqual(res["sessions"]["sess-x"]["calls"]["turns"], {"main": 1, "sub": 2})
            res = measure.scan_transcripts(measure.find_transcripts([d]), subagents=False)
            self.assertEqual(res["sessions"]["sess-x"]["calls"]["turns"], {"main": 1, "sub": 0})
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_c_time_window(self):
        t = measure.parse_time
        res = self.scan(since=t("2026-11-22T00:00:00Z"))
        late = [c for c in CASES if c[1] == "sub" or c[2] == S2]
        idx = dict((c[0], i) for i, c in enumerate([c for c in CASES if c[1] == "main" and c[2] == S1]))
        late += [c for c in CASES if c[0] in idx and 20 + idx[c[0]] % 5 >= 22]
        self.assertEqual(self.totals(res), expected(late)[0])
        self.assertEqual(res["sessions"][S1]["compact_boundaries"], 1)
        res = self.scan(until=t("2026-11-20T00:00:00Z"))
        self.assertEqual(self.totals(res), expected([])[0])
        res = self.scan(since=t("2026-11-25T00:00:00Z"), until=t("2026-11-26T00:00:00Z"))
        self.assertEqual(sorted(res["sessions"]), [S2])
        self.assertEqual(self.totals(res)["turns"], {"main": 1, "sub": 0})

    def test_c_single_session_filter(self):
        res = self.scan(only_session=S2)
        self.assertEqual(sorted(res["sessions"]), [S2])
        self.assertEqual(res["sessions"][S2]["calls"]["turns"], {"main": 1, "sub": 0})

    def test_c_explicit_files_and_missing_paths(self):
        one = os.path.join(self.projects, "-w-proj", S2 + ".jsonl")
        res = measure.scan_transcripts(measure.find_transcripts([one, os.path.join(self.root, "does-not-exist")]))
        self.assertEqual(res["files"], {"main": 1, "sub": 0})
        self.assertEqual(res["sessions"][S2]["calls"]["turns"], {"main": 3, "sub": 0})      # without S1 its copied calls count here
        self.assertEqual(measure.scan_transcripts(measure.find_transcripts([]))["sessions"], {})

    def test_c_scanning_is_read_only(self):
        def snapshot():
            out = {}
            for d, _dirs, files in os.walk(self.root):
                for n in files:
                    p = os.path.join(d, n)
                    with open(p, "rb") as f:
                        out[p] = (os.path.getmtime(p), f.read())
            return out
        before = snapshot()
        self.scan()
        measure.scan_ctx_dir(os.path.join(self.root, "projects"))
        self.assertEqual(snapshot(), before)


class HookRecords(unittest.TestCase):
    """The second half of the report: what the hook itself recorded (real hook, real files)."""

    @classmethod
    def setUpClass(cls):
        cls.sb = S.Sandbox().enter()
        sb = cls.sb
        for i in range(1, 4):
            sb.feed(ups("질문 %d" % i, "p%d" % i, S1))
            sb.feed(stop("답변 %d 입니다. 내용이 이어집니다." % i, "p%d" % i, S1))
        sb.feed(session_start(sid=S1))
        sb.feed(ups("답이 없는 질문", "p4", S1))
        sb.feed(stop("요청 없는 답변입니다. 내용.", "p-orphan", S1))
        sb.feed(ups("서브에이전트 입력", "p5", S1, agent_id="agent-1"))
        sb.feed(session_start(sid=S1, pid="p4"))
        for i in range(1, 61):
            sb.feed(ups(S.REQ_BIG[i % 5] + " #%d" % i, "q%d" % i, S2))
            sb.feed(stop(S.ANS_BIG[i % 4], "q%d" % i, S2))
        sb.feed(session_start(sid=S2))
        sb.feed(session_start(sid="cccccccc-3333-4333-8333-333333333333"))          # compaction of a session without turns
        ci.log_error("lock", "timeout waiting for the session lock; continuing without it", S1)
        ci.log_error("main", "Traceback ...", None)
        with open(os.path.join(sb.sdir(S1), "events.jsonl"), "ab") as f:
            f.write(b"not json\n[1]\n")
        os.makedirs(os.path.join(sb.base, "dddddddd-empty"))
        cls.res = measure.scan_ctx_dir(sb.base)

    @classmethod
    def tearDownClass(cls):
        cls.sb.leave()
        cls.sb.destroy()

    def test_c_turns_compactions_and_injections(self):
        s1, s2 = self.res["sessions"][S1], self.res["sessions"][S2]
        self.assertEqual((s1["turns"], s1["turn_files"], s1["unanswered"]), (5, 5, 1))
        self.assertEqual(s1["kinds"], {"user": 4, "orphan": 1})
        self.assertEqual((s1["compactions"], s1["injections"], s1["stages"]), (2, 2, {"full": 2}))
        self.assertEqual((s2["turns"], s2["compactions"], s2["injections"], s2["folded"]), (60, 1, 1, 5))
        self.assertEqual(list(s2["stages"]), ["2a"])
        self.assertLessEqual(s2["max_utf16"], 6000)
        self.assertGreater(s2["max_chars"], 3000)
        empty = self.res["sessions"]["cccccccc-3333-4333-8333-333333333333"]
        self.assertEqual((empty["turns"], empty["compactions"], empty["injections"], empty["stages"]), (0, 1, 0, {"empty": 1}))
        self.assertEqual(self.res["sessions"]["dddddddd-empty"]["turns"], 0)

    def test_c_errors_events_and_timings(self):
        s1 = self.res["sessions"][S1]
        self.assertEqual((s1["errors"], self.res["root_errors"]), (1, 1))
        self.assertEqual(self.res["error_where"], {"lock": 1, "main": 1})
        self.assertEqual(s1["events"], {"UserPromptSubmit": 5, "Stop": 4, "SessionStart": 2})
        self.assertEqual(s1["actions"], {"new_turn": 4, "answer": 3, "orphan_turn": 1, "skip_agent": 1, "inject": 2})
        self.assertEqual((s1["agent_inputs"], s1["answer_src"]), (1, {"payload": 4}))
        self.assertEqual(self.res["bad_lines"], 2)
        self.assertEqual(len(self.res["ms"]), 11 + 121 + 1)
        self.assertEqual(self.res["ms"], sorted(self.res["ms"]))
        self.assertEqual(s1["hook"]["version"], ci.VERSION)

    def test_c_time_window_applies_to_hook_records(self):
        future = measure.parse_time("2999-01-01")
        res = measure.scan_ctx_dir(self.sb.base, since=future)
        self.assertEqual((res["sessions"][S1]["compactions"], res["sessions"][S1]["errors"], res["root_errors"], res["ms"]), (0, 0, 0, []))
        self.assertEqual(res["sessions"][S1]["turns"], 5)        # the turn count is the current state of the index
        res = measure.scan_ctx_dir(self.sb.base, only_session=S2)
        self.assertEqual(sorted(res["sessions"]), [S2])

    def test_c_missing_or_broken_directory(self):
        res = measure.scan_ctx_dir(os.path.join(self.sb.root, "nope"))
        self.assertEqual((res["exists"], res["sessions"]), (False, {}))
        d = tempfile.mkdtemp(prefix="ctxidx-broken-")
        try:
            os.makedirs(os.path.join(d, "sess", "turns"))
            for name, blob in (("meta.json", b"\x00garbage"), ("compactions.jsonl", b'{"chars":"x","stage":null}\n\xff\n'),
                               ("events.jsonl", b'{"ms":"slow","ev":5}\n'), ("errors.jsonl", b"{}\n")):
                with open(os.path.join(d, "sess", name), "wb") as f:
                    f.write(blob)
            with open(os.path.join(d, "errors.jsonl"), "wb") as f:
                f.write(b"\xff\xfe")
            res = measure.scan_ctx_dir(d)
            self.assertEqual((res["sessions"]["sess"]["turns"], res["sessions"]["sess"]["compactions"], res["sessions"]["sess"]["errors"]), (0, 1, 1))
        finally:
            shutil.rmtree(d, ignore_errors=True)


class Report(unittest.TestCase):
    """The command line: text and JSON output, files, encodings."""

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="ctxidx-report-")
        cls.projects = build_tree(cls.root)
        cls.sb = S.Sandbox().enter()
        for i in range(1, 3):
            cls.sb.feed(ups("질문 %d" % i, "p%d" % i, S1))
            cls.sb.feed(stop("답변 %d 입니다. 내용이 이어집니다." % i, "p%d" % i, S1))
        cls.sb.feed(session_start(sid=S1))
        cls.sb.feed(ups("fork 한 세션의 질문", "p1", S2))
        cls.args = ["--projects", cls.projects, "--ctx-dir", cls.sb.base]

    @classmethod
    def tearDownClass(cls):
        cls.sb.leave()
        cls.sb.destroy()
        shutil.rmtree(cls.root, ignore_errors=True)

    def run_cli(self, *extra, **kw):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")        # a pipe would otherwise get the ANSI code page on Windows
        env.update(kw.get("env") or {})
        return subprocess.run([sys.executable, SCRIPT] + self.args + list(extra), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)

    def test_c_json_report(self):
        cp = self.run_cli("--json")
        self.assertEqual((cp.returncode, cp.stderr), (0, b""))
        rep = json.loads(cp.stdout.decode("utf-8"))
        self.assertEqual(rep["references"], {"turns": {"main": 16, "sub": 1}, "transcript": {"main": 4, "sub": 1},
                                             "ctx_other": {"main": 3, "sub": 0}, "agents": {"main": 0, "sub": 0}})
        self.assertEqual(rep["references_detail"], {"turns_by_wildcard": {"main": 0, "sub": 0}})
        self.assertEqual((rep["transcripts"]["files"], rep["transcripts"]["files_workflow"], rep["transcripts"]["files_other"]),
                         ({"main": 3, "sub": 1}, 0, 0))
        self.assertEqual((rep["agents"]["sessions"], rep["agents"]["cli_boundaries"]), ([], 0))
        self.assertEqual((rep["hook"]["slow"]["n"], sorted(rep["hook"]["ms_by_act"])), (0, ["answer", "inject", "new_turn"]))
        self.assertIsNone(rep["meta"]["exclude"])
        self.assertEqual(rep["transcripts"]["tool_calls"], {"main": 29, "sub": 3})
        self.assertEqual(rep["transcripts"]["duplicates"], 3)
        rows = dict((r["session"], r) for r in rep["sessions"])
        self.assertEqual((rows[S1]["ref_turns"], rows[S1]["ref_transcript"], rows[S1]["ref_ctx_other"], rows[S1]["turn_files_named"]), (16, 5, 3, 8))
        self.assertEqual((rows[S1]["turns"], rows[S1]["compactions"], rows[S1]["injections"], rows[S1]["compact_boundaries"]), (2, 1, 1, 2))
        self.assertEqual((rows[S2]["ref_turns"], rows[S2]["turns"], rows[S2]["injections"]), (1, 1, 0))
        self.assertEqual((rep["sessions_with_injection"], rep["sessions_with_injection_and_turns_reference"]), (1, 1))
        self.assertEqual((rep["hook"]["turns"], rep["hook"]["compactions"], rep["hook"]["injections"], rep["hook"]["stages"]), (3, 1, 1, {"full": 1}))
        self.assertEqual(len(rep["writes_under_ctx_index"]), 2)
        self.assertEqual(rep["by_tool"]["Bash"]["transcript"], {"main": 2, "sub": 1})

    def test_c_text_report(self):
        cp = self.run_cli()
        self.assertEqual((cp.returncode, cp.stderr), (0, b""))
        text = cp.stdout.decode("utf-8")
        lines = [" ".join(line.split()) for line in text.split("\n")]
        self.assertIn("턴 파일 (ctx-index/…/turns/) 16 1 17", lines)
        self.assertIn("트랜스크립트 (.claude/projects/….jsonl) 4 1 5", lines)
        self.assertIn("ctx-index 기타 (meta.json 등) 3 0 3", lines)
        self.assertIn("에이전트 지시 파일 (ctx-index/…/agents/) 0 0 0", lines)
        self.assertIn("전체 도구 호출 29 3 32", lines)
        self.assertIn("도구 턴 파일 트랜스크립트 ctx-index 기타 에이전트 지시 파일", lines)
        self.assertIn("Read 5 1 1 0", lines)
        self.assertIn("Bash 2 3 1 0", lines)
        self.assertIn("Write(text) 1 0 0 0", lines)
        self.assertIn("읽은 파일: 메인 트랜스크립트 3개, 서브에이전트 트랜스크립트 1개(Workflow 에이전트 0개 포함), "
                      "그 밖의 JSONL 0개(읽지 않음) · 세션 2개", lines)
        self.assertIn("100ms를 넘은 훅 호출: 없음", lines)
        self.assertIn("[5] 에이전트 압축 (서브에이전트 · Workflow 에이전트, 부모 세션별)", lines)
        self.assertNotIn("턴 파일 중 경로에 turns가 없는 호출", text)
        self.assertIn("주입이 있었던 세션 1개 중 턴 파일을 참조한 세션: 1개", lines)
        self.assertIn("%s 2 1 2 1 16 8 5 0" % S1, lines)
        self.assertIn("%s 1 0 0 0 1 1 0 0" % S2, lines)
        self.assertTrue(any(line.startswith("압축 1회 · 주입 1회 · 접기 단계: full 1") for line in lines))
        self.assertTrue(any(line.startswith("경고: 쓰기 도구가 ctx-index 아래를 대상으로 한 호출 2건") for line in lines))
        self.assertNotIn(chr(0xC815) + chr(0xBCF8), text)

    def test_c_out_file_is_utf8(self):
        out = os.path.join(self.root, "report.txt")
        cp = self.run_cli("--out", out, env={"PYTHONIOENCODING": "ascii", "LC_ALL": "C", "PYTHONUTF8": "0"})
        self.assertEqual((cp.returncode, cp.stdout, cp.stderr), (0, b"", b""))
        with open(out, "rb") as f:
            self.assertIn("ctx-index 실사용 측정", f.read().decode("utf-8"))

    def test_c_ascii_console_cannot_crash_the_report(self):
        cp = self.run_cli(env={"PYTHONIOENCODING": "ascii", "LC_ALL": "C", "PYTHONUTF8": "0"})
        self.assertEqual((cp.returncode, cp.stderr), (0, b""))
        self.assertIn(b"16", cp.stdout)

    def test_c_options(self):
        rep = json.loads(self.run_cli("--json", "--no-subagents").stdout.decode("utf-8"))
        self.assertEqual(rep["references"]["turns"], {"main": 16, "sub": 0})
        rep = json.loads(self.run_cli("--json", "--session", S2).stdout.decode("utf-8"))
        self.assertEqual([r["session"] for r in rep["sessions"]], [S2])
        rep = json.loads(self.run_cli("--json", "--since", "2026-11-25", "--until", "2026-11-26").stdout.decode("utf-8"))
        self.assertEqual(rep["references"]["turns"], {"main": 1, "sub": 0})
        rep = json.loads(self.run_cli("--json", "--days", "0.0001").stdout.decode("utf-8"))
        self.assertEqual(rep["references"]["turns"], {"main": 0, "sub": 0})
        self.assertEqual(self.run_cli("--since", "not-a-date").returncode, 2)
        rep = json.loads(self.run_cli("--json", "--since", "2026-11-25T00:00", "--until", "2026-11-26 00:00").stdout.decode("utf-8"))
        self.assertEqual(rep["references"]["turns"], {"main": 1, "sub": 0})          # a time without seconds is a time
        for opt, bad in (("--since", "2026-11-25T13"), ("--since", "2026-11-25T13:00+09"), ("--until", "2026-11-25T13:00+09:75"),
                         ("--until", "2026-11-25x")):
            cp = self.run_cli(opt, bad)
            self.assertEqual((cp.returncode, cp.stdout), (2, b""), bad)          # not read as a bare date any more
            self.assertIn(opt.encode("ascii"), cp.stderr)
        one = os.path.join(self.projects, "-w-proj", S2 + ".jsonl")
        rep = json.loads(self.run_cli("--json", one).stdout.decode("utf-8"))
        self.assertEqual(rep["transcripts"]["files"], {"main": 1, "sub": 0})

    def test_c_defaults_point_into_the_home_directory(self):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        env.pop("CTX_INDEX_DIR", None)                           # set by the sandbox of this test class
        cp = subprocess.run([sys.executable, SCRIPT, "--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(cp.returncode, 0)
        rep = json.loads(cp.stdout.decode("utf-8"))
        self.assertEqual(rep["meta"]["projects"], [os.path.join(S.FAKE_HOME, ".claude", "projects")])
        self.assertEqual(rep["hook"]["dir"], os.path.join(S.FAKE_HOME, ".claude", "ctx-index"))

    def test_c_empty_everything(self):
        cp = subprocess.run([sys.executable, SCRIPT, "--projects", os.path.join(self.root, "none"), "--ctx-dir", os.path.join(self.root, "none2")],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual((cp.returncode, cp.stderr), (0, b""))
        self.assertIn("트랜스크립트를 찾지 못했습니다", cp.stdout.decode("utf-8"))

    def test_c_display_width(self):
        self.assertEqual([measure.display_width(x) for x in ("abc", "한글", "a한b", "…", "")], [3, 4, 4, 1, 0])


# =============================================================================== phase 5
NIXROOT = "/home/u/.claude/ctx-index"
WINROOT = "C:\\Users\\me\\.claude\\ctx-index"
S3 = "cccccccc-3333-4333-8333-333333333333"
S4 = "dddddddd-4444-4444-8444-444444444444"


def write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        for e in rows:
            f.write(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
    return path


def boundary(sid, ts, uuid=None, **kw):
    e = {"type": "system", "subtype": "compact_boundary", "sessionId": sid, "timestamp": ts, "content": "Conversation compacted"}
    if uuid:
        e["uuid"] = uuid
    e.update(kw)
    return e


def call(cid, tool, inp, sid, ts, **kw):
    return assistant(sid, [{"type": "tool_use", "id": cid, "name": tool, "input": inp}], ts, **kw)


def snapshot(root):
    out = {}
    for d, _dirs, files in os.walk(root):
        for n in files:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                out[p] = (os.path.getmtime(p), f.read())
    return out


def run_measure(*args, **kw):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.update(kw.get("env") or {})
    return subprocess.run([sys.executable, SCRIPT] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)


def text_lines(cp):
    return [" ".join(line.split()) for line in cp.stdout.decode("utf-8").split("\n")]


class Rules(unittest.TestCase):
    """The rules added in phase 5, one call or one value at a time."""

    def cats(self, tool, inp):
        got, _label, _files, _writes, via = measure.classify_detail(tool, inp)
        return sorted(k for k, v in got.items() if v), via

    def test_c_md_wildcards_next_to_ctx_index_count_as_turn_lookups(self):
        hits = [("Grep", {"pattern": "retry", "path": NIXROOT, "glob": "**/*.md"}),
                ("Grep", {"pattern": "retry", "path": WIN, "glob": "*.md", "output_mode": "content"}),
                ("Glob", {"pattern": "**/*.md", "path": "~/.claude/ctx-index"}),
                ("Glob", {"pattern": "*.md", "path": WINROOT + "\\" + S1}),
                ("Bash", {"command": 'rg -n -g "*.md" retry ~/.claude/ctx-index'}),
                ("Bash", {"command": "grep -rn retry --include=*.md ~/.claude/ctx-index/%s" % S1}),
                ("Bash", {"command": "find ~/.claude/ctx-index -name \\*.md | xargs grep -l retry"}),
                ("Bash", {"command": "rg retry %s -g '**/*.md'" % NIX}),
                ("PowerShell", {"command": "Get-ChildItem %s -Filter *.md -Recurse | Select-String retry" % WINROOT}),
                ("Bash", {"command": "ls ~/.claude/ctx-index/**/*.MD"})]
        for tool, inp in hits:
            self.assertEqual(self.cats(tool, inp), (["turns"], "wildcard"), (tool, inp))
        misses = [("Bash", {"command": "cat ~/.claude/ctx-index/%s/*.md" % S1}),      # <dir>/*.md: that is index.md there
                  ("Bash", {"command": "rg -g '!*.md' retry ~/.claude/ctx-index"}),
                  ("Glob", {"pattern": "*.mdx", "path": NIXROOT}),
                  ("Glob", {"pattern": "*.md-old", "path": NIXROOT}),
                  ("Bash", {"command": "ls ~/.claude/ctx-index/x*.md"})]
        for tool, inp in misses:
            self.assertEqual(self.cats(tool, inp), (["ctx_other"], None), (tool, inp))
        self.assertEqual(self.cats("Grep", {"pattern": "x", "path": "/work", "glob": "**/*.md"}), ([], None))
        self.assertEqual(self.cats("Read", {"file_path": NIX + "/turns/0001.md"}), (["turns"], "path"))
        self.assertEqual(measure.classify_call("Grep", {"pattern": "x", "path": NIXROOT, "glob": "**/*.md"})[2], [])

    def test_c_grep_over_the_ctx_index_directory_counts_as_turn_lookups(self):
        for path in (NIXROOT, NIXROOT + "/", NIX, NIX + "/", WINROOT, WIN, WIN + "\\", "~/.claude/ctx-index",
                     "%USERPROFILE%\\.claude\\CTX-INDEX\\" + S1, " " + NIX + " "):
            self.assertEqual(self.cats("Grep", {"pattern": "retry", "path": path, "-n": True}), (["turns"], "grep"), path)
            self.assertEqual(self.cats("Grep", {"pattern": "retry", "path": path, "glob": "*.json"}), (["ctx_other"], None), path)
            self.assertEqual(self.cats("Grep", {"pattern": "retry", "path": path, "type": "json"}), (["ctx_other"], None), path)
            self.assertEqual(self.cats("Bash", {"command": "grep -rn retry " + path}), (["ctx_other"], None), path)
        for path in (NIX + "/meta.json", NIX + "/index.md", NIX + "/" + S1):           # a file, or two levels down
            self.assertEqual(self.cats("Grep", {"pattern": "retry", "path": path}), (["ctx_other"], None), path)
        self.assertEqual(self.cats("Grep", {"pattern": "retry", "path": NIX + "/agents"}), (["agents"], None))
        self.assertEqual(self.cats("Grep", {"pattern": "retry", "path": "/home/u/.claude/ctx-index-old"}), ([], None))
        self.assertEqual(self.cats("Grep", {"pattern": "retry", "path": 5}), ([], None))
        self.assertEqual(self.cats("Grep", ["retry", NIXROOT]), (["ctx_other"], None))   # not a dict: no Grep rule

    def test_c_agent_instruction_files(self):
        aid = "a0f1e2d3c4b5a6978"
        hits = [("Read", {"file_path": NIX + "/agents/agent-%s.md" % aid}),
                ("Read", {"file_path": WIN + "\\agents\\agent-%s.md" % aid}),
                ("Read", {"file_path": "%USERPROFILE%\\.CLAUDE\\CTX-INDEX\\" + S1 + "\\AGENTS\\AGENT-X.MD"}),
                ("Grep", {"pattern": "재시도", "path": NIX + "/agents"}),
                ("Glob", {"pattern": "**/agents/*.md", "path": "~/.claude/ctx-index"}),       # not a turns wildcard
                ("Bash", {"command": "ls ~/.claude/ctx-index/*/agents/ && cat ~/.claude/agents/reviewer.md"})]
        for tool, inp in hits:
            self.assertEqual(self.cats(tool, inp), (["agents"], None), (tool, inp))
        both = {"paths": [NIX + "/turns/0002.md", NIX + "/agents/agent-%s.md" % aid]}
        self.assertEqual(self.cats("mcp__fs__read_files", both), (["agents", "turns"], "path"))
        near = [("Read", {"file_path": "/home/u/.claude/agents/reviewer.md"}, []),          # agent definitions
                ("Read", {"file_path": "C:\\Users\\me\\.claude\\agents\\x.md"}, []),
                ("Bash", {"command": "cat ~/.claude/ctx-index/%s/index.md ~/.claude/agents/x.md" % S1}, ["ctx_other"]),
                ("Read", {"file_path": NIX + "/AGENTS.md"}, ["ctx_other"]),
                ("Read", {"file_path": NIX + "/agents.md"}, ["ctx_other"]),
                ("Read", {"file_path": NIX + "/agents-old/x.md"}, ["ctx_other"]),
                ("Bash", {"command": "ls ~/.claude/projects/-w/%s/subagents/ ~/.claude/ctx-index" % S1}, ["ctx_other"]),
                ("Read", {"file_path": "/work/agents/agent-a1.md"}, [])]
        for tool, inp, want in near:
            self.assertEqual(self.cats(tool, inp)[0], want, inp)

    def test_c_writes_to_agent_files_are_flagged(self):
        target = NIX + "/agents/agent-a1.md"
        for tool, inp in (("Write", {"file_path": target, "content": "x"}),
                          ("Edit", {"file_path": WIN + "\\agents\\agent-a1.md", "old_string": "a", "new_string": "b"}),
                          ("MultiEdit", {"file_path": target, "edits": []}),
                          ("NotebookEdit", {"notebook_path": NIX + "/agents/x.ipynb", "new_source": "x"})):
            cats, label, _files, writes, _via = measure.classify_detail(tool, inp)
            self.assertEqual((writes, label, cats["agents"]), (True, tool, True), tool)
        cats, label, _files, writes, _via = measure.classify_detail("Write", {"file_path": "/w/notes.md", "content": "지시 파일: " + target})
        self.assertEqual((writes, label, cats["agents"]), (False, "Write(text)", True))

    def test_c_strict_since_and_until(self):
        utc = datetime.timezone.utc
        local = lambda *a: datetime.datetime(*a).astimezone()
        good = {"2026-12-07": local(2026, 12, 7),
                "2026-12-07T13:05": local(2026, 12, 7, 13, 5),
                "2026-12-07 13:05": local(2026, 12, 7, 13, 5),
                " 2026-12-07T13:05:09 ": local(2026, 12, 7, 13, 5, 9),
                "2026-12-07T13:05:09.5": local(2026, 12, 7, 13, 5, 9, 500000),
                "2026-12-07T13:05:09.123456Z": datetime.datetime(2026, 12, 7, 13, 5, 9, 123456, tzinfo=utc),
                "2026-12-07t13:05z": datetime.datetime(2026, 12, 7, 13, 5, tzinfo=utc),
                "2026-12-07T13:05+09:00": datetime.datetime(2026, 12, 7, 4, 5, tzinfo=utc),
                "2026-12-07T13:05:09-0230": datetime.datetime(2026, 12, 7, 15, 35, 9, tzinfo=utc),
                "2026-12-07T00:00+23:59": datetime.datetime(2026, 12, 6, 0, 1, tzinfo=utc)}
        for text, want in good.items():
            got = measure.parse_cli_time(text)
            self.assertEqual(got, want, text)
            self.assertIsNotNone(got.tzinfo, text)
        bad = ["2026-12-07T13", "2026-12-07T13+09:00", "2026-12-07T13:05+09", "2026-12-07T13:05+09:75", "2026-12-07T13:05+24:00",
               "2026-12-07x", "2026-12-07Z", "2026-12-07T13:05:09.1234567", "2026-12-07T24:00", "2026-12-07T13:05:60",
               "2026-02-30", "26-12-07", "2026-12-7", "2026/12/07", "", "  ", "yesterday", None, 20261207,
               "\uff12\uff10\uff12\uff16-12-07", "2026-12-07T13:05:09+09:00:00", "2026-12-07T13:05\n+09:00"]
        for text in bad:
            self.assertIsNone(measure.parse_cli_time(text), repr(text))
        self.assertEqual(len(bad), 22)
        self.assertEqual(measure.parse_time("2026-12-07T13:05Z"), measure.parse_time("2026-12-07"))   # records stay lenient

    def test_c_transcript_roles(self):
        R, W = "/h/.claude/projects", "C:\\Users\\me\\.claude\\projects"
        A = R + "/-w/" + S1 + "/subagents/"
        cases = [
            (R + "/-w/" + S1 + ".jsonl", R, ("main", None, None)),
            (A + "agent-a1.jsonl", R, ("sub", S1, "flat")),
            (A + "workflows/wf_01/agent-a2.jsonl", R, ("sub", S1, "workflow")),
            (A + "workflows/wf_01/journal.jsonl", R, ("other", S1, None)),
            (A + "other/agent-a3.jsonl", R, ("sub", S1, "nested")),
            (A + "workflows/wf_01/x/agent-a4.jsonl", R, ("sub", S1, "workflow")),
            (W + "\\C--w\\" + S1 + "\\subagents\\agent-a1.jsonl", W, ("sub", S1, "flat")),
            ("C:/Users/me\\.claude/projects\\C--w/" + S1 + "\\subagents/workflows\\wf_2/agent-b.jsonl", W, ("sub", S1, "workflow")),
            (R + "/-w/" + S1 + "/SUBAGENTS/WORKFLOWS/WF/AGENT-A5.JSONL", R, ("sub", S1, "workflow")),
            (R + "/subagents/" + S1 + ".jsonl", R, ("main", None, None)),                   # a project named subagents
            (R + "/-w/subagents/subagents/agent-a6.jsonl", R, ("sub", "subagents", "flat")),  # ... a session too
            ("/home/subagents/.claude/projects/-w/x/" + S1 + ".jsonl", "/home/subagents/.claude/projects", ("main", None, None)),
            (A + "agent-a1.jsonl", R + "/-w/" + S1, ("sub", S1, "flat")),                   # the session folder as the root
            (A + "agent-a1.jsonl", A, ("main", None, None)),                                 # its subagents folder: the known limit
            ("projects/-w/" + S1 + "/subagents/agent-a1.jsonl", "projects", ("sub", S1, "flat")),   # a relative root
            ("/p/-w/" + S1 + "/subagents/agent-a1.jsonl", "/", ("sub", S1, "flat")),                # the file system root
            (R + "/" + S1 + ".jsonl", R, ("main", None, None)),                                     # right under the root
            (A + "agent-a1.jsonl", None, ("sub", S1, "flat")),                               # named on the command line
            (A + "workflows/wf_01/journal.jsonl", None, ("main", None, None)),
            (A + "notes.txt", None, ("other", None, None)),
            ("/x/notes.JSONL", None, ("main", None, None)),
        ]
        for path, root, want in cases:
            self.assertEqual(measure.transcript_role(path, root), want, (path, root))
        self.assertGreaterEqual(len(cases), 19)


class AgentLayout(unittest.TestCase):
    """Where 2.1.337 keeps agent transcripts, and the agents' own compactions (section [5])."""

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="ctxidx-layout-")
        proj = os.path.join(cls.root, "projects", "-w-proj")
        sd = os.path.join(proj, S1)
        wf = os.path.join(sd, "subagents", "workflows", "wf_01")
        write_jsonl(os.path.join(proj, S1 + ".jsonl"), [
            call("m1", "Read", {"file_path": NIX + "/turns/0001.md"}, S1, "2026-12-01T01:00:00.000Z"),
            boundary(S1, "2026-12-01T02:00:00.000Z", "b-main")])
        write_jsonl(os.path.join(sd, "subagents", "agent-a1.jsonl"), [
            call("s1", "Read", {"file_path": NIX + "/agents/agent-a1.md"}, S1, "2026-12-02T01:00:00.000Z", isSidechain=True, agentId="a1"),
            boundary(S1, "2026-12-02T02:00:00.000Z", "b-a1", isSidechain=True, agentId="a1")])
        write_jsonl(os.path.join(wf, "agent-a2.jsonl"), [
            call("s2", "Bash", {"command": "grep -c x ~/.claude/projects/-w-proj/%s/subagents/workflows/wf_01/agent-a2.jsonl" % S1},
                 S1, "2026-12-03T01:00:00.000Z", isSidechain=True, agentId="a2"),
            boundary(S1, "2026-12-03T02:00:00.000Z", "b-a2-1", isSidechain=True, agentId="a2"),
            call("s3", "Glob", {"pattern": "**/*.md", "path": "~/.claude/ctx-index/" + S1}, S1, "2026-12-03T03:00:00.000Z",
                 isSidechain=True, agentId="a2"),
            boundary(S1, "2026-12-04T02:00:00.000Z", "b-a2-2", isSidechain=True, agentId="a2")])
        write_jsonl(os.path.join(wf, "journal.jsonl"), [                    # the run's journal: never read
            call("j1", "Read", {"file_path": NIX + "/turns/0009.md"}, S1, "2026-12-03T01:00:00.000Z"),
            boundary(S1, "2026-12-03T02:00:00.000Z", "b-journal")])
        for path, blob in ((os.path.join(wf, "agent-a2.meta.json"), b'{"agentType":"workflow-subagent"}'),
                           (os.path.join(sd, "subagents", "agent-a1.meta.json"), b"{}"),
                           (os.path.join(sd, "workflows", "wf_01.json"), b"{}"),
                           (os.path.join(sd, "subagents", "before-cleanup", "agent-a0.jsonl.replaced"),
                            json.dumps(boundary(S1, "2026-12-01T00:00:00Z", "b-old", isSidechain=True)).encode("ascii") + b"\n")):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(blob)
        write_jsonl(os.path.join(proj, S2 + ".jsonl"), [                      # a fork of S1, then its own work
            boundary(S2, "2026-12-01T02:00:00.000Z", "b-main"),             # S1's boundary, copied
            call("m1", "Read", {"file_path": NIX + "/turns/0001.md"}, S2, "2026-12-01T01:00:00.000Z"),
            boundary(S2, "2026-12-05T02:00:00.000Z", "b-side", isSidechain=True, agentId="a9"),
            boundary(S2, "2026-12-05T03:00:00.000Z", "b-s2")])
        os.utime(os.path.join(proj, S1 + ".jsonl"), (1000000000, 1000000000))
        cls.projects = os.path.join(cls.root, "projects")
        cls.nodir = os.path.join(cls.root, "no-ctx-index")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def scan(self, subagents=True, **kw):
        return measure.scan_transcripts(measure.find_transcripts([self.projects], subagents=subagents), subagents=subagents, **kw)

    def test_c_files_by_role(self):
        files = measure.find_transcripts([self.projects])
        got = [(os.path.basename(f), parent, role) for f, parent, role in files]
        self.assertEqual(sorted(got[:2]), [(S1 + ".jsonl", None, "main"), (S2 + ".jsonl", None, "main")])
        self.assertEqual(sorted(got[2:4]), [("agent-a1.jsonl", S1, "flat"), ("agent-a2.jsonl", S1, "workflow")])
        self.assertEqual(got[4:], [("journal.jsonl", S1, "other")])
        res = self.scan()
        self.assertEqual((res["files"], res["files_workflow"], res["files_other"]), ({"main": 2, "sub": 2}, 1, 1))
        self.assertEqual([os.path.basename(p) for p in res["other_examples"]], ["journal.jsonl"])

    def test_c_agent_compactions_are_not_main_ones(self):
        res = self.scan()
        s1, s2 = res["sessions"][S1], res["sessions"][S2]
        self.assertEqual((s1["compact_boundaries"], s1["agent_compact_boundaries"], sorted(s1["agents_compacted"])), (1, 3, ["a1", "a2"]))
        self.assertEqual((s2["compact_boundaries"], s2["agent_compact_boundaries"], sorted(s2["agents_compacted"])), (1, 1, ["a9"]))
        self.assertEqual(res["agent_compact_boundaries"], 4)
        self.assertEqual((s1["calls"]["turns"], s1["calls"]["agents"], s1["calls"]["transcript"]),
                         ({"main": 1, "sub": 1}, {"main": 0, "sub": 1}, {"main": 0, "sub": 1}))
        self.assertEqual(res["turns_by_wildcard"], {"main": 0, "sub": 1})
        self.assertEqual(sorted(s1["turn_files"]), ["0001"])                  # nothing from journal.jsonl
        self.assertEqual(res["duplicates"], 1)

    def test_c_time_window_session_and_no_subagents(self):
        res = self.scan(since=measure.parse_cli_time("2026-12-03"))
        s1 = res["sessions"][S1]
        self.assertEqual((s1["compact_boundaries"], s1["agent_compact_boundaries"], sorted(s1["agents_compacted"])), (0, 2, ["a2"]))
        res = self.scan(only_session=S2)
        self.assertEqual((sorted(res["sessions"]), res["agent_compact_boundaries"]), ([S2], 1))
        res = self.scan(subagents=False)
        self.assertEqual((res["files"], res["files_other"], res["agent_compact_boundaries"]), ({"main": 2, "sub": 0}, 1, None))
        self.assertEqual([(s["compact_boundaries"], s["agent_compact_boundaries"]) for _k, s in sorted(res["sessions"].items())],
                         [(1, 0), (1, 0)])

    def test_c_report_section_5(self):
        before = snapshot(self.root)
        cp = run_measure("--projects", self.projects, "--ctx-dir", self.nodir)
        self.assertEqual((cp.returncode, cp.stderr), (0, b""))
        lines = text_lines(cp)
        self.assertIn("읽은 파일: 메인 트랜스크립트 2개, 서브에이전트 트랜스크립트 2개(Workflow 에이전트 1개 포함), "
                      "그 밖의 JSONL 1개(읽지 않음) · 세션 2개", lines)
        self.assertIn("에이전트 지시 파일 (ctx-index/…/agents/) 0 1 1", lines)
        self.assertIn("턴 파일 중 경로에 turns가 없는 호출(**/*.md 같은 와일드카드, ctx-index 폴더를 대상으로 한 Grep): 1회 "
                      "(메인 0 · 서브에이전트 1)", lines)
        self.assertIn("[5] 에이전트 압축 (서브에이전트 · Workflow 에이전트, 부모 세션별)", lines)
        self.assertIn("세션 압축(훅) 압축(CLI) 압축된 에이전트 지시 파일 주입 지시 파일 지시 파일 참조 트랜스크립트 참조", lines)
        self.assertIn("%s - 3 2 - - 1 1" % S1, lines)
        self.assertIn("%s - 1 1 - - 0 0" % S2, lines)
        self.assertIn("%s - - 1 - 2 1 1 0" % S1, lines)                      # [3]: one main compaction, two turns lookups
        self.assertIn("훅 기록 디렉터리가 없어 훅 쪽 열은 셀 수 없습니다(-).", lines)
        self.assertIn("트랜스크립트가 아닌 JSONL 1개(Workflow 진행 기록 journal.jsonl 등)는 읽지 않았습니다.", lines)
        rep = json.loads(run_measure("--projects", self.projects, "--ctx-dir", self.nodir, "--json").stdout.decode("utf-8"))
        self.assertEqual((rep["transcripts"]["files_workflow"], rep["transcripts"]["files_other"],
                          rep["transcripts"]["agent_compact_boundaries"], rep["agents"]["cli_boundaries"]), (1, 1, 4, 4))
        self.assertEqual([(r["session"], r["cli_boundaries"], r["agents_compacted"], r["ref_agents"], r["ref_transcript"])
                          for r in rep["agents"]["sessions"]], [(S1, 3, 2, 1, 1), (S2, 1, 1, 0, 0)])
        cp = run_measure("--projects", self.projects, "--ctx-dir", self.nodir, "--no-subagents")
        lines = text_lines(cp)
        self.assertIn("해당하는 세션이 없습니다. (--no-subagents: 에이전트 기록은 읽지 않았습니다)", lines)
        self.assertIn("읽은 파일: 메인 트랜스크립트 2개, 서브에이전트 트랜스크립트 0개 (제외함), 그 밖의 JSONL 1개(읽지 않음) · 세션 2개", lines)
        self.assertEqual(snapshot(self.root), before)                        # read-only


class Exclusion(unittest.TestCase):
    """--exclude: experiment directories left out, and their sessions in the hook records too."""

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="ctxidx-exclude-")
        cls.projects = os.path.join(cls.root, "lab-home", "projects")        # an ancestor's name never counts
        for folder, sid in (("-w-proj", S1), ("LAB-Run1", S3), ("lab-x", S4), ("-w-proj", S4)):
            write_jsonl(os.path.join(cls.projects, folder, sid + ".jsonl"),
                        [call("t-%s-%s" % (folder, sid[:4]), "Read", {"file_path": NIXROOT + "/%s/turns/0001.md" % sid},
                              sid, "2026-12-01T01:00:00.000Z")])
        write_jsonl(os.path.join(cls.projects, "lab-x", S4, "subagents", "agent-a1.jsonl"),
                    [call("t-sub", "Read", {"file_path": NIXROOT + "/%s/turns/0002.md" % S4}, S4, "2026-12-01T01:00:00.000Z",
                          isSidechain=True)])
        cls.ctx = os.path.join(cls.root, "ctx-index")
        for sid in (S1, S3, S4):
            os.makedirs(os.path.join(cls.ctx, sid))
            with open(os.path.join(cls.ctx, sid, "events.jsonl"), "wb") as f:
                f.write(json.dumps({"ts": "2026-12-01T01:00:00+00:00", "v": "1.1.0", "ev": "UserPromptSubmit",
                                    "act": "new_turn", "ms": 1.0}).encode("ascii") + b"\n")
        with open(os.path.join(cls.ctx, "errors.jsonl"), "wb") as f:
            for sid in (S3, S4, None, ["not", "hashable"]):
                rec = {"ts": "2026-12-01T01:00:00+00:00", "v": "1.1.0", "where": "main", "error": "x"}
                if sid:
                    rec["session"] = sid
                f.write(json.dumps(rec).encode("ascii") + b"\n")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def report(self, *args):
        cp = run_measure("--ctx-dir", self.ctx, "--json", *args)
        self.assertEqual((cp.returncode, cp.stderr), (0, b""), args)
        return json.loads(cp.stdout.decode("utf-8"))

    def test_c_directories_are_pruned_case_insensitively(self):
        rep = self.report("--projects", self.projects)
        self.assertEqual((rep["transcripts"]["files"], rep["hook"]["sessions"], rep["hook"]["errors"]), ({"main": 4, "sub": 1}, 3, 4))
        rep = self.report("--projects", self.projects, "--exclude", "lab-*")
        self.assertEqual(rep["meta"]["exclude"], {"patterns": ["lab-*"], "dirs": 2, "main_files": 2, "sessions": 1})
        self.assertEqual((rep["transcripts"]["files"], rep["references"]["turns"]), ({"main": 2, "sub": 0}, {"main": 2, "sub": 0}))
        self.assertEqual(sorted(r["session"] for r in rep["sessions"] if r["in_ctx_index"]), [S1, S4])   # S4 was read elsewhere too
        self.assertEqual(rep["hook"]["errors"], 3)                            # the root errors.jsonl line of S3 is left out
        files, skipped = measure.find_transcripts([self.projects], exclude=["LAB-RUN*", "nomatch"], skipped={}), {}
        self.assertEqual(len([f for f in files if f[2] == "main"]), 3)
        measure.find_transcripts([self.projects], exclude=["LAB-RUN*", "nomatch"], skipped=skipped)
        self.assertEqual(skipped, {"dirs": 1, "main_files": 1, "sessions": {S3}})

    def test_c_the_root_itself_and_files_named_on_the_command_line(self):
        run1 = os.path.join(self.projects, "LAB-Run1")
        rep = self.report(run1, "--exclude", "lab-*")
        self.assertEqual((rep["transcripts"]["files"]["main"], rep["meta"]["exclude"]["dirs"], rep["hook"]["sessions"]), (0, 1, 2))
        rep = self.report(os.path.join(run1, S3 + ".jsonl"), "--exclude", "lab-*")
        self.assertEqual((rep["transcripts"]["files"]["main"], rep["meta"]["exclude"]["dirs"], rep["hook"]["sessions"]), (1, 0, 3))

    def test_c_report_lines_and_bad_patterns(self):
        cp = run_measure("--projects", self.projects, "--ctx-dir", self.ctx, "--exclude", "lab-*")
        self.assertIn("제외: 이름이 lab-*인 디렉터리 2개 · 그 안의 메인 트랜스크립트 2개 · 훅 기록에서 뺀 세션 1개", text_lines(cp))
        cp = run_measure("--projects", self.projects, "--ctx-dir", self.ctx, "--exclude", "nomatch-*", "--exclude", "x?")
        self.assertIn("--exclude: 이름이 nomatch-*, x?인 디렉터리가 없습니다.", text_lines(cp))
        for bad in ("", "lab/x", "lab\\x"):
            cp = run_measure("--projects", self.projects, "--ctx-dir", self.ctx, "--exclude", bad)
            self.assertEqual((cp.returncode, cp.stdout), (2, b""), bad)
            self.assertIn(b"--exclude", cp.stderr)


class AgentRecords(unittest.TestCase):
    """The hook's side of [5] and the slow calls of [4]: a real 1.1.0 hook, plus synthetic 1.0.0
    lines and values the hook never writes (Infinity, NaN, strings, negative numbers)."""

    @classmethod
    def setUpClass(cls):
        cls.sb = S.Sandbox().enter()
        sb = cls.sb
        main_tp = os.path.join(sb.root, "proj", S1 + ".jsonl")
        os.makedirs(os.path.dirname(main_tp))
        S.write_transcript(main_tp, [S.tx_user("메인 질문", "p1")])
        S.write_transcript(S.agent_transcript_path(main_tp), S.agent_rows("에이전트 지시"))
        sb.feed(ups("메인 질문", "p1", S1))
        for payload in (S.agent_compact(main_tp, sid=S1), S.agent_compact(main_tp, sid=S1),
                        S.agent_compact(main_tp, aid="a9999999999999999", sid=S1),     # no transcript
                        S.agent_compact(main_tp, aid="a/b", sid=S1),                    # not an id
                        session_start("resume", sid=S1, agent_id=S.AID)):            # not a compaction
            sb.feed(payload)
        agents = os.path.join(sb.sdir(S1), "agents")
        for junk in ("notes.md", "agent-.md", "agent-x.md.tmp123"):
            with open(os.path.join(agents, junk), "wb") as f:
                f.write(b"x")
        lines = [{"ts": "2026-12-07T07:40:00+09:00", "v": "1.0.0", "ev": "SessionStart", "act": "skip_agent", "ms": 0.4, "agent": True},
                 {"ts": "2026-12-07T07:41:00+09:00", "v": "1.0.0", "ev": "SessionStart", "act": "skip_agent", "ms": 0.5, "agent": True},
                 {"ts": "2026-12-07T07:45:00+09:00", "v": "1.1.0", "ev": "UserPromptSubmit", "act": "append_request", "ms": 264.0,
                  "ph": {"t0": "2026-12-07T07:44:59.736+09:00", "lock": 240.0, "lk": 12, "save": 12.0, "mb": 46182, "tb": 3277,
                         "cpu": 6.0}},
                 {"ts": "2026-12-07T07:46:00+09:00", "v": "1.0.0", "ev": "UserPromptSubmit", "act": "append_request", "ms": 141.0},
                 {"ts": "2026-12-07T07:47:00+09:00", "v": "1.1.0", "ev": "Stop", "act": "answer", "ms": 100.0, "ph": {"lock": 90.0}},
                 {"ts": "2026-12-07T07:48:00+09:00", "v": "1.1.0", "ev": "Stop", "act": "answer", "ms": 99.9}]
        raw = [json.dumps(e).encode("ascii") for e in lines]
        raw += [b'{"ts":"2026-12-07T07:49:00+09:00","v":"1.1.0","ev":"Stop","act":"answer","ms":150.5,"ph":{"lock":"x","rr":true,'
                b'"load":Infinity,"save":NaN,"t0":"' + b"x" * 50 + b'","zz":5,"write":120.0,"rp":-1}}',
                b'{"ts":"2026-12-07T07:50:00+09:00","ev":"Stop","act":"answer","ms":Infinity}',
                b'{"ts":"2026-12-07T07:51:00+09:00","ev":"Stop","act":"answer","ms":NaN}',
                b'{"ts":"2026-12-07T07:52:00+09:00","ev":"Stop","act":"answer","ms":true}']
        with open(os.path.join(sb.sdir(S1), "events.jsonl"), "ab") as f:
            f.write(b"\n".join(raw) + b"\n")
        cls.ctx = measure.scan_ctx_dir(sb.base)
        meta = {"projects": [], "since": None, "until": None, "subagents": True, "session": None, "generated": "-", "exclude": None}
        cls.rep = measure.build_report(measure.scan_transcripts([]), cls.ctx, meta)
        cls.lines = [" ".join(line.split()) for line in measure.render_text(cls.rep).split("\n")]

    @classmethod
    def tearDownClass(cls):
        cls.sb.leave()
        cls.sb.destroy()

    def test_c_agent_compactions_by_outcome(self):
        a = self.ctx["sessions"][S1]["agent"]
        self.assertEqual(a["acts"], {"agent_inject": 2, "agent_no_transcript": 1, "agent_bad_id": 1, "skip_agent": 2})
        self.assertEqual((a["compactions"], a["files"], a["afile"], a["why"], a["layout"]),
                         (6, 1, {"new": 1, "existing": 1}, {"not_found": 1}, {"flat": 1}))
        ag = self.rep["agents"]
        self.assertEqual((ag["hook_compactions"], ag["injections"], ag["skipped_v100"], ag["files"], ag["cli_boundaries"]), (6, 2, 2, 1, 0))
        self.assertIn("%s 6 0 0 2 1 0 0" % S1, self.lines)
        self.assertIn("훅의 처리: agent_inject 2, skip_agent 2, agent_bad_id 1, agent_no_transcript 1", self.lines)
        self.assertIn("주입하지 못한 이유: not_found 1", self.lines)
        self.assertIn("훅 1.0.0이 기록만 하고 건너뛴 에이전트 압축(skip_agent): 2회 — 1.1.0부터 지시 파일을 주입합니다.", self.lines)
        self.assertTrue(any(line.startswith("지시 파일: existing 1, new 1 (") for line in self.lines))

    def test_c_english_report(self):
        """--lang en: the same report in English; the Korean one is the default and unchanged."""
        self.assertEqual(measure.render_text(self.rep, "ko"), measure.render_text(self.rep))
        en = [" ".join(line.split()) for line in measure.render_text(self.rep, "en").split("\n")]
        self.assertEqual(len(en), len(self.lines))
        self.assertEqual([line for line in en if re.search("[\uac00-\ud7a3]", line)], [])
        self.assertEqual(en[0], "ctx-index real-use measurement")
        self.assertIn("hook calls over 100ms: 3 · with a phase record: 2 (of them lock waits 1 · lock create refused 0 · "
                      "meta read retries 0 · meta replace retries 0 · direct writes 0)", en)
        self.assertIn("264.0ms · 2026-12-07T07:44:59.736+09:00 · aaaaaaaa · UserPromptSubmit/append_request · lock 240.0 · "
                      "save 12.0 · other 12.0 · lock waits 12 · meta.json 45.1KB · turn file 3.2KB · cpu 6.0ms · cause: lock waits", en)
        self.assertIn("150.5ms · 2026-12-07T07:49:00+09:00 · aaaaaaaa · Stop/answer · write 120.0 · other 30.5 · cause: write phase", en)
        self.assertIn("141.0ms · 2026-12-07T07:46:00+09:00 · aaaaaaaa · UserPromptSubmit/append_request · no phase record (hook 1.0.0)", en)
        self.assertIn("hook actions: agent_inject 2, skip_agent 2, agent_bad_id 1, agent_no_transcript 1", en)
        self.assertIn("agent compactions hook 1.0.0 only logged and skipped (skip_agent): 2 — from 1.1.0 the instruction file is injected.", en)
        self.assertEqual(measure.REPORT_LANG, "ko")                     # rendering in English leaves no state behind
        for key, label in measure.PHASES[:4]:
            self.assertEqual(measure.cause_label(key), label + " 구간")

    def test_c_every_report_string_has_its_english(self):
        import ast
        with open(SCRIPT, "rb") as f:
            tree = ast.parse(f.read().decode("utf-8"))
        keys = set(n.args[0].value for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == "T" and n.args and isinstance(n.args[0], ast.Constant))
        self.assertGreater(len(keys), 80)
        self.assertEqual(sorted(k for k in keys if k not in measure.EN), [])
        labels = set(label for _k, label in measure.PHASES + measure.COUNTERS) | {"%s 구간", "구간 밖(기타)"}
        self.assertEqual(sorted(k for k in measure.EN if k not in keys | labels), [])          # nothing stale
        for ko, en in measure.EN.items():
            self.assertFalse(re.search("[\uac00-\ud7a3]", en), en)
            self.assertEqual(re.findall(r"%[-0-9.]*[sdgf]", ko), re.findall(r"%[-0-9.]*[sdgf]", en), ko)
        with tempfile.TemporaryDirectory() as d:
            cp = run_measure("--projects", os.path.join(d, "none"), "--ctx-dir", os.path.join(d, "ctx"), "--lang", "en")
            self.assertEqual(cp.returncode, 0, cp.stderr)
            out = cp.stdout.decode("utf-8")
            self.assertEqual(out.splitlines()[0], "ctx-index real-use measurement")
            self.assertIn("No transcripts found. Give their location with --projects.", out)
            self.assertFalse(re.search("[\uac00-\ud7a3]", out), out)

    def test_c_slow_calls(self):
        ms = self.ctx["ms"]
        self.assertTrue(all(v - v == 0 for v in ms))                           # no Infinity, no NaN, no booleans
        self.assertEqual(len(ms), len(self.sb.events(S1)) - 3)
        sl = self.rep["hook"]["slow"]
        self.assertEqual((sl["threshold"], sl["n"], sl["with_ph"]), (100.0, 3, 2))
        self.assertEqual(sl["causes"], {"lk": 1, "lkd": 0, "rr": 0, "rp": 0, "rpf": 0})
        a, b, c = sl["top"]
        self.assertEqual((a["ms"], a["ts"], a["phases"], a["counts"], a["other"], a["mb"], a["tb"], a["cpu"], a["cause"]),
                         (264.0, "2026-12-07T07:44:59.736+09:00", {"lock": 240.0, "save": 12.0}, {"lk": 12}, 12.0, 46182, 3277, 6.0, "lk"))
        self.assertEqual((b["ms"], b["ts"], b["phases"], b["counts"], b["other"], b["cause"]),
                         (150.5, "2026-12-07T07:49:00+09:00", {"write": 120.0}, {}, 30.5, "write"))
        self.assertEqual((c["ms"], c["has_ph"], c["v"], c["cause"]), (141.0, False, "1.0.0", None))
        self.assertEqual(self.rep["hook"]["ms_by_act"]["append_request"], {"n": 2, "median": 141.0, "max": 264.0})
        self.assertIn("100ms를 넘은 훅 호출 3회 · 구간 기록이 있는 호출 2회(그중 잠금 대기 1회 · 잠금 생성 거부 0회 · "
                      "meta 읽기 재시도 0회 · meta 교체 재시도 0회 · 직접 쓰기 0회)", self.lines)
        self.assertIn("264.0ms · 2026-12-07T07:44:59.736+09:00 · aaaaaaaa · UserPromptSubmit/append_request · 잠금 240.0 · "
                      "저장 12.0 · 기타 12.0 · 잠금 대기 12회 · meta.json 45.1KB · 턴 파일 3.2KB · cpu 6.0ms · 원인: 잠금 대기", self.lines)
        self.assertIn("150.5ms · 2026-12-07T07:49:00+09:00 · aaaaaaaa · Stop/answer · 쓰기 120.0 · 기타 30.5 · 원인: 쓰기 구간", self.lines)
        self.assertIn("141.0ms · 2026-12-07T07:46:00+09:00 · aaaaaaaa · UserPromptSubmit/append_request · 구간 기록 없음(훅 1.0.0)",
                      self.lines)
        self.assertTrue(any(line.startswith("처리 내용별(호출이 많은 4개): ") for line in self.lines))

    def test_c_clean_ph_and_slow_cause(self):
        self.assertEqual(measure.clean_ph({"lock": 1, "lk": True, "t0": "", "x": 1, "save": float("inf"), "rr": 0}), {"lock": 1, "rr": 0})
        self.assertEqual(measure.clean_ph(["lock", 1]), {})
        self.assertEqual(measure.slow_cause({"lk": 1, "rr": 2}, {}, None), "rr")      # 20 ms against 60 ms
        self.assertEqual(measure.slow_cause({"lk": 3, "rr": 2}, {}, None), "lk")      # 60 ms each: the first wins
        self.assertEqual(measure.slow_cause({"rp": 10, "rpf": 1}, {"save": 1100.0}, None), "rp")
        self.assertEqual(measure.slow_cause({}, {"load": 50.0}, 80.0), "other")
        self.assertIsNone(measure.slow_cause({}, {}, None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
