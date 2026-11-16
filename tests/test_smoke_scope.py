from __future__ import annotations

import unittest

from core.turn_integrity import smoke_should_auto_retry
from tools.builtin_web_smoke import format_smoke_user_choice_prompt
from tools.project_verify import VerifyGateReport


class SmokeScopeTests(unittest.TestCase):
    def test_footer_add_no_auto_retry(self) -> None:
        self.assertFalse(smoke_should_auto_retry("add a footer to the test page"))

    def test_contrast_request_retries(self) -> None:
        self.assertTrue(smoke_should_auto_retry("fix contrast on the cards"))

    def test_fix_intent_retries(self) -> None:
        self.assertTrue(smoke_should_auto_retry("repair the broken theme toggle"))

    def test_choice_prompt_mentions_allow_deny(self) -> None:
        report = VerifyGateReport(config_path=None, title="web smoke")
        report.failures.append({"name": "contrast", "error": "card text low contrast"})
        text = format_smoke_user_choice_prompt(report)
        self.assertIn("Allow", text)
        self.assertIn("Deny", text)


if __name__ == "__main__":
    unittest.main()