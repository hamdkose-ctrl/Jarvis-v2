"""Fiyat defteri: yalnız kullanıcının yazdığı fiyatla maliyet tahmini (Faz 5 · 603)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import price_book


class FiyatDefteri(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "fiyat.json"
        self.patch = patch.object(price_book, "_path", return_value=self.path)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def _yaz(self, data):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def test_gecerli_fiyat_okunur(self):
        self._yaz({"gemini/flash": {"in": 3500, "out": 10500}})
        self.assertEqual(price_book.load(), {"gemini/flash": {"in": 3500, "out": 10500}})

    def test_dosya_yoksa_bos(self):
        self.assertEqual(price_book.load(), {})
        self.assertIsNone(price_book.cost_line([]))

    def test_bozuk_kayitlar_atilir(self):
        self._yaz({
            "gemini/flash": {"in": 3500, "out": 10500},
            "tam-anahtar-yok": {"in": 1, "out": 1},
            "groq/a": {"in": -1, "out": 5},
            "groq/b": {"in": True, "out": 5},
            "groq/c": {"in": 5},
            "groq/d": {"in": 5, "out": 5, "ek": 1},
            "groq/e": {"in": "5", "out": 5},
        })
        self.assertEqual(set(price_book.load()), {"gemini/flash"})

    def test_bilinen_fiyatla_maliyet(self):
        rows = [{"p": "gemini", "m": "flash", "usage": {"input_tokens": 1_000_000, "output_tokens": 1_000_000}}]
        self.assertEqual(price_book.estimate(rows, {"gemini/flash": {"in": 3500, "out": 10500}}), (14_000, 1, 0))

    def test_fiyatsiz_satir_sayilir_token_yoksa_sayilmaz(self):
        rows = [
            {"p": "gemini", "m": "flash", "usage": {"input_tokens": 10}},
            {"p": "bilinmeyen", "m": "x", "usage": {"input_tokens": 10}},
            {"p": "bilinmeyen", "m": "y"},
        ]
        total, priced, unpriced = price_book.estimate(rows, {"gemini/flash": {"in": 3500, "out": 0}})
        self.assertEqual((priced, unpriced), (1, 1))
        self.assertEqual(total, 0)

    def test_fiyat_yoksa_satir_uyarir(self):
        rows = [{"p": "gemini", "m": "flash", "usage": {"input_tokens": 10}}]
        line = price_book.cost_line(rows, {"baska/model": {"in": 1, "out": 1}})
        self.assertIn("fiyat yok", line)

    def test_kucuk_tutar_sifir_gostermez(self):
        rows = [{"p": "gemini", "m": "flash", "usage": {"input_tokens": 1000}}]
        line = price_book.cost_line(rows, {"gemini/flash": {"in": 3500, "out": 0}})
        self.assertIn("<0,01 $", line)

    def test_kismi_fiyatsizlik_yazilir(self):
        rows = [
            {"p": "gemini", "m": "flash", "usage": {"input_tokens": 1_000_000}},
            {"p": "x", "m": "y", "usage": {"input_tokens": 5}},
        ]
        line = price_book.cost_line(rows, {"gemini/flash": {"in": 2_000_000, "out": 0}})
        self.assertIn("1 çağrı fiyatsız", line)


if __name__ == "__main__":
    unittest.main()
