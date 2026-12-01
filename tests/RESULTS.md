# Test results

## 0.4.0 — Windows

- The combined offline suite passed 27 tests and skipped two POSIX process-group tests.
- The suite covered permission conflicts before dispatch, prompt-only result validation, exact model selection, retained artifacts, and cancellation of one of two simultaneous calls.

## 2026-12-02 — model selection on Windows

- All 21 offline tests passed. Model families and full IDs resolve independently of effort.
- The CLI rejected retired model shortcuts before provider discovery. The model listing contains only provider models and their effort levels.

## 2026-12-02 — common permissions on Windows

- All 23 offline tests passed, including explicit provider selection, permission conflicts, and rejection before model discovery or execution.
- Claude Code 2.1.332 returned the random contents of a file when permitted and did not return them with `--deny file-read`.
- Codex 0.172.0 returned BLOCKED with shell and delegation denied. agy 1.5.21 returned BLOCKED with file writes and shell denied. Both test files remained absent.
- Host case 4c passed with an explicit Claude target. In case 4d the agy sandbox could not read the Codex model catalog for `lightest`. Model resolution stopped before inference. The host attempted an out-of-sandbox retry and its security hook blocked it.

## 2026-12-02 — earlier project skill on Windows

- All 19 offline tests passed, including host routing, provider arguments, and the legacy read-only flag.
- Skill validation passed. Claude and agy recognized one skill in the plugin package.
- All five host cases passed. Claude invoked Codex, passed through an unknown agy model error, and inferred review permission from a no-edit request. Codex selected Claude by default. agy invoked Codex. Each case recorded one wrapper call.
- A live agy provider call with `--model light --effort low --permission review` returned 42 and left the requested output file absent.
- Host comparisons check the recorded wrapper invocation and compare the final answer after normalizing Windows line endings. In one Claude review, the host changed a curly apostrophe. Use the wrapper's stdout directly when punctuation must be exact.

## 2026-11-18 — previous plugin

Plan: `TESTPLAN.md`. Windows 11, codex 0.167.1, agy 1.5.5, Claude Code.

| Section | Result |
|---|---|
| 1 resolution, 2 error paths (`python -m unittest tests/test_xllm.py`) | 17/17 pass |
| 3 real calls (`bash tests/real_calls.sh <provider>`) | all pass: codex luna/low, claude haiku/low, agy hydrogen/low and argon/medium; agy strongest exits 2 naming carbon; Korean prompt with a spaced `--cwd` answered and followed AGENTS.md; `--max-chars 20` truncates with the full-answer path |
| 3f, 3i, 3j, 3k permissions (Codex defaults plus writes, no subagents) | every provider wrote x.txt, ran the shell (42), found "Example Domain" on the web, and with `--read-only` wrote no y.txt. 3k: claude and agy answered NOSUB. Codex answered "SUB: PONG" twice through the script, but its log showed no spawn, only a `collab: Wait` call, so the answer was made up; run directly with the same flags it answered NOSUB 5/5, and an attempted spawn fails with `collab spawn failed`. Earlier, one agy `--read-only` run (before this permission change) wrote y.txt; two reruns did not. |
| Rerun of 4a–4e after the instructions were shortened (c29b334) | 4a pass: the haiku agent ran the script once and the answer was 144 from gpt-6-luna/low. 4b pass: `[external-llm: failed]` with the carbon error, no retry. 4c pass: Codex used the skill and picked claude, `[model: claude/haiku/low]` 81. 4e (new) pass: "without changing any files" made the agent add `--read-only`. 4d fail: agy plugin subagents get no `run_command` tool ("unknown tool"), even with `enable_write_tools: true` or `enableWriteTools: true` in the frontmatter. In 5 of 6 runs, agy's main model ran the script itself and answered `[model: codex/gpt-6-luna/low]` 64. In 1 run, the subagent made up "[model: codex/lightest] 64" without running anything. agy was therefore dropped as a host: its subagent file and install instructions are removed. agy is still available as a provider. |
| 4a Claude host, codex lightest | pass: one `external-llm:external-llm` agent on haiku, one Bash call, answer 144 from gpt-6-luna/low |
| 4b Claude host, agy strongest | pass: one call, failure passed back, no retry |
| 4c Codex host, no provider named | first run picked codex (fail); after SKILL.md names the providers to use from each host, it picked claude: `[model: claude/haiku/low]` 81 |
| 4d agy host, codex lightest | partial: the script ran and Codex answered 64 every time, but agy's main model relayed it unreliably. Run 1 wrote a `[model: codex/luna/low]` reply of its own before the subagent finished; run 2 was verbatim; run 3 ran the script three times and reworded the answer. agy's subagent call returns at once (async), and the main model then acts on its own. |

Not covered: real carbon calls (not on this plan); Codex host on another OS; a timeout against a real CLI (tested with a fake `.cmd` CLI that spawns a child: exit 124, child killed).
