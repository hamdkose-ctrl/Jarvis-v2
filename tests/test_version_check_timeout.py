"""T104: resmi güncelleme doğrulaması 600 sn'de kesiliyordu.

Canlı bulgu (1 Aralık 2026, 11:58): `~/.jarvis/guncelleme-testleri.log` şu satırla bitiyor:
"Sürüm kontrolleri tamamlanmadı: Command '... -m modules.validation' ... timed out after
600 seconds". Yani resmi sürüm güncellemesi, kendi belgelenmiş sınırı 3600 sn iken
(`modules.validation.python_timeout`) 600 sn'de kesiliyor ve hiçbir güncelleme uygulanmıyor.
"""
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from modules import release_workspace as workspace
from modules import validation


class VersionCheckTimeoutTest(unittest.TestCase):

    def test_dogrulama_kendi_sozlesme_sinirini_kullanir(self):
        kayit = {}

        def sahte(cmd, **kw):
            kayit.update(kw)
            kayit["cmd"] = cmd
            return subprocess.CompletedProcess(cmd, 0, "ok", "")

        with mock.patch.object(workspace.subprocess, "run", sahte):
            ok, log = workspace._version_checks(Path("/tmp/x"))
        self.assertTrue(ok)
        self.assertEqual(kayit["timeout"], validation.python_timeout())
        self.assertGreaterEqual(kayit["timeout"], 900)

    def test_zaman_asimi_dogrulanmadi_der(self):

        def sahte(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))

        with mock.patch.object(workspace.subprocess, "run", sahte):
            ok, log = workspace._version_checks(Path("/tmp/x"))
        self.assertFalse(ok)
        self.assertIn("tamamlanmadı", log)

    def test_env_ile_ayarlanabilir(self):
        with mock.patch.dict("os.environ", {"JARVIS_VALIDATION_TIMEOUT": "1234"}):
            self.assertEqual(validation.python_timeout(), 1234)


if __name__ == "__main__":
    unittest.main()
