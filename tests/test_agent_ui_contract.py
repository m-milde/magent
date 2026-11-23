# Copyright (c) 2026 M.Milde <m.milde@gmail.com>

from __future__ import annotations

import inspect
import unittest

from interface.terminal_ui import AgentUI
from interface.textual_ui import TextualAgentUI


class AgentUiContractTests(unittest.TestCase):
    def test_llm_wait_start_accepts_context_estimate(self) -> None:
        for cls in (AgentUI, TextualAgentUI):
            sig = inspect.signature(cls.llm_wait_start)
            params = sig.parameters
            self.assertIn("context_tokens_est", params)


if __name__ == "__main__":
  unittest.main()