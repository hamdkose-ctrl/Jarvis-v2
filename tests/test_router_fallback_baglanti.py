"""Yonlendirici denemesi bittiginde yedek gecis kaydi da guncellenir (T131)."""
import re
import unittest
from pathlib import Path


class YedekKaydiBaglantisi(unittest.TestCase):
    def setUp(self):
        self.kaynak = Path("modules/smart_router.py").read_text(encoding="utf-8")
    
    def test_basarili_denemede_model_kaydedilir(self):
        self.assertIn("_remember_route_model(spec)", self.kaynak)
    
    def test_yardimci_is_parcaciginda_yedege_yazar(self):
        blok = self.kaynak.split("def _remember_route_model(")[1].split("\ndef ")[0]
        self.assertIn("_remember_fallback", blok)
        self.assertIn("model_names(owner)", blok)
        self.assertIn("except (ValueError, TypeError)", blok)
    
    def test_kayit_basaridan_sonra_tek_kez_yapilir(self):
        cagri = len(re.findall(r"_remember_route_model\(spec\)\n", self.kaynak))
        self.assertEqual(cagri, 1)


if __name__ == "__main__":
    unittest.main()
