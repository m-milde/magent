# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

from typing import Any

NUDGE_PREFIXES = (
    "Syntax verification blocked",
    "Built-in browser smoke",
    "Project verification blocked",
    "You described fixing files",
    "These files still fail syntax",
    "Your last assistant message was empty",
    "Continue the same task now",
    "Delivery gate:",
)


def push_guidance(messages: list[dict[str, Any]], content: str) -> None:
    """Append a gate nudge, replacing the previous nudge so retries do not stack."""
    last = messages[-1] if messages else None
    if (
        isinstance(last, dict)
        and last.get("role") == "user"
        and isinstance(last.get("content"), str)
        and last["content"].startswith(NUDGE_PREFIXES)
    ):
        messages[-1] = {"role": "user", "content": content}
        return
    messages.append({"role": "user", "content": content})