"""Özel API bağlantısı da egress kapısına bağlıdır; credential gövdesi çıkmaz."""
import unittest
from unittest.mock import Mock, patch

from modules import provider_protocols

CONNECTION = {"id": "c1", "base_url": "https://api.example.net/v1",
              "protocol": "openai_compatible", "model": "m"}
BODY = {"messages": [{"role": "user", "content": "merhaba"}]}


class ProviderProtocolsEgressTests(unittest.TestCase):
    def _run(self, body, *, connection=CONNECTION):
        response = Mock(status_code=200, headers={})
        response.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
        with patch.object(provider_protocols.requests, "request", return_value=response) as send:
            try:
                provider_protocols._request(connection, "secret", "POST", "/chat", body)
                return send.call_args
            except provider_protocols.ProtocolError as exc:
                return exc, send.call_args

    def test_credential_in_body_never_reaches_transport(self):
        result, call = self._run({"prompt": "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2"})
        self.assertIsInstance(result, provider_protocols.ProtocolError)
        self.assertEqual(result.reason_code, "EGRESS_RESTRICTED")
        self.assertIsNone(call)

    def test_ordinary_body_reaches_transport_once(self):
        call = self._run(BODY)
        self.assertIsNotNone(call)
        self.assertIs(call.kwargs["json"], BODY)

    def test_pii_email_is_allowed_after_consent(self):
        call = self._run({"messages": [{"role": "user", "content": "a@b.com"}]})
        self.assertIsNotNone(call)

    def test_local_connection_never_receives_credential(self):
        local = {"id": "c2", "base_url": "http://127.0.0.1:11434/v1",
                 "protocol": "openai_compatible", "model": "m"}
        result, call = self._run({"prompt": "parola: supersecret123"}, connection=local)
        self.assertIsInstance(result, provider_protocols.ProtocolError)
        self.assertIsNone(call)
