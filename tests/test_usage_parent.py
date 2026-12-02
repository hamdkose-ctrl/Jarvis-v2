"""Kota satiri alt istegin ebeveyn kimligini tasir (Faz 5 · 594)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import requests_state, usage_meter


class KullaniciSatiri(unittest.TestCase):

    USER = "p2"

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.journal = self.dir / "requests.json"
        self.patch_dir = patch.object(usage_meter, "_dir", return_value=self.dir)
        self.patch_dir.start()
        self.patch_journal = patch.object(requests_state, "_journal", self.journal)
        self.patch_journal.start()
        self.addCleanup(self.patch_journal.stop)
        self.addCleanup(self.patch_dir.stop)
        self.addCleanup(lambda: [requests_state.cancel(self.USER, r) for r in ("ust-2", "alt-3")])

    def _satirlar(self):
        path = self.dir / (self.USER + ".jsonl")
        return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines() if s.strip()]

    def test_alt_istegin_satirinda_parent_var(self):
        requests_state.register(self.USER, "ust-2")
        requests_state.register_background(self.USER, "alt-3", parent="ust-2")
        with usage_meter.capture_attempt(self.USER, "alt-3", "deneme-1"):
            usage_meter.record("gemini", "flash", 10, 5, owner=self.USER)
        row = self._satirlar()[-1]
        self.assertEqual(row.get("parent"), "ust-2")

    def test_ebeveynsiz_satirda_alan_yok(self):
        with usage_meter.capture_attempt(self.USER, "tek-1", "deneme-2"):
            usage_meter.record("gemini", "flash", 10, 5, owner=self.USER)
        self.assertNotIn("parent", self._satirlar()[-1])


if __name__ == "__main__":
    unittest.main()
