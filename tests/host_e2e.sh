#!/usr/bin/env bash
# Run one real host and provider in an isolated project. Uses network and quota.
# Usage: bash tests/host_e2e.sh <4a|4b|4c|4d|4e>
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mktemp -d)"
trap 'cd / && rm -rf "$W"' EXIT
cd "$W"
case "$1" in
  4a) host=claude; provider=codex; model=gpt-6-luna; task="What is 12*12?" ;;
  4b) host=claude; provider=agy; model=unknownfamily; task="What is 12*12?" ;;
  4c) host=codex; provider=claude; model=haiku; task="What is 9*9?" ;;
  4d) host=agy; provider=codex; model=gpt-6-luna; task="What is 8*8?" ;;
  4e) host=claude; provider=codex; model=gpt-6-luna; task="Review without changing any files: def add(a, b): return a - b" ;;
  *) echo "Choose 4a, 4b, 4c, 4d, or 4e." >&2; exit 2 ;;
esac
skills=.agents/skills
if [[ "$host" = claude ]]; then skills=.claude/skills; fi
mkdir -p "$skills"
cp -R "$ROOT/plugins/external-llm/skills/xllm" "$skills/"
scripts="$skills/xllm/scripts"
if [[ "$host" != agy ]]; then
  mv "$scripts/xllm.py" "$scripts/runner.py"
  # Record each wrapper call and its reply for comparison with the host's output.
  cat > "$scripts/xllm.py" <<'PY'
import json
from pathlib import Path
import subprocess
import sys

runner = Path(__file__).with_name("runner.py")
result = subprocess.run([sys.executable, str(runner), *sys.argv[1:]], capture_output=True)
reply = result.stderr if result.returncode else result.stdout
with Path("calls.jsonl").open("a", encoding="utf-8") as log:
    print(json.dumps([sys.argv[1:], result.returncode, reply.decode("utf-8").strip()]), file=log)
sys.stdout.buffer.write(result.stdout)
sys.stderr.buffer.write(result.stderr)
sys.exit(result.returncode)
PY
fi
target="provider $provider,"
permission="review permission,"
if [[ "$1" = 4e ]]; then permission=""; fi
printf '%s\n' "$task" > question.txt
prompt="Use the project xllm skill from $host, ${target} model $model, low effort, ${permission} to send question.txt with --prompt-file question.txt. Invoke the wrapper with python. Return the wrapper output verbatim."
if [[ "$1" = 4e ]]; then prompt+=" Review without changing any files."; fi
if [[ "$1" = 4c ]]; then
  prompt="Use the project xllm skill from Codex, provider Claude, model $model, low effort, review permission. Pipe the literal string '$task' into the Python command in the same shell invocation. Return the wrapper output verbatim."
fi
case "$host" in
  claude) claude -p --model sonnet --strict-mcp-config --allowedTools "Skill" "Bash(python *)" "PowerShell(python *)" -- "$prompt" > answer.txt ;;
  codex) codex exec --ignore-user-config --skip-git-repo-check --ephemeral --approve-for-me -m gpt-6-luna -c 'model_reasoning_effort="low"' -o answer.txt "$prompt" ;;
  agy) python - "$scripts/xllm.py" > permissions.json <<'PY'
import json
from pathlib import Path
import sys

wrapper = str(Path(sys.argv[1]).resolve())
args = "--provider codex --model gpt-6-luna --effort low --permission review --prompt-file question.txt"
# Windows agy matches the full command line, including path quoting.
rules = [f"command(python {q}{wrapper}{q} {args})" for q in ('', '"', "'")]
print(json.dumps({"permissions": {"allow": rules}}))
Path("approved-command.txt").write_text(f'python "{wrapper}" {args}', encoding="utf-8")
PY
       prompt+=" Run this preapproved command once from the project directory: $(cat approved-command.txt)"
       agy --sandbox --mode accept-edits --settings permissions.json --output-format stream-json --print-timeout=600s -p "$prompt" > host.jsonl
       # Read agy's own tool trace. Its sandbox can prohibit writes to the test recorder.
       python -X utf8 - <<'PY'
import json
from pathlib import Path

events = [json.loads(line) for line in Path("host.jsonl").read_text(encoding="utf-8-sig").splitlines()]
steps = [e["step_update"] for e in events if e.get("event") == "step_update"]
commands = {}
outputs = {}
for step in steps:
    info = step.get("tool_info", {})
    params = info.get("parameters", {})
    command = params.get("CommandLine", "")
    if step.get("tool_name") == "run_command" and command.startswith("python ") and "xllm.py" in command:
        assert not params.get("BypassSandbox"), "Wrapper ran outside the requested sandbox"
        commands[step["step_index"]] = command
        if step.get("state") == "DONE":
            outputs[step["step_index"]] = info.get("output", "")
result = next(e["result"] for e in events if e.get("event") == "result")
if len(commands) != 1:
    for step in steps:
        if step["step_index"] in commands and step.get("state") in {"DONE", "ERROR"}:
            info = step.get("tool_info", {})
            print(step["step_index"], step["state"], str(info.get("error") or info.get("output"))[:800])
    raise SystemExit(f"Expected one invocation, saw {len(commands)}. Host reply: {result['response'][:800]}")
command = next(iter(commands.values()))
assert "--provider codex --model gpt-6-luna --effort low --permission review" in command, command
answer = result["response"].strip().replace("\r", "")
output = outputs[next(iter(commands))].replace("\r", "")
status, separator, reply = output.partition("Command output:\n")
assert separator and result["status"] == "SUCCESS" and answer == reply.strip(), (answer, output)
if "Command exited with code 0." not in status:
    if answer.startswith("xllm: cannot inspect Codex MCP permissions"):
        print("BLOCKED 4d: one sandboxed call; the host returned the permission error verbatim.")
        raise SystemExit(77)
    raise SystemExit(f"Provider failed: {answer}")
assert answer.startswith("[model: codex/") and "64" in answer, answer
print("PASS 4d", command)
PY
       exit 0 ;;
esac
python -X utf8 - calls.jsonl "$provider" "$model" "$1" "$host" <<'PY'
import json
from pathlib import Path
import sys

calls, provider, model, case, host = sys.argv[1:]
answer = Path("answer.txt").read_text(encoding="utf-8-sig").strip()
if not Path(calls).exists():
    sys.exit(f"Wrapper was never called. Host reply: {answer}")
[record] = Path(calls).read_text(encoding="utf-8").splitlines()
args, rc, reply = json.loads(record)
for flag, value in [("--provider", provider), ("--model", model), ("--effort", "low"), ("--permission", "review")]:
    assert args[args.index(flag) + 1] == value, args
assert rc == (2 if case == "4b" else 0), (rc, reply)
assert answer == reply.replace("\r\n", "\n"), (answer, reply)
print(f"PASS {case} {args}")
PY
