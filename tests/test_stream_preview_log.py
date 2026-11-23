# Copyright (c) 2026 M.Milde <m.milde@gmail.com>

from __future__ import annotations

import time
import unittest
from unittest.mock import MagicMock

from interface.textual_ui import TextualAgentUI


class StreamPreviewLogTests(unittest.TestCase):
    def test_logs_first_preview_immediately(self) -> None:
        app = MagicMock()
        ui = TextualAgentUI(app)
        ui._activity_line = MagicMock()
        ui._maybe_log_stream_preview("hello world", "hello world")
        ui._activity_line.assert_called_once()
        self.assertIn("hello world", ui._activity_line.call_args[0][0])

    def test_throttles_unchanged_hint(self) -> None:
        app = MagicMock()
        ui = TextualAgentUI(app)
        ui._activity_line = MagicMock()
        ui._last_logged_hint = "same"
        ui._maybe_log_stream_preview("same", "same text")
        ui._activity_line.assert_not_called()

    def test_throttles_by_interval(self) -> None:
        app = MagicMock()
        ui = TextualAgentUI(app)
        ui._activity_line = MagicMock()
        ui._maybe_log_stream_preview("a", "text a")
        ui._activity_line.reset_mock()
        ui._maybe_log_stream_preview("ab", "text ab")
        ui._activity_line.assert_not_called()
        ui._last_model_output_log_at = time.monotonic() - 5.0
        ui._maybe_log_stream_preview("abc", "text abc")
        ui._activity_line.assert_called_once()


if __name__ == "__main__":
    unittest.main()