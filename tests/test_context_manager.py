# Copyright (c) 2026 M.Milde <m.milde@gmail.com>

from __future__ import annotations

import unittest

from core.context_manager import estimate_message_chars, trim_context


class ContextManagerTests(unittest.TestCase):
    def test_keeps_system_and_recent(self) -> None:
        messages = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "u1"},
            {"role": "assistant", "content": "a1"},
            {"role": "tool", "content": "t1" * 5000},
            {"role": "user", "content": "u2"},
        ]
        out = trim_context(messages, max_chars=2000)
        self.assertEqual(out[0]["role"], "system")
        self.assertTrue(any(m.get("content") == "u2" for m in out))

    def test_shrinks_tool_before_drop(self) -> None:
        big = "x" * 50_000
        messages = [
            {"role": "system", "content": "s"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}]},
            {"role": "tool", "content": big},
            {"role": "user", "content": "latest"},
        ]
        before = estimate_message_chars(messages)
        out = trim_context(messages, max_chars=8000)
        after = estimate_message_chars(out)
        self.assertLess(after, before)
        self.assertIn("latest", out[-1]["content"])

    def test_tool_pair_removed_together_when_needed(self) -> None:
        messages = [
            {"role": "system", "content": "s"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}}]},
            {"role": "tool", "content": "old"},
            {"role": "user", "content": "keep"},
        ]
        out = trim_context(messages, max_chars=80)
        self.assertEqual(out[-1]["content"], "keep")


if __name__ == "__main__":
    unittest.main()