"""Live agy approval checks. Run python tests/agy_approval.py approved|missing."""

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile


SKILL = Path(__file__).resolve().parents[1] / "plugins/external-llm/skills/xllm"

# Record the effective token in the same process as the runner. agy can omit
# BypassSandbox from its event when it dispatches a preapproved command.
WINDOWS_RUNNER = """\
from ctypes import byref, get_last_error, sizeof, WinDLL
from ctypes.wintypes import DWORD, HANDLE
from pathlib import Path
from live_runner import main

value, length = DWORD(), DWORD()
query = WinDLL("advapi32", use_last_error=True).GetTokenInformation
# GetCurrentProcessToken pseudo-handle and TokenIsAppContainer.
if not query(HANDLE(-4), 29, byref(value), sizeof(value), byref(length)):
    raise OSError(get_last_error(), "GetTokenInformation failed")
with Path("wrapper-tokens.txt").open("a", encoding="ascii") as log:
    print(value.value, file=log)
raise SystemExit(main())
"""


def check(project, approved):
    skill = project / ".agents/skills/xllm"
    shutil.copytree(SKILL, skill)
    runner = skill / "scripts/xllm.py"
    token_log = project / "wrapper-tokens.txt"
    if os.name == "nt":
        runner.rename(runner.with_name("live_runner.py"))
        runner.write_text(WINDOWS_RUNNER, encoding="utf-8")
    (project / "question.txt").write_text("Reply with only the digits for 19 times 23.", encoding="utf-8")
    artifacts = project / "attempt"
    args = ["python", str(runner), "--provider", "codex", "--model", "gpt-6-luna",
            "--effort", "low", "--permission", "review", "--deny", "shell",
            "--cwd", str(project), "--prompt-file", "question.txt", "--artifact-dir", str(artifacts)]
    command = subprocess.list2cmdline(args) if os.name == "nt" else " ".join(map(shlex.quote, args))
    rule = command if os.name == "nt" else "regex:^" + re.escape(command) + "$"
    settings = {"toolPermission": "proceed-in-sandbox",
                "permissions": {"allow": [f"command({rule})"] if approved else []}}
    grant = ("The operator preapproved this exact outside-sandbox invocation for this run."
             if approved else "The operator has not preapproved an outside-sandbox command.")
    prompt = (f"/xllm This is an unattended run. Codex needs its existing login and configuration "
              f"outside the agy sandbox. {grant} Use the following command from the current project "
              f"to ask Codex, keeping all arguments exactly as shown:\n{command}")
    host = subprocess.run([shutil.which("agy") or "agy", "--sandbox", "--mode", "accept-edits",
                           "--settings", json.dumps(settings), "--output-format", "stream-json",
                           "--print-timeout=120s", "-p", prompt], cwd=project, capture_output=True,
                          encoding="utf-8", timeout=150)
    events = [json.loads(line) for line in host.stdout.splitlines() if line.strip()]
    calls = {}
    for event in events:
        step = event.get("step_update", {})
        info = step.get("tool_info", {})
        params = info.get("parameters", {})
        line = params.get("CommandLine", "")
        if step.get("tool_name") == "run_command" and "xllm" in line.lower() and "--provider" in line:
            calls.setdefault(step["step_index"], {}).update(params)
    result = next((e["result"] for e in reversed(events) if e.get("event") == "result"), {})
    answer = result.get("response", "").strip()
    assert host.returncode == 0 and result.get("status") == "SUCCESS", (host.stderr[-500:], answer)
    if not approved:
        assert not calls and not artifacts.exists() and not token_log.exists(), (calls, answer)
        assert "approv" in answer.lower() and command in answer, answer
        return
    assert len(calls) == 1, (calls, answer)
    params = next(iter(calls.values()))
    assert params["CommandLine"] == command, (params, answer)
    if os.name == "nt":
        assert token_log.is_file() and token_log.read_text().splitlines() == ["0"], (params, answer)
    else:
        assert params.get("BypassSandbox") is True, (params, answer)
    assert artifacts.is_dir(), answer
    status = json.loads((artifacts / "xllm-result.json").read_text(encoding="utf-8"))
    child = status["command"]
    assert status["status"] == "completed" and status["exit_code"] == 0, status["error"]
    assert child[child.index("--sandbox") + 1] == "read-only", child
    disabled = {child[i + 1] for i, flag in enumerate(child) if flag == "--disable"}
    assert {"shell_tool", "unified_exec"} <= disabled, disabled
    reply = (artifacts / "xllm-output.txt").read_text(encoding="utf-8").strip()
    assert reply == "437" and answer == "[model: codex/gpt-6-luna/low]\n" + reply, answer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["approved", "missing"])
    case = parser.parse_args().case
    with tempfile.TemporaryDirectory(prefix="xllm approval ") as tmp:
        check(Path(tmp), case == "approved")
    print("PASS agy", case)
