---
name: xllm
description: Ask Codex, Antigravity (Gemini), or Claude for a second opinion, review, or delegated task. Use when the user asks to consult another model through its CLI.
---

# Call an external model

- Run Python 3 once from the project directory. Use the absolute path to `scripts/xllm.py` inside this skill.
- Require the user to name Claude, Codex, or agy. Ask for the provider if omitted. Pass `--provider claude|codex|agy`.
- Pass the user's model selection with `--model`.
- Pass the requested `--effort low|medium|high|xhigh|max`. Omit unspecified model and effort options to use their defaults.
- Pass `--permission review` for a review or a request to keep files unchanged. Pass `--permission edit` when edits are requested. Honor an explicitly selected permission.
- Pass each requested capability with `--allow` or `--deny`. Use `file-read`, `file-write`, `shell`, and `subagents`. For an “only” request, deny the remaining capabilities in this list. Report a requested web restriction as unsupported before calling.
- Report permission conflicts before proceeding. Keep the user's selected provider and restrictions.
- Send the user's task, paths, and constraints on stdin or via a UTF-8 `--prompt-file`. Honor file-read restrictions when preparing the prompt. Use `--cwd` for a named project directory.
- Use the host's normal shell tool and approval flow.
- Wait for the command to finish. Return only its stdout on success or its stderr on failure. Copy the text verbatim. Stop after an error or a denied invocation.
