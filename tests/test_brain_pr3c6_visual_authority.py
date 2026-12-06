"""PR3C-6 RED tests: chat visual creation must be proposed by canonical Brain.

The current visual_chat keyword detector runs before Understanding and can claim
ordinary text. These tests pin the desired proposal boundary before production
changes: explicit visual creation is a typed capability; asking about a visual
term remains ordinary chat.
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

import test_brain_pr3b_legacy_front_door_authority as pr3b
from modules.brain_contracts import (
    Confidence, ConversationRelation, RequestKind, TemporalNeed, neutral_observation,
)
from modules.brain_core_map import core_plan
from modules.brain_capabilities import VISUAL_CAPABILITY
from modules.brain_model_understanding import apply_model_understanding


OWNER = "hamdi"


class CanonicalVisualProposalTests(unittest.TestCase):
    def test_primary_model_chat_remains_nonexecuting(self):
        from modules.brain_model_understanding import UnderstandingProposal

        result = neutral_observation(owner=OWNER, request_id="visual-authority-test", text="zihin haritası oluştur")
        proposal = UnderstandingProposal(
            operation="chat",
            conversation_relation=ConversationRelation.NEW_REQUEST,
            temporal_need=TemporalNeed.UNSURE,
            confidence=Confidence.MEDIUM,
        )
        with patch("modules.brain_model_understanding.propose", return_value=proposal):
            refined = apply_model_understanding(result, "zihin haritası oluştur")
        self.assertIsNot(refined, result)
        self.assertEqual(refined.request_kind, RequestKind.CHAT)
        self.assertIsNone(refined.capability_hint)
        self.assertEqual(refined.actions, ())

    def test_core_rejects_unknown_visual_kind(self):
        self.assertIsNone(core_plan(VISUAL_CAPABILITY, {"kind": "arbitrary", "original_text": "görsel oluştur"}))

class VisualCoreDispatchTests(pr3b._RawDoorHarness):
    def test_chat_visual_request_reaches_core_and_only_opens_source_question(self):
        from modules import visual_chat

        with patch.object(visual_chat.visual_commands, "create_visual") as create_visual:
            entry, out, _handle, _feedback = self.turn("zihin haritası oluştur")

        self.assertIs(entry.understanding.request_kind, RequestKind.CAPABILITY)
        self.assertEqual(entry.understanding.capability_hint, VISUAL_CAPABILITY)
        self.assertIn("sohbetten mi, dosyadan mı", out)
        self.assertEqual(
            self.ctx._session().pending_visual,
            {"text": "zihin haritası oluştur", "kind": "mindmap", "stage": "source"},
        )
        create_visual.assert_not_called()
        self.ctx._extra_commands.assert_not_called()



class VisualConversationRoundTripTests(pr3b._RawDoorHarness):
    def test_brain_state_core_worker_round_trip_uses_the_bound_source_answer(self):
        from modules.visual_commands import VisualResult

        fake = VisualResult(kind="mindmap", label="zihin haritası", path="/x/mindmap.png")
        with patch("modules.visual_commands.create_visual", return_value=fake) as generate, \
             patch.object(self.ctx.history, "read", return_value=[
                 {"text": "Birinci adım"}, {"text": "İkinci adım"},
             ]) as history_read:
            first, question, _handle, first_feedback = self.turn("zihin haritası oluştur")
            self.assertEqual(first.understanding.capability_hint, VISUAL_CAPABILITY)
            self.assertIn("sohbetten mi, dosyadan mı", question)
            self.assertEqual(first_feedback.result_status, "needs_input")
            self.assertIsNotNone(self.ctx._session().pending_visual)

            second, output, _handle, second_feedback = self.turn("sohbetten")
        self.assertTrue(second.state_gate.matched)
        self.assertEqual(second.state_gate.protocol, "session.pending_visual.select")
        self.assertEqual(second.state_gate.selection, "chat")
        self.assertIn("/x/mindmap.png", output)
        self.assertIsNone(self.ctx._session().pending_visual)
        self.assertEqual(second_feedback.result_status, "handled")
        generate.assert_called_once_with(
            "zihin haritası oluştur", "Birinci adım\nİkinci adım",
            slug=self.owner, kind="mindmap",
        )
        history_read.assert_called_once()

    def test_second_visual_request_does_not_overwrite_the_first_pending_source(self):
        first, _question, _handle, _feedback = self.turn("zihin haritası oluştur")
        pending_before = dict(self.ctx._session().pending_visual)
        second, reply, _handle, _feedback = self.turn("infografik hazırla")
        self.assertEqual(second.understanding.capability_hint, VISUAL_CAPABILITY)
        self.assertEqual(self.ctx._session().pending_visual, pending_before)
        self.assertIn("önce bekleyen zihin haritası", reply.casefold())
        self.assertNotEqual(first.request_id, second.request_id)

    def test_file_source_answer_uses_the_existing_explicit_file_button(self):
        with patch("modules.visual_commands.create_visual") as generate:
            self.turn("zihin haritası oluştur")
            second, reply, _handle, feedback = self.turn("dosyadan olsun")
        self.assertTrue(second.state_gate.matched)
        self.assertEqual(second.state_gate.selection, "file")
        self.assertIn("Dosyayı sohbete ekle", reply)
        self.assertIsNone(self.ctx._session().pending_visual)
        self.assertEqual(feedback.result_status, "handled")
        generate.assert_not_called()

if __name__ == "__main__":
    unittest.main()
