"""Resolve tool permissions before model discovery or execution."""

import json
from pathlib import Path
from dataclasses import dataclass
from typing import Optional


CAPABILITIES = ("file-read", "file-write", "shell", "subagents")


@dataclass(frozen=True)
class Permissions:
    read: bool
    write: bool
    shell: bool
    # None preserves the existing provider default for native delegation.
    subagents: Optional[bool]


def resolve_permissions(provider, preset, allow, deny):
    allowed, denied = set(allow), set(deny)
    unknown = (allowed | denied).difference(CAPABILITIES)
    if unknown:
        raise ValueError("unknown capabilities: " + ", ".join(sorted(unknown)))
    conflicts = allowed & denied
    if conflicts:
        raise ValueError("both allowed and denied: " + ", ".join(sorted(conflicts)))
    if preset == "review" and "file-write" in allowed:
        raise ValueError("review conflicts with --allow file-write")

    write = preset == "edit" and "file-write" not in denied
    read = "file-read" not in denied
    agents = None
    if "subagents" in allowed or "subagents" in denied:
        agents = "subagents" in allowed
    problems = []
    if not read:
        if provider != "claude":
            problems.append("file-read (project files can enter the model's startup context)")
        if "file-write" in allowed:
            problems.append("file-read with file-write (edit tools can reveal existing content)")
        write = False
    if provider == "agy" and agents is False:
        problems.append("subagents (no session rule disables native delegation)")

    # A shell can perform these actions without using any dedicated CLI tool.
    shell_conflicts = []
    if not read:
        shell_conflicts.append("file-read")
    if not write and provider != "codex":
        shell_conflicts.append("file-write")
    if agents is False:
        shell_conflicts.append("subagents")
    if shell_conflicts and "shell" in allowed:
        problems.append("shell with denied " + ", ".join(shell_conflicts))
    shell = "shell" not in denied and not shell_conflicts

    if agents and (not read or not write or not shell):
        problems.append("subagents with restricted tools (child permissions cannot be verified)")
    if problems:
        raise ValueError(f"{provider} cannot enforce: " + "; ".join(problems))
    return Permissions(read, write, shell, agents)


def codex_flags(policy):
    flags = ["--strict-config",
             "--sandbox", "workspace-write" if policy.write else "read-only",
             "-c", 'approval_policy="never"']
    # Exclude integrations that execute outside the shell sandbox.
    for feature in ("apps", "plugins", "hooks", "browser_use", "in_app_browser",
                    "computer_use", "code_mode"):
        flags.extend(["--disable", feature])
    for feature in ("multi_agent", "multi_agent_v2"):
        flags.extend(["--enable" if policy.subagents else "--disable", feature])
    if not policy.shell:
        flags.extend(["--disable", "shell_tool", "--disable", "unified_exec"])
    return flags


def claude_flags(policy):
    tools = []
    if policy.read:
        tools.extend(["Read", "Glob", "Grep"])
    if policy.write:
        tools.extend(["Edit", "Write", "NotebookEdit"])
    if policy.shell:
        tools.extend(["Bash", "PowerShell"])
    tools.extend(["WebSearch", "WebFetch"])
    blocked = ["mcp__*"]
    if policy.subagents:
        tools.append("Agent")
    else:
        blocked.extend(["Agent", "Task", "Workflow"])
    selected = ",".join(tools)
    flags = ["--permission-mode", "dontAsk", "--tools", selected, "--allowedTools", selected,
             "--strict-mcp-config", "--disallowedTools", ",".join(blocked)]
    if not policy.shell:
        flags.append("--restricted")
    if not policy.read:
        flags.append("--safe-mode")  # Skip CLAUDE.md, skills and auto memory.
    return flags


def agy_flags(policy, cwd):
    allow = ["read_url(*)"]
    deny = ["mcp(*)"]
    if not policy.shell:
        deny.append("command(*)")
    if policy.write and policy.shell:
        workspace = Path(cwd).resolve().as_posix()
        if "*" in workspace:
            raise ValueError("agy cannot express a literal workspace path containing '*'")
        allow.append(f"write_file({workspace})")
    elif not policy.write:
        deny.extend(["write_file(*)", "execute_url(*)"])
    settings = {"toolPermission": "proceed-in-sandbox", "permissions": {"allow": allow, "deny": deny}}
    return ["--mode", "accept-edits" if policy.write else "plan", "--sandbox",
            "--settings", json.dumps(settings)]


def grok_flags(policy):
    tools = ["Read", "Glob", "Grep"]
    if policy.write:
        tools.extend(["Edit", "Write"])
    if policy.shell:
        tools.append("Bash")
    if policy.subagents:
        tools.extend(["Agent", "Task"])
    flags = ["--sandbox", "enabled",
           "--permission-mode", "acceptEdits" if policy.write else "plan",
           "--tools", ",".join(tools), "--deny", "mcp__*"]
    for tool in tools:
        flags.extend(["--allow", tool])
    if not policy.subagents:
        flags.append("--no-subagents")
    return flags
