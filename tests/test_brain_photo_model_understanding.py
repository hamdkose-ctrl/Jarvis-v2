"""BRAIN-02 — üretim yüzey paritesi: photo turu ve kota, birincil zarfın dışında kalamaz.

İki dikiş birlikte ölçülür: (1) AST ile üretim çağrı sitelerinin kendisi (yüzey gerçekten
bayrağı geçiyor mu), (2) gerçek `EngineContext` + canonical photo artifact üzerinden davranış
(zarf çalıştığında photo kararı ve yetkisi bozuluyor mu). Zarf taşıması `smart_router.run`
düzeyinde taklit edilir; anlamlandırma, çitler, `core_plan` ve photo executor gerçektir.
"""
from __future__ import annotations
from modules import core_brain_adapter
from provider_fixture import routed_response, routed_plan

import ast
import inspect
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import test_brain_closeout_a  # noqa: F401  (shared test stubs)
import test_brain_production_entry as fixtures  # noqa: F401  (import ordering fixtures)
from test_brain_photo_core_cutover import PHOTO, EVIL, _PhotoHarness

from modules import brain_entry, engine_live_brain, engine_loop, requests_state
from modules import brain_model_understanding as model
from modules import failure_policy
from modules.brain_contracts import (
    Confidence, ContextReference, ConversationRelation, RequestKind, TemporalNeed,
    UnderstandingResult,
)
from modules.brain_model_understanding import SCHEMA_VERSION
from modules.brain_capabilities import PHOTO_CAPABILITY

REPO = Path(__file__).resolve().parents[1]

ENVELOPE_KEYS = ("schema_version", "operation", "conversation_relation", "temporal_need",
                 "target_goal_ids", "goal", "actions", "clarification", "confidence")


def photo_envelope(operation="chat", *, actions=(), confidence="LOW", **changes) -> str:
    """Photo turunun karar alanları: artifact devamı CONTINUE_ACTIVE, confidence HIGH doğar."""
    changes.setdefault("conversation_relation", "CONTINUE_ACTIVE")
    changes.setdefault("temporal_need", "UNSURE")
    return envelope(operation, actions=actions, confidence=confidence, **changes)


def envelope(operation="chat", *, actions=(), confidence="LOW", **changes) -> str:
    values = {
        "schema_version": SCHEMA_VERSION,
        "operation": operation,
        "conversation_relation": "NEW_REQUEST",
        "temporal_need": "UNSURE",
        "target_goal_ids": [],
        "goal": None,
        "actions": list(actions),
        "clarification": {"required": False, "question": None, "reason_code": None},
        "confidence": confidence,
    }
    assert set(changes) <= set(ENVELOPE_KEYS)
    values.update(changes)
    return json.dumps(values)


def photo_action(arguments: dict, *, action_id="a1") -> dict:
    return {
        "action_id": action_id,
        "capability_id": PHOTO_CAPABILITY,
        "arguments": arguments,
        "reference_slots": [],
        "depends_on": [],
    }


def _prepare_calls(tree: ast.AST, *, bare_names_in: str | None = None) -> list[ast.Call]:
    """All canonical Brain entry sites: prepare or JSON-only prepare_json.

    The JSON boundary must not silently bypass semantic admission by merely
    renaming the original preparation call.
    """
    rows = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        func = call.func
        if isinstance(func, ast.Attribute) and func.attr in {"prepare", "prepare_json"}:
            holder = func.value
            name = holder.id if isinstance(holder, ast.Name) else getattr(holder, "attr", "")
            if name == "brain_entry":
                rows.append(call)
        elif bare_names_in and isinstance(func, ast.Name) and func.id in {"prepare", "prepare_json"}:
            rows.append(call)
    return rows


