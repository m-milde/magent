# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import time
from typing import Any, Callable

CancelCheck = Callable[[], bool] | None

from openai import OpenAI
from openai.types.chat import ChatCompletionMessage
from openai.types.chat.chat_completion_message_tool_call import (
    ChatCompletionMessageToolCall,
    Function,
)

from config import LLM_MAX_TOKENS, LLM_TEMPERATURE
from core.text_sanitize import inside_think_block, strip_think_blocks

LiveHook = Callable[[str], None] | None


def live_preview_text(buffer: str, *, max_chars: int = 120) -> str:
    """Short status line from partial assistant output."""
    if not buffer:
        return ""
    if inside_think_block(buffer) and not strip_think_blocks(buffer).strip():
        return "Reasoning…"
    visible = strip_think_blocks(buffer).strip()
    if not visible:
        return "Composing response…"
    one_line = " ".join(visible.split())
    if len(one_line) > max_chars:
        return one_line[: max_chars - 1] + "…"
    return one_line


def _merge_tool_deltas(
    acc: dict[int, dict[str, Any]], tool_calls: list | None
) -> None:
    if not tool_calls:
        return
    for tc in tool_calls:
        idx = tc.index if tc.index is not None else 0
        slot = acc.setdefault(
            idx,
            {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
        )
        if tc.id:
            slot["id"] = tc.id
        if tc.function:
            if tc.function.name:
                slot["function"]["name"] = (
                    slot["function"]["name"] + tc.function.name
                )
            if tc.function.arguments:
                slot["function"]["arguments"] = (
                    slot["function"]["arguments"] + tc.function.arguments
                )


def _tool_names_from_acc(acc: dict[int, dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for idx in sorted(acc):
        name = (acc[idx].get("function") or {}).get("name") or ""
        if name:
            names.append(name)
    return names


def complete_chat(
    client: OpenAI,
    *,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict] | None,
    stream: bool,
    on_live: LiveHook = None,
    should_cancel: CancelCheck = None,
) -> tuple[ChatCompletionMessage | None, str | None]:
    """
    Returns (message, error). message matches non-streaming shape.
    on_live receives periodic preview strings during streaming.
    """
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": LLM_TEMPERATURE,
        "max_tokens": LLM_MAX_TOKENS,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    if should_cancel and should_cancel():
        return None, "Cancelled"

    if not stream:
        try:
            response = client.chat.completions.create(**kwargs)
        except Exception as e:
            return None, str(e)
        if should_cancel and should_cancel():
            return None, "Cancelled"
        return response.choices[0].message, None

    kwargs["stream"] = True
    try:
        stream_resp = client.chat.completions.create(**kwargs)
    except Exception as e:
        return None, str(e)

    def _close_stream() -> None:
        close = getattr(stream_resp, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass

    content_buf = ""
    tool_acc: dict[int, dict[str, Any]] = {}
    last_tool_hint = ""
    last_live_at = 0.0
    cancelled = False
    try:
        for chunk in stream_resp:
            if should_cancel and should_cancel():
                cancelled = True
                break
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                content_buf += delta.content
                if on_live:
                    now = time.monotonic()
                    if now - last_live_at >= 0.25:
                        last_live_at = now
                        hint = live_preview_text(content_buf)
                        if hint:
                            on_live(hint)
            if delta.tool_calls:
                _merge_tool_deltas(tool_acc, delta.tool_calls)
                names = _tool_names_from_acc(tool_acc)
                joined = ",".join(names)
                if names and joined != last_tool_hint:
                    last_tool_hint = joined
                    if on_live:
                        on_live(f"Preparing tool(s): {', '.join(names)}")
    except Exception as e:
        _close_stream()
        return None, str(e)
    finally:
        _close_stream()

    if cancelled:
        return None, "Cancelled"

    tool_calls: list[ChatCompletionMessageToolCall] | None = None
    if tool_acc:
        tool_calls = []
        for idx in sorted(tool_acc):
            slot = tool_acc[idx]
            fn = slot.get("function") or {}
            tool_calls.append(
                ChatCompletionMessageToolCall(
                    id=slot.get("id") or f"call_{idx}",
                    type="function",
                    function=Function(
                        name=fn.get("name") or "",
                        arguments=fn.get("arguments") or "{}",
                    ),
                )
            )

    message = ChatCompletionMessage(
        role="assistant",
        content=content_buf or None,
        tool_calls=tool_calls,
    )
    return message, None
