# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

from pathlib import Path

MEMORY_DIR_NAME = ".local-agent"
SUBDIR = "project_memory"
FILES = ("overview.md", "architecture.md", "conventions.md", "dependencies.md", "decisions.md")


def project_memory_root(workspace: Path) -> Path:
    return workspace.resolve() / MEMORY_DIR_NAME / SUBDIR


def ensure_project_memory(workspace: Path) -> Path:
    root = project_memory_root(workspace)
    root.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        fp = root / name
        if not fp.exists():
            fp.write_text(f"# {name.replace('.md', '').title()}\n\n_(Not yet analyzed.)_\n", encoding="utf-8")
    return root


def load_project_memory_summary(workspace: Path, max_chars: int = 6000) -> str:
    root = project_memory_root(workspace)
    if not root.is_dir():
        return ""
    parts: list[str] = []
    for name in FILES:
        fp = root / name
        if not fp.is_file():
            continue
        text = fp.read_text(encoding="utf-8", errors="replace").strip()
        if text and "Not yet analyzed" not in text:
            parts.append(f"## {name}\n{text}")
    body = "\n\n".join(parts)
    if len(body) > max_chars:
        body = body[:max_chars] + "\n… (truncated)"
    return body


def list_memory_files(workspace: Path) -> list[str]:
    root = project_memory_root(workspace)
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.glob("*.md"))
