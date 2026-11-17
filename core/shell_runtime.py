# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path

SHELL_ENV_BLOCKLIST = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "MAGENT_LM_STUDIO_API_KEY",
)


def shell_name() -> str:
    if platform.system() == "Windows":
        return "PowerShell"
    return "bash"


def shell_argv(command: str) -> list[str]:
    cmd = command.strip()
    if platform.system() == "Windows":
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd]
    shell = shutil.which("bash") or shutil.which("sh") or "/bin/sh"
    return [shell, "-lc", cmd]


def sanitized_shell_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in list(env):
        upper = key.upper()
        if upper in SHELL_ENV_BLOCKLIST or any(
            upper.endswith(suffix) for suffix in ("_TOKEN", "_SECRET", "_PASSWORD")
        ):
            env.pop(key, None)
    return env


def run_shell_command(
    workspace: Path,
    command: str,
    *,
    timeout_sec: int,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        shell_argv(command),
        cwd=str(workspace.resolve()),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
        stdin=subprocess.DEVNULL,
        env=sanitized_shell_env(),
    )