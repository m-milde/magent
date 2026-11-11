# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import json
from typing import Any


def estimate_message_chars(messages: list[dict[str, Any]]) -> int:
    total = 0
    for m in messages:
        c = m.get("content")
        if isinstance(c, str):
            total += len(c)
        if m.get("tool_calls"):
            total += len(json.dumps(m["tool_calls"], ensure_ascii=False))
    return total


def trim_context(messages: list[dict[str, Any]], max_chars: int = 120_000) -> list[dict[str, Any]]:
    """Drop oldest non-system messages when context is too large. Keeps system + recent tail."""
    if estimate_message_chars(messages) <= max_chars:
        return messages
    if not messages:
        return messages
    system = messages[0] if messages[0].get("role") == "system" else None
    rest = messages[1:] if system else messages[:]
    while rest and estimate_message_chars(([system] if system else []) + rest) > max_chars:
        # Remove from front; skip splitting tool call pairs badly — remove pairs of assistant+tools
        if len(rest) >= 2 and rest[0].get("role") == "assistant" and rest[1].get("role") == "tool":
            rest = rest[2:]
        else:
            rest = rest[1:]
    if system:
        return [system] + rest
    return rest
