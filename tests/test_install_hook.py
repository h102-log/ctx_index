# -*- coding: utf-8 -*-
"""Tests for tools/install_hook.py: merge into settings.json with a backup, keep existing hooks,
no duplicate registration on a second run - and the registered command really starts the hook.

Every test works on a settings file inside a temporary directory; the real
~/.claude/settings.json is never opened (support.py also points HOME at a throwaway directory).
"""
import ast
import contextlib
import copy
import importlib.util
import io
import json
import marshal
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # make `support` importable however the tests are started
import support as S  # noqa: E402

inst = S.load_module("install_hook", os.path.join(S.TOOLS, "install_hook.py"))
SCRIPT = os.path.join(S.TOOLS, "install_hook.py")
EVENTS = ["UserPromptSubmit", "Stop", "SessionStart"]
# The condition on which the cache lines say a cache will be written again (as text here, not read from the installer).
REBUILT_IF = "그곳에 쓸 수 있고, 그 Python의 시작 설정(sitecustomize · .pth)이 캐시를 끄거나 다른 곳에 두게 하지 않았으면"

USER_SETTINGS = {
    "model": "opus",
    "permissions": {"allow": ["Bash(git status:*)"], "deny": []},
    "env": {"한글_키": "값 🙂"},
    "hooks": {
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo pre"}]}],
        "Stop": [{"hooks": [{"type": "command", "command": "python3 ~/.claude/hooks/notify.py", "timeout": 5}]}],
        "SessionStart": [
            {"matcher": "startup", "hooks": [{"type": "command", "command": "echo start"}]},
            {"matcher": "compact", "hooks": [{"type": "command", "command": "echo after-compact"}]},
        ],
        "Notification": [],
    },
    "statusLine": {"type": "command", "command": "echo status"},
}


def ours(settings):
    return [(e, m, h) for e, _gi, _hi, m, h in inst.find_ours(settings)]


def without_ours(settings):
    s = copy.deepcopy(settings)
    inst.remove_ours(s)
    return s


def launcher_cache(source):
    """Where the registered command keeps the cache of the interpreter running the tests: __pycache__ next to the
    file. It runs with -I, so PYTHONPYCACHEPREFIX and optimisation do not apply to it - unlike
    importlib.util.cache_from_source, which follows this process's settings."""
    d, name = os.path.split(source)
    return os.path.join(d, "__pycache__", "%s.%s.pyc" % (os.path.splitext(name)[0], sys.implementation.cache_tag))


class InstallCase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ctxidx-install-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.cfg = os.path.join(self.root, "home", ".claude")
        os.makedirs(self.cfg)
        self.settings = os.path.join(self.cfg, "settings.json")

    def write(self, obj, path=None, raw=None):
        with open(path or self.settings, "wb") as f:
            f.write(raw if raw is not None else json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"))

    def read(self, path=None):
        with open(path or self.settings, "rb") as f:
            return f.read()

    def load(self, path=None):
        return json.loads(self.read(path).decode("utf-8"))

    def cli(self, *args, **kw):
        argv = [sys.executable, SCRIPT, "--settings", kw.pop("settings", self.settings)] + list(args)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")        # a pipe would otherwise get the ANSI code page on Windows
        env.update(kw.pop("env", {}))
        cp = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=300)
        cp.text = cp.stdout.decode("utf-8", "replace")
        return cp

    def backups(self):
        return sorted(n for n in os.listdir(self.cfg) if n.startswith("settings.json.bak-"))

    def listing(self):
        out = {}
        for d, _dirs, files in os.walk(self.root):
            for n in files:
                p = os.path.join(d, n)
                with open(p, "rb") as f:
                    out[os.path.relpath(p, self.root)] = f.read()
        return out


