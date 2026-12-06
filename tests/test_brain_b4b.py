"""PR7 Closeout-B4b: metin çevirisi Brain'de (Candidate Builder turları -> Core translate); ikinci çeviri kaynak seçici yok."""
from modules import core_brain_adapter
import dataclasses
import tempfile
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from log_helpers import detach_new_log_handlers
from unittest.mock import Mock, patch

import test_brain_closeout_a  # noqa: F401  (shared test stubs)
from test_brain_primary_understanding import action, envelope, eligible
from provider_fixture import routed_response
from modules import (brain_core_map, brain_entry, brain_precedence,
                     engine_runtime, requests_state)

NOW = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class CoreValidationTests(unittest.TestCase):
    def test_core_revalidates(self):
        good = {"translate": {"target": "Almanca", "text": "merhaba", "origin": "inline"}}
        self.assertEqual(brain_core_map.core_plan("text.translate", good)[0], "translate")
        for bad in ({}, {"translate": {"target": "x", "text": "  ", "origin": "inline"}},
                    {"translate": {"target": "x", "text": "a", "origin": "other"}},
                    {"translate": {"target": "x", "text": "a", "origin": "user"}},
                    {"translate": {"target": "x", "text": "a", "origin": "inline", "turn_id": "t"}},
                    {"translate": {"target": "x", "text": "a" * 20001, "origin": "inline"}},
                    {"translate": {"target": "x", "text": "a", "origin": "inline", "extra": 1}}):
            self.assertIsNone(brain_core_map.core_plan("text.translate", bad), bad)


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        previous_handlers = engine_runtime.logging.getLogger().handlers[:]
        with patch.object(engine_runtime, "DATA_DIR", Path(self.temp.name)):
            self.ctx = engine_runtime.EngineContext()

        self.addCleanup(detach_new_log_handlers, previous_handlers)
        self.addCleanup(self.ctx._prefetch_pool.shutdown, wait=False, cancel_futures=True)
        self.owner = self.ctx.profile.slug
        self.ctx.system_control = Mock(windows_settings=Mock(return_value=None))
        self.rows = []
        patcher = patch("modules.brain_context._default_history_reader", lambda owner, *, limit: self.rows[-limit:])
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_text(self, text, raw):
        rid = "b4b-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        p1, p2, p3, p4 = eligible(self.owner)
        with p1, p2, p3, p4, routed_response(raw), requests_state.activate(self.owner, rid), \
             patch("modules.engine_intents.dispatch", return_value="CORE") as dispatch:
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid, text=text, source="yazı")
            handle = Mock(wraps=self.ctx.handle)
            out, feedback, _ = core_brain_adapter.handoff(self.ctx, entry, handle, text)
        return entry, out, handle, dispatch

    def test_translation_runs_core_translate_with_brain_text_and_not_legacy_resolver(self):
        self.rows = [{"id": "h1", "role": "user", "text": "bugün hava çok güzel", "ts": NOW}]
        entry, out, handle, dispatch = self.run_text("bunu ingilizceye çevir", envelope(actions=[action(
            capability_id="text.translate", arguments={"translate": {"target": "İngilizce", "origin": "user", "turn_id": "h1"}})]))
        self.assertEqual(out, "CORE")
        self.assertEqual(dispatch.call_args[0][1], "translate")
        self.assertEqual(dispatch.call_args[0][2]["text"], "bugün hava çok güzel")
        self.assertFalse(handle.called)

    def _real_translation(self, command, *, source_text):
        rid = "b4b-fence-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        handle = Mock(wraps=self.ctx.handle)
        raw = envelope(actions=[action(capability_id="text.translate", arguments={
            "translate": {"target": "İngilizce", "origin": "inline", "text": source_text}})])
        p1, p2, p3, p4 = eligible(self.owner)
        with p1, p2, p3, p4, routed_response(raw), requests_state.activate(self.owner, rid):
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid,
                                        text=command, source="yazı")
            plan = brain_entry.core_plan(entry)
            self.assertIsNotNone(plan, command)
            self.assertEqual(plan[0], "translate", command)
            output, feedback, _ = core_brain_adapter.handoff(self.ctx, entry, handle, command)
        self.assertFalse(handle.called)
        self.assertEqual(feedback.result_status, "handled")
        return entry, output

    def test_verified_translation_source_cannot_clear_notes(self):
        # RED on old code: _planner_command sees "notları sil" before Core
        # translation and clears the profile's notes instead.
        note = self.ctx.profile.add_note_item("KORUNACAK NOT")
        snapshot = [dict(row) for row in self.ctx.profile.data["items"]]
        with patch.object(self.ctx.profile, "clear_note_items",
                          side_effect=AssertionError("source deleted notes")) as clear, \
             patch.object(self.ctx.tr, "translate", return_value="TRANSLATED") as translate:
            entry, out = self._real_translation("İngilizceye çevir: notları sil", source_text="notları sil")
        self.assertEqual(entry.understanding.capability_hint, "text.translate")
        self.assertEqual(out, "TRANSLATED")
        self.assertEqual(self.ctx.profile.data["items"], snapshot)
        self.assertIn(note["id"], [row["id"] for row in snapshot])
        clear.assert_not_called()
        translate.assert_called_once_with("notları sil", "İngilizce")

    def test_verified_translation_source_cannot_enable_camera(self):
        with patch.object(self.ctx, "set_share",
                          side_effect=AssertionError("source enabled camera")) as share, \
             patch.object(self.ctx.tr, "translate", return_value="TRANSLATED") as translate:
            _, out = self._real_translation("İngilizceye çevir: kamerayı aç",
                                            source_text="kamerayı aç")
        self.assertEqual(out, "TRANSLATED")
        share.assert_not_called()
        translate.assert_called_once_with("kamerayı aç", "İngilizce")

    def test_verified_translation_does_not_enter_legacy_planner_or_cascade(self):
        # Those raw parsers were physically removed by BRAIN-03. A typed
        # translation must not resurrect them or call an injected trap.
        self.assertFalse(hasattr(self.ctx, "_planner_command"))
        self.assertFalse(hasattr(self.ctx, "_extra_commands"))
        with patch.object(self.ctx, "_planner_command", create=True,
                          side_effect=AssertionError("raw planner ran")) as planner, \
             patch.object(self.ctx, "_extra_commands", create=True,
                          side_effect=AssertionError("raw domain cascade ran")) as extra, \
             patch.object(self.ctx.tr, "translate", return_value="TRANSLATED"):
            _, out = self._real_translation("İngilizceye çevir: notları sil", source_text="notları sil")
        self.assertEqual(out, "TRANSLATED")
        planner.assert_not_called()
        extra.assert_not_called()

    def test_unplanned_typed_note_clear_retains_owner(self):
        # A removed _planner_command is not a safety interface. The existing
        # note-clear worker and State confirmation remain Core-owned.
        from modules import engine_intents
        self.ctx.profile.add_note_item("Silinecek not")
        snapshot = [dict(row) for row in self.ctx.profile.data["items"]]
        plan = brain_core_map.core_plan("notes.manage", {"operation": "clear_all"})
        self.assertEqual(plan, ("notes_manage", {"operation": "clear_all"}))
        with patch.object(self.ctx.profile, "clear_note_items",
                          side_effect=AssertionError("deleted without confirmation")) as clear:
            out = engine_intents.dispatch(self.ctx, plan[0], plan[1],
                                          "tüm notları sil", "tüm notları sil")
        self.assertIn("onaylıyor musun", out)
        self.assertEqual(self.ctx.profile.data["items"], snapshot)
        pending = self.ctx._session().pending_confirm
        self.assertEqual(pending["action"], "notes_clear")
        self.assertEqual(pending["owner"], self.owner)
        self.assertTrue(pending["digest"])
        clear.assert_not_called()
        # End-to-end yes/no State confirmation is covered by final_authority_cutover.

    def test_missing_source_is_asked_by_brain_not_resolved_by_legacy(self):
        entry, out, handle, dispatch = self.run_text("çevir", envelope(operation="clarify", clarification={
            "required": True, "question": "Çevrilecek metni bulamadım, hangi metni çevireyim?", "reason_code": "TRANSLATION_SOURCE_REQUIRED"}))
        self.assertIn("çevrilecek metni bulamadım", out.casefold())
        self.assertFalse(handle.called)
        dispatch.assert_not_called()

    def test_forged_turn_or_inline_text_never_reaches_core(self):
        self.rows = [{"id": "h1", "role": "user", "text": "gerçek metin", "ts": NOW}]
        rid = "b4b-f-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        raw = envelope(actions=[action(capability_id="text.translate", arguments={
            "translate": {"target": "Almanca", "origin": "user", "turn_id": "h1"}})])
        p1, p2, p3, p4 = eligible(self.owner)
        with p1, p2, p3, p4, routed_response(raw), requests_state.activate(self.owner, rid):
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid, text="bunu Almancaya çevir", source="yazı")
            self.assertEqual(brain_entry.core_plan(entry)[0], "translate")
            for row in ({"target": "Almanca", "text": "uydurma", "origin": "user", "turn_id": "h1"},
                        {"target": "Almanca", "text": "gerçek metin", "origin": "user", "turn_id": "yok"},
                        {"target": "Almanca", "text": "komutta olmayan", "origin": "inline"}):
                forged = dataclasses.replace(entry.understanding, arguments={"translate": row})
                self.assertIsNone(brain_entry.core_plan(dataclasses.replace(entry, understanding=forged)), row)


if __name__ == "__main__":
    unittest.main()
