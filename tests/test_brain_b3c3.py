"""PR7 Closeout-B3c-3: notes.read -> Core notes_read (read-only; all notes or one resolved note id)."""
from modules import core_brain_adapter
import logging
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from test_brain_primary_understanding import action, envelope, eligible
from provider_fixture import routed_response

import test_brain_closeout_a  # noqa: F401  (shared test stubs)
from log_helpers import detach_new_log_handlers  # noqa: F401  (log kilidi temizliği)
from modules import brain_core_map, brain_entry, brain_precedence, engine_runtime, requests_state


class CoreValidationTests(unittest.TestCase):
    def test_core_revalidates(self):
        self.assertEqual(brain_core_map.core_plan("notes.read", {"notes": {"which": "all"}}),
                         ("notes_read", {"which": "all"}))
        self.assertEqual(brain_core_map.core_plan("notes.read", {"notes": {"which": "one", "id": " n7 "}}),
                         ("notes_read", {"which": "one", "id": "n7"}))
        for bad in ({}, {"notes": {"which": "one"}}, {"notes": {"which": "all", "id": "x"}},
                    {"notes": {"which": "delete"}}, {"notes": {"which": "one", "id": 7}},
                    {"notes": {"which": "all", "extra": 1}}, {"notes": "all"}):
            self.assertIsNone(brain_core_map.core_plan("notes.read", bad), bad)


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        before = list(logging.getLogger().handlers)
        self.addCleanup(self.temp.cleanup)
        with patch.object(engine_runtime, "DATA_DIR", Path(self.temp.name)):
            self.ctx = engine_runtime.EngineContext()
        # EngineContext kendi log dosyasını açıyor; kapatılmazsa Windows geçici
        # klasörü silemiyor (WinError 32). Temizlik, temp silmeden önce çalışır.
        self.addCleanup(detach_new_log_handlers, before)
        self.addCleanup(self.ctx._prefetch_pool.shutdown, wait=False, cancel_futures=True)
        self.owner = self.ctx.profile.slug
        self.ctx.system_control = Mock(windows_settings=Mock(return_value=None))
        self.ctx.profile.data["items"] = []
        self.first = self.ctx.profile.add_note_item("süt al")
        self.second = self.ctx.profile.add_note_item("diş randevusu")

    def through_brain(self, text, raw):
        rid = "b3c3-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        p1, p2, p3, p4 = eligible(self.owner)
        with p1, p2, p3, p4, routed_response(raw), requests_state.activate(self.owner, rid):
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid, text=text, source="yazı")
            handle = Mock(wraps=self.ctx.handle)
            out, feedback, _ = core_brain_adapter.handoff(self.ctx, entry, handle, text)
        return entry, out, handle

    def real_claim_run(self, text, raw):
        """prepare -> handoff with the REAL brain_precedence.claim (front gates included)."""
        with patch("modules.engine_intents.dispatch", return_value="CORE") as dispatch:
            entry, out, handle = self.through_brain(text, raw)
        core = dispatch.call_args[0][1:3] if dispatch.called else None
        return entry, out, handle, core

    def test_plural_show_reaches_core_instead_of_selfctl_navigation(self):
        for text in ("notlarımı göster", "notları göster", "notlarımı bana göster"):
            raw = envelope(actions=[action(capability_id="notes.read", arguments={"notes": {"which": "all"}})])
            entry, out, handle, core = self.real_claim_run(text, raw)
            self.assertEqual(entry.understanding.arguments["notes"], {"which": "all"}, text)
            self.assertEqual(core, ("notes_read", {"which": "all"}), text)
            self.assertEqual(out, "CORE", text)
            self.assertFalse(handle.called, text)

    def test_single_note_reaches_core_with_its_id_through_real_claim(self):
        self.ctx.profile.data["items"] = [self.second]
        entry, out, handle, core = self.real_claim_run("son notu göster", envelope(actions=[action(
            capability_id="notes.read", arguments={"notes": {"which": "one"}}, reference_slots=["note_0"])]))
        self.assertEqual(core, ("notes_read", {"which": "one", "id": str(self.second["id"])}))
        self.assertEqual(out, "CORE")
        self.assertFalse(handle.called)

    def test_last_note_uses_current_profile_list_position(self):
        entry, out, handle, core = self.real_claim_run("son notu göster", envelope(actions=[action(
            capability_id="notes.read", arguments={"notes": {"which": "one"}}, reference_slots=["note_0"])]))
        self.assertEqual(core, ("notes_read", {"which": "one", "id": str(self.second["id"])}))
        self.assertFalse(entry.understanding.needs_input)

    def test_handoff_rejects_id_not_in_brain_references(self):
        import dataclasses
        self.ctx.profile.data["items"] = [self.second]
        rid = "b3c3-ref-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        raw = envelope(actions=[action(capability_id="notes.read",
            arguments={"notes": {"which": "one"}}, reference_slots=["note_0"])])
        p1, p2, p3, p4 = eligible(self.owner)
        with p1, p2, p3, p4, routed_response(raw), requests_state.activate(self.owner, rid):
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid, text="son notu göster", source="yazı")
            self.assertIsNotNone(brain_entry.core_plan(entry))
            forged = dataclasses.replace(entry.understanding, arguments={"notes": {"which": "one", "id": "forged-id"}})
            self.assertIsNone(brain_entry.core_plan(dataclasses.replace(entry, understanding=forged)))

    def test_unknown_note_id_is_reported_not_guessed(self):
        from modules import engine_intents
        out = engine_intents.dispatch(self.ctx, "notes_read", {"which": "one", "id": "yok"}, "x", "x")
        self.assertEqual(out, "Bu notu bulamadım.")

    def test_one_note_by_id_returns_that_note_only(self):
        from modules import engine_intents
        out = engine_intents.dispatch(self.ctx, "notes_read", {"which": "one", "id": self.second["id"]}, "x", "x")
        self.assertIn("diş randevusu", out)
        self.assertNotIn("süt al", out)


class LogCleanupTests(unittest.TestCase):
    """Kendi log handler'ını kapatmayan EngineContext, Windows'ta geçici klasörü silemez (T83)."""

    def test_context_closes_its_log_handler_before_temp_cleanup(self):
        root = logging.getLogger()
        before = list(root.handlers)
        try:
            root.handlers[:] = []
            case = EndToEndTests('runTest')
            case.setUp()
            added = [h for h in root.handlers if h not in before]
            self.assertEqual(len(added), 1, 'EngineContext tek log handler açmalı')
            log_path = Path(str(getattr(added[0], 'baseFilename', '')))
            case.doCleanups()
            self.assertFalse(log_path.exists(), 'geçici log dosyası silinebilmeliydi')
        finally:
            root.handlers[:] = before

if __name__ == "__main__":
    unittest.main()
