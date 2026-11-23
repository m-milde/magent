# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

from config import CONTEXT_LIMIT_CHARS, CONTEXT_LIMIT_TOKENS, CONTEXT_RESERVE_TOKENS, LLM_MAX_TOKENS


def _tokens_to_chars(tokens: int) -> int:
    return max(8_000, tokens * 4)


def loaded_context_tokens(model_id: str | None) -> int | None:
    if not model_id:
        return None
    from core import lmstudio

    return lmstudio.model_context_tokens(model_id)


def effective_llm_max_tokens(model_id: str | None) -> int:
    """Cap completion tokens for small LM Studio context windows (4 GB GPUs)."""
    ctx = loaded_context_tokens(model_id)
    if not ctx:
        return LLM_MAX_TOKENS
    # Leave room for prompt + tools; do not consume the whole window.
    cap = max(512, min(LLM_MAX_TOKENS, ctx // 4))
    return cap


def effective_context_char_limit(model_id: str | None = None) -> int:
    """Best-effort char cap from config + loaded model context."""
    if CONTEXT_LIMIT_TOKENS:
        return _tokens_to_chars(CONTEXT_LIMIT_TOKENS)
    ctx = loaded_context_tokens(model_id)
    if ctx and ctx >= 2048:
        max_out = effective_llm_max_tokens(model_id)
        usable_tokens = max(512, ctx - CONTEXT_RESERVE_TOKENS - max_out)
        return min(CONTEXT_LIMIT_CHARS, _tokens_to_chars(usable_tokens))
    return CONTEXT_LIMIT_CHARS