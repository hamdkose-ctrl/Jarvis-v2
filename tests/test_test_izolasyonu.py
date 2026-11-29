"""Test koşusu kullanıcının gerçek veri klasörüne yazmamalı (T71)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

import config

_EV = Path.home() / ".jarvis"


def _calistir(kod: str) -> str:
    kok = Path(__file__).resolve().parents[1]
    ortam = {k: v for k, v in os.environ.items() if k != "JARVIS_DATA_DIR"}
    ortam["PYTHONPATH"] = str(kok)
    sonuc = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", kod],
        cwd=kok, capture_output=True, text=True, timeout=180, env=ortam,
    )
    if sonuc.returncode != 0:
        raise AssertionError(sonuc.stdout[-500:] + sonuc.stderr[-800:])
    return sonuc.stdout.strip().splitlines()[-1]


class TestIzolasyonu(unittest.TestCase):
    def test_veri_dizini_kullanici_profilinde_degil(self):
        self.assertNotIn(_EV, Path(config.DATA_DIR).parents)
        self.assertNotEqual(Path(config.DATA_DIR), _EV)

    def test_unittest_kesfi_gecici_dizine_yerlesir(self):
        # Belgelenen koşu: `unittest discover -s tests`; `-t` yok, paket yüklenmez.
        cikti = _calistir(
            "import unittest; "
            "unittest.defaultTestLoader.discover('tests', pattern='test_awareness_hafiza.py'); "
            "import config; print(config.DATA_DIR)"
        )
        self.assertNotIn(str(_EV), cikti)
        self.assertIn("jarvis-test-data-", cikti)

    def test_urun_sureci_gercek_dizini_kullanir(self):
        # Üretim/yordam süreçleri `unittest` içe aktarmaz; yolları değişmemeli.
        cikti = _calistir("import config; print(config.DATA_DIR)")
        self.assertEqual(Path(cikti), _EV)


if __name__ == "__main__":
    unittest.main()
