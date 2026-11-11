# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

"""Application configuration (local-only; no cloud APIs)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
AGENT_STATE_DIR = APP_DIR / ".local-agent"

LM_STUDIO_HOST = "http://127.0.0.1:1234"
LM_STUDIO_BASE_URL = f"{LM_STUDIO_HOST}/v1"
LM_STUDIO_API_KEY = "local-agent"

LLM_TIMEOUT_SEC = 300
LLM_MAX_TOKENS = 8192
LLM_TEMPERATURE = 0.3
MAX_AGENT_ITERATIONS = 30
AUTO_ANALYZE_ON_START = True

# Strip Qwen / reasoning-model hidden reasoning blocks from visible output
_TH = "think"
THINK_TAG_PATTERN = rf"(?s)<{_TH}>.*?(?:</{_TH}>|$)"


class PermissionMode(str, Enum):
    READ_ONLY = "read_only"
    EDIT = "edit"
    FULL = "full"


@dataclass
class AppConfig:
    workspace: Path = field(default_factory=Path.cwd)
    model_id: str | None = None
    permission: PermissionMode = PermissionMode.EDIT
    streaming: bool = True


def ensure_dirs() -> None:
    for name in ("logs", "sessions", "backups"):
        (APP_DIR / name).mkdir(parents=True, exist_ok=True)
    AGENT_STATE_DIR.mkdir(parents=True, exist_ok=True)
