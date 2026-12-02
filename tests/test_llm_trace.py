"""LLM izi: sağlayıcı çağrısının modeli, süresi, sonucu (Faz 5).

Kota satırı sağlayıcıyı, modeli ve sonucu yazıyordu; **süre** yazmıyordu. Bu yüzden
"hangi model ne kadar yavaş" sorusu cevapsızdı ve tur süresi ile model süresi
karışıyordu.
"""
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from modules import usage_meter

TR = timezone(timedelta(hours=3))


def bugun():
    return datetime.now(TR).date().isoformat()


class LlmTraceTest(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "kota").mkdir()
        self.owner = "iz-owner"
        for item in (patch.object(usage_meter, "_dir", return_value=self.root / "kota"),
                     patch.object(usage_meter, "_owner", return_value=self.owner)):
            item.start()
            self.addCleanup(item.stop)

    def kota(self, provider="gemini", model="gemini-3", result="ok", ms=None, tokens=(10, 5)):
        row = {"t": bugun() + "T10:00:00+03:00", "p": provider, "m": model, "s": "test.x",
               "i": 10, "o": 5, "r": result}
        if ms is not None:
            row["ms"] = ms
        if tokens:
            row["ti"], row["to"] = tokens
        path = self.root / "kota" / (usage_meter._slug(self.owner) + ".jsonl")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def test_yakalanan_denemede_sure_yazilir(self):
        with usage_meter.capture_attempt(self.owner, "rid1", "a1"):
            usage_meter.record("gemini", "gemini-3", 10, 5, "ok", source="test.x")
        rows = usage_meter.rows(self.owner)
        self.assertEqual(len(rows), 1)
        self.assertIs(type(rows[0].get("ms")), int)
        self.assertGreaterEqual(rows[0]["ms"], 0)

    def test_yakalama_yoksa_sure_uydurulmaz(self):
        usage_meter.record("gemini", "gemini-3", 10, 5, "ok", source="test.x")
        rows = usage_meter.rows(self.owner)
        self.assertNotIn("ms", rows[0])

    def test_iz_model_bazinda_ortanca_sure_verir(self):
        self.kota(ms=100, tokens=(10, 5))
        self.kota(ms=300, tokens=(10, 5))
        self.kota(ms=500, result="429", tokens=(10, 5))
        self.kota(ms=None, tokens=None)
        trace = usage_meter.trace(self.owner)
        entry = trace["gemini|gemini-3"]
        self.assertEqual(entry["calls"], 4)
        self.assertEqual(entry["ok"], 3)
        self.assertEqual(entry["errors"], 1)
        self.assertEqual(entry["timed"], 3)
        self.assertEqual(entry["p50_ms"], 300)
        self.assertEqual(entry["tokens"], (30, 15))

    def test_ozet_ortanca_sureyi_yazar(self):
        self.kota(ms=800)
        self.kota(ms=1000)
        text = usage_meter.summary(self.owner)
        self.assertIn("ortanca", text)
        self.assertIn("1,0 sn", text)


if __name__ == "__main__":
    unittest.main()
