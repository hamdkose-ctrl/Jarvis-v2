"""PR3C-2: Core reddi ham kapıya düşmez; açıklama sorusu etki yetkisi taşımaz.

Ölçülen taban (`d03b944`, yalıtılmış kanonical zincir):

- Kanonical öneri Core'da doğrulanmadığında (`core_plan` None) `handoff` kontrolü
  `handler(command)`'a bırakıyordu. Tam tipli çeviri önerisi (`text.translate`) reddedilince
  ham `_extra_commands` cevabı kullanıcıya dönüyordu (`HAM KAPI CEVABI`), feedback ise `handled`
  diyordu: reddin üzerine etki ve sahte başarı.
- `dosya taşımak güvenli mi?` ve `mail göndermenin riskleri neler?` EXPLANATION_REQUEST
  taşımıyordu; tur ham kapıların tamamını dolaşıyordu.
- `dolar kaç tl ne demek?` hem EXPLANATION_REQUEST hem `research.search` ipucu taşıyordu:
  tanım sorusu `task` planına dönüşüp Goal yürütmesi başlatıyordu.

Üretim zinciri geçici profil ve günlükle sınanır. Açıklama soruları sohbete gider.
Core'un reddettiği tipli öneriler ve model kesintisinde doğrulanamayan istekler işlem başlatmaz.
"""
from __future__ import annotations

import uuid
import unittest
from unittest.mock import Mock, patch

import test_brain_pr3b_legacy_front_door_authority as b3b
from modules import brain_core_map, brain_entry, requests_state
from modules.brain_contracts import RequestKind
from modules.brain_understanding import EXPLANATION_REQUEST_CODE

REJECTED_MESSAGE = "güvenli biçimde doğrulayamadım"


class _Pr3c2Harness(b3b._RawDoorHarness):
    """PR3B yalıtılmış hattı + tur başına sıfırlanan kapı/etki defteri."""

    def reset(self) -> None:
        for name in b3b.RAW_DOORS:
            getattr(self.ctx, name).reset_mock()
        for mock in self.seams.values():
            mock.reset_mock()
        self.door.reset_mock()
        self.run_goal.reset_mock()
        self.ctx._mail_handle.reset_mock()
        self.ctx._web_search.reset_mock()
        self.ctx._screen_ocr.reset_mock()
        self.ctx._copy_text.reset_mock()
        self.ctx.tr.reset_mock()

    def owner_silent(self) -> list[str]:
        return self.silent("modules.folder_analysis", "modules.file_ops", "modules.pc_guide",
                           "modules.task_agents", "modules.watcher",
                           "modules.learning", "modules.finance", "modules.selfctl",
                           "modules.notify", "modules.worktrack", "modules.handoff")

    def codes(self, entry) -> tuple[str, ...]:
        return tuple(entry.understanding.reason_codes)

    def _entry(self, text: str):
        rid = "pr3c2-" + uuid.uuid4().hex[:8]
        requests_state.register(self.owner, rid)
        with requests_state.activate(self.owner, rid):
            return brain_entry.prepare(self.ctx, owner=self.owner, request_id=rid, text=text, source="yazı")

    def superseded(self, text: str) -> bool | None:
        with brain_entry.bind(self._entry(text)):
            return brain_entry.goal_question_superseded(self.ctx)


