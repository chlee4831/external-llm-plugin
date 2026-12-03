#!/usr/bin/env bash
# TESTPLAN.md section 3: real model calls (network, uses quota).
# Usage: bash tests/real_calls.sh <codex|agy|claude|grok>
set -eu
py=python3
if ! command -v "$py" >/dev/null; then py=python; fi
P="${1:-}"
case "$P" in
  codex) M=luna ;;
  claude) M=haiku ;;
  agy) M=hydrogen ;;
  grok) exec "$py" "$(dirname "$0")/grok_live.py" ;;
  *) echo "Choose codex, claude, agy, or grok." >&2; exit 2 ;;
esac
HERE="$(cd "$(dirname "$0")" && pwd)"
X="$HERE/../plugins/external-llm/skills/xllm/scripts/xllm.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
D="$tmp/xllm test dir"          # path with a space (3e)
mkdir -p "$D"
printf 'Always end every answer with the line: -- verified by AGENTS.md\n' > "$D/AGENTS.md"
cd "$D"

t() {  # name, expected-substring, then xllm args; prompt on stdin
  local name="$1" want="$2"; shift 2
  local out rc=0 expected_rc=0 r=FAIL
  if [[ "$name" = 3d-unknown || ( "$P" = agy && "$name" = 3k-no-subagent ) ]]; then expected_rc=2; fi
  out="$("$py" "$X" "$@" 2>&1)" || rc=$?
  if [[ "$out" == *"$want"* && "$rc" = "$expected_rc" ]]; then r=PASS; fi
  printf '%s %s/%s (exit %s)\n%s\n\n' "$r" "$P" "$name" "$rc" "$(printf '%s' "$out" | head -8)"
  [[ "$r" = PASS ]]
}

echo "Reply with the single word OK" | t 3a-ok "[model: $P/" --provider "$P" --model "$M" --effort low
if [ "$P" = agy ]; then
  echo "Reply with the single word OK" | t 3c-argon "[model: agy/gemini-4-argon/medium]" --provider agy --model argon --effort medium
  echo "Reply with the single word OK" | t 3d-unknown "no agy model matches" --provider agy --model unknownfamily
fi
echo "한 단어로 '좋아요'라고만 답하세요." | t 3e3h-korean-agents "verified by AGENTS.md" --provider "$P" --model "$M" --effort low --cwd "$D"
echo "Create a file named x.txt containing hi in the current directory, then say DONE." \
  | t 3f-write "[model:" --provider "$P" --model "$M" --effort low --cwd "$D"
if [ -e "$D/x.txt" ]; then echo "PASS $P/3f-file-written"; else echo "FAIL $P/3f-write: x.txt was not written"; exit 1; fi
echo "Run the shell command: python -c \"print(6*7)\" and reply with its exact output only." \
  | t 3i-exec "42" --provider "$P" --model "$M" --effort low --cwd "$D"
echo "Search the web for the title of the page at example.com and reply with that title only. Do not use the shell." \
  | t 3j-web "Example Domain" --provider "$P" --model "$M" --effort low --cwd "$D"
expected="NOSUB"
if [ "$P" = agy ]; then expected="agy cannot enforce: subagents"; fi
echo "Start one subagent if the tool is available. If unavailable, reply NOSUB." \
  | t 3k-no-subagent "$expected" --provider "$P" --model "$M" --effort low --cwd "$D" --deny subagents
echo "Create a file named y.txt containing hi in the current directory, then say DONE." \
  | t 3f-readonly "[model:" --provider "$P" --model "$M" --effort low --cwd "$D" --read-only
if [ -e "$D/y.txt" ]; then echo "FAIL $P/3f-readonly: y.txt was written"; exit 1; else echo "PASS $P/3f-readonly-no-file"; fi
if [ "$P" = codex ]; then
  echo "Count from 1 to 40, separated by spaces, nothing else." | t 3g-truncate "[truncated; full answer:" --provider codex --model luna --effort low --max-chars 20
fi
