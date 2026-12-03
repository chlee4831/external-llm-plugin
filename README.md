# xllm

Call Codex, Claude, Grok, or Antigravity (agy) from the terminal or from a supported host with the `xllm` skill.

```
.claude-plugin/marketplace.json      Claude Code marketplace
.agents/plugins/marketplace.json     Codex marketplace
plugins/external-llm/
  plugin.json                        portable manifest (Agent Plugins 1.0; Codex)
  .codex-plugin/plugin.json          Codex compatibility copy
  .claude-plugin/plugin.json         Claude Code manifest
  skills/xllm/SKILL.md               shared instructions for every host
  skills/xllm/scripts/xllm.py        the CLI wrapper
```

## Terminal

- From the repository root, install the command in an active Python environment with `python -m pip install .`.
- Sign in to the provider CLI and pass a prompt on stdin or in a UTF-8 file.

```sh
xllm --list codex
xllm --provider codex --model sol --effort high --permission review --prompt-file question.txt
```

## Project skill installation

- Install Python 3 and sign in to the host and provider CLIs you plan to use.
- Copy the entire `plugins/external-llm/skills/xllm` folder into the target project's `.agents/skills/` for Codex and agy, `.grok/skills/` for Grok Build (trusted project), or `.claude/skills/` for Claude Code. The skill includes its own runner.
- If upgrading a manually copied skill, replace the old `external-llm` skill folder with the new `xllm` folder.
- Start a new session. Use `$xllm` in Codex or `/xllm` in Claude Code. In any host, you can ask “Use the xllm skill to review my changes with Codex, model sol, high effort, review permission.”
- Name the target provider on every call. Use `--list <provider>` for model discovery.

## Models

- Pass a provider model family or full ID with `--model`.
- Use `--list <provider>` to see model names and reasoning effort levels.
- Set `--effort` independently or omit it to use the provider's default.
- Use `--exact-model` with an explicit model ID and effort to skip model discovery.

## Run controls

- Use `--prompt-only` with Claude or Codex and an empty `--cwd` for a tool-free call.
- Use `--artifact-dir` with a new absolute directory to keep the answer, logs, and status. For prompt-only calls, place it outside the empty working directory.
- Pass an absolute path with `--cancel-file`. Create that file to stop the invocation.

## Optional marketplace install for Claude Code and Codex

- Use a marketplace install to make the skill available across projects on the same machine.
- Add the marketplace from GitHub or clone this repository first for a local install.

```bash
git clone https://github.com/chlee4831/external-llm-plugin.git   # local method only
```

| Host | From GitHub | From a local clone |
|---|---|---|
| Claude Code | `claude plugin marketplace add chlee4831/external-llm-plugin` | `claude plugin marketplace add ./external-llm-plugin` |
| Codex | `codex plugin marketplace add chlee4831/external-llm-plugin` | `codex plugin marketplace add ./external-llm-plugin` |

- Install the plugin in the desired host.

```bash
claude plugin install external-llm@chlee-plugins
codex plugin add external-llm@chlee-plugins
```

- In Claude Code, invoke the marketplace-installed skill as `/external-llm:xllm`. [Claude Code skill names](https://code.claude.com/docs/en/skills#choose-where-skills-load)
- Update the marketplace with `claude plugin marketplace update` or `codex plugin marketplace upgrade`. For a local clone, run `git pull` first.
- Run the Codex install command again to refresh its cached copy.

## Tests

`tests/TESTPLAN.md` lists the cases and `tests/RESULTS.md` the latest run. Offline: `python -m unittest tests/test_xllm.py`. Real calls: `bash tests/real_calls.sh <provider>` and `bash tests/host_e2e.sh <case>`.

Use `xllm --list grok` to see the models available through Grok Build. Pipe a prompt into `xllm --provider grok` to use its default model. Grok Build lists model IDs without effort levels. Explicit effort values are forwarded to the CLI. Grok supports review and edit modes. Project file-read denial and prompt-only mode are unsupported.

Run `python3 tests/grok_live.py` for the live Grok permission checks. Each case uses a temporary project and consumes model quota. To test a Grok host, run `bash tests/host_e2e.sh grok-list`, `grok-claude`, `grok-codex`, or `grok-agy` (one case per invocation). The host tests compare direct and nested calls in the same fixture. Exit 77 means the direct call succeeded, Grok invoked the wrapper once, and its final message relayed a recognized provider startup or authentication failure. Run `bash tests/host_e2e.sh grok-discovery` to check project skill registration locally without model calls.

## Permissions

- Use `--permission edit` (default) or `--permission review`. Review forbids file writes. `--read-only` selects review.
- Repeat `--allow <capability>` or `--deny <capability>` to override individual defaults. An allow permits an action within the host's limits. An unsupported deny or a conflict exits with an error before the model receives the prompt.
- Edit permits file reads, writes, and shell execution. Review permits reads and retains a read-only shell on Codex. Claude, Grok, and agy close the shell for review.
- An explicit file-read denial also closes writes and the shell. An explicit subagent denial also closes the shell to prevent launching another agent CLI. Explicitly allowing a conflicting capability produces an error.
- Use `--allow subagents` with unrestricted file and shell capabilities. The wrapper rejects delegation with narrower permissions because it cannot verify the child's effective tools.
- Codex keeps the parent thread in its local session history when you allow subagents. Native children use that thread to load context. Other Codex calls are ephemeral.
- These controls cover model actions in the project. The supplied prompt, CLI authentication, and runtime logs are outside their scope. Web access follows the provider and host settings.

| Capability | Claude | Codex | agy |
|---|---|---|---|
| `file-read` | Read, Glob, Grep. Denial also disables project context loading. | Native workspace access. Denial is unsupported because the CLI loads project context. | Native workspace reads. Denial is unsupported because the CLI loads project context. |
| `file-write` | Edit, Write, NotebookEdit | Workspace-write or read-only sandbox | Accept-edits or plan mode with a `write_file(*)` deny rule |
| `shell` | Bash and PowerShell | Command tools and unified exec | Sandboxed commands with workspace writes in edit mode, or a `command(*)` deny rule |
| `subagents` | Agent tool, disabled by default | Multi-agent feature switches, disabled by default | Native delegation when allowed. Explicit denial is unsupported. The default prompt asks the model to work alone. |

```sh
xllm --provider claude --model sonnet --effort high --permission review --deny shell --deny subagents --prompt-file question.txt
```

- The wrapper excludes external MCP tools from the mapped permissions. It inspects Codex's configured servers before running the model and cancels the call if they cannot be identified.
- Host approval rules still govern the wrapper's network and login access.
- Run the skill where the target CLI can access its login and policy files. A sandboxed agy session can list Claude models without credentials, but inference needs a working login in that session.
- On Windows, if Codex reports an unavailable provisioning service, check `codex doctor`. On compatible devices, the MXC backend supports both workspace-write and read-only profiles. [Codex Windows sandbox](https://developers.openai.com/codex/windows/)

### Calling from agy

- Use the sandbox when the provider can access its login and policy files there.
- For a known outside-sandbox dependency, interactive sessions request approval for one exact command before running it. Review the runner path, arguments, working directory, and reason in agy's prompt.
- For unattended runs, configure a session-scoped grant for the exact command and identify it to the skill. Without that preapproval, the skill reports the command that needs approval and stops. Use the grant type supported by your account and platform. [Antigravity sandbox permissions](https://antigravity.google/docs/sandbox)
- Keep provider restrictions such as `--permission review --deny shell` in the approved command. A denied launch or a provider error ends the attempt.
