"""Offline tests for xllm.py (TESTPLAN.md sections 1 and 2). Run: python -m unittest -v tests/test_xllm.py"""

import hashlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from argparse import Namespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "plugins", "external-llm", "skills", "xllm", "scripts")
XLLM = os.path.abspath(os.path.join(SCRIPTS, "xllm.py"))
sys.path.insert(0, SCRIPTS)
import xllm  # noqa: E402

E5 = ["low", "medium", "high", "xhigh"]
FAKE = {
    "codex": [("gpt-6.1-sol", E5), ("gpt-6-astra", E5), ("gpt-6.1-terra", E5),
              ("gpt-6-sol", E5), ("gpt-6-luna", ["low", "medium"])],
    "agy": [("gemini-4-argon", ["low", "medium", "high"]), ("gemini-4-hydrogen", E5),
            ("gemini-3.8-flash-lite", []), ("gemini-3.8-flash", ["low", "medium", "high"])],
}


def fake_lists(lists):
    def list_models(provider):
        return xllm.CLAUDE_MODELS if provider == "claude" else lists.get(provider, [])
    return mock.patch.object(xllm, "list_models", list_models)


def run(args, stdin=None, env=None, cwd=None):
    e = dict(os.environ, **(env or {}))
    return subprocess.run([sys.executable, XLLM] + args, input=stdin, capture_output=True,
                          env=e, cwd=cwd, timeout=120)


class Resolution(unittest.TestCase):
    def test_1a_provider_names(self):
        self.assertEqual(xllm.resolve_model("claude", "haiku"), "haiku")
        with fake_lists(FAKE):
            self.assertEqual(xllm.resolve_model("codex", "sol"), "gpt-6.1-sol")
            self.assertEqual(xllm.resolve_model("codex", "gpt-6-sol"), "gpt-6-sol")
            self.assertEqual(xllm.resolve_model("agy", "flash"), "gemini-3.8-flash")

    def test_1b_removed_names_fail_before_discovery(self):
        with mock.patch.object(xllm, "list_models") as discovery:
            for provider in xllm.PROVIDERS:
                for name in ("lightest", "light", "standard", "strongest", "Strongest"):
                    with self.subTest(provider=provider, name=name), self.assertRaisesRegex(xllm.XllmError, "--list"):
                        xllm.resolve_model(provider, name)
            discovery.assert_not_called()

    def test_grok_catalog(self):
        output = b"- login notice\r\nAvailable models:\r\n  - default\r\n  * grok-4.7 (default)\r\n"
        with mock.patch.object(xllm, "find_exe", return_value="grok"), mock.patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, stdout=output)
            self.assertEqual(xllm.grok_models(), [("default", []), ("grok-4.7", [])])
            self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
            run.side_effect = subprocess.TimeoutExpired("grok models", 120)
            with self.assertRaisesRegex(xllm.XllmError, "timed out"):
                xllm.grok_models()

    def test_1c_without_catalog(self):
        with fake_lists({}):
            self.assertEqual(xllm.resolve_model("codex", "gpt-6-luna"), "gpt-6-luna")
            self.assertIsNone(xllm.resolve_model("codex", None))

    def test_1d_list_contains_only_provider_models(self):
        r = run(["--list", "claude"])
        self.assertEqual(r.returncode, 0)
        expected = [f"{model}\t{','.join(efforts)}" for model, efforts in xllm.CLAUDE_MODELS]
        self.assertEqual(r.stdout.decode().splitlines(), expected)

    def test_1f_unknown_names(self):
        with fake_lists(FAKE):
            with self.assertRaisesRegex(xllm.XllmError, "--list"):
                xllm.resolve_model("codex", "nosuch")
            self.assertEqual(xllm.resolve_model("codex", "gpt-9-new"), "gpt-9-new")

    def test_1g_family_does_not_set_effort(self):
        for flags, effort in (([], None), (["--effort", "xhigh"], "xhigh")):
            args = ["xllm", "--provider", "codex", "--model", "luna", *flags]
            runner = mock.Mock(return_value=(0, "ok", None))
            with fake_lists(FAKE), mock.patch.dict(xllm.PROVIDERS, {"codex": runner}), \
                    mock.patch.object(sys, "argv", args), mock.patch.object(sys, "stdout"), \
                    mock.patch.object(sys, "stdin", io.StringIO("test")):
                self.assertEqual(xllm.main(), 0)
                options = runner.call_args.args[1]
                self.assertEqual((options.model, options.effort), ("gpt-6-luna", effort))

    def test_1h_no_substring_match(self):
        with fake_lists(FAKE):
            with self.assertRaises(xllm.XllmError):
                xllm.resolve_model("codex", "so")


