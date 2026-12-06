"""PR7 Closeout-B2: weather via Core, open pending_level superseded by an explicit level request, end-to-end."""
from modules import core_brain_adapter
import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

import test_privacy_voice_and_pending
if 'pyautogui' not in sys.modules:
    _keyboard = ModuleType('pyautogui')
    _keyboard.__getattr__ = lambda name: Mock()
    sys.modules['pyautogui'] = _keyboard

from modules import brain_core_map, brain_entry, brain_model_understanding, engine_intents, session_state
from test_brain_primary_understanding import action, envelope, eligible
from provider_fixture import routed_response
from modules.brain_contracts import ActiveContext, ContextReference, ConversationRelation, RequestKind

OWNER = "hamdi"
RID = "req-b2-1"


class WeatherCoreMapTests(unittest.TestCase):
    def test_plan_validates_and_capitalizes_city(self):
        for hint in ("weather.read", "weather.read.current"):
            self.assertEqual(brain_core_map.core_plan(hint, {"location": "izmir"}), ("weather", {"location": "İzmir"}))
            self.assertEqual(brain_core_map.core_plan(hint, {"location": "ısparta"}), ("weather", {"location": "Isparta"}))
            self.assertEqual(brain_core_map.core_plan(hint, {}), ("weather", {}))

    def test_capitalized_city_from_the_model_is_accepted(self):
        """Model şehri büyük harfle önerir; biçim hükmü harf büyüklüğüne takılmamalı.

        Canlı kanıt (21 Kasım 10:35): kullanıcı "istanbul" dedi, Gemini "İstanbul"
        önerdi, Core `_CITY` (küçük harf) yüzünden reddetti ve tur
        "güvenli biçimde doğrulayamadım" ile bitti.
        """
        for spelling in ("istanbul", "İstanbul", "Ankara", "ANKARA", "İZMİR"):
            plan = brain_core_map.core_plan("weather.read", {"location": spelling})
            self.assertIsNotNone(plan, spelling)
            self.assertEqual(plan[0], "weather")
            self.assertNotIn(";", plan[1]["location"])

    def test_invalid_location_is_not_executed(self):
        for location in ("ab", "x" * 40, "izmir; rm -rf", 5, "", "izmir hava"):
            self.assertIsNone(brain_core_map.core_plan("weather.read", {"location": location}), location)


class WeatherIntentTests(unittest.TestCase):
    def test_dispatch_uses_the_validated_location(self):
        runtime = SimpleNamespace(_weather=Mock(return_value="Güneşli"), _session=lambda: session_state.SessionState())
        with patch("modules.requests_state.check"):
            self.assertEqual(engine_intents.dispatch(runtime, "weather", {"location": "İzmir"}, "x", "x"), "Güneşli")
        runtime._weather.assert_called_once_with("İzmir")
        runtime._weather.reset_mock()
        with patch("modules.requests_state.check"):
            engine_intents.dispatch(runtime, "weather", {}, "x", "x")
        runtime._weather.assert_called_once_with(None)


    def test_stale_pending_city_reply_cannot_start_a_lookup(self):
        state = session_state.SessionState()
        runtime = SimpleNamespace(_weather=Mock(), _session=lambda: state)
        with patch("modules.requests_state.check"):
            result = engine_intents.dispatch(
                runtime, "weather", {"pending_location": "answer", "location": "İzmir"}, "İzmir", "izmir",
            )
        self.assertFalse(result.ok)
        runtime._weather.assert_not_called()


