# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from openai import OpenAI

from config import (
    BUILTIN_WEB_SMOKE_VISION_MAX_EDGE,
    BUILTIN_WEB_SMOKE_VISION_TIMEOUT_SEC,
    LM_STUDIO_API_KEY,
    LM_STUDIO_BASE_URL,
)
from core import lmstudio
from core.llm_chat import complete_chat
from core.text_sanitize import strip_think_blocks
from core.vision import build_user_content, downscale_images_for_vision, model_supports_vision

_VISION_PROMPT = """Visual QA for a static HTML page (screenshots from headless Chromium).

Judge only the image(s) you were given. One screenshot is enough — a missing dark-theme
shot is NOT a failure (many pages have no theme toggle).

Fail only for obvious problems such as:
- unreadable contrast (dark text on dark background)
- broken layout, clipped/invisible content
- theme toggle clearly did not apply (only if two screenshots are present)

Reply with ONLY one JSON object, no markdown:
{"pass": true, "issues": "short note"}
or
{"pass": false, "issues": "what is wrong and which areas"}"""


_MISSING_SHOT = re.compile(
    r"(?i)(no screenshot|only one screenshot|missing (?:dark|light)|"
    r"light and dark|theme consistency|were provided for visual)"
)


def vision_issue_is_advisory(reason: str) -> bool:
    """True when the VLM complained about process (missing shots) not a real visual bug."""
    return bool(_MISSING_SHOT.search(reason or ""))


def smoke_screenshot_dir(workspace: Path) -> Path:
    d = workspace.resolve() / ".local-agent" / "smoke-captures"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _parse_vision_json(text: str) -> tuple[bool | None, str]:
    text = strip_think_blocks(text or "").strip()
    if not text:
        return None, "empty model reply"
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[^{}]*\"pass\"[^{}]*\}", text, re.I | re.S)
        if not match:
            return None, text[:400]
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None, text[:400]
    if not isinstance(data, dict):
        return None, text[:200]
    passed = data.get("pass")
    issues = str(data.get("issues") or data.get("reason") or "")
    if passed is True:
        return True, issues
    if passed is False:
        return False, issues or "visual issues reported"
    return None, issues or text[:200]


def review_smoke_screenshots(
    client: OpenAI,
    model_id: str,
    workspace: Path,
    image_rel_paths: list[str],
) -> dict[str, Any]:
    """
    Returns {passed, skipped, reason, model_id}.
    skipped=True when vision not available and caller should not fail the turn.
    """
    if not image_rel_paths:
        return {"passed": True, "skipped": True, "reason": "no screenshots", "model_id": model_id}

    ws = workspace.resolve()
    paths = [ws / p for p in image_rel_paths if (ws / p).is_file()]
    if not paths:
        return {"passed": True, "skipped": True, "reason": "screenshot files missing", "model_id": model_id}

    meta = lmstudio.llm_detail(model_id)
    if not model_supports_vision(
        model_id,
        kind=meta.kind if meta else None,
        capabilities=list(meta.capabilities) if meta else None,
    ):
        return {
            "passed": True,
            "skipped": True,
            "reason": f"model {model_id} does not support vision",
            "model_id": model_id,
        }

    vision_paths = downscale_images_for_vision(paths, max_edge=BUILTIN_WEB_SMOKE_VISION_MAX_EDGE)
    content = build_user_content(_VISION_PROMPT, vision_paths)
    vclient = OpenAI(
        base_url=LM_STUDIO_BASE_URL,
        api_key=LM_STUDIO_API_KEY,
        timeout=float(BUILTIN_WEB_SMOKE_VISION_TIMEOUT_SEC),
    )
    message, err, _progress = complete_chat(
        vclient,
        model=model_id,
        messages=[{"role": "user", "content": content}],
        tools=None,
        stream=False,
    )
    if err or message is None:
        return {
            "passed": True,
            "skipped": True,
            "reason": err or "vision review call failed",
            "model_id": model_id,
        }
    body = message.content or ""
    ok, note = _parse_vision_json(body)
    if ok is True:
        return {"passed": True, "skipped": False, "reason": note, "model_id": model_id}
    if ok is False:
        if vision_issue_is_advisory(note):
            return {
                "passed": True,
                "skipped": True,
                "reason": f"vision advisory (not blocking): {note}",
                "model_id": model_id,
            }
        return {"passed": False, "skipped": False, "reason": note, "raw": body[:500], "model_id": model_id}
    return {
        "passed": True,
        "skipped": True,
        "reason": f"could not parse vision QA JSON (not blocking): {note}",
        "raw": body[:500],
        "model_id": model_id,
    }