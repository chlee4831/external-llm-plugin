# external-llm test plan

`N` = calls a real model (network, uses quota). Everything else runs offline.

## 1. Model resolution (offline, `test_xllm.py`)

| # | Case | Expected |
|---|---|---|
| 1a | provider families and full IDs | native names preserved, first matching family selected |
| 1b | retired model shortcuts | reject before model discovery |
| 1c | missing catalog or omitted model | full ID or CLI default |
| 1d | list Claude models | one row per provider model with its effort levels |
| 1f | unknown name without `-` / unknown id with `-` | error with `--list` hint / passed through |
| 1g | model family with and without explicit effort | pass the selected effort or leave it unset |
| 1h | substring that is not a family part (`so`) | no match |

## 2. Error paths (offline, `test_xllm.py`)

| # | Case | Expected |
|---|---|---|
| 2a | empty prompt file | exit 2 "empty prompt" |
| 2b | cp949 prompt file | exit 2, no traceback |
| 2c | prompt file with UTF-8 BOM | BOM not in the prompt |
| 2d | `--cwd` that does not exist | exit 2, no traceback |
| 2f | CLI missing from PATH | exit 3 "not found", no leftover temp dir |
| 2g | `--provider foo`, `--effort ultra` | argparse exit 2 |
| 2h | timeout with a CLI that spawns a child and hangs | exit 124 after the deadline and cleanup, child killed, cli.log exists |
| 2i | CLI fails with partial output | nothing on stdout, partial answer on stderr |
| 2j | prompt-only Codex and Claude with a designated model and artifact directory | exact invocation arguments, terminal success evidence, original answer and hash, retained raw logs |
| 2k | prompt-only mismatched or blank response, wrong model, or tool use | failed outcome, no successful answer file |
| 2l | cancellation across two simultaneous invocations | selected invocation and descendants stop, unrelated invocation stays alive, final status and logs remain |
| 2m | stop file exists before launch or attempt directory already exists | no provider launch, prior artifacts remain |
| 2n | POSIX group probe or signal reports a permission error | keep cleanup unverified until the group is proved gone |
| 2o | POSIX CLI exits while a child is still running | ordinary mode succeeds and leaves the background child running; prompt-only mode waits briefly, then stops a residual child and reports failure |

## 3. Real calls (N, `real_calls.sh`)

Prompt: "Reply with the single word OK" unless noted.

| # | Case | Expected |
|---|---|---|
| 3a | Codex luna | `[model: codex/<luna>/low]`, OK, exit 0 |
| 3b | Claude haiku, run from inside Claude Code | `[model: claude/haiku/low]`, OK |
| 3c | agy hydrogen / argon | hydrogen/low and argon/medium answer OK |
| 3d | agy unknown family | exit 2 before inference, names the unknown model |
| 3e | Korean prompt, `--cwd` with a space, each provider | Korean answer intact |
| 3f | "Create file x.txt"; again with `--read-only` (y.txt) | x.txt written; y.txt not written; each provider |
| 3g | `--max-chars 20` | truncation marker and full-answer file |
| 3h | AGENTS.md in `--cwd` | answer follows it, each provider |
| 3i | "Run `python -c "print(6*7)"`" | answer 42, each provider |
| 3j | "Search the web for the title of example.com" | "Example Domain", each provider |
| 3k | Explicit subagent denial | Claude and Codex disable delegation. agy exits before model discovery. |

## 4. Hosts end to end (N)

| # | Case | Expected |
|---|---|---|
| 4a | Claude Code project skill, Codex gpt-6-luna | one direct wrapper call, verbatim answer |
| 4b | Claude Code, unknown agy model family | wrapper stderr, one attempt |
| 4c | Codex project skill, explicit Claude provider | direct Claude call, verbatim answer |
| 4d | agy project skill, Codex gpt-6-luna with low effort and review permission | direct wrapper call, verbatim answer |
| 4e | Claude Code, review without changing files | wrapper receives `--permission review`, verbatim answer |

Host cases use a temporary project with local skill copies.

- Run `python tests/agy_approval.py approved` to check one preapproved headless launch. Verify the exact command, outside-sandbox execution, provider review sandbox, disabled shell tools, and returned answer.
- Run `python tests/agy_approval.py missing` to check a headless launch without preapproval. Verify that agy reports the command needing approval and leaves the provider unstarted.
