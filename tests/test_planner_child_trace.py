"""Planlayıcı alt işi ana tura bağlı ölçülüyor (Faz 5: parent/child izleme).

`canonical_planning_queue.execute` arka planda model çağırıyor ve `_planner_rid`
kimliğiyle çalışıyor; ama tur ölçümüne hiç satır yazmıyordu. Bu yüzden "hangi
arka plan planı hangi kullanıcı turundan doğdu" ölçülemiyordu.
"""
from contextlib import ExitStack, nullcontext
import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from modules import (
    canonical_planning_queue, execution_record, goal_executor, goal_state_store,
    model_wait, requests_state, turn_metrics,
)

PLAN = json.dumps({"tasks": [
    {"id": "source", "agent": "research", "depends": [],
     "input": {"url": "https://example.test/article", "question": "compare"}},
]})


class PlannerChildTraceTest(TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.owner = "trace-owner"
        self.request_id = "tur-abc"          # kullanıcının ön plan turu
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(goal_executor, "STORE", self.root))
        (self.root / "tur").mkdir()
        self.stack.enter_context(patch.object(turn_metrics, "_dir", return_value=self.root / "tur"))
        self.stack.enter_context(patch.object(requests_state, "register_background", return_value=True))
        self.stack.enter_context(patch.object(requests_state, "check", return_value=None))
        self.stack.enter_context(patch.object(requests_state, "activate",
                                              side_effect=lambda *a, **k: nullcontext()))
        self.stack.enter_context(patch.object(requests_state, "allow_long_operation"))
        self.stack.enter_context(patch.object(requests_state, "is_cancelled", return_value=False))
        self.stack.enter_context(patch.object(model_wait, "ask", return_value=PLAN))
        turn_metrics._STARTS.clear()
        turn_metrics._ACTS.clear()

    def rows(self):
        path = self.root / "tur" / (turn_metrics._slug(self.owner) + ".jsonl")
        if not path.exists():
            return []
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]

    def test_planlayici_alt_isi_ana_tura_bagli_kaydedilir(self):
        job_id, _ = canonical_planning_queue.enqueue(self.owner, self.request_id, "İki kaynağı araştır.")
        outcome = canonical_planning_queue.execute(
            SimpleNamespace(slug=self.owner), job_id, stop_event=threading.Event())
        self.assertEqual(outcome, "planned")
        rows = [r for r in self.rows() if r.get("src") == "planlayici"]
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0]["par"], self.request_id)
        self.assertEqual(rows[0]["r"], "ok")
        self.assertGreaterEqual(rows[0]["ms"], 0)

    def test_basarisiz_planlama_hata_olarak_yazilir(self):
        job_id, _ = canonical_planning_queue.enqueue(self.owner, self.request_id, "Plan bozuk.")
        with patch.object(model_wait, "ask", return_value="bu json degil"):
            outcome = canonical_planning_queue.execute(
                SimpleNamespace(slug=self.owner), job_id, stop_event=threading.Event())
        self.assertEqual(outcome, "review")
        rows = [r for r in self.rows() if r.get("src") == "planlayici"]
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0]["r"], "hata")
        self.assertEqual(rows[0]["par"], self.request_id)

    def test_ozet_alt_is_satirini_yalniz_veri_varsa_yazar(self):
        turn_metrics.record({"t": "2026-12-01T10:00:00+03:00", "rid": "r1", "src": "yazi", "ms": 10, "r": "ok"}, self.owner)
        self.assertNotIn("Alt iş", turn_metrics.summary(self.owner, "2026-12-01"))
        turn_metrics.record({"t": "2026-12-01T10:01:00+03:00", "rid": "p1", "src": "planlayici",
                             "ms": 20, "r": "ok", "par": "r1"}, self.owner)
        text = turn_metrics.summary(self.owner, "2026-12-01")
        self.assertIn("Alt iş", text)
        self.assertIn("1 alt iş", text)


if __name__ == "__main__":
    unittest.main()
