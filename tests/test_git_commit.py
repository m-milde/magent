# Copyright (c) 2026 M.Milde <m.milde@gmail.com>

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from config import PermissionMode
from tools.git import tool_git_commit


class GitCommitTests(unittest.TestCase):
    def test_skips_protected_env(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            subprocess.run(["git", "init"], cwd=ws, capture_output=True, check=True)
            (ws / ".env").write_text("SECRET=1\n", encoding="utf-8")
            subprocess.run(
                ["git", "config", "user.email", "t@example.com"],
                cwd=ws,
                check=True,
            )
            subprocess.run(
                ["git", "config", "user.name", "t"],
                cwd=ws,
                check=True,
            )
            r = tool_git_commit(ws, "test", PermissionMode.EDIT)
            self.assertFalse(r["success"])
            self.assertIn("protected", r["error"].lower())
            status = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=ws,
                capture_output=True,
                text=True,
            )
            self.assertIn(".env", status.stdout or "")


if __name__ == "__main__":
    unittest.main()