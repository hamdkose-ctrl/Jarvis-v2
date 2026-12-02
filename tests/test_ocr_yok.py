"""OCR bileşeni yokken Jarvis bunu arıza değil eksik yetenek olarak söyler (T100)."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import engine_intents, pc_vision

KOK = Path(__file__).resolve().parents[1]


class OcrYok(unittest.TestCase):
    def test_winsdk_yoksa_hazir_false_ve_hata_kaydi_yok(self):
        with patch.dict(sys.modules, {"winsdk": None}), \
             patch.object(pc_vision, "_record_failure") as kayit:
            self.assertFalse(pc_vision.available())
        self.assertFalse(kayit.called)

    def test_winsdk_yoksa_ekran_okuma_bos_ve_sessiz(self):
        with patch.dict(sys.modules, {"winsdk": None}), \
             patch.object(pc_vision, "_record_failure") as kayit:
            self.assertEqual(pc_vision.read_screen(), [])
        self.assertFalse(kayit.called)

    def test_ocr_yoksa_yanit_yeteneksizligi_soyler(self):
        with patch.object(pc_vision, "available", return_value=False), \
             patch.object(pc_vision, "read_screen") as oku:
            yanit = engine_intents.dispatch(None, "screen_read_text", {}, "", "")
        self.assertIn("OCR", yanit)
        self.assertFalse(oku.called)

    def test_ocr_varsa_ekrandaki_metni_doner(self):
        with patch.object(pc_vision, "available", return_value=True), \
             patch.object(pc_vision, "read_screen", return_value=[{"text": "Merhaba"}]), \
             patch.object(pc_vision, "_record_failure") as kayit:
            yanit = engine_intents.dispatch(None, "screen_read_text", {}, "", "")
        self.assertIn("Merhaba", yanit)
        self.assertFalse(kayit.called)

    def test_bundle_ocr_bagimliligini_python_surumune_bagli_beyan_eder(self):
        from packaging.requirements import Requirement
        satir = next(s for s in (KOK / "requirements-bundle.txt").read_text(encoding="utf-8").splitlines()
                     if s.startswith("winsdk"))
        marker = Requirement(satir).marker
        self.assertTrue(marker.evaluate({"sys_platform": "win32", "python_version": "3.12"}))
        self.assertFalse(marker.evaluate({"sys_platform": "win32", "python_version": "3.13"}))
        self.assertFalse(marker.evaluate({"sys_platform": "linux", "python_version": "3.12"}))


    def test_winsdk_ilk_cagrida_ice_aktarilir(self):
        import importlib.util
        if importlib.util.find_spec("winsdk") is None:
            self.skipTest("winsdk bu ortamda kurulu değil")
        with patch.dict(sys.modules):
            sys.modules.pop("winsdk", None)
            self.assertFalse(pc_vision._winsdk_missing())


if __name__ == "__main__":
    unittest.main()
