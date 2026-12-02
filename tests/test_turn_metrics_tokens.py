"""Tur başına sağlayıcı token'ı (Faz 5: maliyet ölçümü, para değil).

Kota sayacı çağrı başına token yazıyor ve `request_id` taşıyor; tur ölçümü ise turu
`rid` ile yazıyor. İkisi birleşmediği için "bu tur ne kadar token harcadı" görünmüyordu.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from modules import turn_metrics, usage_meter

TR = timezone(timedelta(hours=3))


def bugun():
    return datetime.now(TR).date().isoformat()


class TokenPerTurnTest(TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "tur").mkdir()
        (self.root / "kota").mkdir()
        self.owner = "token-owner"
        self.patches = [
            patch.object(turn_metrics, "_dir", return_value=self.root / "tur"),
            patch.object(usage_meter, "_dir", return_value=self.root / "kota"),
            patch.object(usage_meter, "_owner", return_value=self.owner),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def kota(self, row):
        path = self.root / "kota" / (usage_meter._slug(self.owner) + ".jsonl")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def tur(self, row):
        turn_metrics.record(row, self.owner)

    def test_token_tur_kimligine_gore_toplanir(self):
        self.kota({"t": bugun() + "T10:00:00+03:00", "p": "gemini", "s": "llm.generate", "r": "ok",
                   "i": 10, "o": 5, "request_id": "r1",
                   "usage": {"input_tokens": 100, "output_tokens": 20}})
        self.kota({"t": bugun() + "T10:00:05+03:00", "p": "groq", "s": "router.classify", "r": "ok",
                   "i": 10, "o": 5, "request_id": "r1", "ti": 40, "to": 8})
        self.kota({"t": bugun() + "T10:00:09+03:00", "p": "gemini", "s": "llm.generate", "r": "ok",
                   "i": 10, "o": 5})                       # tur kimliği yok: sayılmaz
        result = usage_meter.tokens_by_request(self.owner)
        self.assertEqual(result, {"r1": (2, 140, 28)})

    def test_ozet_token_satirini_yalniz_eslesen_turda_yazar(self):
        self.tur({"t": bugun() + "T10:00:00+03:00", "rid": "r1", "src": "yazi", "ms": 900, "r": "ok"})
        self.assertNotIn("Token:", turn_metrics.summary(self.owner))
        self.kota({"t": bugun() + "T10:00:01+03:00", "p": "gemini", "s": "llm.generate", "r": "ok",
                   "i": 10, "o": 5, "request_id": "r1",
                   "usage": {"input_tokens": 1200, "output_tokens": 34}})
        self.kota({"t": bugun() + "T10:00:02+03:00", "p": "gemini", "s": "llm.generate", "r": "ok",
                   "i": 10, "o": 5, "request_id": "baska-tur",
                   "usage": {"input_tokens": 9999, "output_tokens": 1}})
        text = turn_metrics.summary(self.owner)
        self.assertIn("Token:", text)
        self.assertIn("1.200 giriş", text)
        self.assertIn("34 çıkış", text)
        self.assertIn("1 sağlayıcı çağrısı", text)


if __name__ == "__main__":
    unittest.main()
