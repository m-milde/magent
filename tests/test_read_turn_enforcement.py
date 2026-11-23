# Copyright (c) 2026 M.Milde <m.milde@gmail.com>

from __future__ import annotations

import unittest

from core import intent_signals
from core.intent_signals import turn_scope_user_suffix, user_task_excludes_theme_work
from core.conversation import augment_user_text_for_read_turn
from core.tool_registry import EXPLORE_READ_TOOL_NAMES, openai_tool_schemas


class ReadTurnEnforcementTests(unittest.TestCase):
    def test_read_project_phrases(self) -> None:
        for msg in (
            "read the project",
            "read the project again",
            "read the simple test project",
            "go through the project and summarize",
        ):
            with self.subTest(msg=msg):
                self.assertTrue(
                    intent_signals.user_read_only_intent(msg),
                    msg,
                )

    def test_fix_request_not_read_only(self) -> None:
        self.assertFalse(
            intent_signals.user_read_only_intent(
                "read the project and fix the contrast on h1"
            )
        )

    def test_augment_appends_suffix_once(self) -> None:
        base = "read the project"
        once = augment_user_text_for_read_turn(base)
        self.assertIn("read-only turn", once)
        self.assertEqual(augment_user_text_for_read_turn(once), once)

    def test_explore_tools_omit_smoke_by_default(self) -> None:
        names = {
            s["function"]["name"]
            for s in openai_tool_schemas(ask_only=True, include_web_smoke=False)
        }
        self.assertEqual(names, EXPLORE_READ_TOOL_NAMES)
        self.assertNotIn("run_web_smoke", names)

    def test_header_task_excludes_theme(self) -> None:
        self.assertTrue(user_task_excludes_theme_work("improve the test page header"))
        self.assertIn("Header/layout", turn_scope_user_suffix("improve the site header"))
        self.assertFalse(user_task_excludes_theme_work("fix theme toggle contrast"))

    def test_smoke_available_when_explicit_qa(self) -> None:
        names = {
            s["function"]["name"]
            for s in openai_tool_schemas(ask_only=True, include_web_smoke=True)
        }
        self.assertIn("run_web_smoke", names)


if __name__ == "__main__":
    unittest.main()