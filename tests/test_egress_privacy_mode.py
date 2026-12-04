"""Gizlilik modu tek egress kapısında uygulanır."""
import unittest
from unittest import mock

from modules import egress_gate


class EgressPrivacyModeTests(unittest.TestCase):
    def _check(self, mode, **kwargs):
        with mock.patch.object(egress_gate.privacy, "mode", return_value=mode):
            return egress_gate.check(**kwargs)

    def test_normal_remote_http_stays_allowed(self):
        result = self._check("normal", destination="https://api.example.net",
                             purpose="okuma", operation=egress_gate.HTTP_REQUEST,
                             data_class=egress_gate.PUBLIC)
        self.assertTrue(result["ok"])

    def test_hidden_mode_closes_every_web_operation(self):
        for operation in (egress_gate.HTTP_REQUEST, egress_gate.SEARCH_QUERY,
                          egress_gate.FORM_SUBMIT, egress_gate.UPLOAD,
                          egress_gate.MESSAGE_SEND, egress_gate.WEBHOOK,
                          egress_gate.API_WRITE):
            with self.subTest(operation=operation):
                result = self._check("gizli", destination="https://api.example.net",
                                     purpose="işlem", operation=operation,
                                     data_class=egress_gate.PUBLIC, permission=True)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason_code"], "EGRESS_PRIVACY_MODE_WEB")

    def test_hidden_mode_keeps_masked_cloud_model_call(self):
        result = self._check("gizli", destination="gemini", purpose="model çağrısı",
                             operation=egress_gate.MODEL_CALL,
                             data_class=egress_gate.CONVERSATION, permission=True)
        self.assertTrue(result["ok"])

    def test_hidden_mode_allows_local_endpoint(self):
        result = self._check("gizli", destination="http://localhost:11434",
                             purpose="yerel model", operation=egress_gate.MODEL_CALL,
                             data_class=egress_gate.CONVERSATION, permission=True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["local"])

    def test_local_only_mode_denies_remote_model_call(self):
        result = self._check("yerel", destination="gemini", purpose="model çağrısı",
                             operation=egress_gate.MODEL_CALL,
                             data_class=egress_gate.CONVERSATION, permission=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_PRIVACY_MODE_LOCAL")

    def test_local_only_mode_allows_loopback_model(self):
        result = self._check("yerel", destination="http://127.0.0.1:11434",
                             purpose="yerel model", operation=egress_gate.MODEL_CALL,
                             data_class=egress_gate.CONVERSATION, permission=True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["local"])

    def test_local_only_mode_denies_remote_http(self):
        result = self._check("yerel", destination="https://api.example.net",
                             purpose="okuma", operation=egress_gate.HTTP_REQUEST,
                             data_class=egress_gate.PUBLIC)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_PRIVACY_MODE_LOCAL")

    def test_unreadable_mode_fails_closed(self):
        with mock.patch.object(egress_gate.privacy, "mode", side_effect=OSError("bozuk")):
            result = egress_gate.check(destination="https://api.example.net",
                                       purpose="okuma", operation=egress_gate.HTTP_REQUEST,
                                       data_class=egress_gate.PUBLIC)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_PRIVACY_MODE_UNKNOWN")

    def test_public_read_allowlist_does_not_bypass_the_gate(self):
        # Herkese açık kaynak istisnası public_sources'ın kendi DNS-pinli kapısındadır;
        # merkezi kapı gizli modda web'i yine kapatır.
        with mock.patch.object(egress_gate.privacy, "public_read", return_value=True):
            result = self._check("gizli", destination="https://api.crossref.org/works",
                                 purpose="kaynak okuma", operation=egress_gate.HTTP_REQUEST,
                                 data_class=egress_gate.PUBLIC)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_PRIVACY_MODE_WEB")

    def test_mode_denial_is_visible_in_the_audit_ring(self):
        with egress_gate._AUDIT_LOCK:
            egress_gate._AUDIT.clear()
        self._check("yerel", destination="https://api.example.net", purpose="okuma",
                    operation=egress_gate.HTTP_REQUEST, data_class=egress_gate.PUBLIC)
        rows = egress_gate.recent()
        self.assertEqual(rows[0]["reason_code"], "EGRESS_PRIVACY_MODE_LOCAL")
        self.assertFalse(rows[0]["ok"])


if __name__ == "__main__":
    unittest.main()