class CoreRejectionFenceTests(_Pr3c2Harness):
    """Kanonical reddedilmiş tam tipli öneri ham kapıdan ikinci kez yürütülemez (§2)."""

    def _reject(self, text: str):
        self.reset()
        self.ctx._extra_commands = Mock(return_value="HAM KAPI CEVABI")
        with patch.object(brain_entry, "core_plan", lambda entry: None):
            return self.turn(text)

    def test_a_rejected_typed_proposal_never_reaches_the_raw_gate(self):
        entry, out, _handle, _ = self._reject("şu notu ingilizceye çevir")
        self.assertIs(entry.understanding.request_kind, RequestKind.CAPABILITY)
        self.assertIn("translate", entry.understanding.arguments)
        self.assertNotIn("HAM KAPI CEVABI", str(out))
        self.assertIn(REJECTED_MESSAGE, str(out))
        self.ctx._extra_commands.assert_not_called()
        self.assertEqual(self.turn_texts, [])
        self.assertEqual(self.silent("modules.file_ops", "modules.folder_analysis"), [])

    def test_the_rejection_is_a_structured_failure_not_a_false_success(self):
        _entry, _out, _handle, feedback = self._reject("şu notu ingilizceye çevir")
        self.assertEqual(feedback.result_status, "failed")
        self.assertEqual(feedback.reason_code, "CORE_PROPOSAL_REJECTED")

    def test_a_rejected_typed_proposal_runs_no_capability_effect(self):
        self._reject("şu notu ingilizceye çevir")
        self.ctx.tr.translate.assert_not_called()
        self.run_goal.assert_not_called()

    def test_incomplete_requests_do_not_reopen_the_old_cascade_on_model_outage(self):
        from modules import brain_model_understanding
        for text in ("beni uyar", "dosyayı aç", "raporda ara"):
            with self.subTest(text=text), \
                 patch.object(brain_model_understanding, "propose", return_value=None):
                self.reset()
                entry, out, _handler, feedback = self.turn_real(
                    text, model_understanding=True)
                self.assertIn("MODEL_UNAVAILABLE", entry.understanding.reason_codes)
                self.assertEqual(feedback.result_status, "failed")
                self.assertEqual(feedback.reason_code, "BRAIN_MODEL_UNAVAILABLE")
                self.assertIn("model", str(out).casefold())
                self.ctx._extra_commands.assert_not_called()
                self.run_goal.assert_not_called()

    def test_a_validated_typed_proposal_still_executes_exactly_once(self):
        self.reset()
        entry, out, handle, feedback = self.turn("şu notu ingilizceye çevir")
        self.assertEqual(entry.understanding.capability_hint, "text.translate")
        self.assertEqual(brain_entry.core_plan(entry)[0], "translate")
        self.assertEqual(out, "ÇEVİRİ")
        self.assertEqual(feedback.result_status, "handled")
        self.ctx.tr.translate.assert_called_once()
        # A Core-validated translation owns its source: the legacy raw-text
        # cascade may neither reinterpret it nor produce a second effect.
        self.ctx._extra_commands.assert_not_called()


