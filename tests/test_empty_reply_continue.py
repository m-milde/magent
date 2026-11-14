from __future__ import annotations

import unittest

from core.execution_loop import empty_reply_should_auto_continue


class EmptyReplyContinueTests(unittest.TestCase):
    def test_after_tool_step(self) -> None:
        self.assertTrue(
            empty_reply_should_auto_continue(
                iteration=2, user_text="hello", ask_mode=False
            )
        )

    def test_fix_intent_first_step(self) -> None:
        self.assertTrue(
            empty_reply_should_auto_continue(
                iteration=1, user_text="fix the theme toggle bug", ask_mode=False
            )
        )

    def test_ask_mode_off(self) -> None:
        self.assertFalse(
            empty_reply_should_auto_continue(
                iteration=3, user_text="fix it", ask_mode=True
            )
        )

    def test_casual_first_turn_off(self) -> None:
        self.assertFalse(
            empty_reply_should_auto_continue(
                iteration=1, user_text="what does this repo do?", ask_mode=False
            )
        )


if __name__ == "__main__":
    unittest.main()