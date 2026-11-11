# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

"""Image attachments for vision / VLM models (LM Studio OpenAI-compatible API)."""

from __future__ import annotations

import base64
import mimetypes
import subprocess
import uuid
from pathlib import Path
from typing import Any

MAX_IMAGE_BYTES = 4 * 1024 * 1024
_ALLOWED_SUFFIX = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


def model_supports_vision(model_id: str, *, kind: str | None = None, capabilities: list[str] | None = None) -> bool:
    if kind and kind.lower() in ("vlm", "vision", "multimodal"):
        return True
    if capabilities and any("vision" in c.lower() or "image" in c.lower() for c in capabilities):
        return True
    low = model_id.lower()
    return any(tag in low for tag in ("gemma", "llava", "vision", "vl-", "qwen2-vl", "qwen3"))


def attachments_dir(workspace: Path) -> Path:
    d = workspace.resolve() / ".local-agent" / "attachments"
    d.mkdir(parents=True, exist_ok=True)
    return d


def import_image_file(workspace: Path, source: Path) -> tuple[Path | None, str | None]:
    """Copy an image into the workspace attachments folder. Returns (path, error)."""
    src = source.expanduser().resolve()
    if not src.is_file():
        return None, f"Not a file: {source}"
    if src.suffix.lower() not in _ALLOWED_SUFFIX:
        return None, f"Unsupported image type (use: {', '.join(sorted(_ALLOWED_SUFFIX))})"
    size = src.stat().st_size
    if size > MAX_IMAGE_BYTES:
        return None, f"Image too large ({size} bytes; max {MAX_IMAGE_BYTES})."
    dest_name = f"{uuid.uuid4().hex[:10]}{src.suffix.lower()}"
    dest = attachments_dir(workspace) / dest_name
    dest.write_bytes(src.read_bytes())
    return dest, None


def save_clipboard_image_windows(workspace: Path) -> tuple[Path | None, str | None]:
    """Save current Windows clipboard image to workspace attachments (no extra deps)."""
    dest = attachments_dir(workspace) / f"clipboard_{uuid.uuid4().hex[:10]}.png"
    path_literal = str(dest).replace("\\", "\\\\")
    ps = f"""
Add-Type -AssemblyName System.Windows.Forms
$img = [System.Windows.Forms.Clipboard]::GetImage()
if ($null -eq $img) {{ exit 2 }}
$img.Save('{path_literal}', [System.Drawing.Imaging.ImageFormat]::Png)
exit 0
"""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    if proc.returncode == 2:
        return None, "Clipboard has no image. Copy a screenshot first (Win+Shift+S), then use /attach clipboard."
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip() or f"exit {proc.returncode}"
        return None, f"Could not read clipboard image: {err}"
    if not dest.is_file():
        return None, "Clipboard save failed."
    if dest.stat().st_size > MAX_IMAGE_BYTES:
        dest.unlink(missing_ok=True)
        return None, "Clipboard image too large."
    return dest, None


def _data_url(image_path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(image_path))
    if not mime or not mime.startswith("image/"):
        mime = "image/png"
    raw = image_path.read_bytes()
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds size limit.")
    b64 = base64.standard_b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def build_user_content(text: str, image_paths: list[Path]) -> str | list[dict[str, Any]]:
    if not image_paths:
        return text
    parts: list[dict[str, Any]] = [{"type": "text", "text": text or "(see attached image)"}]
    for img in image_paths:
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": _data_url(img.resolve())},
            }
        )
    return parts