class ProviderOptions(unittest.TestCase):
    def test_grok_result_events(self):
        init = {"type": "system", "subtype": "init", "model": "grok-test"}
        success = {"type": "result", "subtype": "success", "result": "안녕", "usage": {"output_tokens": 2}}
        with mock.patch.object(xllm, "find_exe", return_value="grok"):
            for result, ok in ((success, True), (dict(success, is_error=True), False), ({}, False)):
                args = Namespace(policy=xllm.resolve_permissions("grok", "review", [], []),
                                 model=None, effort=None, result={})
                output = "\n".join(map(json.dumps, (init, result)))
                with self.subTest(result=result), mock.patch.object(xllm, "call", return_value=(0, output)):
                    rc, answer, error = xllm.run_grok("hello", args, ".")
                    self.assertEqual(rc == 0 and error is None, ok)
                    if ok:
                        self.assertEqual(answer, "안녕")
                        self.assertEqual(args.result, {"observed_model": "grok-test", "usage": success["usage"]})

    def test_provider_arguments(self):
        for provider, runner in xllm.PROVIDERS.items():
            for permission in ("review", "edit"):
                with self.subTest(provider=provider, permission=permission):
                    policy = xllm.resolve_permissions(provider, permission, [], [])
                    args = Namespace(model="test-model", effort="high", policy=policy, timeout=90,
                                     cwd=".", prompt_only=False, artifact_dir=None)
                    with mock.patch.object(xllm, "find_exe", side_effect=lambda name: name), \
                            mock.patch.object(xllm, "codex_mcp_flags", return_value=[]), \
                            mock.patch.object(xllm, "call", return_value=(0, "")) as call, \
                            mock.patch.object(xllm, "read_text", return_value=""):
                        runner("test", args, ".")
                    cmd = call.call_args.args[0]
                    review = permission == "review"
                    model_flag = "-m" if provider == "codex" else "--model"
                    self.assertEqual(cmd[cmd.index(model_flag) + 1], args.model)
                    if provider == "codex":
                        self.assertIn('model_reasoning_effort="high"', cmd)
                        self.assertEqual(cmd[cmd.index("--sandbox") + 1],
                                         "read-only" if review else "workspace-write")
                        continue
                    self.assertEqual(cmd[cmd.index("--effort") + 1], args.effort)
                    if provider == "grok":
                        tools = cmd[cmd.index("--tools") + 1].split(",")
                        self.assertEqual("Write" in tools, not review)
                        self.assertEqual("Bash" in tools, not review)
                        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "plan" if review else "acceptEdits")
                        self.assertEqual(cmd[cmd.index("--sandbox") + 1], "enabled")
                        self.assertEqual(cmd[cmd.index("--deny") + 1], "mcp__*")
                        self.assertIn("--no-subagents", cmd)
                        self.assertEqual(call.call_args.args[1], b"test")
                    elif provider == "agy":
                        self.assertEqual(cmd[cmd.index("--mode") + 1], "plan" if review else "accept-edits")
                        rules = json.loads(cmd[cmd.index("--settings") + 1])["permissions"]
                        self.assertNotIn("command(*)", rules["allow"])
                        self.assertEqual("command(*)" in rules["deny"], review)
                        if review:
                            self.assertIn("write_file(*)", rules["deny"])
                            self.assertNotIn("command(*)", rules["allow"])
                    else:
                        allowed = cmd[cmd.index("--allowedTools") + 1].split(",")
                        self.assertEqual("Write" in allowed, not review)
                        self.assertEqual("Bash" in allowed, not review)
                        if review:
                            self.assertEqual(cmd[cmd.index("--tools") + 1].split(","), allowed)
                            self.assertIn("mcp__*", cmd[cmd.index("--disallowedTools") + 1])

    def test_cli_routing_and_permissions(self):
        cases = [
            (["--provider", "codex"], "codex", "edit"),
            (["--provider", "claude", "--read-only"], "claude", "review"),
            (["--provider", "agy", "--permission", "edit"], "agy", "edit"),
            (["--provider", "codex", "--permission", "review"], "codex", "review"),
            (["--host", "claude", "--provider", "agy"], "agy", "edit"),
        ]
        for flags, provider, permission in cases:
            runners = {name: mock.Mock(return_value=(0, "ok", None)) for name in xllm.PROVIDERS}
            with self.subTest(flags=flags), mock.patch.dict(xllm.PROVIDERS, runners), \
                    mock.patch.object(sys, "argv", ["xllm", *flags]), \
                    mock.patch.object(sys, "stdout"), mock.patch.object(sys, "stdin", io.StringIO("test")):
                self.assertEqual(xllm.main(), 0)
                runners[provider].assert_called_once()
                self.assertEqual(runners[provider].call_args.args[1].permission, permission)

    def test_preflight_before_prompt_model_lookup_or_dispatch(self):
        cases = [
            ("grok", ["--deny", "file-read"], ["file-read"]),
            ("grok", ["--permission", "review", "--allow", "shell"], ["shell", "file-write"]),
            ("grok", ["--allow", "subagents", "--deny", "shell"], ["subagents"]),
            ("agy", ["--deny", "subagents"], ["subagents"]),
            ("codex", ["--prompt-only", "--allow", "shell"], ["--prompt-only", "shell"]),
            ("codex", ["--deny", "file-read"], ["file-read"]),
            ("agy", ["--deny", "file-read"], ["file-read"]),
            ("claude", ["--allow", "shell", "--deny", "file-write"], ["shell", "file-write"]),
            ("claude", ["--allow", "file-write", "--deny", "file-read"], ["file-read", "file-write"]),
            ("claude", ["--allow", "shell", "--deny", "shell"], ["shell"]),
            ("codex", ["--permission", "review", "--allow", "file-write"], ["review", "file-write"]),
            ("codex", ["--allow", "subagents", "--deny", "shell"], ["subagents"]),
        ]
        for provider, flags, names in cases:
            args = ["xllm", "--provider", provider, "--model", "sol",
                    "--prompt-file", "missing-input.txt", *flags]
            with self.subTest(args=args), mock.patch.object(sys, "argv", args), \
                    mock.patch.object(sys, "stderr", io.StringIO()) as err, \
                    mock.patch.object(xllm, "resolve_model") as resolve, \
                    mock.patch.object(subprocess, "Popen") as process:
                self.assertEqual(xllm.main(), 2)
                for name in names:
                    self.assertIn(name, err.getvalue())
                resolve.assert_not_called()
                process.assert_not_called()

    def test_explicit_provider_required(self):
        for flags in ([], ["--host", "codex"]):
            r = run(flags, b"hi")
            self.assertEqual(r.returncode, 2)
            self.assertIn(b"--provider", r.stderr)
            self.assertFalse(r.stdout)

    def test_capability_mappings(self):
        names = xllm.CAPABILITIES
        policy = xllm.resolve_permissions("claude", "edit", [], names)
        flags = xllm.claude_flags(policy)
        self.assertEqual(flags[flags.index("--tools") + 1], "WebSearch,WebFetch")
        self.assertIn("--safe-mode", flags)
        self.assertIn("--strict-mcp-config", flags)
        policy = xllm.resolve_permissions("claude", "edit", [], ["shell"])
        flags = xllm.claude_flags(policy)
        tools = flags[flags.index("--tools") + 1].split(",")
        self.assertEqual(set(tools), {"Read", "Glob", "Grep", "Write", "Edit", "NotebookEdit",
                                      "WebSearch", "WebFetch"})

        policy = xllm.resolve_permissions("codex", "edit", [], ["shell", "subagents"])
        flags = xllm.codex_flags(policy)
        disabled = {flags[i+1] for i, flag in enumerate(flags) if flag == "--disable"}
        self.assertTrue({"shell_tool", "unified_exec", "multi_agent", "multi_agent_v2"} <= disabled)

        policy = xllm.resolve_permissions("agy", "edit", [], ["file-write", "shell"])
        flags = xllm.agy_flags(policy, ".")
        rules = json.loads(flags[flags.index("--settings") + 1])["permissions"]
        self.assertIn("write_file(*)", rules["deny"])
        self.assertIn("command(*)", rules["deny"])
        for provider in xllm.PROVIDERS:
            policy = xllm.resolve_permissions(provider, "edit", names, [])
            self.assertTrue(all(vars(policy).values()))
        flags = xllm.codex_flags(policy)
        enabled = {flags[i + 1] for i, flag in enumerate(flags) if flag == "--enable"}
        self.assertEqual(enabled, {"multi_agent", "multi_agent_v2"})
        flags = xllm.claude_flags(policy)
        self.assertIn("Agent", flags[flags.index("--tools") + 1].split(","))
        with mock.patch.object(xllm, "find_exe", return_value="agy"), \
                mock.patch.object(xllm, "call", return_value=(0, "")) as call:
            xllm.run_agy("user task", Namespace(policy=policy, timeout=5, model=None, effort=None, cwd="."), ".")
        cmd = call.call_args.args[0]
        rules = json.loads(cmd[cmd.index("--settings") + 1])["permissions"]
        self.assertIn(f"write_file({Path.cwd().as_posix()})", rules["allow"])
        self.assertNotIn("write_file(*)", rules["allow"])
        self.assertEqual(json.loads(call.call_args.args[1])["message"]["content"], "user task")

    def test_codex_mcp_inherited_servers(self):
        with mock.patch.object(subprocess, "run", return_value=Namespace(
                returncode=0, stdout=b'[{"name":"project-files","enabled":true}]')):
            self.assertEqual(xllm.codex_mcp_flags("codex", "."), ["-c", "mcp_servers.project-files.enabled=false"])
        for output in (b"{}", b"broken", b'[{"name":"unhandled.name"}]'):
            with mock.patch.object(subprocess, "run", return_value=Namespace(returncode=0, stdout=output)):
                with self.assertRaisesRegex(xllm.XllmError, "cancelled"):
                    xllm.codex_mcp_flags("codex", ".")


