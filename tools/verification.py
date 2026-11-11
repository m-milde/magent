# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import json
import py_compile
import subprocess
import tempfile
from pathlib import Path

from security.workspace_guard import resolve_in_workspace


def tool_verify_file(workspace: Path, path: str) -> dict:
    try:
        target = resolve_in_workspace(workspace, path)
    except PermissionError as e:
        return {"success": False, "error": str(e)}
    exists = target.exists()
    is_file = target.is_file()
    size = target.stat().st_size if exists and is_file else 0
    return {
        "success": True,
        "path": path,
        "exists": exists,
        "is_file": is_file,
        "size_bytes": size,
    }


def tool_validate_syntax(workspace: Path, path: str) -> dict:
    try:
        target = resolve_in_workspace(workspace, path)
    except PermissionError as e:
        return {"success": False, "error": str(e)}
    if not target.is_file():
        return {"success": False, "error": f"Not a file: {path}"}

    ext = target.suffix.lower()
    try:
        if ext == ".py":
            py_compile.compile(str(target), doraise=True)
            return {"success": True, "path": path, "language": "python", "valid": True}
        if ext == ".json":
            json.loads(target.read_text(encoding="utf-8"))
            return {"success": True, "path": path, "language": "json", "valid": True}
        if ext in (".js", ".mjs", ".cjs"):
            completed = subprocess.run(
                ["node", "--check", str(target)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if completed.returncode != 0:
                return {
                    "success": True,
                    "path": path,
                    "language": "javascript",
                    "valid": False,
                    "error": (completed.stderr or completed.stdout or "syntax error")[:2000],
                }
            return {"success": True, "path": path, "language": "javascript", "valid": True}
    except py_compile.PyCompileError as e:
        return {"success": True, "path": path, "language": "python", "valid": False, "error": str(e)}
    except json.JSONDecodeError as e:
        return {"success": True, "path": path, "language": "json", "valid": False, "error": str(e)}
    except FileNotFoundError:
        return {"success": False, "error": "Node.js not found (needed for .js validation)."}
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Validation timed out."}
    except OSError as e:
        return {"success": False, "error": str(e)}

    return {
        "success": True,
        "path": path,
        "valid": None,
        "note": f"No built-in validator for {ext}; use run_terminal if needed.",
    }
