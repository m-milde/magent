from __future__ import annotations

import unittest

from core.llm_stream_stats import (
    SessionTokenTotals,
    StreamProgress,
    apply_usage,
    format_token_count,
    progress_status_suffix,
)


class LlmStreamStatsTests(unittest.TestCase):
    def test_format_token_count(self) -> None:
        self.assertEqual(format_token_count(42), "42")
        self.assertEqual(format_token_count(2400), "2.4k")

    def test_progress_suffix_with_usage(self) -> None:
        p = StreamProgress(
            completion_tokens=120,
            elapsed_sec=6.0,
            tokens_per_sec=20.0,
        )
        s = progress_status_suffix(p)
        self.assertIn("120 out", s)
        self.assertIn("tok/s", s)

    def test_session_totals_add(self) -> None:
        t = SessionTokenTotals()
        p = StreamProgress(prompt_tokens=100, completion_tokens=40)
        t.add(p)
        self.assertEqual(t.prompt_in, 100)
        self.assertEqual(t.completion_out, 40)
        self.assertEqual(t.llm_calls, 1)

    def test_apply_usage_object(self) -> None:
        class U:
            prompt_tokens = 1000
            completion_tokens = 50
            total_tokens = 1050

        p = StreamProgress()
        apply_usage(p, U())
        self.assertEqual(p.prompt_tokens, 1000)
        self.assertEqual(p.completion_tokens, 50)


if __name__ == "__main__":
    unittest.main()