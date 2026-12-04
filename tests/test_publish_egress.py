"""Yayın/API yazma gövdesi egress kapısına bağlıdır; credential çıkmaz."""
import unittest
from unittest.mock import Mock, patch

from modules import publish_services


class PublishEgressTests(unittest.TestCase):
    def _post(self, payload, headers=None):
        response = Mock(status_code=200)
        response.json.return_value = {"ok": True}
        with patch("requests.post", return_value=response) as send:
            try:
                result = publish_services._http("https://api.telegram.org/botSECRET/sendMessage",
                                                payload, headers)
                return result, send.call_args
            except PermissionError as exc:
                return exc, send.call_args

    def test_credential_in_payload_never_reaches_transport(self):
        result, call = self._post({"text": "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2"})
        self.assertIsInstance(result, PermissionError)
        self.assertIsNone(call)

    def test_ordinary_payload_reaches_transport_once(self):
        result, call = self._post({"text": "merhaba"})
        self.assertEqual(result, {"ok": True})
        self.assertEqual(call.args[0], "https://api.telegram.org/botSECRET/sendMessage")

    def test_pii_email_is_allowed_after_consent(self):
        result, call = self._post({"text": "a@b.com"})
        self.assertEqual(result, {"ok": True})
        self.assertIsNotNone(call)

    def test_provider_auth_header_is_not_scanned(self):
        result, call = self._post({"text": "merhaba"}, {"Authorization": "Bearer sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2"})
        self.assertEqual(result, {"ok": True})
        self.assertIsNotNone(call)