class ExplanationRequestAuthorityTests(_Pr3c2Harness):
    """Açıklama/risk soruları etki başlatmaz; gerçek istekler kendi sahibinde kalır (§3)."""

    def _explained(self, text: str):
        self.reset()
        entry, out, _handle, _ = self.turn(text)
        self.assertIn(EXPLANATION_REQUEST_CODE, self.codes(entry), text)
        self.assertIs(entry.understanding.request_kind, RequestKind.CHAT, text)
        self.assertIsNone(entry.understanding.capability_hint, text)
        self.assertEqual(out, "CHAT", text)
        self.door.assert_not_called()
        for name in b3b.RAW_DOORS:
            getattr(self.ctx, name).assert_not_called()
        self.assertEqual(self.owner_silent(), [])
        self.run_goal.assert_not_called()
        self.ctx._web_search.assert_not_called()
        return entry

    def test_a_safety_question_is_an_explanation_turn(self):
        self._explained("dosya taşımak güvenli mi?")

    def test_a_risk_question_is_an_explanation_turn(self):
        self._explained("mail göndermenin riskleri neler?")

    def test_a_definition_question_that_mentions_a_market_phrase_starts_no_research(self):
        entry = self._explained("dolar kaç tl ne demek?")
        self.assertEqual(set(entry.understanding.arguments), {"original_text"})

    def test_the_already_closed_explanation_examples_stay_closed(self):
        for text in ("döviz kuru nedir?",
                     "rapor dosyasını belgelerime taşımak ne demek?",
                     "ekrandaki metni okumak nasıl yapılır?",
                     "panoya kopyalamak nedir?"):
            with self.subTest(text=text):
                self._explained(text)

    def test_a_real_research_request_still_reaches_its_owner(self):
        self.reset()
        text = "dolar kaç tl araştır"
        with patch("modules.canonical_planning_queue.enqueue", return_value=("a"*16, "QUEUED")) as enqueue:
            entry, out, _handle, _ = self.turn(text)
        self.assertEqual(entry.understanding.capability_hint, "research.search")
        self.assertNotIn(EXPLANATION_REQUEST_CODE, self.codes(entry))
        self.assertEqual(brain_core_map.core_plan(entry.understanding.capability_hint,
                                                  entry.understanding.arguments)[0], "task")
        self.assertEqual(out, "QUEUED")
        enqueue.assert_called_once_with(self.owner, entry.request_id, text)

    def test_provider_outage_never_converts_unverified_move_or_draft_to_a_goal(self):
        self.reset()
        for text in ("bu dosyayı taşı", "mail taslağı hazırla"):
            with self.subTest(text=text), \
                 patch.object(brain_entry, "apply_model_understanding", side_effect=lambda current, *a, **k: current):
                _, out, _, feedback = self.turn(text, model_understanding=True)
                self.assertIn("işlem başlatmadım", out)
                self.assertEqual(feedback.reason_code, "BRAIN_MODEL_UNAVAILABLE")
        self.run_goal.assert_not_called()
        self.door.assert_not_called()

    def test_a_real_reminder_request_still_reaches_the_reminder_plan(self):
        self.reset()
        entry, _out, _handle, _ = self.turn("yarın bana hatırlat")
        self.assertEqual(entry.understanding.capability_hint, "reminder.propose")
        self.assertNotIn(EXPLANATION_REQUEST_CODE, self.codes(entry))
        self.assertEqual(brain_core_map.core_plan(entry.understanding.capability_hint,
                                                  entry.understanding.arguments)[0], "reminder")

    def test_an_explicit_freshness_request_is_not_demoted_to_explanation(self):
        # Pure Understanding keeps the freshness route; the model-owned finance override is
        # exercised through the production proposal path in test_brain_b3_finance_authority.
        for text in ("güncel dolar kuru nedir?", "bugünkü dolar kuru nedir?"):
            with self.subTest(text=text):
                self.reset()
                with patch("modules.canonical_planning_queue.enqueue", return_value=("a"*16, "QUEUED")) as enqueue:
                    entry, out, _handle, _ = self.turn(text)
                self.assertNotIn(EXPLANATION_REQUEST_CODE, self.codes(entry))
                self.assertEqual(entry.understanding.capability_hint, "research.search")
                self.assertEqual(out, "QUEUED")
                enqueue.assert_called_once_with(self.owner, entry.request_id, text)

    def test_a_fresh_news_tell_request_is_not_an_explanation(self):
        # "haberleri anlat" bir açıklama fiiliyle biter ama taze dış veri isteğidir; tek
        # kanonical tazelik kuralı kazanır, araştırma planı korunur.
        self.reset()
        text = "yapay zeka haberlerini anlat"
        with patch("modules.canonical_planning_queue.enqueue", return_value=("a"*16, "QUEUED")) as enqueue:
            entry, out, _handle, _ = self.turn(text)
        enqueue.assert_called_once_with(self.owner, entry.request_id, text)
        self.assertNotIn(EXPLANATION_REQUEST_CODE, self.codes(entry))
        self.assertEqual(entry.understanding.capability_hint, "research.search")
        self.assertEqual(out, "QUEUED")

    def test_a_troubleshooting_phrase_without_model_authority_does_not_probe(self):
        # Soru işareti tek başına açıklama yetkisi değildir: teşhis sahibi çalışmaya devam eder.
        self.reset()
        _entry, out, _handle, _ = self.turn("neden çalışmıyor?")
        self.assertNotEqual(out, "ARIZA")
        self.seams["modules.diagnose.run"].assert_not_called()