class ErrorPaths(unittest.TestCase):
    def test_provider_startup_diagnostics(self):
        agy_error = {"event": "result", "result": {"status": "ERROR", "error": "authentication failed or timed out"}}
        claude_error = {"type": "result", "subtype": "success", "is_error": True,
                        "result": "Not logged in · Please run /login"}
        cases = [
            ("agy", agy_error, "silent auth failed", "agy silent authentication failed in this process"),
            ("agy", agy_error, "", "authentication failed or timed out"),
            ("claude", claude_error, "", "Claude reports no login in this process"),
            ("codex", {}, "failed to initialize in-process app-server client: Operation not permitted",
             "Codex app-server startup was denied by the runtime"),
            ("codex", {}, "unrelated permission error", None),
        ]
        with tempfile.TemporaryDirectory() as work, mock.patch.object(xllm, "find_exe", side_effect=str), \
                mock.patch.object(xllm, "codex_mcp_flags", return_value=[]):
            for provider, event, stderr, expected in cases:
                args = Namespace(cwd=work, timeout=90, result={}, prompt_only=False, model=None, effort=None,
                                 policy=xllm.resolve_permissions(provider, "review", [], []))
                (Path(work) / "xllm-stderr.log").write_text(stderr, encoding="utf-8")
                with self.subTest(provider=provider, stderr=stderr), \
                        mock.patch.object(xllm, "call", return_value=(1, json.dumps(event))):
                    rc, _, reason = xllm.PROVIDERS[provider]("test", args, work)
                    self.assertEqual((rc, reason), (1, expected))


    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="xllm-test-")

    def write(self, name, data):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def assert_clean_exit(self, r, code, text):
        err = r.stderr.decode("utf-8", "replace")
        self.assertEqual(r.returncode, code, err)
        self.assertIn(text, err)
        self.assertNotIn("Traceback", err)

    def test_2a_empty_prompt(self):
        r = run(["--provider", "claude", "--prompt-file", self.write("e.txt", b"  \n")])
        self.assert_clean_exit(r, 2, "empty prompt")

    def test_2b_cp949_prompt(self):
        r = run(["--provider", "claude", "--prompt-file", self.write("k.txt", "안녕".encode("cp949"))])
        self.assert_clean_exit(r, 2, "xllm:")

    def test_2c_bom_removed(self):
        path = self.write("b.txt", b"\xef\xbb\xbfhello")
        with mock.patch.object(sys, "argv", ["xllm", "--provider", "claude", "--prompt-file", path]), \
                mock.patch.dict(xllm.PROVIDERS, {"claude": lambda p, a, w: (0, repr(p), None)}):
            with mock.patch("builtins.print") as pr:
                self.assertEqual(xllm.main(), 0)
        self.assertEqual(pr.call_args_list[-1].args[0], "'hello'")

    def test_2d_bad_cwd(self):
        r = run(["--provider", "claude", "--cwd", os.path.join(self.tmp, "nope")], b"hi")
        self.assert_clean_exit(r, 2, "--cwd is not a directory")

    def test_2f_cli_missing_no_leftover(self):
        tmpdir = os.path.join(self.tmp, "t")
        os.mkdir(tmpdir)
        env = {"PATH": os.path.dirname(sys.executable), "TMP": tmpdir, "TEMP": tmpdir, "TMPDIR": tmpdir}
        r = run(["--provider", "codex"], b"hi", env)
        self.assert_clean_exit(r, 3, "not found")
        self.assertEqual(os.listdir(tmpdir), [])

    def test_2g_bad_arguments(self):
        self.assertEqual(run(["--provider", "foo"], b"hi").returncode, 2)
        self.assertEqual(run(["--provider", "codex", "--effort", "ultra"], b"hi").returncode, 2)
        self.assertEqual(run(["--provider", "codex", "--permission", "unknown"], b"hi").returncode, 2)
        self.assertEqual(run(["--provider", "codex", "--permission", "edit", "--read-only"], b"hi").returncode, 2)
        for flag in ("--allow", "--deny"):
            self.assertEqual(run(["--provider", "claude", flag, "web"], b"hi").returncode, 2)


