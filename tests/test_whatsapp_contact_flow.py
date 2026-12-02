"""WhatsApp recipient resolution wired into the existing pending-message flow."""
import re
import unittest
from types import SimpleNamespace
from unittest import mock

from modules import engine_intents, engine_tools


class ContactFlow(unittest.TestCase):
    def _runtime(self, to="bitaneme", contacts=None):
        session = SimpleNamespace(pending_msg={"stage": "confirm", "to": to, "text": "M2 testi"})
        return SimpleNamespace(
            _session=lambda: session,
            profile=SimpleNamespace(data={"contacts": contacts or {}}),
            messaging=SimpleNamespace(name_matches=lambda _contacts, _name: []),
            re=re,
        )

    def test_visible_name_is_found_then_the_user_still_opens_and_confirms(self):
        runtime = self._runtime()
        with mock.patch("modules.whatsapp_ui.show", return_value={"status": "done", "text": ""}), \
             mock.patch("modules.whatsapp_vision.visible_contact_names", return_value=["Fatma", "Bi Tanem"]), \
             mock.patch("modules.whatsapp_ui.open_search", return_value={"status": "done", "text": "arattım"}) as search, \
             mock.patch("modules.whatsapp_ui.remember_pending") as remember:
            reply = engine_tools._message_step(runtime, None, "")
        self.assertIn("Bi Tanem", reply)
        self.assertIn("gönder", reply)
        self.assertIn("açıp", reply)
        search.assert_called_once_with("Bi Tanem")
        remember.assert_called_once_with("Bi Tanem", "M2 testi")
        self.assertEqual(runtime._session().pending_msg["to"], "Bi Tanem")
        self.assertEqual(runtime._session().pending_msg["stage"], "confirm")

    def test_confirmation_sends_the_matching_pending_preview(self):
        runtime = self._runtime(to="Bi Tanem", contacts={})
        runtime._session().pending_msg["text"] = "M2 testi"
        with mock.patch("modules.whatsapp_ui.pending",
                        return_value={"name": "Bi Tanem", "text": "M2 testi"}), \
             mock.patch("modules.whatsapp_ui.send_pending",
                        return_value={"status": "done", "text": "gönderdim"}) as send:
            reply = engine_tools._message_step(runtime, "evet gönder", "evet gönder")
        self.assertEqual(reply, "gönderdim")
        send.assert_called_once_with(confirm=True)
        self.assertIsNone(runtime._session().pending_msg)

    def test_fast_send_clears_the_session_draft_after_success(self):
        session = SimpleNamespace(pending_msg={"stage": "confirm", "to": "Bi Tanem", "text": "M2 testi"})
        runtime = SimpleNamespace(_session=lambda: session)
        with mock.patch("modules.whatsapp_ui.send_pending",
                        return_value={"status": "done", "text": "gönderdim"}) as send:
            reply = engine_intents.dispatch(runtime, "whatsapp_send", {}, "gönder", "gönder")
        self.assertEqual("gönderdim", reply)
        send.assert_called_once_with(confirm=True)
        self.assertIsNone(session.pending_msg)

    def test_two_matching_people_are_asked_not_auto_selected(self):
        runtime = self._runtime(to="Ayşe")
        with mock.patch("modules.whatsapp_ui.show", return_value={"status": "done", "text": ""}), \
             mock.patch("modules.whatsapp_vision.visible_contact_names",
                        return_value=["Ayşe Yılmaz", "Ayşe Demir"]), \
             mock.patch("modules.whatsapp_ui.open_search") as search:
            reply = engine_tools._message_step(runtime, None, "")
        self.assertIn("birkaç aday", reply)
        self.assertIn("Ayşe Yılmaz", reply)
        search.assert_not_called()
        self.assertEqual(runtime._session().pending_msg["to"], "")

    def test_no_match_uses_the_existing_honest_search_fallback(self):
        runtime = self._runtime(to="Zeynep")
        with mock.patch("modules.whatsapp_ui.show", return_value={"status": "done", "text": ""}), \
             mock.patch("modules.whatsapp_vision.visible_contact_names", return_value=["Fatma"]), \
             mock.patch("modules.whatsapp_ui.open_search", return_value={"status": "failed", "text": "pencere yok"}) as search:
            reply = engine_tools._message_step(runtime, None, "")
        self.assertIn("arayamadım", reply)
        search.assert_called_once_with("Zeynep")


if __name__ == "__main__":
    unittest.main()
