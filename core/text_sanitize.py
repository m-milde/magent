# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import re

from config import THINK_TAG_PATTERN


def strip_think_blocks(text: str) -> str:
    return re.sub(THINK_TAG_PATTERN, "", text, flags=re.S | re.I).strip()


_THINK = "think"
_OPEN_THINK = re.compile(rf"(?i)<{_THINK}\b")
_CLOSE_THINK = re.compile(rf"(?i)</{_THINK}>")


def inside_think_block(text: str) -> bool:
    """True while model is still inside an unclosed reasoning block."""
    if not text:
        return False
    open_m = _OPEN_THINK.search(text)
    if not open_m:
        return False
    tail = text[open_m.start() :]
    return _CLOSE_THINK.search(tail) is None
