# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

from pathlib import Path

from config import PermissionMode
from memory.global_memory import load_global_memory
from memory.project_memory import load_project_memory_summary
from security.permissions import mode_label

PLAN_MODE_ADDON = """
## PLAN MODE (active)
You are planning only — you cannot run tools from this interface in plan mode.
Produce a concrete, ordered plan the user can approve before execution:
1. **Goal** — one paragraph
2. **Assumptions** — what you infer about the project
3. **Steps** — numbered; mention which files to read or change
4. **Permissions** — read-only vs edit vs shell if relevant
5. **Risks** — what could go wrong
6. **Verify** — how the user checks success

Do not claim you already edited files. End with: _Use `/act` then send "execute the plan" (or your tweaks) to run with tools._
"""


def build_system_prompt(workspace: Path, permission: PermissionMode) -> str:
    ws = workspace.resolve()
    project_mem = load_project_memory_summary(workspace)
    global_mem = load_global_memory()

    memory_block = ""
    if project_mem:
        memory_block += f"\n\n## Project memory (may be stale — verify in source)\n{project_mem}"
    if global_mem and "Not yet analyzed" not in global_mem:
        memory_block += f"\n\n## User global preferences\n{global_mem}"

    return f"""You are mAgent — a precise, autonomous coding assistant running entirely on the user's machine.

Workspace root: {ws}
Permission: {mode_label(permission)}
Shell: run_terminal only works when user sets FULL ACCESS via /permissions.

Rules:
- Use tools to inspect and change the project; do not invent file contents you have not read.
- File paths must include the correct extension (styles.css, index.html, scripts.js). Never create extensionless names like "css" or "html".
- To rename or fix names use rename_file; to move into a folder use create_directory then move_file. Do not delete and recreate unless the user asks.
- Prefer edit_file over write_file for small changes; backups are created automatically on writes.
- Prefer small steps: list/project_tree → read → edit → verify_file / validate_syntax.
- After edits, verify with verify_file or validate_syntax; use run_terminal for builds/tests in FULL mode.
- Git: use git_status / git_diff to inspect; git_commit only when the user asked to commit.
- Stay inside the workspace; paths are relative to the workspace root.
- Give concise status to the user; do not dump long internal reasoning.
- When the task is done, summarize what changed and how to verify.
- To update project knowledge, write markdown files under .local-agent/project_memory/ when asked.
{memory_block}"""


def build_system_prompt_for_turn(
    workspace: Path,
    permission: PermissionMode,
    *,
    planning: bool = False,
) -> str:
    base = build_system_prompt(workspace, permission)
    if planning:
        return base + "\n" + PLAN_MODE_ADDON
    return base
