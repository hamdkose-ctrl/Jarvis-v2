"""Typed read-only WhatsApp message capability, wired through Brain and Core."""
import unittest
from types import SimpleNamespace
from unittest import mock

from modules import brain_core_map, brain_model_understanding, engine_intents, whatsapp_ui, whatsapp_vision


class MessageReadContract(unittest.TestCase):
    def test_core_accepts_only_whatsapp_last_read(self):
        self.assertEqual(brain_core_map.core_plan("message.read",
                                                    {"channel": "whatsapp", "scope": "last"}),
                         ("message_read", {"channel": "whatsapp", "scope": "last"}))

    def test_core_rejects_send_arguments_or_other_channels(self):
        for arguments in (
            {"channel": "whatsapp", "scope": "last", "recipient": "Ayşe"},
            {"channel": "whatsapp", "scope": "last", "body": "selam"},
            {"channel": "mail", "scope": "last"},
            {"channel": "whatsapp", "scope": "all"},
            {"channel": "whatsapp"},
        ):
            self.assertIsNone(brain_core_map.core_plan("message.read", arguments), arguments)

    def test_empty_read_arguments_are_completed_from_the_fixed_contract(self):
        payload, refs = brain_model_understanding._action_arguments(
            capability_id="message.read", supplied={}, text="WhatsApp’ta son mesajı oku",
            deterministic_arguments={}, slots=(), by_slot={}, slot_labels={},
            current=None, resolving_file_ambiguity=False, file_operation_hint=None,
            file_refs=[], owner="hamdi")
        self.assertEqual(payload["channel"], "whatsapp")
        self.assertEqual(payload["scope"], "last")
        self.assertEqual(refs, ())
        self.assertIsNotNone(brain_core_map.core_plan("message.read", payload))

    def test_model_purpose_is_read_only_and_not_mail(self):
        purpose, boundary = brain_model_understanding._CAPABILITY_PURPOSES["message.read"]
        self.assertIn("WhatsApp", purpose)
        self.assertIn("read-only", boundary)
        self.assertNotIn("mail", purpose.lower())
        self.assertNotIn("e-posta", purpose.lower())

    def test_dispatch_reads_and_never_sends(self):
        runtime = SimpleNamespace(_cur_rid="")
        with mock.patch.object(whatsapp_vision, "read_last_text", return_value="son mesaj: merhaba") as read, \
             mock.patch.object(whatsapp_ui, "send_text") as send, \
             mock.patch.object(whatsapp_ui, "send_pending") as pending_send:
            result = engine_intents.dispatch(runtime, "message_read",
                                             {"channel": "whatsapp", "scope": "last"},
                                             "son mesajı oku", "son mesajı oku")
        self.assertEqual(result, "son mesaj: merhaba")
        read.assert_called_once_with()
        send.assert_not_called()
        pending_send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
