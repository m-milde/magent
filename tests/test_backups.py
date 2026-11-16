# Copyright (c) 2026 M.Milde <m.milde@gmail.com>

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from security.backups import BackupStore


class BackupStoreTests(unittest.TestCase):
    def test_persist_and_reload_changes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            f = ws / "f.txt"
            f.write_text("v1", encoding="utf-8")
            store = BackupStore(ws)
            store.backup_before_write(f, "f.txt", "write_file")
            f.write_text("v2", encoding="utf-8")
            self.assertEqual(len(store.changes), 1)
            store2 = BackupStore(ws)
            self.assertEqual(len(store2.changes), 1)
            rb = store2.rollback("f.txt")
            self.assertTrue(rb["success"])
            self.assertEqual(f.read_text(encoding="utf-8"), "v1")


if __name__ == "__main__":
    unittest.main()