class EndToEndTests(unittest.TestCase):
    """Real SessionStore -> build_active_context -> prepare (gates, candidates, understanding) -> handoff."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        from modules import llm, service_store
        token=llm._key_context.set(OWNER)
        self.addCleanup(llm._key_context.reset,token)
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        checkpoint_root=patch.object(service_store,'ROOT',Path(temporary.name))
        checkpoint_root.start();self.addCleanup(checkpoint_root.stop)
        self.store = session_state.SessionStore()
        self.state = self.store.for_owner(OWNER)
        self.runtime = SimpleNamespace(
            profile=SimpleNamespace(slug=OWNER, name="Hamdi", data={}),
            _sessions=self.store, _session=lambda: self.state,
            flags={"sleep": False}, _pending_photo={},
        )

    def run_turn(self, text, *, raw=None, real_dispatch=False):
        history = lambda owner, *, limit: []
        original = brain_entry.brain_context.build_active_context

        def context(**kwargs):
            kwargs.setdefault("history_reader", history)
            kwargs.setdefault("history_filter", lambda owner, rows: rows)
            kwargs.setdefault("goal_reader", lambda owner: None)
            kwargs.setdefault("goal_is_open", lambda row: False)
            return original(**kwargs)

        handler = Mock(return_value="<<handler>>")
        transport = (routed_response(raw) if raw is not None
                     else patch.object(brain_model_understanding, "propose", return_value=None))
        dispatch_options = {"wraps": engine_intents.dispatch} if real_dispatch else {"return_value": "<<dispatch>>"}
        p1, p2, p3, p4 = eligible()
        with p1, p2, p3, p4, transport, patch("modules.requests_state.check"), \
             patch.object(brain_entry.brain_context, "build_active_context", context), \
             patch("modules.job_front.observe", lambda owner: None), \
             patch("modules.desktop_agent._load", lambda owner: None), \
             patch.object(core_brain_adapter, "_correlated_job_id", return_value=None), \
             patch("modules.engine_intents.dispatch", **dispatch_options) as dispatch:
            entry = brain_entry.prepare(self.runtime, owner=OWNER, request_id=RID, text=text, source="yazı")
            output, feedback, _ = core_brain_adapter.handoff(self.runtime, entry, handler, text)
        return entry, output, feedback, handler, dispatch

    def test_open_pending_level_is_superseded_by_an_explicit_level_request(self):
        self.state.pending_level = 70
        entry, output, feedback, handler, dispatch = self.run_turn("sesi 30 yap", raw=envelope(actions=[action(capability_id="pc.level.set", arguments={"property": "volume", "level": 30})]))
        handler.assert_not_called()   # eski handler pending'deki 70'i uygulamamalı
        dispatch.assert_called_once()
        self.assertEqual(dispatch.call_args.args[1:3], ("level_set", {"property": "volume", "level": 30}))

    def test_level_set_intent_clears_the_stale_question(self):
        self.state.pending_level = 70
        runtime = SimpleNamespace(_session=lambda: self.state,
                                  system_control=Mock(set_volume=Mock(return_value=True)))
        with patch("modules.requests_state.check"):
            engine_intents.dispatch(runtime, "level_set", {"property": "volume", "level": 30}, "x", "x")
        self.assertIsNone(self.state.pending_level)
        runtime.system_control.set_volume.assert_called_once_with(30)

    def test_answer_to_the_level_question_still_goes_through_state_gate(self):
        self.state.pending_level = 70
        entry, output, feedback, handler, dispatch = self.run_turn("ses")
        self.assertEqual((entry.stage, entry.state_gate.protocol), ("state", "session.pending_level.select"))
        # PR3A: cevabın etkisi legacy handler'ın ham metin dalından değil, tek sahibinden yürür.
        handler.assert_not_called()
        self.assertEqual(dispatch.call_args.args[1:3], ("level_set", {"property": "volume", "level": 70}))

    def test_unrelated_pending_state_does_not_veto_the_level_plan(self):
        self.state.pending_confirm = "shutdown"
        entry, output, feedback, handler, dispatch = self.run_turn("sesi 30 yap", raw=envelope(actions=[action(capability_id="pc.level.set", arguments={"property": "volume", "level": 30})]))
        # NEW_REQUEST + CAPABILITY bağımsız istektir: açık onay yalnız kendi cevabını sahiplenir.
        self.assertEqual(brain_entry.core_plan(entry), ("level_set", {"property": "volume", "level": 30}))
        self.assertEqual(dispatch.call_args.args[1:3], ("level_set", {"property": "volume", "level": 30}))
        self.assertEqual(self.state.pending_confirm, "shutdown")

    def test_weather_with_city_dispatches_core_intent_end_to_end(self):
        entry, output, feedback, handler, dispatch = self.run_turn("ankara'da hava nasıl", raw=envelope(actions=[action(capability_id="weather.read", arguments={"location": "ankara"})]))
        handler.assert_not_called()
        self.assertEqual(dispatch.call_args.args[1:3], ("weather", {"location": "Ankara"}))

    def test_sequenced_requests_execute_only_the_model_action_batch(self):
        from brain_turn_fixture import batch_model
        proposal = batch_model(("weather.read", {"location": "ankara"}),
                               ("pc.level.set", {"property": "volume", "level": 30}))
        with patch.object(brain_entry, "apply_model_understanding", side_effect=proposal):
            entry, output, feedback, handler, dispatch = self.run_turn(
                "ankara'da hava nasıl ardından sesi 30 yap")
        handler.assert_not_called()
        self.assertEqual(dispatch.call_count, 2)
        self.assertEqual([call.args[1] for call in dispatch.call_args_list], ["weather", "level_set"])
        self.assertEqual(feedback.result_status, "partial")
        self.assertIn("a1:", output)
        self.assertIn("a2:", output)
        # Plain transport strings are not domain success receipts.

    def test_model_selected_city_answer_consumes_only_the_open_weather_question(self):
        self.state.pending_weather_location = True
        self.runtime._weather = Mock(return_value="İstanbul: parçalı bulutlu")
        raw = envelope(relation="ANSWER_TO_PENDING", actions=[
            action(capability_id="weather.read", arguments={"location": "istanbul"})])
        entry, output, feedback, handler, _ = self.run_turn("istanbul", raw=raw, real_dispatch=True)
        self.assertEqual(brain_entry.core_plan(entry),
                         ("weather", {"location": "İstanbul", "pending_location": "answer"}))
        self.runtime._weather.assert_called_once_with("İstanbul")
        handler.assert_not_called()
        self.assertEqual(output, "İstanbul: parçalı bulutlu")
        self.assertFalse(self.state.pending_weather_location)

    def test_model_outage_keeps_weather_question_without_raw_city_guess(self):
        self.state.pending_weather_location = True
        self.runtime._weather = Mock()
        entry, _, feedback, handler, dispatch = self.run_turn("istanbul")
        self.assertIn("MODEL_UNAVAILABLE", entry.understanding.reason_codes)
        self.assertEqual(feedback.result_status, "failed")
        self.assertTrue(self.state.pending_weather_location)
        self.runtime._weather.assert_not_called()
        handler.assert_not_called()
        dispatch.assert_not_called()

    def test_pending_weather_answer_without_valid_typed_city_does_not_execute(self):
        self.state.pending_weather_location = True
        for raw in (
                envelope(operation="chat", relation="ANSWER_TO_PENDING"),
                envelope(relation="ANSWER_TO_PENDING", actions=[
                    action(capability_id="weather.read", arguments={})]),
                envelope(relation="ANSWER_TO_PENDING", actions=[
                    action(capability_id="weather.read", arguments={"location": "izmir hava"})])):
            with self.subTest(raw=raw):
                entry, _, feedback, handler, dispatch = self.run_turn("istanbul", raw=raw)
                self.assertIsNone(brain_entry.core_plan(entry))
                self.assertIn(feedback.result_status, {"needs_input", "failed"})
                self.assertTrue(self.state.pending_weather_location)
                handler.assert_not_called()
                dispatch.assert_not_called()

    def test_weather_request_is_not_captured_by_an_open_location_question(self):
        self.state.pending_weather_location = True
        entry, output, feedback, handler, dispatch = self.run_turn("hava nasıl", raw=envelope(actions=[action(capability_id="weather.read", arguments={})]))
        # "hava nasıl" yeni bir hava isteğidir; açık şehir sorusunun cevabı sayılmaz.
        self.assertEqual(entry.understanding.conversation_relation, ConversationRelation.NEW_REQUEST)
        self.assertEqual(brain_entry.core_plan(entry), ("weather", {}))
        self.assertEqual(dispatch.call_args.args[1], "weather")
        self.assertIs(self.state.pending_weather_location, True)


if __name__ == "__main__":
    unittest.main()
