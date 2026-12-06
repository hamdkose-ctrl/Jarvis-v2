from modules import core_brain_adapter
import dataclasses
import logging
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from test_brain_primary_understanding import action, envelope, eligible
from provider_fixture import routed_response

import test_brain_closeout_a  # noqa: F401  (shared test stubs)
from log_helpers import detach_new_log_handlers  # noqa: F401  (T86: geçici log kilidi)
from modules import brain_core_map, brain_entry, engine_runtime, requests_state


class ResearchCoreValidationTests(unittest.TestCase):
    def test_core_revalidates_and_public_claim_is_rejected(self):
        good = {"research": {"query": " deprem haberlerini araştır ", "route": "PRIVATE"}}
        self.assertEqual(
            brain_core_map.core_plan("research.search", good),
            ("task", {"query": "deprem haberlerini araştır", "route": "PRIVATE"}),
        )
        for bad in (
            {},
            {"research": {"query": "x", "route": "PUBLIC"}},
            {"research": {"query": "x"}},
            {"research": {"query": "", "route": "PRIVATE"}},
            {"research": {"query": 5, "route": "PRIVATE"}},
            {"research": {"query": "x" * 1001, "route": "PRIVATE"}},
            {"research": {"query": "x\x00y", "route": "PRIVATE"}},
            {"research": {"query": "x", "route": "PRIVATE", "extra": 1}},
        ):
            self.assertIsNone(brain_core_map.core_plan("research.search", bad), bad)


class ResearchEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        before = list(logging.getLogger().handlers)
        self.addCleanup(self.temp.cleanup)
        with patch.object(engine_runtime, "DATA_DIR", Path(self.temp.name)):
            self.ctx = engine_runtime.EngineContext()
        # EngineContext açtığı log dosyasını kapatmaz; Windows geçici klasörü
        # silemez (WinError 32). Temizlik, temp silmeden önce çalışır (T86).
        self.addCleanup(detach_new_log_handlers, before)
        self.addCleanup(self.ctx._prefetch_pool.shutdown, wait=False, cancel_futures=True)
        self.owner = self.ctx.profile.slug
        self.ctx.system_control = Mock(windows_settings=Mock(return_value=None))

    def run_text(self, text):
        rid = "b4d-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        raw = envelope(actions=[action(capability_id="research.search",
            arguments={"research": {"query": text, "route": "PRIVATE"}})])
        p1, p2, p3, p4 = eligible(self.owner)
        with p1, p2, p3, p4, routed_response(raw), requests_state.activate(self.owner, rid), \
             patch("modules.goal_executor.run", return_value="BULGU") as run:
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid, text=text, source="yazı")
            handle = Mock(wraps=self.ctx.handle)
            out, feedback, _ = core_brain_adapter.handoff(self.ctx, entry, handle, text)
        return entry, out, handle, run, feedback

    def test_prepare_handoff_runs_explicit_research_through_core_task(self):
        for text in ("son yapay zeka haberlerini araştır", "bu hafta yapay zeka haberlerini araştır"):
            entry, out, handle, run, feedback = self.run_text(text)
            self.assertEqual(entry.understanding.capability_hint, "research.search", text)
            self.assertEqual(out, "BULGU", text)
            run.assert_called_once_with(self.ctx, text)
            self.assertFalse(handle.called, text)
            self.assertEqual(feedback.result_status, "handled")

    def test_brain_query_rewrite_never_becomes_executable_text(self):
        text = "deprem haberlerini araştır"
        rid = "b4d-forge-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        raw = envelope(actions=[action(capability_id="research.search",
            arguments={"research": {"query": text, "route": "PRIVATE"}})])
        p1, p2, p3, p4 = eligible(self.owner)
        with p1, p2, p3, p4, routed_response(raw), requests_state.activate(self.owner, rid), \
             patch("modules.goal_executor.run", return_value="BULGU") as run:
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid, text=text, source="yazı")
            forged = dataclasses.replace(
                entry.understanding,
                arguments={"research": {"query": "başka bir şey", "route": "PRIVATE"}},
            )
            entry = dataclasses.replace(entry, understanding=forged)
            out, _, _ = core_brain_adapter.handoff(self.ctx, entry, Mock(wraps=self.ctx.handle), text)
        self.assertEqual(out, "BULGU")
        run.assert_called_once_with(self.ctx, text)


if __name__ == "__main__":
    unittest.main()
