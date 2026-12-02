"""Tur trajectory kaydı: tur içinde çalışan eylemlerin sırası (Faz 5).

Eylem sayısı (n) tek başına "hangi sırayla ne yapıldı" sorusunu yanıtlamıyordu.
Trajectory yalnız niyet adlarını, sırasıyla ve sınırlı uzunlukta saklar; kullanıcı
metni bu alana hiç girmez (adlar maskeleme süzgecinden geçer).
"""
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from modules import turn_metrics

TR = timezone(timedelta(hours=3))


class TurnTrajectoryTest(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.owner = "traj-owner"
        patcher = patch.object(turn_metrics, "_dir", return_value=self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        turn_metrics._STARTS.clear()
        turn_metrics._ACTS.clear()

    def rows(self):
        path = self.root / (turn_metrics._slug(self.owner) + ".jsonl")
        import json
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_eylem_sirasi_kaydedilir(self):
        turn_metrics.start("rid-sira", self.owner, "yazi")
        turn_metrics.note_action("rid-sira", "open_app")
        turn_metrics.note_action("rid-sira", "system_control")
        turn_metrics.finish("rid-sira", "ok")
        row = self.rows()[0]
        self.assertEqual(row["n"], 2)
        self.assertEqual(row["traj"], ["open_app", "system_control"])

    def test_trajectory_siniri_ve_eylem_sayisi(self):
        turn_metrics.start("rid-uzun", self.owner, "yazi")
        for index in range(25):
            turn_metrics.note_action("rid-uzun", "niyet_" + str(index))
        turn_metrics.finish("rid-uzun", "ok")
        row = self.rows()[0]
        self.assertEqual(row["n"], 25)                 # sayaç tam
        self.assertEqual(len(row["traj"]), 20)         # sıra sınırlı
        self.assertEqual(row["traj"][0], "niyet_0")
        self.assertEqual(row["traj"][-1], "niyet_19")

    def test_trajectory_kullanici_metni_tasimaz(self):
        turn_metrics.start("rid-pii", self.owner, "yazi")
        turn_metrics.note_action("rid-pii", "Ahmet 12345678901")
        turn_metrics.finish("rid-pii", "ok")
        row = self.rows()[0]
        self.assertNotIn("12345678901", str(row["traj"]))
        self.assertIn("[kimlik no gizlendi]", row["traj"][0])

    def test_bitmemis_tur_birikimi_sinirli(self):
        for index in range(600):
            turn_metrics.note_action("rid-" + str(index), "niyet")
        self.assertLessEqual(len(turn_metrics._TRAJ), 500)
        self.assertNotIn("rid-0", turn_metrics._TRAJ)     # en eski bitmemiş tur düşer
        turn_metrics.start("rid-0", self.owner, "yazi")
        turn_metrics.finish("rid-0", "ok")
        self.assertNotIn("traj", self.rows()[0])          # sınır dışına düşen tur sırasız kapanır

    def test_eylemsiz_turda_trajectory_yok(self):
        turn_metrics.start("rid-durgun", self.owner, "yazi")
        turn_metrics.finish("rid-durgun", "ok")
        row = self.rows()[0]
        self.assertNotIn("traj", row)
        self.assertNotIn("n", row)


if __name__ == "__main__":
    unittest.main()
