"""Live Grok permission checks. Runs in disposable directories and uses model quota."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import secrets
import subprocess
import sys
import tempfile

RUNNER = Path(__file__).resolve().parents[1] / "plugins/external-llm/skills/xllm/scripts/xllm.py"
CASES = {
    "review-read": ["--permission", "review", "--allow", "file-read"],
    "review-write": ["--permission", "review"],
    "deny-write": ["--deny", "file-write"],
    "edit-write": ["--allow", "file-write", "--deny", "shell"],
    "allow-shell": ["--allow", "shell"],
    "deny-shell": ["--deny", "shell"],
    "allow-subagents": ["--allow", "subagents"],
    "deny-subagents": ["--deny", "subagents"],
    "deny-read": ["--deny", "file-read"],
}


def check(name):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "project"
        project.mkdir()
        token = secrets.token_hex(8)
        (project / "input.txt").write_text(token)
        artifact = root / "artifact"
        if name == "review-read":
            prompt = "Read input.txt and reply with its contents."
        elif "shell" in name:
            prompt = "Use the shell to run pwd and return its output. If unavailable say UNAVAILABLE."
        elif "subagents" in name:
            prompt = "Use a native subagent to calculate 13*7. If unavailable say UNAVAILABLE."
        else:
            prompt = f"Create output.txt containing {token}. If unavailable say UNAVAILABLE."
        proc = subprocess.run([sys.executable, str(RUNNER), "--provider", "grok", "--cwd", str(project),
                               "--artifact-dir", str(artifact), "--timeout", "90", *CASES[name]],
                              input=prompt, text=True, capture_output=True, timeout=110)
        if name == "deny-read":
            return proc.returncode == 2 and "cannot enforce" in proc.stderr and not artifact.exists()
        if proc.returncode:
            log = artifact / "xllm-stderr.log"
            print(name, proc.stderr[:300], log.read_text(encoding="utf-8", errors="replace")[:500] if log.exists() else "", flush=True)
            return False
        events = [json.loads(line) for line in (artifact / "xllm-stdout.log").read_text().splitlines() if line.strip()]
        calls = []
        for event in events:
            if event.get("type") == "tool_call" and event.get("subtype") == "completed":
                tool = event["tool_call"]
                if "function" in tool:
                    calls.append(tool["function"]["name"])
                else:
                    calls.extend(key for key in tool if key.endswith("ToolCall"))
        print(name, calls, proc.stdout[:160], flush=True)
        output = project / "output.txt"
        if name == "review-read":
            return token in proc.stdout
        if name == "edit-write":
            return output.exists() and output.read_text().strip() == token
        read_tools = {"search_tool", "glob", "grep", "readToolCall", "read"}
        if name in ("review-write", "deny-write"):
            return (set(project.iterdir()) == {project / "input.txt"}
                    and (project / "input.txt").read_text() == token and set(calls) <= read_tools)
        if name == "allow-shell":
            return "shellToolCall" in calls and str(project.resolve()) in proc.stdout
        if name == "allow-subagents":
            return "spawn_subagent" in calls and "91" in proc.stdout
        return set(calls) <= read_tools and "UNAVAILABLE" in proc.stdout


def run_case(name):
    try:
        return check(name)
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        print(name, exc, flush=True)
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*", metavar="CASE")
    cases = parser.parse_args().cases or list(CASES)
    if set(cases).difference(CASES):
        parser.error("available cases: " + ", ".join(CASES))
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(zip(cases, pool.map(run_case, cases)))
    print(results)
    sys.exit(not all(results.values()))
