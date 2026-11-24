# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

from config import LLM_TIMEOUT_SEC, LLAMA_SERVER_ENABLED, MODEL_SERVER_NAME


def friendly_llm_error(err: str | None) -> str | None:
    if not err:
        return err
    low = err.lower()
    if "timed out" in low or "timeout" in low:
        return (
            f"{MODEL_SERVER_NAME} request timed out (limit ~{LLM_TIMEOUT_SEC}s). "
            "Heavy models or large tool output in context slow the first token — "
            "try /clear, read_file with start_line/end_line, a smaller quant, "
            "or set MAGENT_LLM_TIMEOUT_SEC higher."
        )
    if "connection" in low:
        if LLAMA_SERVER_ENABLED:
            return (
                "Connection error talking to llama-server. "
                "Often the GPU is busy (coder + vision loading), the server restarted, "
                "or the prompt is too large after a vision summary — try /clear, wait a few "
                "seconds, and send again; check /serverlog if it keeps failing."
            )
        return (
            f"Connection error talking to {MODEL_SERVER_NAME}. "
            "Check that LM Studio local server is running on MAGENT_LM_STUDIO_HOST."
        )
    return err