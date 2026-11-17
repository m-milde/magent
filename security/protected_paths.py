# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

from pathlib import Path

PROTECTED_RELATIVE = (
    ".git",
    ".env",
    ".env.local",
    ".env.production",
    ".local-agent/verify.yaml",
)


def is_protected_workspace_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").strip().lstrip("./")
    if not norm:
        return False
    for pat in PROTECTED_RELATIVE:
        if norm == pat or norm.startswith(pat + "/") or norm.endswith("/" + pat):
            return True
    parts = Path(norm).parts
    if parts and parts[0] == ".git":
        return True
    return False


def protected_path_reason(rel_path: str) -> str | None:
    if not is_protected_workspace_path(rel_path):
        return None
    return (
        f"Path is protected ({rel_path}): use explicit user approval before editing "
        "credentials, git metadata, or verify hooks."
    )