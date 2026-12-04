"""Otonomi kuyruğu: kapalıyken çalışmaz, bütçe uygular, onayda durur."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import pc_autonomy_queue as q


class Queue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "queue.json"
        self.patch_file = patch.object(q, "QUEUE_FILE", self.file)
        self.patch_file.start()

    def tearDown(self):
        self.patch_file.stop()
        self.tmp.cleanup()

    def _state(self):
        return json.loads(self.file.read_text(encoding="utf-8"))

    def test_disabled_does_not_run(self):
        with patch.object(q.pc_autonomy, "execute") as run:
            result = q.run_due()
        self.assertEqual(result["status"], "disabled")
        self.assertEqual(run.call_count, 0)

    def test_enqueue_then_run(self):
        q.set_enabled(True)
        q.enqueue("not defterinde kaydet düğmesine bas")
        fake = {"status": "done", "text": "tamam", "steps": [1, 2], "report": "r.json"}
        with patch.object(q.pc_autonomy, "execute", return_value=fake) as run:
            result = q.run_due()
        self.assertEqual(result["status"], "done")
        self.assertEqual(run.call_args[0][0], "not defterinde kaydet düğmesine bas")
        self.assertEqual(self._state()["spent_today"], 2)

    def test_daily_budget_blocks_further_runs(self):
        q.set_enabled(True)
        q.enqueue("iş")
        state = self._state(); state["spent_today"] = q.DAILY_STEP_BUDGET; self.file.write_text(json.dumps(state), encoding="utf-8")
        with patch.object(q.pc_autonomy, "execute") as run:
            result = q.run_due()
        self.assertEqual(result["status"], "budget")
        self.assertEqual(run.call_count, 0)

    def test_future_goal_is_not_run_yet(self):
        q.set_enabled(True)
        q.enqueue("ileride", when=time.time() + 3600)
        with patch.object(q.pc_autonomy, "execute") as run:
            self.assertEqual(q.run_due()["status"], "idle")
        self.assertEqual(run.call_count, 0)

    def test_paused_goal_is_not_retried_automatically(self):
        q.set_enabled(True)
        q.enqueue("sil")
        with patch.object(q.pc_autonomy, "execute", return_value={"status": "paused", "text": "onay", "steps": []}):
            q.run_due()
        with patch.object(q.pc_autonomy, "execute") as run:
            self.assertEqual(q.run_due()["status"], "idle")
        self.assertEqual(run.call_count, 0)

    def test_cancel_during_run_is_terminal_and_late_result_cannot_reopen(self):
        q.set_enabled(True)
        ident = q.enqueue("uzun iş")["goal_id"]
        seen = {}

        def fake_execute(command, *, abort=None, stop=None, **_):
            seen["before"] = stop()
            self.assertEqual(q.cancel_goal(ident)["status"], "ok")
            seen["after"] = stop()
            return {"status": "done", "text": "geç sonuç", "steps": [1], "report": "r.json"}

        with patch.object(q.pc_autonomy, "execute", side_effect=fake_execute):
            result = q.run_due()
        self.assertEqual(seen, {"before": False, "after": True})
        self.assertEqual(result["status"], "cancelled")
        state = self._state()
        self.assertEqual(state["goals"][0]["status"], "cancelled")
        self.assertEqual(state["goals"][0]["last"]["status"], "done")
        self.assertNotIn("started", state["goals"][0])
        self.assertNotIn("lease_until", state["goals"][0])
        self.assertEqual(state["spent_today"], 1)
        with patch.object(q.pc_autonomy, "execute") as run:
            self.assertEqual(q.run_due()["status"], "idle")
        self.assertEqual(run.call_count, 0)

    def test_pause_during_run_is_preserved_and_resumable(self):
        q.set_enabled(True)
        ident = q.enqueue("duraklatılacak iş")["goal_id"]
        seen = {}

        def fake_execute(command, *, abort=None, stop=None, **_):
            seen["before"] = stop()
            self.assertEqual(q.pause_goal(ident)["status"], "ok")
            seen["after"] = stop()
            return {"status": "done", "text": "geç sonuç", "steps": [1]}

        with patch.object(q.pc_autonomy, "execute", side_effect=fake_execute):
            self.assertEqual(q.run_due()["status"], "paused")
        self.assertEqual(seen, {"before": False, "after": True})
        state = self._state()
        self.assertEqual(state["goals"][0]["status"], "paused")
        self.assertEqual(state["goals"][0]["last"]["status"], "done")
        self.assertNotIn("started", state["goals"][0])
        self.assertNotIn("lease_until", state["goals"][0])
        self.assertEqual(q.resume_goal(ident)["status"], "ok")
        self.assertEqual(self._state()["goals"][0]["status"], "waiting")

    def test_mode_stop_leaves_the_job_resumable_not_failed(self):
        q.set_enabled(True)
        ident = q.enqueue("yarıda kalan iş")["goal_id"]
        with patch.object(q.pc_autonomy, "execute",
                          return_value={"status": "stopped", "text": "Durduruldu.", "steps": [1]}):
            self.assertEqual(q.run_due()["status"], "paused")
        state = self._state()
        self.assertEqual(state["goals"][0]["status"], "paused")
        self.assertEqual(state["spent_today"], 1)
        self.assertEqual(q.resume_goal(ident)["status"], "ok")

    def _make_stale(self, ident=None, *, started=None, lease_until=None):
        state = self._state()
        goal = next(g for g in state["goals"] if ident is None or g.get("id") == ident)
        if started is None:
            started = time.time() - q.RUNNING_LEASE_SECONDS - 1
        goal["started"] = started
        goal["lease_until"] = (lease_until if lease_until is not None
                               else (started + q.RUNNING_LEASE_SECONDS
                                     if isinstance(started, (int, float)) else time.time() - 1))
        self.file.write_text(json.dumps(state), encoding="utf-8")
        return goal["id"]

    def test_stale_lease_is_paused_not_rerun(self):
        q.set_enabled(True)
        ident = q.enqueue("yarıda kalan iş")["goal_id"]
        self._make_stale(ident)
        with patch.object(q.pc_autonomy, "execute") as run:
            result = q.run_due()
        self.assertEqual(run.call_count, 0)
        self.assertEqual(result["status"], "paused")
        goal = self._state()["goals"][0]
        self.assertEqual(goal["status"], "paused")
        self.assertTrue(goal.get("stale"))
        self.assertEqual(goal["last"]["status"], "stale")
        self.assertIn("baştan", goal["last"]["text"])
        self.assertNotIn("started", goal)
        self.assertNotIn("lease_until", goal)

    def test_fresh_lease_is_not_reclaimed(self):
        q.set_enabled(True)
        ident = q.enqueue("taze iş")["goal_id"]
        self._make_stale(ident, started=time.time(), lease_until=time.time() + 60)
        with patch.object(q.pc_autonomy, "execute") as run:
            result = q.run_due()
        self.assertEqual(run.call_count, 0)
        self.assertEqual(result["status"], "idle")
        self.assertEqual(self._state()["goals"][0]["status"], "waiting")

    def test_corrupt_stale_marker_fails_closed(self):
        q.set_enabled(True)
        ident = q.enqueue("bozuk iz")["goal_id"]
        self._make_stale(ident, started="bozuk", lease_until=time.time() - 1)
        with patch.object(q.pc_autonomy, "execute") as run:
            result = q.run_due()
        self.assertEqual(run.call_count, 0)
        self.assertEqual(result["status"], "paused")
        self.assertEqual(self._state()["goals"][0]["last"]["status"], "stale")

    def test_resume_of_stale_goal_is_explicit_and_warned(self):
        q.set_enabled(True)
        ident = q.enqueue("yarıda kalan iş")["goal_id"]
        self._make_stale(ident)
        self.assertEqual(q.run_due()["status"], "paused")
        resumed = q.resume_goal(ident)
        self.assertEqual(resumed["status"], "ok")
        self.assertEqual(resumed["text"], q.STALE_RESUME)
        goal = self._state()["goals"][0]
        self.assertEqual(goal["status"], "waiting")
        self.assertFalse(goal.get("stale"))
        self.assertNotIn("started", goal)
        with patch.object(q.pc_autonomy, "execute",
                          return_value={"status": "done", "text": "tamam", "steps": []}):
            self.assertEqual(q.run_due()["status"], "done")

    def test_lease_is_recorded_while_running_and_cleared_after(self):
        q.set_enabled(True)
        q.enqueue("izlenen iş")
        seen = {}

        def fake_execute(command, *, abort=None, stop=None, **_):
            seen.update(self._state()["goals"][0])
            return {"status": "done", "text": "tamam", "steps": []}

        with patch.object(q.pc_autonomy, "execute", side_effect=fake_execute):
            self.assertEqual(q.run_due()["status"], "done")
        self.assertIn("started", seen)
        self.assertGreaterEqual(seen.get("lease_until", 0), seen.get("started", 0))
        goal = self._state()["goals"][0]
        self.assertNotIn("started", goal)
        self.assertNotIn("lease_until", goal)

    def test_step_boundary_heartbeat_renews_lease_without_moving_started(self):
        q.set_enabled(True)
        q.enqueue("uzun iş")
        seen = {}

        def fake_execute(command, *, abort=None, stop=None, **_):
            state = self._state()
            goal = state["goals"][0]
            seen["started"] = goal["started"]
            goal["lease_until"] = 0.0
            self.file.write_text(json.dumps(state), encoding="utf-8")
            seen["active"] = stop()
            after = self._state()["goals"][0]
            seen["lease_until"] = after["lease_until"]
            seen["started_after"] = after["started"]
            return {"status": "done", "text": "tamam", "steps": []}

        with patch.object(q.pc_autonomy, "execute", side_effect=fake_execute):
            self.assertEqual(q.run_due()["status"], "done")
        self.assertFalse(seen["active"])
        self.assertGreaterEqual(seen["lease_until"], time.time() + q.RUNNING_LEASE_SECONDS - 60)
        self.assertEqual(seen["started"], seen["started_after"])
        goal = self._state()["goals"][0]
        self.assertNotIn("started", goal)
        self.assertNotIn("lease_until", goal)

    def test_summary_is_honest_when_disabled(self):
        self.assertIn("kapalı", q.summary())


class TickLoop(unittest.TestCase):
    """Otonomi saati: kapalıyken çalışmaz, açıkken kuyruğa bakar, hatada ölmez."""

    def test_disabled_loop_does_not_run(self):
        import threading
        runs = []
        with patch.object(q, "enabled", return_value=False):
            q.tick_loop(threading.Event(), interval=0, runner=lambda abort=None: runs.append(1),
                        sleeper=lambda i: None, max_ticks=2)
        self.assertEqual(runs, [])

    def test_enabled_loop_checks_queue(self):
        import threading
        runs = []
        with patch.object(q, "enabled", return_value=True):
            q.tick_loop(threading.Event(), interval=0,
                        runner=lambda abort=None: runs.append(1) or {"status": "idle"},
                        sleeper=lambda i: None, max_ticks=3)
        self.assertEqual(len(runs), 3)

    def test_loop_survives_errors(self):
        import threading
        runs = []
        def boom(abort=None):
            runs.append(1)
            raise RuntimeError("kuyruk bozuk")
        with patch.object(q, "enabled", return_value=True):
            q.tick_loop(threading.Event(), interval=0, runner=boom, sleeper=lambda i: None, max_ticks=2)
        self.assertEqual(len(runs), 2)         # hata döngüyü öldürmedi


if __name__ == "__main__":
    unittest.main()
