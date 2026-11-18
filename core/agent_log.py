# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import logging
from pathlib import Path

from config import APP_DIR

_LOGGER: logging.Logger | None = None


def _log_file() -> Path:
    d = APP_DIR / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / "magent.log"


def agent_logger() -> logging.Logger:
    global _LOGGER
    if _LOGGER is not None:
        return _LOGGER
    logger = logging.getLogger("magent")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.FileHandler(_log_file(), encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        )
        logger.addHandler(handler)
    _LOGGER = logger
    return logger


def log_event(message: str, *, level: int = logging.INFO) -> None:
    agent_logger().log(level, message)