"""İşbirlikçi durdurma: kısa beklemeler, adım ortası jetonu ve kuyruk yoklaması."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import pc_autonomy, pc_autonomy_queue as q, pc_hands, pc_task


class CancelTokenTests(unittest.TestCase):
    def test_abort_is_checked_before_should_stop(self):
        event = threading.Event(); event.set()
        token = pc_autonomy.CancelToken(
            abort=event, should_stop=lambda: self.fail("should_stop çağrılmamalı"))
        self.assertTrue(token.is_set())

    def test_should_stop_is_polled_and_latches(self):
        now = [0.0]
        calls = []

        def should_stop():
            calls.append(now[0])
            return now[0] >= 1.0

        token = pc_autonomy.CancelToken(
            should_stop=should_stop, poll_seconds=0.5, clock=lambda: now[0])
        self.assertFalse(token.is_set())          # t=0
        now[0] = 0.49
        self.assertFalse(token.is_set())          # aralık dolmadı
        now[0] = 0.5
        self.assertFalse(token.is_set())          # ilk gerçek yoklama
        now[0] = 1.0
        self.assertTrue(token.is_set())           # karar geldi
        calls_after_true = len(calls)
        now[0] = 99.0
        self.assertTrue(token.is_set())           # True kalıcı
        self.assertEqual(len(calls), calls_after_true)

    def test_should_stop_exception_fails_closed(self):
        def boom():
            raise RuntimeError("kuyruk okunamadı")

        token = pc_autonomy.CancelToken(should_stop=boom, poll_seconds=0)
        self.assertTrue(token.is_set())

    def test_no_sources_means_not_cancelled(self):
        self.assertFalse(pc_autonomy.CancelToken().is_set())

    def test_clock_exception_fails_closed(self):
        def boom():
            raise RuntimeError("saat okunamadı")

        token = pc_autonomy.CancelToken(should_stop=lambda: False, clock=boom)
        self.assertTrue(token.is_set())

    def test_abort_object_exception_fails_closed(self):
        class Broken:
            def is_set(self):
                raise RuntimeError("olay okunamadı")

        self.assertTrue(pc_autonomy.CancelToken(abort=Broken()).is_set())


class PauseTests(unittest.TestCase):
    def test_pause_returns_early_after_abort(self):
        event = threading.Event()
        threading.Timer(0.05, event.set).start()
        started = time.monotonic()
        self.assertFalse(pc_hands._pause(2.0, event))
        self.assertLess(time.monotonic() - started, 0.8)

    def test_pause_checks_a_plain_abort_object(self):
        class Abort:
            def __init__(self):
                self.calls = 0
            def is_set(self):
                self.calls += 1
                return self.calls >= 3

        abort = Abort()
        started = time.monotonic()
        self.assertFalse(pc_hands._pause(10.0, abort))
        self.assertEqual(abort.calls, 3)
        self.assertLess(time.monotonic() - started, 0.8)

    def test_pause_without_abort_still_waits(self):
        self.assertTrue(pc_hands._pause(0.01))

    def test_invalid_duration_fails_closed(self):
        self.assertFalse(pc_hands._pause("sonsuz", threading.Event()))

    def test_abort_error_fails_closed(self):
        class Broken:
            def is_set(self):
                raise RuntimeError("olay okunamadı")

        self.assertFalse(pc_hands._pause(1.0, Broken()))


class AttemptTests(unittest.TestCase):
    def test_abort_during_retry_wait_prevents_second_attempt(self):
        event = threading.Event()
        calls = []

        def first(*, abort=None):
            calls.append("first")
            threading.Timer(0.05, event.set).start()
            return {"status": "no_change", "text": "ekran değişmedi"}

        def second(*, abort=None):
            calls.append("second")
            return {"status": "done", "text": "olmamalı"}

        result = pc_hands.attempt(first, abort=event)
        self.assertEqual(calls, ["first"])
        self.assertEqual(result["status"], "stopped")

    def test_normal_retry_still_runs_when_not_aborted(self):
        calls = []

        def flaky(*, abort=None):
            calls.append(len(calls) + 1)
            if len(calls) == 1:
                return {"status": "no_change", "text": "ekran değişmedi"}
            return {"status": "done", "text": "tamam"}

        with patch.object(pc_hands, "_pause", return_value=True):
            result = pc_hands.attempt(flaky)
        self.assertEqual(calls, [1, 2])
        self.assertEqual(result["status"], "done")


class ExecuteMidStepTests(unittest.TestCase):
    def test_should_stop_cancels_a_running_runner_before_next_step(self):
        started = threading.Event()
        cancel = threading.Event()
        seen = []

        def slow(args, *, abort=None):
            started.set()
            for _ in range(100):
                if abort.is_set():
                    return {"status": "stopped", "text": "Durduruldu."}
                time.sleep(0.01)
            return {"status": "done", "text": "bitmemeli"}

        plan = {"status": "ok", "steps": [
            ("bir", "pc_click", {"window": "x", "target": "bir"}),
            ("iki", "pc_click", {"window": "x", "target": "iki"}),
        ]}

        def should_stop():
            seen.append(started.is_set())
            return cancel.is_set()

        with patch.object(pc_autonomy.pc_task, "plan", return_value=plan), \
             patch.dict(pc_task._RUNNERS, {"pc_click": slow}):
            worker = threading.Thread(
                target=lambda: threading.Timer(0.08, cancel.set).start(), daemon=True)
            worker.start()
            result = pc_autonomy.execute("komut", should_stop=should_stop)
            worker.join(timeout=1)

        self.assertEqual(result["status"], "stopped")
        self.assertEqual(len(result["steps"]), 1)
        self.assertEqual(result["steps"][0]["status"], "stopped")
        self.assertTrue(seen and any(seen))

    def test_immediate_should_stop_skips_the_runner(self):
        def should_not_run(args, *, abort=None):
            self.fail("runner çalışmamalı")

        plan = {"status": "ok", "steps": [("bir", "pc_click", {"window": "x", "target": "bir"})]}
        with patch.object(pc_autonomy.pc_task, "plan", return_value=plan), \
             patch.dict(pc_task._RUNNERS, {"pc_click": should_not_run}):
            result = pc_autonomy.execute("komut", should_stop=lambda: True)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["steps"], [])

    def test_abort_event_during_runner_is_seen_without_new_stop_source(self):
        event = threading.Event()
        calls = []

        def slow(args, *, abort=None):
            calls.append(1)
            for _ in range(100):
                if abort.is_set():
                    return {"status": "stopped", "text": "Durduruldu."}
                time.sleep(0.01)
            return {"status": "done", "text": "bitmemeli"}

        plan = {"status": "ok", "steps": [("bir", "pc_click", {"window": "x", "target": "bir"})]}
        threading.Timer(0.08, event.set).start()
        with patch.object(pc_autonomy.pc_task, "plan", return_value=plan), \
             patch.dict(pc_task._RUNNERS, {"pc_click": slow}):
            result = pc_autonomy.execute("komut", abort=event)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(len(calls), 1)


class HandsWaitTests(unittest.TestCase):
    def test_ensure_window_checks_abort_before_lookup(self):
        event = threading.Event(); event.set()
        with patch.object(pc_hands.pc_awareness, "find_window") as find:
            result = pc_hands.ensure_window("X", timeout=5.0, abort=event)
        self.assertEqual(result["status"], "stopped")
        find.assert_not_called()

    def test_ensure_window_stops_during_frozen_wait(self):
        event = threading.Event()
        frozen = {"title": "X yanit vermiyor", "hwnd": 1}
        threading.Timer(0.08, event.set).start()
        with patch.object(pc_hands.pc_awareness, "find_window",
                          return_value={"match": frozen, "reason": ""}):
            started = time.monotonic()
            result = pc_hands.ensure_window("X", timeout=5.0, abort=event)
        self.assertEqual(result["status"], "stopped")
        self.assertLess(time.monotonic() - started, 1.0)

    def test_runner_passes_abort_to_click(self):
        event = threading.Event()
        with patch.object(pc_task.pc_hands, "click",
                          return_value={"status": "done", "text": "ok"}) as click:
            result = pc_task._RUNNERS["pc_click"](
                {"window": "x", "target": "y"}, abort=event)
        self.assertEqual(result["status"], "done")
        click.assert_called_once_with("x", "y", abort=event)

    def test_pc_task_run_passes_abort_to_runner(self):
        event = threading.Event()
        seen = {}

        def fake(args, *, abort=None):
            seen["abort"] = abort
            return {"status": "done", "text": "ok"}

        plan = {"status": "ok", "steps": [("bir", "pc_click", {"window": "x", "target": "y"})]}
        with patch.object(pc_task, "plan", return_value=plan), \
             patch.dict(pc_task._RUNNERS, {"pc_click": fake}):
            result = pc_task.run("komut", abort=event)
        self.assertEqual(result["status"], "done")
        self.assertIs(seen["abort"], event)


class QueueWatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "queue.json"
        self.patch_file = patch.object(q, "QUEUE_FILE", self.file)
        self.patch_file.start()
        q.set_enabled(True)

    def tearDown(self):
        self.patch_file.stop()
        self.tmp.cleanup()

    def test_run_due_passes_a_mid_step_stop_source(self):
        ident = q.enqueue("uzun iş")["goal_id"]
        seen = {}

        def fake_execute(command, *, abort=None, stop=None, should_stop=None, **_):
            seen["callable"] = callable(should_stop)
            seen["before"] = should_stop()
            self.assertEqual(q.pause_goal(ident)["status"], "ok")
            seen["after"] = should_stop()
            return {"status": "done", "text": "geç sonuç", "steps": [1]}

        with patch.object(q.pc_autonomy, "execute", side_effect=fake_execute):
            result = q.run_due()
        self.assertTrue(seen["callable"])
        self.assertFalse(seen["before"])
        self.assertTrue(seen["after"])
        self.assertEqual(result["status"], "paused")
        state = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(state["goals"][0]["status"], "paused")
        self.assertEqual(state["goals"][0]["last"]["status"], "done")

    def test_mode_off_mid_step_is_seen_by_stop_source(self):
        q.enqueue("mod kapanacak iş")
        seen = {}

        def fake_execute(command, *, abort=None, stop=None, should_stop=None, **_):
            q.set_enabled(False)
            seen["after_off"] = should_stop()
            return {"status": "stopped", "text": "Durduruldu.", "steps": [1]}

        with patch.object(q.pc_autonomy, "execute", side_effect=fake_execute):
            result = q.run_due()
        self.assertTrue(seen["after_off"])
        self.assertEqual(result["status"], "paused")

    def test_mid_step_poll_refreshes_lease_before_reading_status(self):
        q.enqueue("uzun iş")
        seen = {}

        def fake_execute(command, *, abort=None, stop=None, should_stop=None, **_):
            before = json.loads(self.file.read_text(encoding="utf-8"))["goals"][0]["lease_until"]
            seen["before"] = before
            self.assertFalse(should_stop())
            after = json.loads(self.file.read_text(encoding="utf-8"))["goals"][0]["lease_until"]
            seen["after"] = after
            return {"status": "done", "text": "tamam", "steps": [1]}

        with patch.object(q, "LEASE_REFRESH_SECONDS", 0.0), \
             patch.object(q.pc_autonomy, "execute", side_effect=fake_execute):
            self.assertEqual(q.run_due()["status"], "done")
        self.assertGreater(seen["after"], seen["before"])


if __name__ == "__main__":
    unittest.main()
