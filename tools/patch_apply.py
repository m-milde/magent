# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

"""Apply unified-diff patches to a single file (Codex/Cursor-style)."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class _Hunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[str]  # include prefix ' ', +, -


_HUNK_HDR = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _parse_hunks(patch: str) -> list[_Hunk]:
    lines = patch.replace("\r\n", "\n").split("\n")
    hunks: list[_Hunk] = []
    i = 0
    while i < len(lines):
        m = _HUNK_HDR.match(lines[i].strip())
        if not m:
            i += 1
            continue
        old_start = int(m.group(1))
        old_count = int(m.group(2) or "1")
        new_start = int(m.group(3))
        new_count = int(m.group(4) or "1")
        i += 1
        body: list[str] = []
        while i < len(lines):
            if lines[i].startswith("@@") and _HUNK_HDR.match(lines[i].strip()):
                break
            if lines[i].startswith(("---", "+++", "\\ No newline")):
                i += 1
                continue
            if lines[i] and lines[i][0] in " +-":
                body.append(lines[i])
                i += 1
                continue
            if not lines[i].strip():
                i += 1
                continue
            break
        hunks.append(
            _Hunk(
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
                lines=body,
            )
        )
    return hunks


def _apply_hunks(lines: list[str], hunks: list[_Hunk]) -> list[str] | None:
    out = list(lines)
    offset = 0
    for hunk in hunks:
        start_idx = hunk.old_start - 1 + offset
        if start_idx < 0 or start_idx > len(out):
            return None
        old_slice: list[str] = []
        new_slice: list[str] = []
        for raw in hunk.lines:
            if not raw:
                continue
            prefix = raw[0]
            text = raw[1:] if len(raw) > 1 else ""
            if prefix == " ":
                old_slice.append(text)
                new_slice.append(text)
            elif prefix == "-":
                old_slice.append(text)
            elif prefix == "+":
                new_slice.append(text)
        for j, expected in enumerate(old_slice):
            idx = start_idx + j
            if idx >= len(out) or out[idx] != expected:
                return None
        del out[start_idx : start_idx + len(old_slice)]
        for j, inserted in enumerate(new_slice):
            out.insert(start_idx + j, inserted)
        offset += len(new_slice) - len(old_slice)
    return out


def apply_unified_patch_to_text(original: str, patch: str) -> tuple[str | None, str | None]:
    """
    Returns (new_text, error). Supports one-file unified diff hunks (@@ headers).
    """
    patch = patch.strip()
    if not patch:
        return None, "empty patch"
    hunks = _parse_hunks(patch)
    if not hunks:
        return None, "no @@ hunks found — include standard unified diff hunks"
    lines = original.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    applied = _apply_hunks(lines, hunks)
    if applied is None:
        return None, "patch hunk did not match file content (read_file and retry)"
    new_text = "\n".join(applied)
    had_trailing_nl = original.endswith("\n")
    new_text = new_text.rstrip("\n")
    if had_trailing_nl or not original:
        new_text += "\n"
    return new_text, None