class DomainOwnerRegressionTests(_Pr3c2Harness):
    """Açıklama hükmü komşu sahipleri (alarm, kural, planner, pending, Goal) yutmaz."""

    def test_unowned_guided_request_does_not_reenter_raw_pc_guide(self):
        self.reset()
        entry, _out, _handle, _ = self.turn("adım adım wifi nasıl açılır")
        self.assertNotIn(EXPLANATION_REQUEST_CODE, self.codes(entry))
        self.seams["modules.pc_guide.handle"].assert_not_called()

    def test_rule_teaching_does_not_reactivate_legacy_learning_parser(self):
        self.reset()
        entry, _out, _handle, _ = self.turn("kural ekle: her sabah su iç")
        self.assertNotIn(EXPLANATION_REQUEST_CODE, self.codes(entry))
        # No model proposal in this deterministic harness: it cannot authorize a write.
        self.seams["modules.learning.execute_typed"].assert_not_called()

    def test_an_alarm_sentence_cannot_reach_retired_raw_parser_on_outage(self):
        from modules import brain_model_understanding
        self.reset()
        with patch.object(brain_model_understanding, "propose", return_value=None):
            entry, out, _handle, feedback = self.turn_real(
                "dolar 45 tl üstüne çıkarsa haber ver", model_understanding=True)
        self.assertEqual(feedback.reason_code, "BRAIN_MODEL_UNAVAILABLE")
        self.assertIn("model", str(out).casefold())
        self.ctx._extra_commands.assert_not_called()
        from modules import finance_alert_commands
        self.assertFalse(hasattr(finance_alert_commands, "matches"))

    def test_a_pending_confirmation_is_still_consumed(self):
        self.reset()
        self.turn("bilgisayarı kapat")
        self.ctx.system_control.shutdown_pc.assert_not_called()
        self.reset()
        _entry, out, _handle, _ = self.turn("evet")
        self.ctx.system_control.shutdown_pc.assert_called_once_with()
        self.assertIn("60 saniye", str(out))

    def test_a_pending_weather_location_answer_is_still_an_answer(self):
        self.reset()
        self.ctx._session().pending_weather_location = True
        entry, out, _handle, _ = self.turn("İzmir")
        self.assertNotIn(EXPLANATION_REQUEST_CODE, self.codes(entry))
        self.assertEqual(out, "HAVA")
        self.ctx._weather.assert_called_once()
        self.assertFalse(self.ctx._session().pending_weather_location)

    def test_an_explanation_question_supersedes_an_open_goal_question(self):
        # Açıklama sorusu açık Goal sorusunun cevabı değildir; Goal onu tüketemez.
        self.assertTrue(self.superseded("dolar kaç tl ne demek?"))
        self.assertTrue(self.superseded("dosya taşımak güvenli mi?"))

    def test_a_real_answer_does_not_supersede_an_open_goal_question(self):
        self.assertFalse(self.superseded("izmir"))

    def test_a_pending_photo_continuation_keeps_its_typed_photo_proposal(self):
        # Açıklama hükmü açık foto bağlamının tipli önerisini silmez: `bunu açıkla`
        # hâlâ photo.action sahibine gider (taban d03b944 ile aynı sahip).
        from test_brain_photo_followup_relation import decide as photo_decide
        semantic = photo_decide("bunu açıkla")
        self.assertIn(EXPLANATION_REQUEST_CODE, tuple(semantic.reason_codes))
        self.assertEqual(semantic.capability_hint, "photo.action")
        self.assertIs(semantic.request_kind, RequestKind.CAPABILITY)


if __name__ == "__main__":
    unittest.main()
