---
name: xllm
description: Ask Codex, Antigravity (Gemini), Grok, or Claude for a second opinion, review, or delegated task. Use when the user asks to consult another model through its CLI.
---

# Call an external model

1. Use the provider named by the user (`claude`, `codex`, `grok`, or `agy`). Ask if omitted. Pass it with `--provider`. Forward `--model` and `--effort` only when requested.
2. Honor explicit permissions. Otherwise use `--permission review` for reviews or requests to preserve files, and `edit` for edits. Forward each `--allow` or `--deny` for `file-read`, `file-write`, `shell`, or `subagents`. For “only”, deny the other capabilities. Report conflicts and unsupported web restrictions before launch.
   Grok requires project read access. Shell requires write access, and subagents require shell. Prompt-only mode supports Claude and Codex.
3. From the project directory, run Python 3 with the absolute path to this skill’s `scripts/xllm.py`. Send the task, paths, and constraints on stdin or via a UTF-8 `--prompt-file`. Respect read restrictions when assembling the prompt. Pass `--cwd` for a named project.
4. Run once inside the host sandbox. When **agy is the host** and a known login or policy dependency requires an outside-sandbox launch, obtain approval **before** that single invocation. In interactive mode request native one-time approval with `BypassSandbox: true`, specifying the exact command, directory, and reason. In unattended mode use only an operator-preapproved exact command. Otherwise report the command requiring approval and stop. Preserve all provider and permission flags.
5. Wait for completion. Return stdout on success or stderr on failure verbatim. A denial, login error, timeout, or nonzero exit ends the attempt.
