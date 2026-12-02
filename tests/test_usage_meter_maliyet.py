"""Kota özetinde maliyet satırı yalnız fiyat defteri doluyken görünür (Faz 5 · 603)."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from modules import price_book, usage_meter


class MaliyetSatiri(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.patch_dir = patch.object(usage_meter, "_dir", return_value=self.dir)
        self.patch_dir.start()
        self.patch_price = patch.object(price_book, "_path", return_value=self.dir / "fiyat.json")
        self.patch_price.start()
        self.addCleanup(self.patch_price.stop)
        self.addCleanup(self.patch_dir.stop)
        self.gun = datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d")

    def _satir_yaz(self):
        row = {
            "t": datetime.now(timezone(timedelta(hours=3))).isoformat(timespec="seconds"),
            "p": "gemini", "m": "flash", "s": "test", "i": 10, "o": 5, "r": "ok",
            "usage": {"input_tokens": 1_000_000, "output_tokens": 0},
        }
        (self.dir / "alice.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    def test_fiyat_tanimliysa_maliyet_gorunur(self):
        self._satir_yaz()
        (self.dir / "fiyat.json").write_text(json.dumps({"gemini/flash": {"in": 3500, "out": 10500}}), encoding="utf-8")
        metin = usage_meter.summary("alice", self.gun)
        self.assertIn("Maliyet (tahmini):", metin)
        self.assertIn("0,00 $", metin.replace("<0,01 $", "0,00 $"))

    def test_fiyat_yoksa_satir_yok(self):
        self._satir_yaz()
        self.assertNotIn("Maliyet", usage_meter.summary("alice", self.gun))


if __name__ == "__main__":
    unittest.main()
