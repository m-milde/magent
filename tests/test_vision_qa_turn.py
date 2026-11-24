# Copyright (c) 2026 M.Milde <m.milde@gmail.com>

from __future__ import annotations

import unittest

from core.intent_signals import user_read_only_intent, user_vision_qa_intent


class VisionQaTurnTests(unittest.TestCase):
    def test_describe_image_not_project_read(self) -> None:
        msg = "[screenshot x.png] describe the image"
        self.assertTrue(user_vision_qa_intent(msg, vision_summary_in_message=True))
        self.assertFalse(user_read_only_intent(msg))

    def test_read_project_still_read_only(self) -> None:
        self.assertTrue(user_read_only_intent("read the project"))
        self.assertFalse(user_vision_qa_intent("read the project"))

    def test_screenshot_fix_is_not_vision_qa_only(self) -> None:
        msg = "[screenshot x.png] the accordion body is still visible when collapsed fix it"
        self.assertFalse(
            user_vision_qa_intent(msg, vision_summary_in_message=True),
        )


if __name__ == "__main__":
    unittest.main()