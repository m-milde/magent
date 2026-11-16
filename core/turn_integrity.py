# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import re
from pathlib import Path

from tools.verification import syntax_check_path

_PATH_RE = re.compile(
    r"(?:^|[\s`\"'(\[])"
    r"([\w][\w./\\-]*\.(?:css|scss|html?|js|mjs|cjs|jsx|ts|tsx|py|json|toml|ya?ml|md))"
    r"(?:$|[\s`\"')\],:;])",
    re.IGNORECASE | re.MULTILINE,
)

_FIX_INTENT = re.compile(
    r"(?i)\b(fix|repair|correct|resolve|syntax|error|broken|invalid|edit|update)\b"
)

_CLAIMS_FILE_WORK = re.compile(
    r"(?i)\b("
    r"fixed|corrected|updated|applied|removed the error|"
    r"i(?:'ve| have) (?:fixed|updated|corrected|edited)|"
    r"changes (?:have been|were) applied|"
    r"file (?:is )?(?:now )?(?:fixed|correct|valid)|"
    r"here(?:'s| is) the (?:fixed|corrected|updated)"
    r")\b"
)

_FENCE_PATCH = re.compile(r"```[\w]*\n[\s\S]*?^[-+]\s", re.MULTILINE)


def paths_mentioned(text: str, *, workspace: Path | None = None) -> set[str]:
    if not text:
        return set()
    found: set[str] = set()
    for m in _PATH_RE.finditer(text):
        raw = m.group(1).replace("\\", "/").lstrip("./")
        if raw.count(".."):
            continue
        if workspace:
            if not (workspace / raw).exists() and "/" not in raw:
                continue
        found.add(raw)
    return found


def user_fix_intent(user_text: str) -> bool:
    return bool(_FIX_INTENT.search(user_text))


_VISUAL_QA = re.compile(
    r"(?i)\b("
    r"smoke|contrast|accessib|a11y|wcag|theme|dark mode|visual|"
    r"color|colour|readable|legib"
    r")\b"
)


def user_visual_qa_intent(user_text: str) -> bool:
    return bool(_VISUAL_QA.search(user_text))


def smoke_should_auto_retry(user_text: str) -> bool:
    """True when automatic browser-smoke retry matches what the user asked for."""
    if user_fix_intent(user_text) or user_visual_qa_intent(user_text):
        return True
    return False


def assistant_claims_files_changed(text: str) -> bool:
    if not text or len(text) < 8:
        return False
    return bool(_CLAIMS_FILE_WORK.search(text))


def assistant_pasted_patch(text: str) -> bool:
    if not text:
        return False
    if _FENCE_PATCH.search(text):
        return True
    lines = text.splitlines()
    plus = sum(1 for ln in lines if ln.startswith("+") and not ln.startswith("+++"))
    minus = sum(1 for ln in lines if ln.startswith("-") and not ln.startswith("---"))
    return plus + minus >= 4


def work_claim_without_disk_edit(
    user_text: str,
    assistant_text: str,
    *,
    successful_edits: int,
) -> bool:
    if successful_edits > 0:
        return False
    if not user_fix_intent(user_text):
        return False
    if assistant_claims_files_changed(assistant_text) or assistant_pasted_patch(assistant_text):
        return True
    return False


def collect_target_paths(user_text: str, assistant_text: str, workspace: Path) -> set[str]:
    paths = paths_mentioned(user_text, workspace=workspace)
    paths |= paths_mentioned(assistant_text, workspace=workspace)
    existing: set[str] = set()
    for rel in paths:
        if (workspace / rel).is_file():
            existing.add(rel)
    return existing


def failing_targets(workspace: Path, targets: set[str]) -> list[dict]:
    out: list[dict] = []
    for rel in sorted(targets):
        check = syntax_check_path(workspace, rel)
        if check.get("valid") is False:
            out.append(
                {
                    "path": rel,
                    "error": check.get("error") or check.get("errors"),
                    "language": check.get("language"),
                }
            )
    return out


def work_claim_nudge(*, user_text: str, failed_edits: list[dict]) -> str:
    parts = [
        "You described fixing files in chat but no successful write_file/edit_file ran this turn.",
        "Do not paste diffs or code blocks — call edit_file or write_file after read_file, then validate_syntax.",
        "",
    ]
    if failed_edits:
        parts.append("Recent edit failures:")
        for item in failed_edits[-3:]:
            parts.append(f"• {item.get('path')}: {item.get('error', 'failed')}")
        parts.append("")
    mentioned = paths_mentioned(user_text)
    if mentioned:
        parts.append(f"Target file(s) from the user: {', '.join(sorted(mentioned))}")
    return "\n".join(parts)


def target_file_nudge(failures: list[dict]) -> str:
    parts = [
        "These files still fail syntax validation on disk. You must fix them with tools, not chat-only diffs:",
        "",
    ]
    for item in failures:
        err = item.get("error")
        if isinstance(err, list):
            err = "; ".join(str(x) for x in err[:4])
        parts.append(f"• {item.get('path')}: {err}")
    parts.append("")
    parts.append("read_file → edit_file (exact old_string from disk) → validate_syntax until valid=true.")
    return "\n".join(parts)
