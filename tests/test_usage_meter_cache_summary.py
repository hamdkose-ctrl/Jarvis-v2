"""Kota özeti: sağlayıcının bildirdiği önbellek (cache) kullanımı görünür olmalı.

`response_usage` cached_tokens alanını topluyordu ama `summary` hiç yazmıyordu;
"cache hit ölçümü" bu yüzden ölçülemiyordu (Faz 5 envanteri: YOK).
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import usage_meter


class CacheSummaryTest(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        p = patch.object(usage_meter, "_dir", return_value=self.dir)
        p.start()
        self.addCleanup(p.stop)

    def _rows(self, rows, owner="alice"):
        (self.dir / (owner + ".jsonl")).write_text(
            "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    def test_onbellekten_okunan_token_ozetde_gorunur(self):
        self._rows([
            {"t": "2026-12-01T10:00:00+03:00", "p": "gemini", "m": "flash", "s": "a", "i": 10,
             "o": 5, "r": "ok", "usage": {"input_tokens": 1000, "cached_tokens": 800}},
            {"t": "2026-12-01T10:01:00+03:00", "p": "gemini", "m": "flash", "s": "a", "i": 10,
             "o": 5, "r": "ok", "usage": {"input_tokens": 1000, "cached_tokens": 200}},
            {"t": "2026-12-01T10:02:00+03:00", "p": "gemini", "m": "flash", "s": "a", "i": 10,
             "o": 5, "r": "ok", "usage": {"input_tokens": 500}},
        ])
        text = usage_meter.summary("alice", "2026-12-01")
        self.assertIn("Önbellek", text)
        self.assertIn("2 çağrı", text)
        self.assertIn("1.000", text)
        self.assertIn("%40", text)          # 1000 / 2500 bildirilen giriş

    def test_onbellek_bildirilmediyse_satir_yok(self):
        self._rows([
            {"t": "2026-12-01T10:00:00+03:00", "p": "groq", "m": "llama", "s": "a", "i": 10,
             "o": 5, "r": "ok", "ti": 100, "to": 20},
        ])
        text = usage_meter.summary("alice", "2026-12-01")
        self.assertNotIn("Önbellek", text)

    def test_sifir_ve_none_onbellek_sayilmaz(self):
        self._rows([
            {"t": "2026-12-01T10:00:00+03:00", "p": "gemini", "m": "flash", "s": "a", "i": 10,
             "o": 5, "r": "ok", "usage": {"input_tokens": 100, "cached_tokens": 0}},
            {"t": "2026-12-01T10:01:00+03:00", "p": "gemini", "m": "flash", "s": "a", "i": 10,
             "o": 5, "r": "ok", "usage": {"input_tokens": 100, "cached_tokens": None}},
        ])
        self.assertNotIn("Önbellek", usage_meter.summary("alice", "2026-12-01"))


if __name__ == "__main__":
    unittest.main()
