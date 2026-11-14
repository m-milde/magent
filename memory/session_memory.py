# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import APP_DIR, PermissionMode


def _sessions_dir() -> Path:
    d = APP_DIR / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class SessionRecord:
    id: str
    workspace: str
    model_id: str
    permission: str
    created_at: str
    updated_at: str
    title: str = ""
    messages: list[dict[str, Any]] = field(default_factory=list)
    modified_files: list[str] = field(default_factory=list)
    token_prompt_in: int = 0
    token_completion_out: int = 0
    token_llm_calls: int = 0
    token_uses_estimates: bool = False

    @staticmethod
    def new(workspace: Path, model_id: str, permission: PermissionMode) -> SessionRecord:
        now = datetime.now(timezone.utc).isoformat()
        return SessionRecord(
            id=uuid.uuid4().hex[:12],
            workspace=str(workspace.resolve()),
            model_id=model_id,
            permission=permission.value,
            created_at=now,
            updated_at=now,
        )

    def touch(self, title: str | None = None) -> None:
        self.updated_at = datetime.now(timezone.utc).isoformat()
        if title and not self.title:
            self.title = title[:120]

    def path(self) -> Path:
        return _sessions_dir() / f"{self.id}.json"

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, session_id: str) -> SessionRecord | None:
        fp = _sessions_dir() / f"{session_id}.json"
        if not fp.is_file():
            return None
        data = json.loads(fp.read_text(encoding="utf-8"))
        return cls(**data)


def list_sessions(limit: int = 30) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for fp in sorted(_sessions_dir().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            rows.append(
                {
                    "id": data.get("id", fp.stem),
                    "title": data.get("title") or "(untitled)",
                    "workspace": data.get("workspace", ""),
                    "updated_at": data.get("updated_at", ""),
                }
            )
        except (json.JSONDecodeError, OSError):
            continue
        if len(rows) >= limit:
            break
    return rows