class ProductionPrepareSiteTests(unittest.TestCase):
    def test_all_production_entry_surfaces_share_the_same_unconditional_api(self):
        self.assertNotIn("model_understanding", inspect.signature(brain_entry.prepare).parameters)
        self.assertNotIn("model_understanding", inspect.signature(brain_entry.prepare_json).parameters)
        for function in (engine_loop.main, engine_live_brain._live_command, core_brain_adapter.run_step):
            calls = _prepare_calls(ast.parse(inspect.getsource(function)), bare_names_in="core")
            self.assertTrue(calls, function.__name__)
            for call in calls:
                self.assertNotIn("model_understanding", {kw.arg for kw in call.keywords})


class PhotoTurnEnvelopeTests(_PhotoHarness):
    """Photo turu zarfla birlikte de aynı canonical kararı ve aynı yetki sınırlarını taşır."""

    def free_route(self):
        return (
            patch("modules.llm.current_user", return_value=self.owner),
            patch("modules.llm.provider", return_value="groq"),
            patch("modules.llm.privacy.mode", return_value="normal"),
            patch("modules.smart_router.selection", return_value={"candidates": ["groq"]}),
        )

    def prepare_photo(self, text: str, *, transport=None, exc: BaseException | None = None):
        rid = self._rid("model")
        self.assertTrue(requests_state.register(self.owner, rid))
        artifact = brain_entry.photo_artifact(owner=self.owner, request_id=rid, path=PHOTO)
        p1, p2, p3, p4 = self.free_route()
        run = ({"side_effect": exc} if exc is not None else {"return_value": transport})
        with p1, p2, p3, p4, routed_plan(count=1), patch("modules.llm.dispatch", **run), \
                requests_state.activate(self.owner, rid, complete=False):
            entry = brain_entry.prepare(
                self.ctx, owner=self.owner, request_id=rid, text=text,
                source="telefon", artifact=artifact,
            )
        return entry, rid

    def test_questionless_photo_intake_never_calls_the_primary_model(self):
        rid = self._rid("intake")
        self.assertTrue(requests_state.register(self.owner, rid))
        artifact = brain_entry.photo_artifact(owner=self.owner, request_id=rid, path=PHOTO)
        with patch.object(brain_entry, "apply_model_understanding", side_effect=AssertionError("no question")) as model, \
                requests_state.activate(self.owner, rid, complete=False):
            entry = brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid,
                                        text="", source="telefon", artifact=artifact)
        model.assert_not_called()
        self.assertIsNone(entry.understanding)
        self.executor.assert_not_called()

    def test_model_chat_does_not_launch_a_photo_effect(self):
        entry, _rid = self.prepare_photo("Bunu analiz et", transport=photo_envelope())
        self.assertIs(entry.understanding.request_kind, RequestKind.CHAT)
        self.assertIsNone(brain_entry.core_plan(entry))
        self.executor.assert_not_called()

    def test_model_selected_photo_action_binds_owner_artifact_and_executes_once(self):
        raw = photo_envelope(
            "direct_action", confidence="HIGH",
            actions=[photo_action({"operation": "analyze"})])
        entry, _rid = self.prepare_photo("Bunu analiz et", transport=raw)
        plan = brain_entry.core_plan(entry)
        self.assertEqual(plan[0], "photo_action")
        self.assertEqual(plan[1]["photo"], PHOTO)
        output, result, job_id = self.run_core(entry)
        self.assertEqual(output, "PHOTO OK")
        self.assertIsNone(job_id)
        self.executor.assert_called_once()
        self.assertEqual(self.executor.call_args.args[1:3], (PHOTO, "analyze"))
        self.assertEqual(result.result_status, "handled")

    def test_pending_photo_model_continuation_executes_only_the_observed_photo(self):
        raw = photo_envelope("direct_action", confidence="HIGH",
                             actions=[photo_action({"operation": "analyze"})])
        p1, p2, p3, p4 = self.free_route()
        with p1, p2, p3, p4, routed_response(raw):
            entry, _ = self.prepare_pending("analiz et")
        self.assertTrue(brain_entry.photo_followup_owned(entry))
        plan = brain_entry.core_plan(entry)
        self.assertEqual(plan[1]["pending_photo_snapshot"]["origin_request_id"], "old-photo")
        output, feedback, _ = self.run_core(entry)
        self.assertEqual(output, "PHOTO OK")
        self.assertEqual(feedback.result_status, "handled")
        self.executor.assert_called_once()
        self.assertNotIn(self.owner, self.ctx._pending_photo)

    def test_replaced_pending_photo_at_same_path_cannot_be_executed_or_cleared(self):
        raw = photo_envelope("direct_action", confidence="HIGH",
                             actions=[photo_action({"operation": "analyze"})])
        p1, p2, p3, p4 = self.free_route()
        with p1, p2, p3, p4, routed_response(raw):
            entry, _ = self.prepare_pending("analiz et")
        self.assertTrue(brain_entry.photo_followup_owned(entry))
        replacement = {**self.ctx._pending_photo[self.owner], "origin_request_id": "replacement"}
        self.ctx._pending_photo[self.owner] = replacement
        output, feedback, _ = self.run_core(entry)
        self.assertIn("fotoğraf değişti", output)
        self.assertEqual(feedback.result_status, "failed")
        self.executor.assert_not_called()
        self.assertEqual(self.ctx._pending_photo[self.owner], replacement)

    def test_model_cannot_point_a_photo_operation_at_another_file(self):
        raw = photo_envelope(
            "direct_action", confidence="HIGH",
            actions=[photo_action({"operation": "analyze", "photo": EVIL})])
        entry, _rid = self.prepare_photo("Bunu analiz et", transport=raw)
        self.assertIsNone(brain_entry.core_plan(entry))
        self.executor.assert_not_called()
        self.assertIn("MODEL_PROPOSAL_REJECTED", entry.understanding.reason_codes)

    def test_photo_action_without_operation_cannot_inherit_old_regex_guess(self):
        raw = photo_envelope(
            "direct_action", confidence="HIGH", actions=[photo_action({})])
        entry, _rid = self.prepare_photo("Bunu analiz et", transport=raw)
        self.assertIsNone(brain_entry.core_plan(entry))
        self.executor.assert_not_called()
        self.assertIn("MODEL_PROPOSAL_REJECTED", entry.understanding.reason_codes)

    def test_quota_exhaustion_fails_closed_without_photo_execution(self):
        error = failure_policy.ProviderExhaustedError(
            "Uygun ücretsiz model yanıt vermedi. HTTP 429 kota. Ücretli modele geçilmedi.")
        entry, _rid = self.prepare_photo("Bunu analiz et", exc=error)
        self.assertIsNone(brain_entry.core_plan(entry))
        self.assertIn("MODEL_UNAVAILABLE", entry.understanding.reason_codes)
        self.executor.assert_not_called()

    def test_user_cancellation_in_the_photo_envelope_is_not_becoming_chat(self):
        with self.assertRaises(requests_state.Cancelled):
            self.prepare_photo("Bunu analiz et", exc=requests_state.Cancelled("iptal"))
        self.assertEqual(self.executor.call_count, 0)

    def test_no_free_route_means_the_photo_turn_never_calls_a_model(self):
        rid = self._rid("noroute")
        self.assertTrue(requests_state.register(self.owner, rid))
        artifact = brain_entry.photo_artifact(owner=self.owner, request_id=rid, path=PHOTO)
        p1, p2, _p3, p4 = self.free_route()
        with p1, p2, p4, patch("modules.smart_router.selection",
                               return_value={"candidates": ["ollama"]}), \
                patch("modules.llm.dispatch") as run, \
                requests_state.activate(self.owner, rid, complete=False):
            entry = brain_entry.prepare(
                self.ctx, owner=self.owner, request_id=rid, text="Bunu analiz et",
                source="telefon", artifact=artifact,
            )
        run.assert_not_called()
        self.assertIsNone(brain_entry.core_plan(entry))
        self.assertIn("MODEL_UNAVAILABLE", entry.understanding.reason_codes)
        self.executor.assert_not_called()


