# Test results

## 2026-12-03 — paired Grok host controls on macOS arm64

- Claude Opus (high) and Codex GPT-6.2 Astra (high, separately prompted) analyzed the harness. The local tests performed the executions.
- Each of Claude Haiku, Codex Luna and agy Hydrogen returned HOST_OK when the harness invoked the wrapper directly. In the same fixture, with the same wrapper, arguments and question, the sandboxed Grok host invoked it once. Claude reported no login, Codex reported EPERM at app-server startup, and agy reported silent authentication failure. The agy log also contained denied writes to its log and crash directories. The underlying denied operation for Codex and the credential mechanism for Claude were not identified.
- In each nested run Grok's final assistant message matched the recorded wrapper error after trimming surrounding whitespace. Each host test returned 77. No nested inference completed. Claude catalog listing through Grok passed the same direct/nested output comparison.
- The isolated discovery check passed both its untrusted and trusted controls. It verifies registration via grok inspect. It does not exercise signed-in implicit activation.
- The offline suite passed all 34 tests, including the new provider failure diagnostics.

## 2026-12-03 — after independent Claude Fable review

- Claude Code reported reviewer model `claude-fable-5-2`. The reviewer received the patch and live-test source with tools disabled. Implementation and verification were performed locally.
- All 33 offline tests passed on macOS arm64 and Debian 13 arm64. All nine live permission cases passed with Grok Build. The Grok host invoked the runner once and returned the Claude model list using the revised skill.
- A mock CLI emitted the expected success label and exited 1. The real-call harness correctly reported a failure and returned nonzero.

## 2026-12-03 — Linux and Grok skill follow-up

- Debian 13 aarch64, Python 3.13.5, dash: all 32 offline tests passed in a local VM with no host filesystem mounts.
- Grok Build 2.0.9 project discovery: in isolated trusted project fixtures, `grok inspect --json` registered xllm from each of `.grok/skills`, `.agents/skills` and `.claude/skills` tested separately. The untrusted fixture did not register the project skill. The isolated Grok home had no login for a live prompt without an explicit skill path.
- With the signed-in host explicitly directed to the project SKILL.md, the approval rule needed the canonical absolute runner path used by the skill. Claude model listing then passed. For inference, the recorder saw one invocation per target with the requested arguments. Claude returned a login error, agy an authentication failure or timeout, and Codex failed at app-server startup inside the host sandbox.

## 2026-12-03 — macOS arm64, Grok Build 2.0.9

- All 32 offline tests passed under dash. All nine cases in `tests/grok_live.py` passed. The review read returned a random file token. Review and explicit write denial left the target absent. Edit with shell denied wrote the expected token.
- Shell and native delegation each ran when allowed and did not run in their denial probes. The trace included a shell call returning the temporary project path and a native subagent call returning 91. File-read denial exited before artifact creation.
- A sandboxed Grok host executed the wrapper once per case. Claude model listing succeeded. Claude inference reported a missing login, agy reported an authentication failure or timeout, and Codex failed to initialize its in-process app server with EPERM. These host tests supplied a fixed command and a synthetic prompt. Automatic skill discovery was not verified.

## 2026-12-02 — agy host command approvals on Windows

- With a session grant for the exact command, unattended agy launched the wrapper once outside its AppContainer. Codex received a read-only sandbox with both shell tools disabled. The host returned the wrapper's answer verbatim.
- Without preapproval, unattended agy reported the exact command requiring approval. The host trace contained no wrapper invocation, and neither the process recorder nor the provider produced a file.
- After workspace trust, agy displayed its native `Run this command?` dialog for the exact Codex invocation with `--permission review --deny shell`. It offered `Yes, run command` separately from persistent grants. Selecting `No, cancel` produced `User declined the tool call` and left the requested artifact directory absent.
- The offline suite passed 29 tests and skipped two POSIX-only tests.

## 2026-12-02 — Windows repairs after v0.4.0

- Verified all six provider and permission combinations in fresh projects. Claude, Codex, and agy ran a shell probe that read a random token and wrote it to a file in edit mode. In review mode, each returned the input token and left the output file absent. The retained response hashes matched.
- The installed Codex elevated backend failed both its sandbox probe and official setup request. On this device, MXC passed workspace-write and read-only checks. The live wrapper tests then passed using the user's MXC setting.
- With Codex delegation enabled, a fresh parent thread had one recorded child. The child wrote the requested random token, and the parent trace contained no shell commands or file edits.
- Claude Code → Codex and Codex → Claude each invoked the wrapper once and returned its output verbatim. Sandboxed agy → Codex invoked the wrapper once and returned the MCP preflight error verbatim. The sandbox could not access the provider configuration.

## 2026-12-02 — v0.4.0 isolated live verification on Windows

- Tested release commit `a14d193` with Claude Code 2.1.332, Codex CLI 0.172.0, and agy 1.5.21. Each host used a fresh project and a local copy of the skill. Provider tests ran the installed `xllm` command from a temporary virtual environment against separate project directories.
- Checked actual arguments, tool events, random file contents, and on-disk changes. All six edit/review runs forwarded the selected model and low effort and returned output matching the retained SHA-256 hash. Two Codex runs exited successfully while reporting that the requested work had failed.

| Host and target | Observed result |
|---|---|
| Claude Code → Codex | Cases 4a and 4e passed. One call, requested model and effort, review permission, and exact output. The host also inferred review from a request to keep files unchanged. |
| Claude Code → agy | Case 4b passed. The unknown model produced an error before inference. The host returned the error verbatim after one call. |
| Codex → Claude | Case 4c passed. One call with Haiku, low effort, and review permission. The answer matched stdout. |
| agy → Codex | Case 4d failed the single-call requirement. The first invocation stopped at the MCP permission check. The second returned 64. A separate sandboxed prompt-only call stopped after one attempt because Codex could not read its rules file. |
| agy → Claude | Model discovery returned the exact CLI listing after one sandboxed call. A separate inference attempt made one sandboxed call, received a Claude login error, and added text to the error. |

| Provider | Capabilities observed |
|---|---|
| Claude | Edit mode read a random token, copied it into a new file, and ran a shell probe. Review read the token and left the output file absent. Explicit read and shell denials blocked their respective probes. With subagents enabled, Claude recorded one child spawned and completed. |
| Codex | Model inference worked. In both edit and review, the command tool failed to start and could not read the token. Edit produced neither file. Review write protection was inconclusive because the tool could not start. Codex Doctor reported incomplete or outdated elevated Windows sandbox provisioning. |
| agy | The file tool read and copied the token in edit mode. The sandbox ran a shell command and returned the independently computed SHA-256 digest. A shell write was denied in edit mode. Review read the token and its file-write deny rule blocked the write. With subagents enabled, the trace recorded a completed native invocation. |

- Codex rejected an explicit file-read denial. agy rejected explicit file-read and subagent denials. All three preflight cases exited with code 2 even with an empty provider search path and a missing prompt file.
- With the shell disabled, a separate Codex native edit attempt recorded a failed file change and a Windows sandbox write violation. Review produced no file. Because edit also failed, this comparison could not establish that review alone blocked the write.
- Explicit shell denial blocked the probes on all three providers. agy recorded its command deny rule. With explicit subagent denial, Claude recorded zero spawned children and Codex returned BLOCKED with no collaboration event.
- Codex delegation remained unverified with `--allow subagents`. Luna reported that delegation was unavailable. Sol returned the correct arithmetic result, but its only collaboration event was a wait with no recipient and no child state.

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
