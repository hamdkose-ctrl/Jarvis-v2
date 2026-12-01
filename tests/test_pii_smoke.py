"""PII smoke testi: kullanıcı metni ölçüm dosyalarına ve tanı günlüğüne sızmıyor (Faz 5).

Ölçüm yazıcılarının genel API'lerine (tur kaydı, kota kaydı, tanı kaydı) gerçek PII
şekilleri taşıyan tek bir işaret metni verilir; sonra diske yazılan her bayt taranır.
Kaynak metin yalnız bu testte yaşar; hiçbir yazıcı onu olduğu gibi saklamamalıdır.
"""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from modules import diagnostics, turn_metrics, usage_meter

MARKER = "Ahmet 12345678901 IBAN TR33 0006 1005 1978 6457 8413 26 mail a@example.com tel 0532 123 45 67"
SHAPES = ("12345678901", "0006 1005", "a@example.com", "0532 123 45 67", "TR33")


class PiiSmokeTest(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "tur").mkdir()
        (self.root / "kota").mkdir()
        self.owner = "pii-owner"
        for module, name in ((turn_metrics, "tur"), (usage_meter, "kota")):
            patcher = patch.object(module, "_dir", return_value=self.root / name)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(usage_meter, "_owner", return_value=self.owner)
        patcher.start()
        self.addCleanup(patcher.stop)
        turn_metrics._STARTS.clear()
        turn_metrics._ACTS.clear()

    def written(self) -> str:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace")
                         for path in self.root.rglob("*") if path.is_file())

    def test_metrik_dosyalarinda_pii_sekli_yok(self):
        turn_metrics.start("rid-pii", self.owner, MARKER)
        turn_metrics.note_action("rid-pii", "system_control")
        turn_metrics.finish("rid-pii", "hata", note=MARKER)
        usage_meter.record("gemini", "gemini-pro", 10, 5, source=MARKER, owner=self.owner)
        text = self.written()
        self.assertIn("rid-pii", text)
        for shape in SHAPES:
            self.assertNotIn(shape, text, "PII diske yazildi: " + shape)

    def test_tani_nedeni_pii_yazmaz(self):
        with self.assertLogs("jarvis", level="ERROR") as logs:
            try:
                raise ValueError(MARKER)
            except ValueError:
                diagnostics.record_failure("tests/pii_smoke.py:test")
        output = "\n".join(logs.output)
        self.assertIn("neden:", output)
        self.assertIn("gizlendi", output)
        for shape in SHAPES:
            self.assertNotIn(shape, output, "PII gunluge yazildi: " + shape)


if __name__ == "__main__":
    unittest.main()
