"""Tur başına eylem (niyet) sayısı: "kaç araç çalıştı" ölçülebilir olmalı.

Faz 5 envanteri "Tool-call sayısı ölçümü: YOK" diyordu: tur kaydı süre ve sonucu
yazıyor, tur içinde kaç eylemin çalıştığını yazmıyordu.
"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from modules import engine_intents, turn_metrics


class ActionCountTest(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        p = patch.object(turn_metrics, "_dir", return_value=self.dir)
        p.start()
        self.addCleanup(p.stop)
        turn_metrics._STARTS.clear()
        turn_metrics._ACTS.clear()

    def rows(self, owner="alice"):
        path = self.dir / (owner + ".jsonl")
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_eylemler_tur_satirinda_sayilir(self):
        turn_metrics.start("r1", "alice", "yazi")
        turn_metrics.note_action("r1", "hava")
        turn_metrics.note_action("r1", "not")
        turn_metrics.finish("r1", "ok")
        rows = self.rows()
        self.assertEqual(rows[0]["n"], 2, rows)

    def test_eylem_yoksa_alan_yazilmaz(self):
        turn_metrics.start("r2", "alice", "yazi")
        turn_metrics.finish("r2", "ok")
        self.assertNotIn("n", self.rows()[0])

    def test_kimliksiz_eylem_yok_sayilir_ve_eski_tura_sizmaz(self):
        turn_metrics.note_action("", "bos")
        turn_metrics.start("r3", "alice", "yazi")
        turn_metrics.finish("r3", "ok")
        self.assertNotIn("n", self.rows()[0])

    def test_ozet_eylem_satirini_yalniz_veri_varsa_yazar(self):
        turn_metrics.start("r4", "alice", "yazi")
        turn_metrics.note_action("r4", "hava")
        turn_metrics.finish("r4", "ok")
        text = turn_metrics.summary("alice")
        self.assertIn("Eylem", text)
        self.assertIn("1 eylem", text)

    def test_dagitici_eylemi_bildirir(self):
        runtime = SimpleNamespace(_cur_rid="r5", system_control=SimpleNamespace(open_windows_settings=lambda page: "açıldı"))
        with patch("modules.requests_state.check", return_value=None), \
             patch.object(engine_intents.turn_metrics, "note_action") as note:
            engine_intents.dispatch(runtime, "windows_settings_open", {"page": "wifi"}, "wifi ayarları", "wifi ayarları")
        note.assert_called_once_with("r5", "windows_settings_open")


if __name__ == "__main__":
    unittest.main()
