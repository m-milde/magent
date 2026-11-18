# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from config import PermissionMode
from core.shell_runtime import ShellCancelled, run_shell_command
from security.permissions import can_run_shell

BLOCKED_PATTERNS = [
    re.compile(r"(?:^|[;&|]\s*)format(?:\s|$)", re.I),
    re.compile(r"diskpart", re.I),
    re.compile(r"remove-item\s+[a-z]:\\", re.I),
    re.compile(r"\brmdir\s+/s\s+[a-z]:\\", re.I),
    re.compile(r"reg\s+delete", re.I),
    re.compile(r"shutdown\s+/[rs]", re.I),
    re.compile(r"\bsudo\s+", re.I),
    re.compile(r"\brm\s+-rf\s+/", re.I),
    re.compile(r"\bmkfs\b", re.I),
    re.compile(r"\bdd\s+if=", re.I),
]

MAX_OUTPUT = 24_000
DEFAULT_TIMEOUT = 120


def shell_command_blocked(command: str) -> str | None:
    """Same block list for run_terminal and verify.yaml hooks."""
    for pat in BLOCKED_PATTERNS:
        if pat.search(command):
            return f"Command blocked by safety policy: {pat.pattern}"
    return None


def tool_run_terminal(
    workspace: Path,
    command: str,
    permission: PermissionMode,
    timeout_sec: int = DEFAULT_TIMEOUT,
    *,
    should_cancel: Callable[[], bool] | None = None,
) -> dict:
    if not can_run_shell(permission):
        return {
            "success": False,
            "error": "Shell execution requires FULL ACCESS permission (/permissions).",
        }
    command = command.strip()
    if not command:
        return {"success": False, "error": "Empty command."}
    reason = shell_command_blocked(command)
    if reason:
        return {"success": False, "error": reason}
    try:
        completed = run_shell_command(
            workspace,
            command,
            timeout_sec=max(5, min(timeout_sec, 600)),
            should_cancel=should_cancel,
        )
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": f"Command timed out after {timeout_sec}s",
            "command": command,
        }
    except ShellCancelled:
        return {
            "success": False,
            "error": "Command cancelled.",
            "command": command,
            "cancelled": True,
        }
    except OSError as e:
        return {"success": False, "error": str(e), "command": command}

    stdout = (completed.stdout or "")[:MAX_OUTPUT]
    stderr = (completed.stderr or "")[:MAX_OUTPUT]
    return {
        "success": completed.returncode == 0,
        "exit_code": completed.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "command": command,
        "truncated": len(completed.stdout or "") > MAX_OUTPUT
        or len(completed.stderr or "") > MAX_OUTPUT,
    }