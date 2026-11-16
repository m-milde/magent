# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import json
from typing import Any, Callable

from config import (
    CONTEXT_LIMIT_CHARS,
    CONTEXT_LIMIT_TOKENS,
    CONTEXT_RESERVE_TOKENS,
    CONTEXT_TOOL_RESULT_MAX_CHARS,
    CONTEXT_WARN_RATIO,
    LLM_MAX_TOKENS,
)

WarnFn = Callable[[str], None] | None


def estimate_message_chars(messages: list[dict[str, Any]]) -> int:
    total = 0
    for m in messages:
        c = m.get("content")
        if isinstance(c, str):
            total += len(c)
        elif isinstance(c, list):
            total += len(json.dumps(c, ensure_ascii=False))
        if m.get("tool_calls"):
            total += len(json.dumps(m["tool_calls"], ensure_ascii=False))
    return total


def _tokens_to_chars(tokens: int) -> int:
    return max(8_000, tokens * 4)


def effective_context_char_limit(model_id: str | None = None) -> int:
    """Best-effort cap from config + LM Studio model context length."""
    if CONTEXT_LIMIT_TOKENS:
        return _tokens_to_chars(CONTEXT_LIMIT_TOKENS)
    from core import lmstudio

    if model_id:
        ctx = lmstudio.model_context_tokens(model_id)
        if ctx and ctx > CONTEXT_RESERVE_TOKENS + LLM_MAX_TOKENS:
            usable = ctx - CONTEXT_RESERVE_TOKENS - LLM_MAX_TOKENS
            return min(CONTEXT_LIMIT_CHARS, _tokens_to_chars(usable))
    return CONTEXT_LIMIT_CHARS


def _truncate_tool_content(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = text[: limit // 2]
    tail = text[-(limit // 3) :]
    return f"{head}\n…[{len(text) - len(head) - len(tail)} chars truncated]…\n{tail}"


def _shrink_tool_results(messages: list[dict[str, Any]], max_chars: int) -> list[dict[str, Any]]:
    """Truncate large tool role payloads before dropping whole turns."""
    if estimate_message_chars(messages) <= max_chars:
        return messages
    out: list[dict[str, Any]] = []
    for m in messages:
        if m.get("role") != "tool":
            out.append(m)
            continue
        c = m.get("content")
        if isinstance(c, str) and len(c) > CONTEXT_TOOL_RESULT_MAX_CHARS:
            m = {**m, "content": _truncate_tool_content(c, CONTEXT_TOOL_RESULT_MAX_CHARS)}
        out.append(m)
    return out


def _drop_oldest(messages: list[dict[str, Any]], max_chars: int) -> list[dict[str, Any]]:
    if not messages:
        return messages
    system = messages[0] if messages[0].get("role") == "system" else None
    rest = messages[1:] if system else messages[:]
    while rest and estimate_message_chars(([system] if system else []) + rest) > max_chars:
        if len(rest) >= 2 and rest[0].get("role") == "assistant" and rest[1].get("role") == "tool":
            rest = rest[2:]
        else:
            rest = rest[1:]
    if system:
        return [system] + rest
    return rest


def trim_context(
    messages: list[dict[str, Any]],
    *,
    model_id: str | None = None,
    max_chars: int | None = None,
    on_warn: WarnFn = None,
) -> list[dict[str, Any]]:
    """Shrink tool blobs, then drop oldest turns. Keeps system + recent tail."""
    limit = max_chars if max_chars is not None else effective_context_char_limit(model_id)
    before = estimate_message_chars(messages)
    if before <= limit:
        if before >= int(limit * CONTEXT_WARN_RATIO) and on_warn:
            on_warn(f"Context ~{before // 4}k tok (est.) — nearing limit ({limit // 4}k).")
        return messages

    compressed = _shrink_tool_results(messages, limit)
    if estimate_message_chars(compressed) < before:
        messages = compressed
        trimmed_tools = True
    else:
        trimmed_tools = False

    after_shrink = estimate_message_chars(messages)
    if after_shrink > limit:
        messages = _drop_oldest(messages, limit)
        dropped = True
    else:
        dropped = False

    final = estimate_message_chars(messages)
    if final >= int(limit * CONTEXT_WARN_RATIO) and on_warn:
        on_warn(
            f"Context trimmed (now ~{final // 4}k tok est.). "
            "Use /clear or shorter tasks if the model forgets earlier steps."
        )
    elif trimmed_tools and on_warn and dropped:
        on_warn("Compressed old tool output and dropped early messages to fit context.")

    return messages