"""Token verimliligi: eylem basina ve eylemsiz tur basina token (Faz 5).

T114 "tur ne kadar token harcadi" sorusunu yanitliyordu; "harcanan token kac eylem
uretti" sorusu cevapsizdi. Bu testler verimlilik hesabini ve ozet satirini olcer.
"""
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from modules import turn_metrics, usage_meter

TR = timezone(timedelta(hours=3))


def bugun():
    return datetime.now(TR).date().isoformat()


class TokenEfficiencyTest(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "tur").mkdir()
        (self.root / "kota").mkdir()
        self.owner = "verim-owner"
        for item in (patch.object(turn_metrics, "_dir", return_value=self.root / "tur"),
                     patch.object(usage_meter, "_dir", return_value=self.root / "kota"),
                     patch.object(usage_meter, "_owner", return_value=self.owner)):
            item.start()
            self.addCleanup(item.stop)

    def kota(self, rid, tin, tout):
        path = self.root / "kota" / (usage_meter._slug(self.owner) + ".jsonl")
        row = {"t": bugun() + "T10:00:00+03:00", "p": "gemini", "s": "llm.generate", "r": "ok",
               "i": 10, "o": 5, "request_id": rid,
               "usage": {"input_tokens": tin, "output_tokens": tout}}
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def tur(self, rid, ms=900, actions=0, outcome="ok"):
        row = {"t": bugun() + "T10:00:00+03:00", "rid": rid, "src": "yazi", "ms": ms, "r": outcome}
        if actions:
            row["n"] = actions
        turn_metrics.record(row, self.owner)

    def test_eylem_basina_ve_sohbet_basina_token(self):
        self.tur("r1", actions=3)
        self.tur("r2")
        self.kota("r1", 3000, 300)
        self.kota("r2", 500, 100)
        result = turn_metrics.efficiency(self.owner)
        self.assertEqual(result["actions"], 3)
        self.assertEqual(result["action_tokens"], 3300)
        self.assertEqual(round(result["per_action"]), 1100)
        self.assertEqual(result["plain_turns"], 1)
        self.assertEqual(result["plain_tokens"], 600)
        self.assertEqual(round(result["per_plain_turn"]), 600)
        self.assertEqual(result["action_turns_without_tokens"], 0)

    def test_token_kaydi_olmayan_eylemli_tur_kapsama_olarak_yazilir(self):
        self.tur("r1", actions=2)
        self.tur("r2", actions=3)
        self.kota("r1", 1000, 0)
        result = turn_metrics.efficiency(self.owner)
        self.assertEqual(result["action_turns"], 1)
        self.assertEqual(result["action_turns_without_tokens"], 1)
        self.assertEqual(round(result["per_action"]), 500)

    def test_token_yoksa_verimlilik_bos(self):
        self.tur("r1", actions=1)
        self.assertEqual(turn_metrics.efficiency(self.owner), {})

    def test_ozet_verimlilik_satirini_yazar(self):
        self.tur("r1", actions=3)
        self.tur("r2")
        self.kota("r1", 3000, 300)
        self.kota("r2", 500, 100)
        text = turn_metrics.summary(self.owner)
        self.assertIn("Token verimliliği:", text)
        self.assertIn("eylem başına 1.100 token", text)
        self.assertIn("tur başına 600 token", text)


if __name__ == "__main__":
    unittest.main()
