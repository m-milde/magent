# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.intent_signals import user_scoped_edit_turn, user_web_repair_turn


class WebRepairIntentTests(unittest.TestCase):
    def test_fix_scripts_js(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "index.html").write_text("<html></html>", encoding="utf-8")
            self.assertTrue(user_web_repair_turn("fix the theme toggle in scripts.js", ws))
            self.assertFalse(user_scoped_edit_turn("fix the theme toggle in scripts.js", ws))

    def test_not_smoke_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "index.html").write_text("<html></html>", encoding="utf-8")
            self.assertFalse(
                user_web_repair_turn("fix contrast and run smoke on h1", ws)
            )

    def test_add_section_not_repair(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            self.assertFalse(user_web_repair_turn("add a hero section", ws))


if __name__ == "__main__":
    unittest.main()