FAKE_CLI = r'''
import json, os, subprocess, sys, time
if sys.argv[1:3] == ["mcp", "list"]:
    print("[]")
    sys.exit(0)
mode = os.environ["FAKE_MODE"]
sys.stdin.read()
if mode == "hang":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    open(os.environ["FAKE_PID"], "w").write(str(child.pid))
    time.sleep(300)
elif mode == "partial":
    out = sys.argv[sys.argv.index("-o") + 1]
    open(out, "w", encoding="utf-8").write("half an answer")
    print("boom", file=sys.stderr)
    sys.exit(1)
elif mode.startswith("claude"):
    assert sys.argv[sys.argv.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in sys.argv
    assert "--safe-mode" in sys.argv
    model = sys.argv[sys.argv.index("--model") + 1]
    if mode == "claude_model":
        model = "claude-other"
    tools = ["Bash"] if mode == "claude_tools" else []
    print(json.dumps({"type": "system", "subtype": "init", "model": model,
                      "tools": tools, "mcp_servers": []}))
    print(json.dumps({"type": "result", "subtype": "success", "result": "  reply\n",
                      "is_error": False, "usage": {"input_tokens": 2}}))
else:
    if mode.startswith("background"):
        child = subprocess.Popen([sys.executable, "-c", "import sys, time; time.sleep(float(sys.argv[1]))",
                                  "0.6" if mode == "background_transient" else "300"])
        with open(os.environ["FAKE_PID"], "w") as f:
            f.write(str(child.pid))
    out = sys.argv[sys.argv.index("-o") + 1]
    answer = "  reply\n" if mode != "empty" else " "
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write(answer)
    print("diagnostic", file=sys.stderr)
    if "--json" in sys.argv:
        if mode in ("launch_failure", "patch_failure", "recovered"):
            item = {"type": "command_execution", "status": "failed", "command": "test", "exit_code": -1}
            if mode == "patch_failure":
                item = {"type": "file_change", "status": "failed", "changes": [{"path": "out.txt"}]}
            print(json.dumps({"type": "item.completed", "item": item}))
            if mode == "recovered":
                print(json.dumps({"type": "item.completed", "item": dict(item, status="completed", exit_code=0)}))
        print(json.dumps({"type": "item.completed", "item": {
            "type": "agent_message", "text": "other" if mode == "mismatch" else answer}}))
        if mode == "tool":
            print(json.dumps({"type": "item.completed", "item": {"type": "mcp_tool_call"}}))
        if mode != "incomplete":
            print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1}}))
'''


