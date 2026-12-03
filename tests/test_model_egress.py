"""Model çağrısı egress kapısı: credential taşıyıcıya hiç ulaşmaz."""
import unittest
from unittest import mock

from modules import llm

JWT = ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0."
       "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U")


class ModelEgressBindingTests(unittest.TestCase):
    def test_credential_prompt_never_reaches_transport(self):
        with mock.patch.object(llm, "_groq") as groq:
            with self.assertRaises(llm.LocalModelError):
                llm._send_provider("groq", "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2", "", 16, [], model="m")
            groq.assert_not_called()

    def test_jwt_in_system_prompt_never_reaches_transport(self):
        with mock.patch.object(llm, "_groq") as groq:
            with self.assertRaises(llm.LocalModelError):
                llm._send_provider("groq", "selam", JWT, 16, [], model="m")
            groq.assert_not_called()

    def test_ordinary_prompt_reaches_transport(self):
        with mock.patch.object(llm, "_groq", return_value="ok") as groq:
            self.assertEqual(llm._send_provider("groq", "merhaba", "", 16, [], model="m"), "ok")
            groq.assert_called_once()

    def test_pii_email_is_allowed_after_consent(self):
        with mock.patch.object(llm, "_groq", return_value="ok") as groq:
            self.assertEqual(llm._send_provider("groq", "ahmet@example.org", "", 16, [], model="m"), "ok")
            groq.assert_called_once()

    def test_local_model_still_never_receives_credential(self):
        with mock.patch.object(llm, "_ollama") as ollama:
            with self.assertRaises(llm.LocalModelError):
                llm._send_provider("ollama", "parola: supersecret123", "", 16, [], model="m")
            ollama.assert_not_called()
