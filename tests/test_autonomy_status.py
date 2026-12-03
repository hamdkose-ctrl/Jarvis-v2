"""Otonomi durdurma görünürlüğü: mod, kapı ve iş sayıları dürüst raporlanır."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import pc_autonomy_queue as q


class StopGateStatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(q, "QUEUE_FILE", Path(self.tmp.name) / "queue.json")
        p.start()
        self.addCleanup(p.stop)

    def test_default_status_is_closed_without_goals(self):
        status = q.stop_gate_status()
        self.assertEqual(status["mode"], q.MODE_OFF)
        self.assertEqual(status["gate"], "closed")
        self.assertEqual(status["counts"]["waiting"], 0)
        self.assertEqual(status["active"], [])
        self.assertIn("kapı kapalı", q.summary())

    def test_enabled_gate_is_open_and_counts_waiting(self):
        q.set_mode(q.MODE_OTONOM)
        queued = q.enqueue("rapor hazırla")
        status = q.stop_gate_status()
        self.assertEqual(status["gate"], "open")
        self.assertEqual(status["counts"]["waiting"], 1)
        self.assertEqual(status["active"][0]["id"], queued["goal_id"])
        self.assertEqual(status["daily_budget"], q.DAILY_STEP_BUDGET)
        self.assertIn("kapı açık", q.summary())

    def test_paused_and_cancelled_are_visible_but_not_active(self):
        q.set_mode(q.MODE_OTONOM)
        first = q.enqueue("bir")
        second = q.enqueue("iki")
        state = q._load()
        for goal in state["goals"]:
            goal["status"] = "paused" if goal["id"] == first["goal_id"] else "cancelled"
        q._save(state)
        status = q.stop_gate_status()
        self.assertEqual(status["counts"]["paused"], 1)
        self.assertEqual(status["counts"]["cancelled"], 1)
        self.assertEqual([row["id"] for row in status["active"]], [first["goal_id"]])
        self.assertIn("1 onay bekleyen", q.summary())
        self.assertIn("1 iptal", q.summary())

    def test_goal_text_and_secret_never_leak_into_status(self):
        q.set_mode(q.MODE_OTONOM)
        q.enqueue("api_key=" + "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2")
        text = json.dumps(q.stop_gate_status(), ensure_ascii=False)
        self.assertNotIn("api_key", text)
        self.assertNotIn("sk-", text)

    def test_serbest_never_opens_the_gate(self):
        result = q.set_mode(q.MODE_SERBEST)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(q.stop_gate_status()["gate"], "closed")
