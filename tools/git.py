# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import subprocess
from pathlib import Path

from config import PermissionMode
from security.permissions import can_write
from security.protected_paths import is_protected_workspace_path

MAX_OUT = 16_000


def _git(workspace: Path, *args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(workspace.resolve()), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _repo(workspace: Path) -> bool:
    if not (workspace / ".git").exists():
        return False
    try:
        r = _git(workspace, "rev-parse", "--is-inside-work-tree")
        return r.returncode == 0 and "true" in (r.stdout or "").lower()
    except (OSError, subprocess.TimeoutExpired):
        return False


def tool_git_status(workspace: Path, permission: PermissionMode) -> dict:
    if not _repo(workspace):
        return {"success": True, "is_git_repo": False, "message": "Not a git repository."}
    r = _git(workspace, "status", "--short", "--branch")
    return {
        "success": r.returncode == 0,
        "is_git_repo": True,
        "status": (r.stdout or r.stderr or "")[:MAX_OUT],
        "exit_code": r.returncode,
    }


def tool_git_diff(workspace: Path, path: str | None = None, permission: PermissionMode = PermissionMode.EDIT) -> dict:
    if not _repo(workspace):
        return {"success": False, "error": "Not a git repository."}
    args = ["diff"]
    if path:
        args += ["--", path]
    r = _git(workspace, *args)
    return {
        "success": r.returncode == 0,
        "diff": (r.stdout or "")[:MAX_OUT] or "(no diff)",
        "exit_code": r.returncode,
    }


def tool_git_log(workspace: Path, limit: int = 15, permission: PermissionMode = PermissionMode.EDIT) -> dict:
    if not _repo(workspace):
        return {"success": False, "error": "Not a git repository."}
    limit = max(1, min(limit, 50))
    r = _git(workspace, "log", f"-{limit}", "--oneline", "--decorate")
    return {
        "success": r.returncode == 0,
        "log": (r.stdout or r.stderr or "")[:MAX_OUT],
        "exit_code": r.returncode,
    }


def tool_git_commit(workspace: Path, message: str, permission: PermissionMode) -> dict:
    if not can_write(permission):
        return {"success": False, "error": "Commit denied in read-only mode."}
    if not _repo(workspace):
        return {"success": False, "error": "Not a git repository."}
    if not message.strip():
        return {"success": False, "error": "Commit message required."}
    status = _git(workspace, "status", "--porcelain", "--untracked-files=all")
    if not (status.stdout or "").strip():
        return {"success": False, "error": "Nothing to commit (clean working tree)."}
    paths: list[str] = []
    skipped_protected: list[str] = []
    for line in (status.stdout or "").splitlines():
        line = line.rstrip()
        if len(line) < 4:
            continue
        entry = line[3:].strip()
        if not entry or entry.endswith("/"):
            continue
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1].strip()
        if entry.endswith("/"):
            continue
        if is_protected_workspace_path(entry):
            if entry not in skipped_protected:
                skipped_protected.append(entry)
            continue
        paths.append(entry)
    if not paths:
        if skipped_protected:
            return {
                "success": False,
                "error": (
                    "Nothing safe to commit — changed paths are protected "
                    f"({', '.join(skipped_protected[:5])})."
                ),
            }
        return {"success": False, "error": "Nothing to commit (no changed paths)."}
    add = _git(workspace, "add", "--", *paths[:200])
    if add.returncode != 0:
        return {"success": False, "error": add.stderr or add.stdout or "git add failed"}
    commit = _git(workspace, "commit", "-m", message.strip())
    out: dict = {
        "success": commit.returncode == 0,
        "output": (commit.stdout or commit.stderr or "")[:MAX_OUT],
        "exit_code": commit.returncode,
    }
    if skipped_protected:
        out["skipped_protected_paths"] = skipped_protected[:20]
    return out
