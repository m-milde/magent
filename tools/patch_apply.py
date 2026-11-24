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


def _normalize_line_for_match(line: str) -> str:
    """Looser than strict diff — tabs and trailing spaces should not break LLM patches."""
    return line.replace("\t", "    ").rstrip()


def _line_equal(a: str, b: str) -> bool:
    return _normalize_line_for_match(a) == _normalize_line_for_match(b)


def _normalize_patch(patch: str) -> str:
    lines = patch.replace("\r\n", "\n").strip().split("\n")
    out: list[str] = []
    for ln in lines:
        if ln.startswith(("--- ", "+++ ", "diff --git")):
            continue
        out.append(ln)
    return "\n".join(out)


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


def _hunk_old_new_slices(hunk: _Hunk) -> tuple[list[str], list[str]]:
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
    return old_slice, new_slice


def _slice_matches(lines: list[str], start: int, expected: list[str], *, fuzzy: bool) -> bool:
    if not expected:
        return 0 <= start <= len(lines)
    pos = start
    for exp in expected:
        if pos > len(lines):
            return False
        if fuzzy and not exp.strip():
            if pos == len(lines):
                return False
            pos += 1
            continue
        if pos >= len(lines):
            return False
        if not _line_equal(lines[pos], exp):
            return False
        pos += 1
    return True


def _find_candidates(
    lines: list[str], old_slice: list[str], *, fuzzy: bool
) -> list[int]:
    if not old_slice:
        return list(range(len(lines) + 1))
    limit = len(lines) - len(old_slice) + 1
    if limit < 0:
        return []
    return [i for i in range(limit + 1) if _slice_matches(lines, i, old_slice, fuzzy=fuzzy)]


def _remove_lines_from_hunk(hunk: _Hunk) -> list[str]:
    out: list[str] = []
    for raw in hunk.lines:
        if raw.startswith("-"):
            out.append(raw[1:] if len(raw) > 1 else "")
    return out


def _find_by_remove_block(lines: list[str], hunk: _Hunk, hint_line_1based: int) -> int | None:
    """Last resort: locate deleted lines when context is wrong (local LLMs)."""
    removes = _remove_lines_from_hunk(hunk)
    if not removes:
        return None
    n = len(removes)
    hint = max(0, hint_line_1based - 1)
    candidates: list[int] = []
    for i in range(len(lines) - n + 1):
        if all(_line_equal(lines[i + j], removes[j]) for j in range(n)):
            candidates.append(i)
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    return min(candidates, key=lambda i: abs(i - hint))


def _find_hunk_start(
    lines: list[str], old_slice: list[str], hint_line_1based: int, *, hunk: _Hunk
) -> tuple[int | None, str]:
    """Returns (start_index, match_mode) or (None, '')."""
    hint = hint_line_1based - 1
    for fuzzy in (False, True):
        exact_at_hint: list[int] = []
        if _slice_matches(lines, hint, old_slice, fuzzy=fuzzy):
            exact_at_hint = [hint]
        pool = exact_at_hint or _find_candidates(lines, old_slice, fuzzy=fuzzy)
        if not pool:
            continue
        start = min(pool, key=lambda i: abs(i - hint))
        mode = "fuzzy" if fuzzy else "exact"
        if len(pool) > 1 and abs(start - hint) > 80:
            continue
        return start, mode
    anchor = _find_by_remove_block(lines, hunk, hint_line_1based)
    if anchor is not None:
        old_slice, _ = _hunk_old_new_slices(hunk)
        if anchor + len(old_slice) <= len(lines) + 3:
            return anchor, "remove-anchor"
    return None, ""


def _mismatch_detail(
    lines: list[str], start: int, old_slice: list[str], file_path: str = ""
) -> str:
    if not old_slice:
        return "empty context in hunk"
    pos = start
    for j, expected in enumerate(old_slice):
        if not expected.strip():
            pos += 1
            continue
        idx = pos
        if idx >= len(lines):
            return (
                f"hunk context ends past EOF at file line {idx + 1}; "
                f"expected: {expected[:120]!r}"
            )
        actual = lines[idx]
        if not _line_equal(actual, expected):
            return (
                f"context mismatch at line {idx + 1}: patch expected "
                f"{expected[:120]!r} but file has {actual[:120]!r}. "
                "Use read_file (line_numbers true) and match exact text, or use edit_file."
            )
        pos += 1
    return "hunk did not match file content"


def _apply_hunks(
    lines: list[str], hunks: list[_Hunk]
) -> tuple[list[str] | None, str | None]:
    out = list(lines)
    offset = 0
    for hunk in hunks:
        old_slice, new_slice = _hunk_old_new_slices(hunk)
        hint = hunk.old_start + offset
        start, mode = _find_hunk_start(out, old_slice, hint, hunk=hunk)
        if start is None:
            diag_start = max(0, hunk.old_start - 1 + offset)
            detail = _mismatch_detail(out, diag_start, old_slice)
            return None, detail
        if mode == "remove-anchor":
            remove_len = len(_remove_lines_from_hunk(hunk))
            del out[start : start + remove_len]
            delta = len(new_slice) - remove_len
        else:
            del out[start : start + len(old_slice)]
            delta = len(new_slice) - len(old_slice)
        for j, inserted in enumerate(new_slice):
            out.insert(start + j, inserted)
        offset += delta
    return out, None


def apply_unified_patch_to_text(original: str, patch: str) -> tuple[str | None, str | None]:
    """
    Returns (new_text, error). Supports one-file unified diff hunks (@@ headers).
    Locates hunks by context lines when @@ line numbers are wrong (common with local LLMs).
    Uses relaxed whitespace matching and treats blank context lines as wildcards on retry.
    """
    patch = _normalize_patch(patch).strip()
    if not patch:
        return None, "empty patch"
    hunks = _parse_hunks(patch)
    if not hunks:
        return (
            None,
            "no @@ hunks found — patch must include @@ -l,s +l,s @@ headers and "
            "lines starting with space, -, or + (not only ---/+++ file headers).",
        )
    lines = original.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    applied, perr = _apply_hunks(lines, hunks)
    if applied is None:
        return None, perr or "patch hunk did not match file content (read_file and retry)"
    new_text = "\n".join(applied)
    had_trailing_nl = original.endswith("\n")
    new_text = new_text.rstrip("\n")
    if had_trailing_nl or not original:
        new_text += "\n"
    return new_text, None