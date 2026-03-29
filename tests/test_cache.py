from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from amentum_cli.cache import CacheStore


class CacheStoreTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = CacheStore(Path(temp_dir))
            key = store.key_for("GET", "https://example.com/thing", {"b": 2, "a": 1})
            store.set(key, {"payload": {"ok": True}})
            self.assertEqual(store.get(key), {"payload": {"ok": True}})

    def test_clear_removes_entries(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = CacheStore(Path(temp_dir))
            key = store.key_for("GET", "https://example.com/thing", {})
            store.set(key, {"payload": {"ok": True}})
            self.assertEqual(store.clear(), 1)
            self.assertIsNone(store.get(key))
