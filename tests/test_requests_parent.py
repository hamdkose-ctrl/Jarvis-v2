"""Alt istek ana tura bagli kaydedilir (Faz 5 · 594 parent/child trace)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import requests_state


class EbeveynKaydi(unittest.TestCase):

    USER = "p1"
    RIDS = ("ust-a", "alt-a", "ust-b", "alt-b", "ust-c", "alt-c")

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.journal = self.dir / "requests.json"
        self.patches = [patch.object(requests_state, "_journal", self.journal)]
        for p in self.patches:
            p.start()
        self.addCleanup(self._temizle)

    def _temizle(self):
        for rid in self.RIDS:
            requests_state.cancel(self.USER, rid)
        for p in reversed(self.patches):
            p.stop()

    def test_arka_plan_istegi_ebeveyni_kaydeder(self):
        self.assertTrue(requests_state.register(self.USER, "ust-a"))
        with requests_state.activate(self.USER, "ust-a", complete=False):
            self.assertTrue(requests_state.register_background(self.USER, "alt-a"))
        self.assertEqual(requests_state.parent_of(self.USER, "alt-a"), "ust-a")

    def test_acik_ebeveyn_verilebilir(self):
        requests_state.register(self.USER, "ust-b")
        requests_state.register_background(self.USER, "alt-b", parent="ust-b")
        self.assertEqual(requests_state.parent_of(self.USER, "alt-b"), "ust-b")

    def test_bilinmeyen_istek_ebeveynsiz(self):
        self.assertIsNone(requests_state.parent_of(self.USER, "yok"))
        self.assertIsNone(requests_state.parent_of(self.USER, ""))

    def test_ebeveyn_kalici_kayda_yazilir(self):
        requests_state.register(self.USER, "ust-c")
        requests_state.register_background(self.USER, "alt-c", parent="ust-c")
        rows = json.loads(self.journal.read_text(encoding="utf-8"))
        alt = [r for r in rows if r["rid"] == "alt-c"][0]
        self.assertEqual(alt.get("parent"), "ust-c")


if __name__ == "__main__":
    unittest.main()