class Install(InstallCase):
    def test_i_fresh_install_creates_the_three_registrations(self):
        cp = self.cli()
        self.assertEqual((cp.returncode, cp.stderr), (0, b""), cp.text)
        s = self.load()
        self.assertEqual(list(s), ["hooks"])
        self.assertEqual(list(s["hooks"]), EVENTS)
        target = os.path.join(self.cfg, "hooks", "ctx_index.py")
        for event in EVENTS:
            (group,) = s["hooks"][event]
            (h,) = group["hooks"]
            self.assertEqual(group.get("matcher"), "compact" if event == "SessionStart" else None)
            self.assertEqual(sorted(h), ["args", "command", "timeout", "type"])
            self.assertEqual((h["type"], h["timeout"]), ("command", 15))
            self.assertTrue(os.path.isabs(h["command"]) and os.path.isfile(h["command"]))
            self.assertEqual(h["args"], ["-I", "-c", inst.LAUNCHER, target])
        self.assertEqual(self.read(target), self.read(S.HOOK))                  # the registered file is a copy of the hook
        self.assertEqual(self.backups(), [])                                    # there was nothing to back up
        self.assertIn("실행 점검: 통과", cp.text)
        self.assertTrue(self.read().endswith(b"}\n"))

    def test_i_existing_settings_and_hooks_are_preserved(self):
        self.write(USER_SETTINGS)
        original = self.read()
        cp = self.cli()
        self.assertEqual(cp.returncode, 0, cp.text)
        s = self.load()
        self.assertEqual(without_ours(s), USER_SETTINGS)                        # everything else is exactly as before
        self.assertEqual(list(s), list(USER_SETTINGS))                          # key order too
        self.assertEqual(list(s["hooks"]), ["PreToolUse", "Stop", "SessionStart", "Notification", "UserPromptSubmit"])
        self.assertEqual([e for e, _m, _h in ours(s)], ["Stop", "SessionStart", "UserPromptSubmit"])
        self.assertEqual(s["hooks"]["Stop"][0], USER_SETTINGS["hooks"]["Stop"][0])            # the user's Stop hook still runs first
        self.assertEqual(s["hooks"]["SessionStart"][:2], USER_SETTINGS["hooks"]["SessionStart"])
        self.assertEqual(s["hooks"]["SessionStart"][2]["matcher"], "compact")
        self.assertEqual(s["hooks"]["Notification"], [])
        (bak,) = self.backups()
        self.assertEqual(self.read(os.path.join(self.cfg, bak)), original)      # byte-for-byte backup of the old file
        self.assertIn("값 🙂".encode("utf-8"), self.read())                     # non-ASCII kept readable

    def test_i_second_run_changes_nothing(self):
        self.write(USER_SETTINGS)
        self.assertEqual(self.cli().returncode, 0)
        first = self.listing()
        cp = self.cli()
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertIn("바꾼 것이 없습니다", cp.text)
        self.assertEqual(self.listing(), first)                                 # no second registration, no second backup
        s = self.load()
        self.assertEqual(sorted(e for e, _m, _h in ours(s)), sorted(EVENTS))
        for _ in range(3):
            self.assertEqual(self.cli().returncode, 0)
        self.assertEqual(self.listing(), first)

    def test_i_older_registrations_are_updated_not_duplicated(self):
        old = {"type": "command", "command": "python3", "args": ["/old/place/ctx_index.py"], "timeout": 15}
        old_shell = {"type": "command", "command": 'python "C:\\old\\CTX_INDEX.PY"'}
        s = copy.deepcopy(USER_SETTINGS)
        s["hooks"]["UserPromptSubmit"] = [{"hooks": [dict(old)]}]
        s["hooks"]["Stop"].append({"hooks": [dict(old), {"type": "command", "command": "echo another"}]})
        s["hooks"]["Stop"].append({"hooks": [dict(old_shell)]})                                # registered twice by mistake
        s["hooks"]["SessionStart"].insert(0, {"hooks": [dict(old)]})                           # without the compact matcher
        s["hooks"]["PreCompact"] = [{"hooks": [dict(old)]}]                                    # an event the hook is not for
        self.write(s)
        cp = self.cli()
        self.assertEqual(cp.returncode, 0, cp.text)
        new = self.load()
        got = ours(new)
        self.assertEqual(sorted(e for e, _m, _h in got), sorted(EVENTS))                       # exactly one each
        self.assertEqual([m for e, m, _h in got if e == "SessionStart"], ["compact"])
        self.assertTrue(all(h["args"][-1] == os.path.join(self.cfg, "hooks", "ctx_index.py") for _e, _m, h in got))
        self.assertNotIn("PreCompact", new["hooks"])
        self.assertIn({"type": "command", "command": "echo another"}, [h for g in new["hooks"]["Stop"] for h in g["hooks"]])
        expect = copy.deepcopy(USER_SETTINGS)
        expect["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": "echo another"}]})
        self.assertEqual(without_ours(new)["hooks"]["Stop"], expect["hooks"]["Stop"])
        self.assertEqual(without_ours(new)["hooks"]["SessionStart"], USER_SETTINGS["hooks"]["SessionStart"])
        again = self.read()
        self.assertEqual(self.cli().returncode, 0)
        self.assertEqual(self.read(), again)

    def test_i_single_registration_is_updated_in_place(self):
        s = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo first"},
                                           {"type": "command", "command": "python3", "args": ["/old/ctx_index.py"]},
                                           {"type": "command", "command": "echo last"}]}]}}
        self.write(s)
        self.assertEqual(self.cli().returncode, 0)
        hooks = self.load()["hooks"]["Stop"][0]["hooks"]
        self.assertEqual([h["command"] for h in hooks][0::2], ["echo first", "echo last"])     # position kept
        self.assertEqual(hooks[1]["args"][:2], ["-I", "-c"])

    def test_i_uninstall_restores_the_previous_settings(self):
        self.write(USER_SETTINGS)
        self.assertEqual(self.cli().returncode, 0)
        cp = self.cli("--uninstall")
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertEqual(self.load(), USER_SETTINGS)
        self.assertEqual(len(self.backups()), 2)                                # one per change
        self.assertTrue(os.path.isfile(os.path.join(self.cfg, "hooks", "ctx_index.py")))       # the copy is left alone
        cp = self.cli("--uninstall")
        self.assertEqual(cp.returncode, 0)
        self.assertIn("등록되어 있지 않습니다", cp.text)
        self.assertEqual(len(self.backups()), 2)

    def test_i_uninstall_of_a_fresh_install_leaves_an_empty_object(self):
        self.assertEqual(self.cli().returncode, 0)
        self.assertEqual(self.cli("--uninstall").returncode, 0)
        self.assertEqual(self.load(), {})

    def test_i_dry_run_writes_nothing(self):
        cp = self.cli("--dry-run")
        self.assertEqual(cp.returncode, 0)
        self.assertEqual(self.listing(), {})
        self.write(USER_SETTINGS)
        before = self.listing()
        for args in (["--dry-run"], ["--dry-run", "--uninstall"], ["--status"]):
            self.cli(*args)
            self.assertEqual(self.listing(), before, args)
        self.assertEqual(self.cli().returncode, 0)
        before = self.listing()
        self.assertEqual(self.cli("--dry-run", "--uninstall").returncode, 0)
        self.assertEqual(self.listing(), before)

    def test_i_unreadable_settings_are_never_overwritten(self):
        bad = [b"{ not json", b'{"hooks": {"Stop": [}', b"// comment\n{}", b"[1, 2]", b'"text"', b"null", b"\xff\xfe\x00\x01",
               b'{"hooks": []}', b'{"hooks": {"Stop": {}}}', b'{"hooks": {"Stop": ["x"]}}', b'{"hooks": {"UserPromptSubmit": [{"hooks": 5}]}}']
        for raw in bad:
            self.write(None, raw=raw)
            for args in ([], ["--uninstall"], ["--status"]):
                cp = self.cli(*args)
                if not (args and raw.startswith(b'{"hooks"') and b"[}" not in raw):   # --uninstall/--status only need parseable JSON
                    self.assertEqual(cp.returncode, 1, (raw, args, cp.text))
                self.assertEqual(self.read(), raw, (raw, args))
            self.assertEqual(self.backups(), [], raw)

    def test_i_empty_settings_file_is_treated_as_empty_object(self):
        self.write(None, raw=b"")
        self.assertEqual(self.cli().returncode, 0)
        self.assertEqual(list(self.load()), ["hooks"])
        self.assertEqual(len(self.backups()), 1)

    def test_i_file_style_is_kept(self):
        raw = b"\xef\xbb\xbf" + json.dumps(USER_SETTINGS, ensure_ascii=False, indent=4).replace("\n", "\r\n").encode("utf-8") + b"\r\n"
        self.write(None, raw=raw)
        self.assertEqual(self.cli().returncode, 0)
        out = self.read()
        self.assertFalse(out.startswith(b"\xef\xbb\xbf"))                       # written back without a BOM
        self.assertNotIn(b"\n", out.replace(b"\r\n", b""))                      # CRLF everywhere
        self.assertIn(b'\r\n    "model": "opus"', out)                          # 4-space indent
        self.assertEqual(without_ours(json.loads(out.decode("utf-8"))), USER_SETTINGS)
        self.write(None, raw=json.dumps(USER_SETTINGS, indent="\t").encode("utf-8"))
        self.assertEqual(self.cli().returncode, 0)
        self.assertIn(b'\n\t"model": "opus"', self.read())

    def test_i_status(self):
        cp = self.cli("--status")
        self.assertEqual(cp.returncode, 1)
        self.assertIn("등록되어 있지 않습니다", cp.text)
        self.assertEqual(self.cli().returncode, 0)
        cp = self.cli("--status")
        self.assertEqual(cp.returncode, 0, cp.text)
        for event in EVENTS:
            self.assertIn("  " + event, cp.text)
        self.assertIn("저장소의 훅과 같음", cp.text)
        self.assertIn("바이트코드 캐시: ctx_index.%s.pyc (훅 파일과 맞음)" % sys.implementation.cache_tag, cp.text)
        os.remove(os.path.join(self.cfg, "hooks", "ctx_index.py"))
        cp = self.cli("--status")
        self.assertIn("등록된 훅 파일이 없습니다", cp.text)
        self.assertNotIn("바이트코드 캐시", cp.text)
        s = self.load()
        del s["hooks"]["Stop"]
        s["disableAllHooks"] = True
        self.write(s)
        cp = self.cli("--status")
        self.assertEqual(cp.returncode, 1)
        self.assertIn("등록되지 않은 이벤트: Stop", cp.text)
        self.assertIn("disableAllHooks", cp.text)

    def test_i_in_place_and_custom_hook_directory(self):
        src = os.path.join(self.root, "repo", "hooks", "ctx_index.py")   # a copy: the self-test leaves a cache next to it
        os.makedirs(os.path.dirname(src))
        shutil.copyfile(S.HOOK, src)
        cp = self.cli("--hook", src, "--in-place")
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertEqual(set(h["args"][-1] for _e, _m, h in ours(self.load())), {src})
        self.assertTrue(os.path.isfile(launcher_cache(src)))
        self.assertFalse(os.path.exists(os.path.join(self.cfg, "hooks")))
        custom = os.path.join(self.root, "other place", "훅 모음")
        cp = self.cli("--hook-dir", custom)
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertEqual(set(h["args"][-1] for _e, _m, h in ours(self.load())), {os.path.join(custom, "ctx_index.py")})
        self.assertEqual(len(ours(self.load())), 3)

    def test_i_copy_is_refreshed_when_the_hook_changes(self):
        self.assertEqual(self.cli().returncode, 0)
        target = os.path.join(self.cfg, "hooks", "ctx_index.py")
        with open(target, "ab") as f:
            f.write(b"\n# local edit\n")
        self.assertIn("저장소의 훅과 다름", self.cli("--status").text)
        settings_before = self.read()
        cp = self.cli()
        self.assertEqual(cp.returncode, 0)
        self.assertIn("훅 파일만 갱신했습니다", cp.text)
        self.assertEqual(self.read(target), self.read(S.HOOK))
        self.assertEqual(self.read(), settings_before)
        self.assertEqual(self.backups(), [])

    def test_i_paths_with_spaces_and_hangul(self):
        cfg = os.path.join(self.root, "사용자 홍 길동", ".claude")
        os.makedirs(cfg)
        settings = os.path.join(cfg, "settings.json")
        cp = self.cli(settings=settings)
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertIn("실행 점검: 통과", cp.text)
        self.assertIn("바이트코드 캐시: ctx_index.%s.pyc (훅 파일과 맞음)" % sys.implementation.cache_tag, cp.text)
        self.assertTrue(os.path.isfile(launcher_cache(os.path.join(cfg, "hooks", "ctx_index.py"))))
        (h,) = [h for e, _m, h in ours(self.load(settings)) if e == "Stop"]
        self.assertEqual(h["args"][-1], os.path.join(cfg, "hooks", "ctx_index.py"))
        self.assertIn("사용자 홍 길동".encode("utf-8"), self.read(settings))

    def test_i_default_settings_path_is_under_home(self):
        self.assertEqual(inst.default_settings_path(), os.path.join(S.FAKE_HOME, ".claude", "settings.json"))
        os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(self.root, "cfg")
        try:
            self.assertEqual(inst.default_settings_path(), os.path.join(self.root, "cfg", "settings.json"))
        finally:
            del os.environ["CLAUDE_CONFIG_DIR"]
        cp = subprocess.run([sys.executable, SCRIPT, "--dry-run"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(cp.returncode, 0)
        self.assertIn(os.path.join(S.FAKE_HOME, ".claude", "settings.json"), cp.stdout.decode("utf-8", "replace"))
        self.assertFalse(os.path.exists(os.path.join(S.FAKE_HOME, ".claude", "settings.json")))

    def test_i_bad_interpreter_or_hook_changes_nothing(self):
        self.write(USER_SETTINGS)
        before = self.listing()
        self.assertEqual(self.cli("--python", os.path.join(self.root, "no-such-python")).returncode, 1)
        fake = os.path.join(self.root, "notpython.txt")
        with open(fake, "wb") as f:
            f.write(b"not an interpreter")
        before[os.path.relpath(fake, self.root)] = b"not an interpreter"
        self.assertEqual(self.cli("--python", fake).returncode, 1)
        self.assertEqual(self.cli("--hook", os.path.join(self.root, "missing.py")).returncode, 1)
        self.assertEqual(self.listing(), before)

    def test_i_failed_self_test_leaves_settings_alone(self):
        self.write(USER_SETTINGS)
        broken = os.path.join(self.root, "src", "ctx_index.py")
        os.makedirs(os.path.dirname(broken))
        for body in (b"import sys\nsys.exit(3)\n", b"pass\n", b"print('noise on stdout')\n", b"this is not python\n"):
            with open(broken, "wb") as f:
                f.write(body)
            cp = self.cli("--hook", broken)
            self.assertEqual(cp.returncode, 1, cp.text)
            self.assertIn("실행 점검: 실패", cp.text)
            self.assertEqual(self.load(), USER_SETTINGS)
            self.assertEqual(self.backups(), [])
        cp = self.cli("--hook", broken, "--no-selftest")                        # explicit override
        self.assertEqual(cp.returncode, 0)
        self.assertEqual(len(ours(self.load())), 3)


class RegisteredCommand(InstallCase):
    """What the installer wrote is started the way Claude Code 2.1.332 starts a hook."""

    def run_registered(self, form, payload, base, break_hook=False):
        cp = self.cli("--form", form)
        self.assertEqual(cp.returncode, 0, cp.text)
        (h,) = [h for e, _m, h in ours(self.load()) if e == payload["hook_event_name"]]
        if break_hook:
            os.remove(os.path.join(self.cfg, "hooks", "ctx_index.py"))
        argv = inst.command_line(h, form)
        env = dict(os.environ, CTX_INDEX_DIR=base)
        return subprocess.run(argv, input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env, cwd=self.root, timeout=120)

    def check_form(self, form):
        base = os.path.join(self.root, "ctx")
        cp = self.run_registered(form, S.ups("등록된 명령으로 실행 🙂", "p1"), base)
        self.assertEqual((cp.returncode, cp.stdout), (0, b""), cp.stderr)
        cp = self.run_registered(form, S.stop("등록된 명령의 답변입니다.", "p1"), base)
        self.assertEqual((cp.returncode, cp.stdout), (0, b""), cp.stderr)
        cp = self.run_registered(form, S.session_start(), base)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        text = S.context_of(cp.stdout.strip())
        self.assertIn("0001.md 0.1KB | 등록된 명령으로 실행 🙂 → 등록된 명령의 답변입니다.", text)
        with open(os.path.join(base, S.SID, "turns", "0001.md"), "rb") as f:
            self.assertIn("등록된 명령으로 실행 🙂".encode("utf-8"), f.read())
        self.assertTrue(os.path.isfile(launcher_cache(os.path.join(self.cfg, "hooks", "ctx_index.py"))))
        # the hook file disappears: the prompt must not be blocked (exit status 2 would block it), and the bytecode
        # cache that is still there must not run in its place
        cp = self.run_registered(form, S.ups("훅 파일이 없을 때", "p2"), base, break_hook=True)
        self.assertNotEqual(cp.returncode, 2, cp.stderr)
        self.assertNotEqual(cp.returncode, 0)
        self.assertEqual(cp.stdout.strip(), b"")
        self.assertIn(b"ctx_index.py", cp.stderr)
        self.assertFalse(os.path.exists(os.path.join(base, S.SID, "turns", "0002.md")))

    def test_i_exec_form_runs_the_hook(self):
        self.check_form("exec")

    def test_i_exec_form_is_not_affected_by_files_in_the_working_directory(self):
        """-I: a json.py in the project directory must not shadow the standard library."""
        for name in ("json.py", "re.py", "hashlib.py", "datetime.py"):
            with open(os.path.join(self.root, name), "wb") as f:
                f.write(b"raise RuntimeError('shadowed standard library module')\n")
        base = os.path.join(self.root, "ctx")
        cp = self.run_registered("exec", S.ups("그늘진 모듈", "p1"), base)
        self.assertEqual((cp.returncode, cp.stdout, cp.stderr), (0, b"", b""))
        self.assertTrue(os.path.isfile(os.path.join(base, S.SID, "turns", "0001.md")))

    @unittest.skipUnless(inst.find_bash(), "bash (Git Bash on Windows) is not available")
    def test_i_bash_form_runs_the_hook(self):
        self.check_form("bash")

    @unittest.skipUnless(inst.find_powershell(), "PowerShell is not available")
    def test_i_powershell_form_runs_the_hook(self):
        self.check_form("powershell")

    def test_i_plain_form_would_block_prompts_when_the_file_is_missing(self):
        """Why the launcher exists: "python <missing file>" exits 2, which Claude Code reads as a block."""
        cp = subprocess.run([sys.executable, os.path.join(self.root, "missing", "ctx_index.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(cp.returncode, 2)
        for launcher in (inst.LAUNCHER,) + inst.LEGACY_LAUNCHERS:
            cp = subprocess.run([sys.executable, "-I", "-c", launcher, os.path.join(self.root, "missing", "ctx_index.py")],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(cp.returncode, 1)
            self.assertIn(b"ctx_index.py", cp.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.root, "missing")))


class BytecodeCache(InstallCase):
    """The registered launcher lets CPython keep the compiled hook in __pycache__ next to the installed copy."""

    def setUp(self):
        super().setUp()
        self.target = os.path.join(self.cfg, "hooks", "ctx_index.py")
        self.pyc = launcher_cache(self.target)                              # the cache of the interpreter running the tests
        self.base = os.path.join(self.root, "ctx")

    def install(self, *args):
        cp = self.cli(*args)
        self.assertEqual(cp.returncode, 0, cp.text)
        return cp

    def registered(self):
        (h,) = [h for e, _m, h in ours(self.load()) if e == "UserPromptSubmit"]
        return inst.command_line(h, "exec")

    def start(self, argv, payload, cwd=None, env=None):
        return subprocess.run(argv, input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=dict(os.environ, CTX_INDEX_DIR=self.base, **(env or {})),
                              cwd=cwd or self.root, timeout=120)

    def header(self, source):
        """What CPython writes before the code: magic, flags 0 (timestamp-based), source mtime and size."""
        st = os.stat(source)
        return (importlib.util.MAGIC_NUMBER + b"\0\0\0\0" + (int(st.st_mtime) & 0xFFFFFFFF).to_bytes(4, "little")
                + (st.st_size & 0xFFFFFFFF).to_bytes(4, "little"))

    def plant(self, data):
        with open(self.pyc, "wb") as f:
            f.write(data)

    def assert_hook_ran(self, cp, sid):
        self.assertEqual((cp.returncode, cp.stdout, cp.stderr), (0, b"", b""))
        self.assertTrue(os.path.isfile(os.path.join(self.base, sid, "turns", "0001.md")), sid)

    def test_i_the_self_test_leaves_a_cache_that_the_registered_command_uses(self):
        cp = self.install()
        self.assertIn("바이트코드 캐시: %s (훅 파일과 맞음)" % os.path.basename(self.pyc), cp.text)
        with open(self.pyc, "rb") as f:
            self.assertEqual(f.read(16), self.header(self.target))
        self.assertEqual(inst.cache_state(self.pyc, self.target), "ok")
        marker = marshal.dumps(compile("import sys\nsys.stdout.write('from-cache')\n", self.target, "exec"))
        self.plant(self.header(self.target) + marker)
        cp = self.start(self.registered(), S.ups("캐시", sid="cache-used"))
        self.assertEqual((cp.returncode, cp.stdout, cp.stderr), (0, b"from-cache", b""))   # the cache ran, not the source
        self.assertFalse(os.path.exists(os.path.join(self.base, "cache-used")))
        stale = self.header(self.target)[:12] + ((os.path.getsize(self.target) + 1) & 0xFFFFFFFF).to_bytes(4, "little")
        self.plant(stale + marker)                                                  # a cache of a file of another size
        self.assertEqual(inst.cache_state(self.pyc, self.target), "stale")
        self.assert_hook_ran(self.start(self.registered(), S.ups("캐시", sid="cache-stale")), "cache-stale")
        with open(self.pyc, "rb") as f:
            self.assertEqual(f.read(16), self.header(self.target))                 # written again for this file
        self.assertEqual(inst.cache_state(self.pyc, self.target), "ok")
        self.assert_hook_ran(self.start(self.registered(), S.ups("캐시", sid="cache-again")), "cache-again")

    def test_i_an_unusable_cache_never_stops_the_hook(self):
        self.install()
        # after the self-test only the registered interpreter's cache counts, not one another version left there
        self.assertIn("없음 — 실행 점검 뒤에도", inst.cache_note(self.target, after_run=True, tag="cpython-30"))
        self.assertIn("캐시를 쓰지 않습니다", inst.cache_note(self.target, after_run=True, tag=None))
        head = self.header(self.target)
        magic = bytes([(importlib.util.MAGIC_NUMBER[0] + 1) % 256]) + importlib.util.MAGIC_NUMBER[1:]
        cases = [("damaged-body", head + b"\xff\xfe not marshal data", "damaged"),          # the launcher compiles instead
                 ("not-code", head + marshal.dumps(42), "damaged"),
                 ("short-header", head[:9], "ok"),                                        # CPython rebuilds these
                 ("other-magic", magic + head[4:] + marshal.dumps(compile("pass", "x", "exec")), "ok"),
                 ("empty", b"", "ok")]
        for name, data, after in cases:
            with self.subTest(name):
                self.plant(data)
                self.assert_hook_ran(self.start(self.registered(), S.ups("캐시 " + name, sid="cache-" + name)), "cache-" + name)
                self.assertEqual(inst.cache_state(self.pyc, self.target), after)
        self.plant(head + b"\xff")
        damaged = "%s (손상됨 — 이 파일을 읽는 Python은 호출마다 컴파일합니다. 지우면 다음 실행 때 다시 만듭니다(%s))" % (
            os.path.basename(self.pyc), REBUILT_IF)
        self.assertIn("바이트코드 캐시: " + damaged, self.cli("--status").text)
        self.assertEqual(inst.cache_note(self.target, after_run=True, tag=sys.implementation.cache_tag), damaged)
        self.plant(head[:4] + b"\x03\0\0\0" + b"\0" * 8 + marshal.dumps(compile("pass", self.target, "exec")))  # hash-based
        self.assertEqual(inst.cache_note(self.target, after_run=True, tag=sys.implementation.cache_tag),
                         "%s (형식을 확인할 수 없음)" % os.path.basename(self.pyc))
        shutil.rmtree(os.path.dirname(self.pyc))
        with open(os.path.dirname(self.pyc), "wb"):                                 # a file where __pycache__ belongs
            pass
        self.assert_hook_ran(self.start(self.registered(), S.ups("캐시 자리에 파일", sid="cache-blocked")), "cache-blocked")
        self.assertTrue(os.path.isfile(os.path.dirname(self.pyc)))
        self.assertIn("바이트코드 캐시: 없음 — %s 이(가) 폴더가 아니어서 만들 수 없습니다. 훅은 그대로 동작하지만, 훅을 실행하는 "
                      "Python의 시작 설정(sitecustomize · .pth)이 캐시를 다른 곳에 두게 한 경우가 아니면 호출마다 컴파일합니다."
                      % os.path.dirname(self.pyc), self.cli("--status").text)
        cp = self.install()                                                         # still installs; says why there is no cache
        self.assertIn("바이트코드 캐시: 없음 — 실행 점검 뒤에도", cp.text)

    def test_i_the_hook_sees_the_same_globals_whichever_way_it_is_loaded(self):
        probe = os.path.join(self.root, "probe", "ctx_index.py")
        os.makedirs(os.path.dirname(probe))
        with open(probe, "wb") as f:
            f.write(b"import json, sys\n"
                    b"sys.stdout.write(json.dumps([__name__, __file__, sorted(globals()), sys._getframe().f_code.co_filename]))\n")
        pyc = launcher_cache(probe)

        def globals_seen(launcher):
            cp = subprocess.run([sys.executable, "-I", "-c", launcher, probe], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                cwd=self.root, timeout=60)
            self.assertEqual((cp.returncode, cp.stderr), (0, b""))
            return json.loads(cp.stdout.decode("utf-8"))

        expected = ["__main__", probe, ["__builtins__", "__file__", "__name__", "json", "sys"], probe]
        self.assertEqual(globals_seen(inst.LEGACY_LAUNCHERS[0]), expected)          # the previous launcher ...
        self.assertFalse(os.path.exists(os.path.dirname(pyc)))                      # ... which never writes a cache
        self.assertEqual(globals_seen(inst.LAUNCHER), expected)                     # compiles and writes the cache
        self.assertTrue(os.path.isfile(pyc))
        self.assertEqual(globals_seen(inst.LAUNCHER), expected)                     # from the cache
        with open(pyc, "r+b") as f:
            f.seek(16)
            f.write(b"\xff" * 8)                                                    # header kept, code damaged
        self.assertEqual(globals_seen(inst.LAUNCHER), expected)                     # compiles the source instead
        shutil.rmtree(os.path.dirname(pyc))
        with open(os.path.dirname(pyc), "wb"):
            pass
        self.assertEqual(globals_seen(inst.LAUNCHER), expected)                     # with no place for a cache at all

    def test_i_refreshing_the_copy_clears_that_files_caches_only(self):
        src = os.path.join(self.root, "src", "ctx_index.py")
        os.makedirs(os.path.dirname(src))
        shutil.copyfile(S.HOOK, src)
        self.install("--hook", src)
        cache_dir = os.path.dirname(self.pyc)
        tag = sys.implementation.cache_tag
        keep = ["other.%s.pyc" % tag, "ctx_index_notes.txt", "ctx_index.py.bak"]
        for name in ["ctx_index.cpython-30.pyc", "ctx_index.%s.opt-1.pyc" % tag, "ctx_index.%s.pyc.140245" % tag] + keep:
            with open(os.path.join(cache_dir, name), "wb") as f:
                f.write(b"planted")
        with open(src, "ab") as f:
            f.write(b"\n# a newer hook\n")
        cp = self.install("--hook", src)
        self.assertIn("복사합니다 (기존 복사본을 갱신)", cp.text)
        self.assertEqual(sorted(os.listdir(cache_dir)), sorted([os.path.basename(self.pyc)] + keep))
        self.assertEqual(inst.cache_state(self.pyc, self.target), "ok")            # written again by the self-test
        self.assertEqual(self.read(self.target), self.read(src))
        before = self.listing()
        self.install("--hook", src)                                                 # nothing to refresh: nothing removed
        self.assertEqual(self.listing(), before)

    def test_i_a_refreshed_copy_is_never_taken_for_the_copy_it_replaced(self):
        """CPython takes a cache while its source's modification time in whole seconds and size match. A cache of the
        replaced copy - one that a hook call still compiling it writes after the refresh, or one that could not be
        removed - must not match a new copy of the same size, so the refresh moves the copy into a later second."""
        src = os.path.join(self.root, "src", "ctx_index.py")
        os.makedirs(os.path.dirname(src))
        with open(S.HOOK, "rb") as f:
            hook = f.read()
        with open(src, "wb") as f:
            f.write(hook + b"\n# copy A\n")
        self.install("--hook", src)
        later = int(time.time()) + 1000                                             # the copy about to be replaced, dated ahead
        os.utime(self.target, (later, later))
        old_header = self.header(self.target)                                       # what a late cache write for it carries
        with open(src, "wb") as f:
            f.write(hook + b"\n# copy B\n")                                         # another hook of the same size
        cp = self.install("--hook", src)
        self.assertIn("복사합니다 (기존 복사본을 갱신)", cp.text)
        self.assertEqual(self.read(self.target), self.read(src))
        # This line is what pins the refresh here: a copy dated ahead differs from the new one even without it.
        # The same second, the case the refresh exists for, is the next test's.
        self.assertEqual(int(os.stat(self.target).st_mtime), later + 1)
        marker = marshal.dumps(compile("import sys\nsys.stdout.write('from-cache')\n", self.target, "exec"))
        self.plant(old_header + marker)
        self.assertEqual(inst.cache_state(self.pyc, self.target), "stale")
        self.assert_hook_ran(self.start(self.registered(), S.ups("갱신 뒤", sid="after-refresh")), "after-refresh")
        self.assertEqual(inst.cache_state(self.pyc, self.target), "ok")

    def test_i_the_new_copy_gets_a_later_whole_second_than_the_one_it_replaces(self):
        """move_past compares whole seconds, as CPython does: the same second must move in either sub-second order,
        a copy already in a later second keeps its time, and where the time cannot be set nothing fails."""
        f = os.path.join(self.root, "copy.py")
        with open(f, "wb") as fh:
            fh.write(b"x")
        s = int(time.time()) + 5000                                                 # clear of the clock: nothing else moves it
        cases = [(s + 0.2, s + 0.9, s + 1), (s + 0.9, s + 0.2, s + 1), (s - 7.5, s + 0.2, s + 1), (s + 3.5, s + 0.2, s + 3),
                 (-100000.7, -100000.2, -99999)]                                    # int() truncates toward zero, as CPython's does
        for own, replaced, second in cases:
            with self.subTest(own=own, replaced=replaced):
                try:
                    os.utime(f, (own, own))
                except (OSError, OverflowError, ValueError):
                    self.skipTest("this file system does not take a modification time of %r" % own)
                inst.move_past(f, replaced)
                self.assertEqual(int(os.stat(f).st_mtime), second)
        os.utime(f, (s + 0.2, s + 0.2))
        with mock.patch.object(inst.os, "utime", side_effect=PermissionError(13, "in use")):
            inst.move_past(f, s + 0.9)                                              # best effort: no error ...
        self.assertEqual(int(os.stat(f).st_mtime), s)                               # ... and the file keeps its own time
        later = time.time() + 5000.3
        copy_path = os.path.join(self.root, "refresh", "ctx_index.py")
        os.makedirs(os.path.dirname(copy_path))
        with open(copy_path, "wb") as fh:
            fh.write(b"x")                                                          # the copy being replaced
        seen, real_replace = [], os.replace

        def spy(src, dst):
            seen.append(int(os.stat(src).st_mtime))                                 # the time it has when it takes the old one's place
            if len(seen) == 1:                                                      # as a Windows sharing violation: replace_file tries again
                raise PermissionError(13, "in use")
            return real_replace(src, dst)
        with mock.patch.object(inst.os, "replace", side_effect=spy):
            inst.replace_file(copy_path, b"y", later_than=later)
        self.assertGreaterEqual(len(seen), 2)
        self.assertEqual(set(seen), {int(later) + 1})                               # set before: every attempt (retries too) has it
        self.assertEqual(int(os.stat(copy_path).st_mtime), int(later) + 1)
        self.assertEqual((self.read(copy_path), os.listdir(os.path.dirname(copy_path))), (b"y", ["ctx_index.py"]))

    def test_i_the_line_after_the_self_test_is_about_the_registered_interpreter(self):
        """The registered interpreter can be another version than the one running the installer (--python): the line
        after the self-test reads that one's cache, by the tag check_python reports for it."""
        for out, expected in ((b"3.12.3\r\ncpython-399\r\n", ("3.12.3", "cpython-399")), (b"3.12.3\nNone\n", ("3.12.3", None))):
            with self.subTest(out=out):
                with mock.patch.object(inst.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, out, b"")):
                    self.assertEqual(inst.check_python(sys.executable), expected)
        buf = io.StringIO()
        with mock.patch.object(inst, "check_python", return_value=("3.12.3", "cpython-399")), contextlib.redirect_stdout(buf):
            rc = inst.main(["--settings", self.settings, "--hook", S.HOOK])         # the self-test itself is real
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertTrue(os.path.isfile(self.pyc))                                   # this interpreter's cache is there ...
        self.assertIn("바이트코드 캐시: 없음 — 실행 점검 뒤에도 %s 에 만들어지지 않았습니다. %s."    # ... but not the registered one's
                      % (os.path.dirname(self.pyc), inst.WHY_NO_CACHE), buf.getvalue())
        stale = self.header(self.target)[:12] + ((os.path.getsize(self.target) + 1) & 0xFFFFFFFF).to_bytes(4, "little")
        self.plant(stale + marshal.dumps(compile("pass", self.target, "exec")))
        name, cache_dir = os.path.basename(self.pyc), os.path.dirname(self.pyc)
        note = inst.cache_note(self.target, after_run=True, tag=sys.implementation.cache_tag)
        self.assertEqual(note, "%s (훅 파일과 다름 — 실행 점검 뒤에도 맞지 않습니다. 설치하는 동안 실행된 다른 훅 호출이 남긴 것이면 다음 호출 때 "
                               "다시 만들어집니다. 그 뒤에도 --status 에 '훅 파일과 다름'으로 나오면 %s)" % (name, inst.WHY_NO_CACHE))
        self.assertNotIn(inst.CACHE_STATES["stale"], note)                         # the self-test was the run that did not rebuild it
        stale_label = "훅 파일과 다름 — 그 버전의 Python이 다음에 훅을 실행할 때 다시 만듭니다(%s)" % REBUILT_IF
        self.assertEqual(inst.cache_note(self.target), "%s (%s)" % (name, stale_label))   # --status: another run may still rebuild it
        # --status names every cache there: another version's, and those for optimised runs (-O, -OO; of any version),
        # which the registered command never reads, writes or rebuilds, so they get no state and no promise
        other = os.path.join(cache_dir, "ctx_index.cpython-30.pyc")
        with open(other, "wb") as f:
            f.write(self.header(self.target) + b"x")
        opt = os.path.join(cache_dir, "ctx_index.%s.opt-1.pyc" % sys.implementation.cache_tag)
        shutil.copyfile(self.pyc, opt)                                              # as stale as the other one
        other_opt = os.path.join(cache_dir, "ctx_index.cpython-30.opt-2.pyc")
        shutil.copyfile(other, other_opt)                                           # matches, but it is not the registered one's
        opt_note = "최적화 실행(-O)용 캐시 — 등록된 명령은 이 파일을 읽거나 쓰지 않습니다"
        self.assertEqual(inst.cache_note(self.target), "%s (%s), %s (훅 파일과 맞음), %s (%s), %s (%s)" % (
            os.path.basename(other_opt), opt_note, os.path.basename(other), os.path.basename(opt), opt_note, name, stale_label))
        # after the self-test only the registered interpreter's cache counts, not its cache for optimised runs
        self.assertEqual(inst.cache_note(self.target, after_run=True, tag=sys.implementation.cache_tag), note)
        shutil.rmtree(cache_dir)
        missing = "없음 (등록된 명령이 실행되면 %s 에 만들어집니다. 실행된 뒤에도 없으면 %s)" % (cache_dir, inst.WHY_NO_CACHE)
        self.assertEqual(inst.cache_note(self.target), missing)
        os.makedirs(cache_dir)                                                      # empty, as a refresh can leave it: still a folder
        self.assertEqual(inst.cache_note(self.target), missing)

    def test_i_status_shows_a_cache_line_only_for_hook_files_the_current_launcher_starts(self):
        self.install()
        other = os.path.join(self.root, "other", "ctx_index.py")
        os.makedirs(os.path.dirname(other))
        shutil.copyfile(S.HOOK, other)
        s = self.load()
        for event, _m, h in ours(s):
            if event == "Stop":
                h["args"][2:] = [inst.LEGACY_LAUNCHERS[0], other]
            elif event == "SessionStart":
                h["args"] = [other]                                                 # "python <hook>", as written by hand
        self.write(s)
        with open(self.pyc + ".123", "wb") as f:                                    # a leftover of an interrupted cache write
            f.write(b"planted")
        cp = self.cli("--status")
        self.assertEqual(cp.returncode, 0, cp.text)
        lines = cp.text.splitlines()
        self.assertEqual([line for line in lines if "바이트코드 캐시:" in line],
                         ["  바이트코드 캐시: %s (훅 파일과 맞음)" % os.path.basename(self.pyc)])
        version = inst.hook_version(S.HOOK)
        i = lines.index("  훅 파일: %s (버전 %s, 저장소의 훅과 같음)" % (self.target, version))
        self.assertTrue(lines[i + 1].startswith("  바이트코드 캐시:"))                # under the file the current launcher starts
        self.assertIn("  훅 파일: %s (버전 %s, 저장소의 훅과 같음)" % (other, version), lines)
        self.assertIn("이전 형식의 실행기로 등록되어 있어", cp.text)

    def test_i_the_cache_goes_next_to_the_hook_whatever_the_environment_says(self):
        """-I: PYTHONDONTWRITEBYTECODE, PYTHONPYCACHEPREFIX and PYTHONOPTIMIZE do not apply to the registered command."""
        self.install()
        shutil.rmtree(os.path.dirname(self.pyc))
        prefix = os.path.join(self.root, "prefix")
        env = {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPYCACHEPREFIX": prefix, "PYTHONOPTIMIZE": "2"}
        self.assert_hook_ran(self.start(self.registered(), S.ups("환경 변수", sid="cache-env"), env=env), "cache-env")
        self.assertEqual(os.listdir(os.path.dirname(self.pyc)), [os.path.basename(self.pyc)])
        self.assertEqual(inst.cache_state(self.pyc, self.target), "ok")
        self.assertFalse(os.path.exists(prefix))

    def test_i_simultaneous_first_runs_leave_one_good_cache(self):
        self.install()
        shutil.rmtree(os.path.dirname(self.pyc))
        argv, env = self.registered(), dict(os.environ, CTX_INDEX_DIR=self.base)
        procs = [subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=self.root)
                 for _ in range(8)]                                                 # all compile and write before reading stdin
        for i, p in enumerate(procs):
            out, err = p.communicate(json.dumps(S.ups("동시에 %d" % i, sid="race-%d" % i), ensure_ascii=False).encode("utf-8"), timeout=120)
            self.assertEqual((p.returncode, out, err), (0, b"", b""))
            self.assertTrue(os.path.isfile(os.path.join(self.base, "race-%d" % i, "turns", "0001.md")))
        self.assertEqual(os.listdir(os.path.dirname(self.pyc)), [os.path.basename(self.pyc)])   # no leftovers of the writes
        self.assertEqual(inst.cache_state(self.pyc, self.target), "ok")

    def test_i_registrations_with_the_previous_launcher_are_shown_and_replaced(self):
        self.install()
        s = self.load()
        for _e, _m, h in ours(s):
            h["args"][2] = inst.LEGACY_LAUNCHERS[0]
        self.write(s)
        cp = self.cli("--status")
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertEqual(cp.text.count("<launcher(이전 형식)>"), 3)
        self.assertIn("이전 형식의 실행기로 등록되어 있어", cp.text)
        self.assertNotIn("바이트코드 캐시:", cp.text)
        cp = self.install()
        self.assertEqual(cp.text.count("기존 ctx-index 등록을 갱신"), 3)
        self.assertTrue(all(h["args"][2] == inst.LAUNCHER for _e, _m, h in ours(self.load())))
        cp = self.cli("--status")
        self.assertNotIn("이전 형식", cp.text)
        self.assertIn("바이트코드 캐시: %s (훅 파일과 맞음)" % os.path.basename(self.pyc), cp.text)

    def test_i_cache_state_reads_the_header_the_way_cpython_does(self):
        hook = os.path.join(self.root, "h", "ctx_index.py")
        os.makedirs(os.path.dirname(hook))
        with open(hook, "wb") as f:
            f.write(b"x = 1\n")
        code = marshal.dumps(compile("x = 1\n", hook, "exec"))
        head = self.header(hook)
        pyc = launcher_cache(hook)
        other = os.path.join(os.path.dirname(pyc), "ctx_index.cpython-30.pyc")        # another interpreter: header only
        os.makedirs(os.path.dirname(pyc))
        cases = [(pyc, head + code, "ok"), (pyc, head[:8] + b"\0\0\0\0" + head[12:] + code, "stale"),
                 (pyc, head[:15], "stale"), (pyc, b"\0\0\r\n" + head[4:] + code, "stale"),
                 (pyc, head[:4] + b"\x03\0\0\0" + b"\0" * 8 + code, "unknown"),     # hash-based
                 (pyc, head + b"\xff", "damaged"), (pyc, head + marshal.dumps("text"), "damaged"),
                 (other, b"\0\0\r\n" + head[4:] + b"\xff", "ok"), (other, head[:8] + b"\0\0\0\0" + head[12:], "stale")]
        for path, data, state in cases:
            with self.subTest(os.path.basename(path), state=state, data=data[:20]):
                with open(path, "wb") as f:
                    f.write(data)
                self.assertEqual(inst.cache_state(path, hook), state)
        real_stat = os.stat
        for mtime in (-100000.7, 2 ** 32 + 12345.9, 1700000000.7):                  # CPython keeps whole seconds in 32 bits
            def fake_stat(path, *args, _mtime=mtime, **kwargs):
                return types.SimpleNamespace(st_mtime=_mtime, st_size=6) if path == hook else real_stat(path, *args, **kwargs)
            for second, state in ((int(mtime), "ok"), (int(mtime) + 1, "stale")):
                with self.subTest(mtime=mtime, state=state):
                    with open(pyc, "wb") as f:
                        f.write(head[:8] + (second & 0xFFFFFFFF).to_bytes(4, "little") + (6).to_bytes(4, "little") + code)
                    with mock.patch.object(os, "stat", fake_stat):
                        self.assertEqual(inst.cache_state(pyc, hook), state)
        self.assertEqual(inst.cache_state(os.path.join(self.root, "nope.pyc"), hook), "unknown")
        self.assertEqual(inst.cache_files(hook), sorted([pyc, other]))
        self.assertEqual(inst.cache_files(os.path.join(self.root, "nowhere", "ctx_index.py")), [])
        self.assertEqual(inst.clear_cache(hook), 2)
        self.assertEqual(inst.cache_files(hook), [])


class Entries(unittest.TestCase):
    def test_i_entry_shapes(self):
        py, hook = "/opt/py thon/bin/python3", "/home/o'brien/.claude/hooks/ctx_index.py"
        e = inst.hook_entry(py, hook, "exec", 15)
        self.assertEqual(e, {"type": "command", "command": py, "args": ["-I", "-c", inst.LAUNCHER, hook], "timeout": 15})
        b = inst.hook_entry(py, hook, "bash", 20)
        self.assertEqual((b["shell"], b["timeout"], "args" in b), ("bash", 20, False))
        self.assertTrue(b["command"].startswith("'/opt/py thon/bin/python3' -I -c '"))
        self.assertTrue(b["command"].endswith(" '/home/o'\\''brien/.claude/hooks/ctx_index.py'"))
        p = inst.hook_entry("C:\\Program Files\\Python312\\python.exe", "C:\\Users\\O'Brien\\.claude\\hooks\\ctx_index.py", "powershell", 15)
        self.assertEqual(p["shell"], "powershell")
        self.assertTrue(p["command"].startswith("& 'C:\\Program Files\\Python312\\python.exe' -I -c '"))
        self.assertTrue(p["command"].endswith(" 'C:\\Users\\O''Brien\\.claude\\hooks\\ctx_index.py'"))
        self.assertIn("n,r,x=''__main__'',''rb'',''exec''", p["command"])         # quotes doubled inside '...'
        self.assertIn('n,r,x="__main__","rb","exec"', b["command"])               # quotes swapped inside '...'
        for entry in (e, b, p):
            self.assertTrue(inst.is_ours(entry))
            self.assertEqual(len(inst.hook_paths(entry)), 1)
            self.assertEqual(inst.launcher_of(entry), "current")
            self.assertIn("<launcher>", inst.describe(entry))
            self.assertNotIn("import sys", inst.describe(entry))
        self.assertEqual(inst.hook_paths(e), [hook])
        self.assertEqual(inst.hook_paths(b), [hook])
        self.assertEqual(inst.hook_paths(p), ["C:\\Users\\O'Brien\\.claude\\hooks\\ctx_index.py"])
        self.assertEqual(inst.hook_paths({"command": 'python "C:\\old\\CTX_INDEX.PY"'}), ["C:\\old\\CTX_INDEX.PY"])
        with self.assertRaises(inst.InstallError):
            inst.hook_entry(py, hook, "cmd", 15)

    def test_i_launcher_has_nothing_a_windows_command_line_would_mangle(self):
        for ch in ('"', "\\", "%", "^", "&", "|", "<", ">", "!", "`", "$", "\n", "\t"):
            self.assertNotIn(ch, inst.LAUNCHER, repr(ch))
        self.assertNotIn("${", inst.LAUNCHER)                                   # the CLI substitutes ${...} in args
        for spelling in inst.launcher_spellings(inst.LAUNCHER)[:2]:             # as an argument, and in the bash form
            compile(spelling, "<launcher>", "exec")
        # the two-line try statement built with chr(10) has no quotes of its own, so neither form's quoting reaches it
        lines = ast.literal_eval(re.search(r"join\((\('try:.*?'\))\)", inst.LAUNCHER).group(1))
        self.assertEqual(len(lines), 2)
        self.assertFalse(any(q in line for q in "'\"" for line in lines))
        compile("\n".join(lines), "<launcher, inner>", "exec")

    def test_i_launchers_are_told_apart_in_every_form(self):
        py, hook = "C:\\Python 3.12\\python.exe", "C:\\Users\\O'Brien\\.claude\\hooks\\ctx_index.py"
        for form in ("exec", "bash", "powershell"):
            with self.subTest(form):
                new = inst.hook_entry(py, hook, form, 15)
                with mock.patch.object(inst, "LAUNCHER", inst.LEGACY_LAUNCHERS[0]):
                    old = inst.hook_entry(py, hook, form, 15)
                self.assertNotEqual(new, old)
                self.assertEqual((inst.launcher_of(new), inst.launcher_of(old)), ("current", "legacy"))
                self.assertIn("<launcher>", inst.describe(new))
                self.assertIn("<launcher(이전 형식)>", inst.describe(old))
                self.assertFalse(any("import sys" in inst.describe(h) for h in (new, old)))
                self.assertEqual(inst.hook_paths(new), inst.hook_paths(old))
        for other in ({"command": "python3 /x/ctx_index.py"}, {"command": "python3", "args": ["/x/ctx_index.py"]},
                      {"command": "python3", "args": ["-I", "-c", inst.LAUNCHER + ";pass", "/x/ctx_index.py"]}):
            self.assertIsNone(inst.launcher_of(other))

    def test_i_bash_paths(self):
        self.assertEqual(inst.to_bash_path("C:\\Users\\me\\x.py", sep="\\"), "C:/Users/me/x.py")
        self.assertEqual(inst.to_bash_path("/home/me/odd\\name.py", sep="/"), "/home/me/odd\\name.py")

    def test_i_only_ctx_index_hooks_are_recognised(self):
        yes = [{"command": "python3", "args": ["/x/ctx_index.py"]}, {"command": "py -3 C:\\h\\CTX_INDEX.PY"},
               {"command": "/usr/bin/python3", "args": ["-I", "-c", inst.LAUNCHER, "/x/hooks/ctx_index.py"]}]
        no = [{"command": "python3 /x/notify.py"}, {"command": "python3", "args": ["/x/ctx_proto.py"]}, {"command": "echo ctx-index"},
              {"command": "python3 lab/proto/ctx_proto.py"}, {}, None, "ctx_index.py", {"command": 5, "args": "ctx_index.py"},
              {"command": "python3 /x/my_ctx_index.py"}, {"command": "python3 tests/test_ctx_index.py"},
              {"command": "python3", "args": ["tools/ctx_index_measure.py"]}, {"command": "cat /x/ctx_index.py.bak"}]
        self.assertTrue(all(inst.is_ours(h) for h in yes))
        self.assertFalse(any(inst.is_ours(h) for h in no))

    def test_i_remove_keeps_the_users_empty_lists(self):
        s = {"hooks": {"Notification": [], "Stop": [{"hooks": [{"command": "python3 /x/ctx_index.py"}]}]}, "x": 1}
        self.assertEqual(inst.remove_ours(s), 1)
        self.assertEqual(s, {"hooks": {"Notification": []}, "x": 1})
        s = {"hooks": {}, "x": 1}
        self.assertEqual(inst.remove_ours(s), 0)
        self.assertEqual(s, {"hooks": {}, "x": 1})

    def test_i_events_and_timeout(self):
        self.assertEqual(inst.EVENTS, (("UserPromptSubmit", None), ("Stop", None), ("SessionStart", "compact")))
        self.assertEqual(inst.DEFAULT_TIMEOUT, 15)
        self.assertEqual(inst.POWERSHELL_ARGS, ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command"])


HANGUL = re.compile("[\uac00-\ud7a3]")


class EnglishOption(InstallCase):
    """Phase 6: --lang en registers the hook with --lang=en after its path and speaks English; a run
    without --lang keeps the language of the existing registration."""

    def target(self):
        return os.path.join(self.cfg, "hooks", "ctx_index.py")

    def test_i_lang_en_registers_the_argument_after_the_hook_path(self):
        cp = self.cli("--lang", "en")
        self.assertEqual((cp.returncode, cp.stderr), (0, b""), cp.text)
        for event, _m, h in ours(self.load()):
            self.assertEqual(h["args"], ["-I", "-c", inst.LAUNCHER, self.target(), "--lang=en"], event)
            self.assertEqual(inst.lang_of(h), "en")
        self.assertIn("Output language: English (--lang=en)", cp.text)
        self.assertIn("Self-test: passed — exit code 0, 0 bytes on stdout, request stored verbatim in a turn file", cp.text)
        self.assertIn("Bytecode cache: ctx_index.%s.pyc (matches the hook file)" % sys.implementation.cache_tag, cp.text)
        self.assertEqual([line for line in cp.text.splitlines() if HANGUL.search(line)], [])
        cp = self.cli("--status")
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertIn("  Output language: English (--lang=en)", cp.text)
        self.assertIn("same as the repository's hook", cp.text)
        self.assertEqual([line for line in cp.text.splitlines() if HANGUL.search(line)], [])

    def test_i_a_run_without_lang_keeps_the_registered_language(self):
        self.cli("--lang", "en")
        before = self.read()
        cp = self.cli()
        self.assertIn("Nothing changed.", cp.text)
        self.assertEqual(self.read(), before)
        cp = self.cli("--lang", "ko")
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertIn("출력 언어: 한국어", cp.text)
        self.assertIn("UserPromptSubmit: 기존 ctx-index 등록을 갱신", cp.text)
        for _e, _m, h in ours(self.load()):
            self.assertEqual(h["args"], ["-I", "-c", inst.LAUNCHER, self.target()])         # exactly what 1.1.0 wrote
        self.assertIn("  출력 언어: 한국어", self.cli("--status").text)
        cp = self.cli("--uninstall", "--lang", "en")
        self.assertIn("Removed: ", cp.text)
        self.assertEqual(self.load(), {})

    def test_i_entries_per_form(self):
        py, hook = os.path.join(self.root, "py thon", "python.exe"), os.path.join(self.root, "ho'ok", "ctx_index.py")
        for form in ("exec", "bash", "powershell"):
            ko, en = inst.hook_entry(py, hook, form, 15), inst.hook_entry(py, hook, form, 15, "en")
            self.assertEqual(inst.hook_entry(py, hook, form, 15, "ko"), ko)
            if form == "exec":
                self.assertEqual(en["args"], ko["args"] + ["--lang=en"])
                self.assertEqual(en["command"], ko["command"])
            else:
                self.assertEqual(en["command"], ko["command"] + " --lang=en")
            self.assertEqual(inst.hook_paths(en), inst.hook_paths(ko), form)
            self.assertTrue(inst.hook_paths(ko) and inst.is_ours(en))
            self.assertEqual((inst.lang_of(ko), inst.lang_of(en)), ("ko", "en"))
            self.assertEqual(inst.launcher_of(en), "current")
        self.assertEqual(inst.lang_of({"command": "python3 /x/ctx_index.py --lang=fr"}), "ko")
        self.assertEqual(inst.lang_of({"command": 5}), "ko")

    def check_registered(self, form):
        cp = self.cli("--lang", "en", "--form", form)
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertIn("Self-test: passed", cp.text)
        base = os.path.join(self.root, "ctx-" + form)
        def run(payload):
            (h,) = [h for e, _m, h in ours(self.load()) if e == payload["hook_event_name"]]
            return subprocess.run(inst.command_line(h, form), input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, CTX_INDEX_DIR=base),
                                  cwd=self.root, timeout=120)
        for payload in (S.ups("Run through the registered command 🙂", "p1"), S.stop("Its answer.", "p1")):
            cp = run(payload)
            self.assertEqual((cp.returncode, cp.stdout), (0, b""), cp.stderr)
        cp = run(S.session_start())
        self.assertEqual(cp.returncode, 0, cp.stderr)
        text = S.context_of(cp.stdout.strip())
        self.assertTrue(text.startswith(S.ci.HEADER_EN + "\nDirectory: "), text[:200])
        self.assertIn("0001.md 0.1KB | Run through the registered command 🙂 → Its answer.", text)
        with open(os.path.join(base, S.SID, "turns", "0001.md"), "rb") as f:
            self.assertIn("\n## ◇ Request · ".encode("utf-8"), f.read())

    def test_i_registered_english_command_exec(self):
        self.check_registered("exec")

    @unittest.skipUnless(inst.find_bash(), "bash (Git Bash on Windows) is not available")
    def test_i_registered_english_command_bash(self):
        self.check_registered("bash")

    @unittest.skipUnless(inst.find_powershell(), "PowerShell is not available")
    def test_i_registered_english_command_powershell(self):
        self.check_registered("powershell")

    def test_i_self_test_fails_when_the_hook_ignores_the_language(self):
        """A hook from before 1.2.0 runs fine with --lang=en but writes Korean: the self-test must say so and
        leave the settings alone, instead of registering an English mode that is not there."""
        with open(S.HOOK, "rb") as f:
            src = f.read()
        old = os.path.join(self.root, "old", "ctx_index.py")
        os.makedirs(os.path.dirname(old))
        with open(old, "wb") as f:
            f.write(src.replace(b"def lang_from_argv(args):", b"def lang_from_argv(args):\n    return 'ko'\n\n\ndef _was(args):", 1))
        self.write({"model": "x"})
        before = self.read()
        cp = self.cli("--lang", "en", "--hook", old)
        self.assertEqual(cp.returncode, 1, cp.text)
        self.assertIn("Self-test: failed — The turn file's section names are not in English (--lang=en)", cp.text)
        self.assertEqual(self.read(), before)
        cp = self.cli("--hook", old)                                    # the same hook in Korean is fine
        self.assertEqual(cp.returncode, 0, cp.text)
        self.assertIn("실행 점검: 통과", cp.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