def alive(pid):
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class FakeCli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="xllm-fakebin-")
        self.addCleanup(tmp.cleanup)
        self.bin = tmp.name
        with open(os.path.join(self.bin, "fake_cli.py"), "w") as f:
            f.write(FAKE_CLI)
        for provider in ("codex", "claude"):
            if os.name == "nt":
                with open(os.path.join(self.bin, provider + ".cmd"), "w", newline="") as f:
                    f.write(f'@"{sys.executable}" "%~dp0fake_cli.py" %*\r\n')
            else:
                p = os.path.join(self.bin, provider)
                with open(p, "w") as f:
                    f.write(f'#!/bin/sh\nexec "{sys.executable}" "$(dirname "$0")/fake_cli.py" "$@"\n')
                os.chmod(p, 0o755)
        self.env = {"PATH": self.bin + os.pathsep + os.environ["PATH"]}

    def test_2h_timeout_kills_tree(self):
        pid_file = os.path.join(self.bin, "pid")
        start = time.time()
        r = run(["--provider", "codex", "--timeout", "1"], b"hi",
                dict(self.env, FAKE_MODE="hang", FAKE_PID=pid_file))
        took = time.time() - start
        err = r.stderr.decode()
        self.assertEqual(r.returncode, 124, err)
        self.assertLess(took, 60)
        log = err.rsplit("log: ", 1)[1].strip()
        self.assertTrue(os.path.exists(log), log)
        time.sleep(1)
        with open(pid_file) as f:
            self.assertFalse(alive(int(f.read())), "child still running")

    def test_2i_partial_answer_not_on_stdout(self):
        r = run(["--provider", "codex"], b"hi", dict(self.env, FAKE_MODE="partial"))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, b"")
        self.assertIn("half an answer", r.stderr.decode())

    def test_codex_tool_outcomes_with_successful_cli_exit(self):
        for mode in ("launch_failure", "patch_failure", "incomplete", "recovered"):
            with self.subTest(mode=mode):
                r = run(["--provider", "codex"], b"test", dict(self.env, FAKE_MODE=mode))
                self.assertEqual(r.returncode, 0 if mode == "recovered" else 1, r.stderr)
                self.assertEqual(bool(r.stdout), mode == "recovered")

    def test_codex_persists_only_delegation_enabled_threads(self):
        for allow in ([], ["subagents"]):
            policy = xllm.resolve_permissions("codex", "edit", allow, [])
            args = Namespace(cwd=".", policy=policy, model=None, effort=None, prompt_only=False)
            with self.subTest(allow=allow), mock.patch.object(xllm, "find_exe", return_value="codex"), \
                    mock.patch.object(xllm, "codex_mcp_flags", return_value=[]), \
                    mock.patch.object(xllm, "call", return_value=(1, "")) as call:
                xllm.run_codex("test", args, self.bin)
                self.assertEqual("--ephemeral" in call.call_args.args[0], not allow)

    def strict_args(self, answer_path, provider="codex"):
        context = Path(self.bin) / "empty context"
        context.mkdir(exist_ok=True)
        model = "gpt-test-specific" if provider == "codex" else "claude-test-specific"
        return ["--provider", provider, "--prompt-only", "--exact-model",
                "--model", model, "--effort", "xhigh", "--cwd", str(context),
                "--artifact-dir", str(answer_path)]

    def test_prompt_only_preserves_raw_answer_and_exact_args(self):
        work = Path(self.bin) / "new attempt"
        args = self.strict_args(work)
        attempted = run(args, b"synthetic prompt", dict(self.env, FAKE_MODE="ok"))
        self.assertEqual(attempted.returncode, 0, attempted.stderr)
        data = (work / "xllm-output.txt").read_bytes()
        self.assertEqual(data, b"  reply\n")
        self.assertEqual((work / "xllm-stderr.log").read_text(), "diagnostic\n")
        result = json.loads((work / "xllm-result.json").read_text())
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["model"], "gpt-test-specific")
        self.assertEqual(result["usage"], {"input_tokens": 1})
        self.assertEqual(result["output_sha256"], hashlib.sha256(data).hexdigest())
        cmd = result["command"]
        self.assertEqual(cmd[cmd.index("-m") + 1], "gpt-test-specific")
        self.assertIn('model_reasoning_effort="xhigh"', cmd)
        self.assertIn("features.shell_tool=false", cmd)
        self.assertIn("--ignore-user-config", cmd)
        again = run(args, b"synthetic prompt", dict(self.env, FAKE_MODE="ok"))
        self.assertEqual(again.returncode, 2, again.stderr)
        self.assertEqual((work / "xllm-output.txt").read_bytes(), data)

    def test_prompt_only_rejects_incomplete_unmatched_tool_and_blank_answers(self):
        for mode in ("incomplete", "mismatch", "tool", "empty"):
            with self.subTest(mode=mode):
                work = Path(self.bin) / mode
                r = run(self.strict_args(work), b"synthetic prompt", dict(self.env, FAKE_MODE=mode))
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertEqual(r.stdout, b"")
                self.assertFalse((work / "xllm-output.txt").exists())
                result = json.loads((work / "xllm-result.json").read_text())
                self.assertEqual(result["status"], "failed")

    def test_prompt_only_checks_claude_tools_and_model(self):
        for mode, expected in (("claude", 0), ("claude_tools", 1), ("claude_model", 1)):
            with self.subTest(mode=mode):
                work = Path(self.bin) / ("attempt_" + mode)
                r = run(self.strict_args(work, "claude"), b"synthetic prompt",
                        dict(self.env, FAKE_MODE=mode))
                self.assertEqual(r.returncode, expected, r.stderr)
                result = json.loads((work / "xllm-result.json").read_text())
                self.assertEqual(result["status"], "failed" if expected else "completed")
                self.assertEqual((work / "xllm-output.txt").exists(), expected == 0)

    def test_prompt_only_rejects_unsupported_provider_and_nonempty_directory(self):
        work = Path(self.bin) / "rejected"
        r = run(self.strict_args(work, "agy"), b"synthetic prompt", self.env)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertFalse(work.exists())
        (Path(self.bin) / "empty context" / "nonempty").touch()
        r = run(self.strict_args(work), b"synthetic prompt", self.env)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertFalse(work.exists())

    def test_preexisting_cancel_request_never_launches(self):
        work = Path(self.bin) / "unstarted"
        stop = Path(self.bin) / "stop before start"
        stop.touch()
        r = run(self.strict_args(work) + ["--cancel-file", str(stop)], b"synthetic prompt",
                dict(self.env, FAKE_MODE="ok"))
        self.assertEqual(r.returncode, 130, r.stderr)
        result = json.loads((work / "xllm-result.json").read_text())
        self.assertEqual(result["status"], "cancelled")
        self.assertIsNone(result["pid"])
        self.assertTrue(result["cleanup_verified"])

    @unittest.skipIf(os.name == "nt", "POSIX process groups")
    def test_group_permission_error_is_not_proof_of_cleanup(self):
        proc = mock.Mock(pid=123, returncode=0)
        proc.poll.return_value = 0
        with mock.patch.object(xllm, "STOP_GRACE", 0), \
                mock.patch.object(os, "killpg", side_effect=PermissionError):
            self.assertTrue(xllm.posix_group_exists(proc.pid))
            self.assertEqual(xllm.kill_tree(proc), (False, False))
            proc.wait.assert_called_once()
        with mock.patch.object(os, "killpg",
                               side_effect=[PermissionError(), PermissionError(), ProcessLookupError()]):
            self.assertEqual(xllm.kill_tree(proc), (False, True))

    @unittest.skipIf(os.name == "nt", "POSIX process groups")
    def test_background_child_compatibility_and_prompt_only_cleanup(self):
        pid_file = Path(self.bin) / "background.pid"
        env = dict(self.env, FAKE_MODE="background", FAKE_PID=str(pid_file))
        normal = run(["--provider", "codex"], b"synthetic prompt", env)
        pid = int(pid_file.read_text())
        try:
            self.assertEqual(normal.returncode, 0, normal.stderr)
            self.assertEqual(normal.stdout, b"[model: codex]\nreply\n")
            self.assertTrue(alive(pid))
        finally:
            if alive(pid):
                os.kill(pid, signal.SIGKILL)

        transient = Path(self.bin) / "transient"
        short = run(self.strict_args(transient), b"synthetic prompt",
                    dict(env, FAKE_MODE="background_transient"))
        self.assertEqual(short.returncode, 0, short.stderr)
        transient_status = json.loads((transient / "xllm-result.json").read_text())
        self.assertTrue(transient_status["cleanup_verified"])

        residual = Path(self.bin) / "residual"
        blocked = run(self.strict_args(residual), b"synthetic prompt", env)
        pid = int(pid_file.read_text())
        try:
            self.assertEqual(blocked.returncode, 1, blocked.stderr)
            self.assertFalse(alive(pid))
            result = json.loads((residual / "xllm-result.json").read_text())
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["exit_code"], 0)
            self.assertFalse((residual / "xllm-output.txt").exists())
        finally:
            if alive(pid):
                os.kill(pid, signal.SIGKILL)

    def test_cancel_kills_only_its_own_tree(self):
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp)
            siblings = [(parent / suffix, parent / (suffix + ".stop"), parent / (suffix + ".pid"))
                        for suffix in ("first", "second")]
            procs = []
            try:
                for work, stop, pid_file in siblings:
                    env = dict(os.environ, **self.env, FAKE_MODE="hang", FAKE_PID=str(pid_file))
                    args = self.strict_args(work) + ["--cancel-file", str(stop)]
                    p = subprocess.Popen([sys.executable, XLLM] + args, stdin=subprocess.PIPE,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
                    procs.append(p)
                    p.stdin.write(b"synthetic prompt")
                    p.stdin.close()
                deadline = time.monotonic() + 15
                while not all(pid.exists() and pid.stat().st_size for _, _, pid in siblings):
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.05)
                work, stop, pid_file = siblings[0]
                child = int(pid_file.read_text())
                other_child = int(siblings[1][2].read_text())
                status = json.loads((work / "xllm-result.json").read_text())
                self.assertEqual(status["status"], "running")
                self.assertIsNotNone(status["pid"])
                stop.touch()
                self.assertEqual(procs[0].wait(timeout=15), 130, procs[0].stderr.read())
                self.assertFalse(alive(child), "cancelled descendant still running")
                self.assertIsNone(procs[1].poll())
                self.assertTrue(alive(other_child), "unrelated invocation was stopped")
                status = json.loads((work / "xllm-result.json").read_text())
                self.assertEqual(status["status"], "cancelled")
                self.assertFalse((work / "xllm-output.txt").exists())
            finally:
                for p, (_, stop, _) in zip(procs, siblings):
                    stop.touch()
                    p.wait(timeout=15)
                    p.stderr.close()


if __name__ == "__main__":
    unittest.main()
