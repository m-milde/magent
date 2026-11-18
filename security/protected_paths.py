# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

from pathlib import PurePosixPath


PROTECTED_RELATIVE = (
    ".git",
    ".env",
    ".local-agent/verify.yaml",
)


def normalize_rel_path(rel_path: str) -> str:
    s = rel_path.replace("\\", "/").strip()
    if s.startswith("./"):
        s = s[2:]
    while s.startswith("/"):
        s = s[1:]
    return s


def is_protected_workspace_path(rel_path: str) -> bool:
    norm = normalize_rel_path(rel_path)
    if not norm:
        return False
    low = norm.lower()
    parts = PurePosixPath(norm).parts
    if parts and parts[0].lower() == ".git":
        return True
    base = PurePosixPath(norm).name.lower()
    if base == ".env" or base.startswith(".env."):
        return True
    for pat in PROTECTED_RELATIVE:
        pl = pat.lower()
        if low == pl or low.startswith(pl + "/"):
            return True
    return False


def protected_path_reason(rel_path: str) -> str | None:
    if not is_protected_workspace_path(rel_path):
        return None
    return (
        f"Path is protected ({rel_path}): use explicit user approval before editing "
        "credentials, git metadata, or verify hooks."
    )