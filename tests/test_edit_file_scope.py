# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import unittest

from core.edit_file_scope import (
    parse_user_edit_file_scope,
    path_allowed_by_edit_scope,
    user_css_only_scope,
)


class EditFileScopeTests(unittest.TestCase):
    def test_css_only_phrase(self) -> None:
        scope = parse_user_edit_file_scope("Work only on css files — fix cards")
        self.assertTrue(scope.active)
        self.assertIn(".css", scope.allowed_suffixes)
        self.assertTrue(path_allowed_by_edit_scope("styles.css", scope))
        self.assertFalse(path_allowed_by_edit_scope("index.html", scope))
        self.assertTrue(user_css_only_scope("Work only on css files — fix cards"))

    def test_js_only(self) -> None:
        scope = parse_user_edit_file_scope("fix toggle — js only")
        self.assertTrue(scope.active)
        self.assertTrue(path_allowed_by_edit_scope("scripts.js", scope))
        self.assertFalse(path_allowed_by_edit_scope("styles.css", scope))

    def test_named_file_only(self) -> None:
        scope = parse_user_edit_file_scope("only edit styles.css for dark theme")
        self.assertTrue(scope.active)
        self.assertIn("styles.css", {p.lower() for p in scope.allowed_paths})
        self.assertTrue(path_allowed_by_edit_scope("styles.css", scope))
        self.assertFalse(path_allowed_by_edit_scope("other.css", scope))

    def test_forbid_html(self) -> None:
        scope = parse_user_edit_file_scope("fix cards in styles.css — do not touch html")
        self.assertTrue(scope.active)
        self.assertFalse(path_allowed_by_edit_scope("index.html", scope))
        self.assertTrue(path_allowed_by_edit_scope("styles.css", scope))

    def test_no_scope_without_cue(self) -> None:
        scope = parse_user_edit_file_scope("fix contrast on cards in dark mode")
        self.assertFalse(scope.active)


if __name__ == "__main__":
    unittest.main()