class PhotoEnvelopeAuthorityTests(unittest.TestCase):
    """Zarf dikişi: photo argümanı modelin yazabileceği bir alan değildir, devam kararı bozulamaz."""

    OWNER = "hamdi"
    RID = "req-photo-authority"

    def photo_result(self):
        return UnderstandingResult(
            owner=self.OWNER,
            request_id=self.RID,
            request_kind=RequestKind.CAPABILITY,
            capability_hint=PHOTO_CAPABILITY,
            arguments={"operation": "analyze", "photo": PHOTO, "question": "",
                       "original_text": "Bunu analiz et"},
            references=(ContextReference(id="photo:" + PHOTO, kind="photo",
                                         source="engine_queue.photo", owner=self.OWNER,
                                         provenance={"path": PHOTO,
                                                     "origin_request_id": self.RID}),),
            conversation_relation=ConversationRelation.CONTINUE_ACTIVE,
            temporal_need=TemporalNeed.UNSURE,
            confidence=Confidence.HIGH,
            needs_input=False,
            ambiguities=(),
        )

    def ask(self, raw, *, text="Bunu analiz et", photo_path=PHOTO):
        p1, p2, p3, p4 = (
            patch("modules.llm.current_user", return_value=self.OWNER),
            patch("modules.llm.provider", return_value="groq"),
            patch("modules.llm.privacy.mode", return_value="normal"),
            patch("modules.smart_router.selection", return_value={"candidates": ["groq"]}),
        )
        with p1, p2, p3, p4, routed_response(raw):
            return model.propose(owner=self.OWNER, text=text,
                                 current=self.photo_result(),
                                 arguments=self.photo_result().arguments,
                                 protected_relation=True,
                                 photo_path=photo_path)

    def test_a_model_supplied_photo_target_is_not_a_valid_proposal(self):
        self.assertIsNone(self.ask(photo_envelope(
            "direct_action", confidence="HIGH",
            actions=[photo_action({"operation": "analyze", "photo": EVIL})])))

    def test_model_action_binds_the_canonical_photo_without_a_model_path(self):
        proposal = self.ask(photo_envelope(
            "direct_action", confidence="HIGH",
            actions=[photo_action({"operation": "analyze"})]))
        self.assertIsNotNone(proposal)
        self.assertEqual(dict(proposal.actions[0].arguments)["photo"], PHOTO)
        self.assertEqual(dict(proposal.actions[0].arguments)["operation"], "analyze")

    def test_photo_note_text_is_grounded_in_user_utterance(self):
        utterance = "bunu not et: garanti belgesi"
        note = photo_action({"operation": "note", "note_text": "garanti belgesi"})
        raw = photo_envelope("direct_action", confidence="HIGH", actions=[note])
        self.assertIsNone(self.ask(raw, text=utterance),
                          "Ungrounded note text may never be saved.")
        note["argument_sources"] = {"note_text": "garanti belgesi"}
        chosen = self.ask(photo_envelope(
            "direct_action", confidence="HIGH", actions=[note]), text=utterance)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen.actions[0].arguments["note_text"], "garanti belgesi")
        self.assertEqual(chosen.actions[0].arguments["photo"], PHOTO)

    def test_photo_action_without_bound_owner_artifact_cannot_run(self):
        raw = photo_envelope("direct_action", confidence="HIGH",
                             actions=[photo_action({"operation": "analyze"})])
        self.assertIsNone(self.ask(raw, photo_path=None))

    def test_chat_is_non_executing_and_does_not_reclassify_an_image(self):
        proposal = self.ask(photo_envelope("chat", confidence="HIGH"))
        self.assertIsNotNone(proposal)
        self.assertEqual(proposal.operation, "chat")
        self.assertEqual(proposal.actions, ())


if __name__ == "__main__":
    unittest.main()
