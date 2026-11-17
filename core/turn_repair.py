# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import json
from typing import Any

from config import TOOL_READ_FILE_MAX_CHARS

_CANCELLED_TOOL = json.dumps(
    {"success": False, "error": "Cancelled or interrupted before this tool finished."},
    ensure_ascii=False,
)


def repair_orphan_tool_calls(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Insert tool results for assistant tool_calls that never got a reply (LM Studio requires pairs)."""
    if not messages:
        return messages
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(messages):
        m = messages[i]
        if m.get("role") == "assistant" and m.get("tool_calls"):
            out.append(m)
            needed = {
                tc.get("id")
                for tc in m["tool_calls"]
                if isinstance(tc, dict) and tc.get("id")
            }
            j = i + 1
            tool_msgs: list[dict[str, Any]] = []
            while j < len(messages) and messages[j].get("role") == "tool":
                tool_msgs.append(messages[j])
                j += 1
            answered = {
                t.get("tool_call_id")
                for t in tool_msgs
                if isinstance(t.get("tool_call_id"), str)
            }
            legacy_untagged = (
                tool_msgs
                and not answered
                and all(not t.get("tool_call_id") for t in tool_msgs)
            )
            if legacy_untagged and len(tool_msgs) >= len(needed):
                out.extend(tool_msgs[: len(needed)])
            else:
                for tid in sorted(needed - answered):
                    out.append(
                        {"role": "tool", "tool_call_id": tid, "content": _CANCELLED_TOOL}
                    )
                out.extend(tool_msgs)
            i = j
            continue
        out.append(m)
        i += 1
    return out


def cap_read_file_result(result: dict[str, Any]) -> dict[str, Any]:
    """Keep read_file tool JSON small so the next LM Studio request is not overloaded."""
    if not result.get("success"):
        return result
    content = result.get("content")
    if not isinstance(content, str) or len(content) <= TOOL_READ_FILE_MAX_CHARS:
        return result
    total = result.get("total_lines")
    path = result.get("path", "")
    head = content[: TOOL_READ_FILE_MAX_CHARS // 2]
    tail = content[-(TOOL_READ_FILE_MAX_CHARS // 4) :]
    trimmed = (
        f"{head}\n…[{len(content) - len(head) - len(tail)} chars omitted]…\n{tail}"
    )
    out = dict(result)
    out["content"] = trimmed
    out["truncated_for_context"] = True
    out["hint"] = (
        f"Full file is {len(content)} chars. Call read_file on {path!r} with "
        "start_line/end_line for the section you need."
    )
    if isinstance(total, int):
        out["total_lines"] = total
    return out


def cap_tool_result(name: str, result: dict[str, Any]) -> dict[str, Any]:
    if name == "read_file":
        return cap_read_file_result(result)
    return result