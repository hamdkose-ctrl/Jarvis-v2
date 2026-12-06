"""Contract of the single worker boundary, independent of the old task executor."""
import unittest
from unittest.mock import patch

from modules import hooks, task_worker_adapter, task_results, task_workers


def _task():
    return {"id": "t1", "agent": "verify", "input": {}, "execution": {"note": "kaydırma"}}


class SingleBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.owner = "worker-boundary-tests"
        self.events = []
        hooks.register("tool", lambda event: self.events.append(event), owner=self.owner)
        self.addCleanup(hooks.clear, owner=self.owner)
        seal_pass = patch.object(task_results, "seal", side_effect=lambda kind, output: output)
        seal_pass.start()
        self.addCleanup(seal_pass.stop)

    def test_native_runner_receives_owner_task_and_dependencies(self):
        with patch.object(task_workers, "run", return_value={"state": "done"}) as native:
            output = task_worker_adapter.worker(self.owner, _task(), {"d": 1})
        native.assert_called_once_with(self.owner, _task(), {"d": 1})
        self.assertEqual(output["state"], "done")

    def test_tool_hooks_report_actual_worker_state_and_identity(self):
        with patch.object(task_workers, "run", return_value={"state": "done"}):
            task_worker_adapter.worker(self.owner, _task(), {})
        self.assertEqual([e["owner"] for e in self.events], [self.owner, self.owner])
        self.assertEqual([e["payload"]["phase"] for e in self.events], ["start", "end"])
        for event in self.events:
            self.assertEqual(event["payload"]["tool"], "verify")
            self.assertEqual(event["payload"]["task_id"], "t1")
        self.assertEqual(self.events[-1]["payload"]["state"], "done")

    def test_seal_receives_agent_kind_and_native_result(self):
        raw = {"state": "done", "text": "ham"}
        sealed = {"state": "done", "sealed": True}
        with patch.object(task_workers, "run", return_value=raw), \
             patch.object(task_results, "seal", return_value=sealed) as seal:
            self.assertEqual(task_worker_adapter.worker(self.owner, _task(), {}), sealed)
        seal.assert_called_once_with("verify", raw)

    def test_invalid_capability_fails_before_hooks_or_native_execution(self):
        with patch.object(task_workers, "run") as native:
            with self.assertRaises(ValueError):
                task_worker_adapter.worker(self.owner, {"id": "t1", "agent": "unknown", "input": {}}, {})
        native.assert_not_called()
        self.assertEqual(self.events, [])

    def test_task_is_deep_copied_before_native_execution(self):
        original = _task()
        def mutate(owner, task, dependencies):
            task["input"]["injected"] = True
            task["execution"]["note"] = "changed"
            task["new_key"] = 1
            return {"state": "done"}
        with patch.object(task_workers, "run", side_effect=mutate):
            task_worker_adapter.worker(self.owner, original, {})
        self.assertEqual(original, _task())

    def test_native_exception_emits_failed_end_hook(self):
        with patch.object(task_workers, "run", side_effect=RuntimeError("worker failed")):
            with self.assertRaises(RuntimeError):
                task_worker_adapter.worker(self.owner, _task(), {})
        self.assertEqual([e["payload"]["phase"] for e in self.events], ["start", "end"])
        self.assertEqual(self.events[-1]["payload"]["state"], "failed")

    def test_seal_exception_emits_failed_end_hook(self):
        with patch.object(task_workers, "run", return_value={"state": "done"}), \
             patch.object(task_results, "seal", side_effect=RuntimeError("seal failed")):
            with self.assertRaises(RuntimeError):
                task_worker_adapter.worker(self.owner, _task(), {})
        self.assertEqual([e["payload"]["phase"] for e in self.events], ["start", "end"])
        self.assertEqual(self.events[-1]["payload"]["state"], "failed")

    def test_state_variants_are_not_reported_as_success(self):
        for raw, expected in (({"state": "waiting"}, "waiting"), ({"text": "no state"}, "failed"), ("not a dict", "failed")):
            with self.subTest(raw=raw), patch.object(task_workers, "run", return_value=raw):
                self.events.clear()
                task_worker_adapter.worker(self.owner, _task(), {})
                self.assertEqual(self.events[-1]["payload"]["state"], expected)

    def test_owner_specific_hooks_are_not_mixed(self):
        other = self.owner + "-probe"
        observed = []
        hooks.register("tool", lambda event: observed.append(event), owner=other)
        self.addCleanup(hooks.clear, owner=other)
        with patch.object(task_workers, "run", return_value={"state": "done"}):
            task_worker_adapter.worker(other, _task(), {})
        self.assertEqual([e["owner"] for e in observed], [other, other])
        self.assertEqual([e["payload"]["phase"] for e in observed], ["start", "end"])
        self.assertEqual(self.events, [])


if __name__ == "__main__":
    unittest.main()
