"""PR7 Closeout: remaining natural-language file operations use one Brain target and Core action."""
from modules import core_brain_adapter
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch
from log_helpers import detach_new_log_handlers

from test_brain_primary_understanding import action, envelope, eligible
from provider_fixture import routed_response

import test_brain_closeout_a  # noqa: F401  (shared test stubs)
from modules import brain_core_map, brain_entry, brain_precedence, engine_runtime, nxapi, requests_state


class CoreValidationTests(unittest.TestCase):
    def test_core_validates_operation_and_exact_paths(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            a, b = root / "a.txt", root / "b.txt"
            a.write_text("a", encoding="utf-8")
            b.write_text("b", encoding="utf-8")
            with patch.object(nxapi, "_roots", return_value=[root]):
                expected = {
                    "summarize": {"operation": "summarize", "path": str(a)},
                    "analyze": {"operation": "analyze", "path": str(a)},
                    "open": {"operation": "open", "path": str(a)},
                    "locate": {"operation": "locate", "path": str(a)},
                    "translate": {"operation": "translate", "path": str(a), "target": "İngilizce"},
                    "convert": {"operation": "convert", "path": str(a), "format": "pdf"},
                    "compare": {"operation": "compare", "paths": (str(a), str(b))},
                    "list": {"operation": "list"},
                }
                for operation, args in expected.items():
                    with self.subTest(operation=operation):
                        self.assertEqual(brain_core_map.core_plan("files.read", args), ("file_action", args))

                self.assertIsNone(brain_core_map.core_plan("files.read", {"operation": "open", "path": str(root / "missing.txt")}))
                self.assertIsNone(brain_core_map.core_plan("files.read", {"operation": "convert", "path": str(a), "format": "exe"}))
                self.assertIsNone(brain_core_map.core_plan("files.read", {"operation": "compare", "paths": (str(a), "/etc/passwd")}))
                answer = {"operation": "analyze", "path": str(a), "question": "Kalan bütçe ne kadar?"}
                self.assertEqual(brain_core_map.core_plan("files.read", answer), ("file_action", answer))
                self.assertEqual(brain_core_map.core_plan(
                    "files.read", {"operation": "analyze", "path": str(a), "question": "  Kalan bütçe ne kadar?  "}),
                    ("file_action", answer))
                self.assertIsNone(brain_core_map.core_plan(
                    "files.read", {"operation": "summarize", "path": str(a), "question": "Kalan bütçe ne kadar?"}))
                self.assertIsNone(brain_core_map.core_plan(
                    "files.read", {"operation": "analyze", "path": str(a), "question": "   "}))
                self.assertIsNone(brain_core_map.core_plan(
                    "files.read", {"operation": "analyze", "path": str(a), "question": "Kalan bütçe ne kadar?", "format": "pdf"}))


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        previous_handlers = engine_runtime.logging.getLogger().handlers[:]
        with patch.object(engine_runtime, "DATA_DIR", Path(self.temp.name)):
            self.ctx = engine_runtime.EngineContext()
        self.addCleanup(self.ctx._prefetch_pool.shutdown, wait=False, cancel_futures=True)
        self.addCleanup(detach_new_log_handlers, previous_handlers)
        self.owner = self.ctx.profile.slug
        self.ctx.system_control = Mock(windows_settings=Mock(return_value=None))
        self.file = Path(self.temp.name) / "rapor.txt"
        self.file.write_text("içerik", encoding="utf-8")
        original = brain_entry.build_candidates
        rows = [{"path": str(self.file), "name": "rapor.txt", "ext": ".txt"}]
        candidate_patch = patch.object(
            brain_entry,
            "build_candidates",
            lambda **kw: original(**{**kw, "file_reader": lambda *, limit: rows[:limit]}),
        )
        candidate_patch.start()
        self.addCleanup(candidate_patch.stop)
        roots = patch.object(nxapi, "_roots", return_value=[Path(self.temp.name)])
        roots.start()
        self.addCleanup(roots.stop)

    def through_brain(self, text, raw, handler=None):
        rid = "file-final-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        p1, p2, p3, p4 = eligible(self.owner)
        with p1, p2, p3, p4, routed_response(raw), requests_state.activate(self.owner, rid):
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid, text=text, source="yazı")
            handle = handler or Mock(return_value="LEGACY")
            out, feedback, _ = core_brain_adapter.handoff(self.ctx, entry, handle, text)
        return entry, out, feedback, handle

    def test_canonical_analyze_dispatches_exact_target_without_legacy_resolve_doc(self):
        with patch.object(self.ctx, "_resolve_doc", side_effect=AssertionError("canonical file path must not be reselected"), create=True), \
             patch.object(brain_precedence, "claim", return_value=None), \
             patch("modules.engine_intents.dispatch", return_value="ANALİZ") as dispatch:
            entry, out, feedback, handle = self.through_brain("rapor.txt dosyasını analiz et", envelope(actions=[action(capability_id="files.read", arguments={"operation": "analyze"}, reference_slots=["file_0"])]))
        self.assertEqual(out, "ANALİZ")
        self.assertEqual(feedback.result_status, "handled")
        self.assertEqual(entry.understanding.arguments.get("path"), str(self.file))
        self.assertEqual(dispatch.call_args[0][1], "file_action")
        self.assertEqual(dispatch.call_args[0][2], {"operation": "analyze", "path": str(self.file)})
        handle.assert_not_called()

    def test_exact_quoted_ui_file_command_still_beats_canonical_plan(self):
        text = f'"{self.file}" dosyasını özetle'
        with patch.object(self.ctx, "_file_command", return_value="DÜĞME", create=True), \
             patch("modules.engine_intents.dispatch", return_value="CORE") as dispatch:
            _entry, out, _feedback, _handle = self.through_brain(text, envelope(actions=[action(capability_id="files.read", arguments={"operation": "summarize"}, reference_slots=["file_0"])]))
        self.assertEqual(out, "DÜĞME")
        dispatch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
