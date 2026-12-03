import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from modules import pc_autonomy_queue


class Control(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name) / "queue.json"
        self.patch = mock.patch.object(pc_autonomy_queue, "QUEUE_FILE", self.file)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_varsayilan_mod_kapali(self):
        self.assertEqual(pc_autonomy_queue.mode(), "off")
        self.assertFalse(pc_autonomy_queue.enabled())
        self.assertIn("kapalı", pc_autonomy_queue.summary())

    def test_eski_enabled_alani_moda_tasinir(self):
        self.file.write_text(json.dumps({"enabled": True, "goals": []}), encoding="utf-8")
        self.assertEqual(pc_autonomy_queue.mode(), "otonom")
        self.assertTrue(pc_autonomy_queue.enabled())

    def test_mod_gecisleri_ve_serbest_kapisi(self):
        self.assertEqual(pc_autonomy_queue.set_mode("otonom")["status"], "ok")
        self.assertTrue(pc_autonomy_queue.enabled())
        self.assertEqual(pc_autonomy_queue.set_mode("off")["status"], "ok")
        self.assertFalse(pc_autonomy_queue.enabled())
        self.assertEqual(pc_autonomy_queue.set_mode("serbest")["status"], "blocked")
        with self.assertRaises(ValueError):
            pc_autonomy_queue.set_mode("belirsiz")

    def test_durakla_devam_et_iptal_et(self):
        pc_autonomy_queue.set_enabled(True)
        added = pc_autonomy_queue.enqueue("rapor yaz")
        goal_id = added["goal_id"]
        self.assertEqual(pc_autonomy_queue.pause_goal(goal_id)["status"], "ok")
        self.assertEqual(pc_autonomy_queue.pending()[0]["status"], "paused")
        self.assertEqual(pc_autonomy_queue.resume_goal(goal_id)["status"], "ok")
        self.assertEqual(pc_autonomy_queue.pending()[0]["status"], "waiting")
        self.assertEqual(pc_autonomy_queue.cancel_goal(goal_id)["status"], "ok")
        self.assertEqual(pc_autonomy_queue.pending(), [])
        self.assertIn("1 iptal", pc_autonomy_queue.summary())
        self.assertEqual(pc_autonomy_queue.pause_goal(goal_id)["status"], "blocked")

    def test_duraklatilmis_is_siraya_girmez(self):
        pc_autonomy_queue.set_enabled(True)
        added = pc_autonomy_queue.enqueue("rapor yaz")
        pc_autonomy_queue.pause_goal(added["goal_id"])
        report = pc_autonomy_queue.run_due(now=time.time() + 10)
        self.assertEqual(report["status"], "idle")
        self.assertEqual(pc_autonomy_queue.pending()[0]["status"], "paused")

    def test_belirsiz_ref_reddedilir(self):
        first = pc_autonomy_queue.enqueue("rapor yaz")
        second = pc_autonomy_queue.enqueue("rapor yaz")
        self.assertNotEqual(first["goal_id"], second["goal_id"])
        result = pc_autonomy_queue.pause_goal("rapor")
        self.assertEqual(result["status"], "not_found")
        self.assertIn("Birden çok", result["text"])

    def test_kimliksiz_ref_reddedilir(self):
        result = pc_autonomy_queue.cancel_goal("")
        self.assertEqual(result["status"], "not_found")
        self.assertIn("Hangi işi", result["text"])


if __name__ == "__main__":
    unittest.main()
