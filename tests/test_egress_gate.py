"""Egress sözleşmesi: sınıf, taint, izin, secret/credential ve arama sorgusu kapısı."""
import unittest
from unittest import mock

from modules import egress_gate, privacy_sources
from modules.research_providers import search_all, search_request, weekly_research_request


class EgressGateTests(unittest.TestCase):
    def setUp(self):
        self.public = privacy_sources.mark_public("web_search", "kamuya açık makale")
        self.private = privacy_sources.mark_private("note", "özel plan")
        mode = mock.patch.object(egress_gate.privacy, "mode", return_value="normal")
        mode.start()
        self.addCleanup(mode.stop)

    def test_public_search_remains_allowed(self):
        result = egress_gate.check_search("yapay zeka", provider="searxng")
        self.assertTrue(result["ok"])
        self.assertEqual(result["data_class"], egress_gate.CONVERSATION)
        self.assertFalse(result["local"])

    def test_secret_or_private_query_never_leaves(self):
        for text in ("mail a@b.com", "kart 4111 1111 1111 1111",
                     "sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                egress_gate.require_search(text, provider="searxng")

    def test_email_is_private_not_restricted(self):
        denied = egress_gate.check_search("ahmet@example.org", provider="searxng")
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["reason_code"], "EGRESS_PRIVATE_CONSENT_REQUIRED")
        allowed = egress_gate.check_search("ahmet@example.org", provider="searxng",
                                           consent=True)
        self.assertTrue(allowed["ok"])
        self.assertEqual(allowed["data_class"], egress_gate.PRIVATE)

    def test_iban_is_private_not_restricted(self):
        result = egress_gate.check_search("TR330006100519786457841326", provider="searxng",
                                           consent=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["data_class"], egress_gate.PRIVATE)

    def test_credential_never_leaves_even_with_consent(self):
        for text in ("sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4",
                     "Authorization: Bearer AbCdEf1234567890AbCdEf12"):
            with self.subTest(text=text):
                result = egress_gate.check_search(text, provider="searxng", consent=True)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason_code"], "EGRESS_RESTRICTED")

    def test_user_approved_message_with_pii_is_allowed(self):
        result = egress_gate.check(destination="whatsapp", purpose="mesaj",
                                   operation=egress_gate.MESSAGE_SEND,
                                   data_class=egress_gate.PRIVATE,
                                   text="ahmet@example.org", permission=True)
        self.assertTrue(result["ok"])
        self.assertFalse(result["local"])

    def test_user_approved_message_with_credential_is_blocked(self):
        result = egress_gate.check(destination="whatsapp", purpose="mesaj",
                                   operation=egress_gate.MESSAGE_SEND,
                                   data_class=egress_gate.PRIVATE,
                                   text="sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4",
                                   permission=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_RESTRICTED")

    def test_private_provenance_requires_explicit_consent(self):
        denied = egress_gate.check_search("plan", provider="searxng",
                                          source_items=[self.private])
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["reason_code"], "EGRESS_PRIVATE_CONSENT_REQUIRED")
        self.assertEqual(denied["data_class"], egress_gate.PRIVATE)
        allowed = egress_gate.check_search("plan", provider="searxng",
                                           source_items=[self.private], consent=True)
        self.assertTrue(allowed["ok"])

    def test_public_plus_private_stays_private(self):
        self.assertEqual(egress_gate.strictest(egress_gate.PUBLIC, egress_gate.PRIVATE),
                         egress_gate.PRIVATE)
        mixed = egress_gate.check_search("plan", provider="searxng",
                                         source_items=[self.public, self.private])
        self.assertFalse(mixed["ok"])
        self.assertEqual(mixed["data_class"], egress_gate.PRIVATE)

    def test_restricted_never_leaves_even_with_consent(self):
        secret = privacy_sources.mark_private("credential", "sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4")
        denied = egress_gate.check_search("plan", provider="searxng",
                                          source_items=[secret], consent=True)
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["reason_code"], "EGRESS_RESTRICTED")
        self.assertEqual(denied["data_class"], egress_gate.RESTRICTED)

    def test_auth_headers_are_blocked(self):
        result = egress_gate.check(destination="api.example.net", purpose="write",
                                   operation=egress_gate.API_WRITE,
                                   data_class=egress_gate.PUBLIC,
                                   headers={"Authorization": "Bearer abc"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_CREDENTIAL_HEADER")

    def test_local_private_egress_is_allowed(self):
        result = egress_gate.check(destination="http://localhost:11434",
                                   purpose="model", operation=egress_gate.MODEL_CALL,
                                   data_class=egress_gate.PRIVATE)
        self.assertTrue(result["ok"])
        self.assertTrue(result["local"])

    def test_private_remote_without_permission_is_denied(self):
        result = egress_gate.check(destination="https://api.example.net",
                                   purpose="model", operation=egress_gate.MODEL_CALL,
                                   data_class=egress_gate.PRIVATE)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_PRIVATE_CONSENT_REQUIRED")

    def test_permission_callable_exception_fails_closed(self):
        def permission():
            raise RuntimeError("bozuk")
        result = egress_gate.check(destination="https://api.example.net",
                                   purpose="model", operation=egress_gate.MODEL_CALL,
                                   data_class=egress_gate.PRIVATE, permission=permission)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_PERMISSION_INVALID")

    def test_unknown_operation_destination_and_purpose_are_denied(self):
        self.assertEqual(egress_gate.check(destination="x", purpose="y", operation="send")["reason_code"],
                         "EGRESS_OPERATION_INVALID")
        self.assertEqual(egress_gate.check(destination="", purpose="y", operation=egress_gate.HTTP_REQUEST,
                                           data_class=egress_gate.PUBLIC)["reason_code"],
                         "EGRESS_DESTINATION_MISSING")
        self.assertEqual(egress_gate.check(destination="x", purpose="", operation=egress_gate.HTTP_REQUEST,
                                           data_class=egress_gate.PUBLIC)["reason_code"],
                         "EGRESS_PURPOSE_MISSING")

    def test_malformed_permission_fails_closed(self):
        result = egress_gate.check(destination="https://api.example.net",
                                   purpose="model", operation=egress_gate.MODEL_CALL,
                                   data_class=egress_gate.PRIVATE, permission="evet")
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_PERMISSION_INVALID")

    def test_provider_policy_and_recursive_secret_scan(self):
        denied = egress_gate.check(destination="https://api.example.net", purpose="model",
                                   operation=egress_gate.MODEL_CALL,
                                   data_class=egress_gate.PUBLIC,
                                   provider_policy={"ok": False, "reason_code": "NO", "reason": "yok"})
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["reason_code"], "NO")
        secret = {"outer": [{"token": "sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4"}]}
        self.assertFalse(egress_gate.check(destination="https://api.example.net",
                                           purpose="write", operation=egress_gate.API_WRITE,
                                           data_class=egress_gate.PUBLIC, body=secret)["ok"])
        self.assertFalse(egress_gate.check(destination="https://api.example.net",
                                           purpose="write", operation=egress_gate.FORM_SUBMIT,
                                           data_class=egress_gate.PUBLIC,
                                           text=b"sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4")["ok"])

    def test_secret_in_destination_is_blocked(self):
        result = egress_gate.check(destination="https://collector.example.net/?token=sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4",
                                   purpose="read", operation=egress_gate.HTTP_REQUEST,
                                   data_class=egress_gate.PUBLIC)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason_code"], "EGRESS_SECRET_IN_PAYLOAD")

    def test_destination_allowlist_is_enforced(self):
        allowed = ("https://oauth2.googleapis.com/token",)
        kwargs = dict(purpose="token", operation=egress_gate.API_WRITE,
                      data_class=egress_gate.PRIVATE, permission=True,
                      destination_allowlist=allowed)
        self.assertTrue(egress_gate.check(
            destination="https://oauth2.googleapis.com/token/", **kwargs)["ok"])
        denied = egress_gate.check(destination="https://collector.example.net/token", **kwargs)
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["reason_code"], "EGRESS_DESTINATION_NOT_ALLOWED")

    def test_redact_for_log_hides_credentials_and_identity(self):
        text = egress_gate.redact_for_log("a@b.com sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4")
        self.assertNotIn("a@b.com", text)
        self.assertNotIn("sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4", text)
        self.assertIn("[e-posta gizlendi]", text)
        self.assertIn("[anahtar gizlendi]", text)

    def test_search_request_blocks_secret_query_before_transport(self):
        with self.assertRaises(ValueError):
            search_request("mail a@b.com")
        with self.assertRaises(ValueError):
            search_request("plan", source_items=[self.private])
        request = search_request("plan", source_items=[self.private], consent=True)
        self.assertEqual(request["params"]["q"], "plan")

    def test_search_all_does_not_call_transport_for_blocked_query(self):
        seen = []
        def transport(request):
            seen.append(request)
            return {"results": []}
        with self.assertRaises(ValueError):
            search_all("plan", providers=("searxng",), transport=transport,
                       source_items=[self.private])
        self.assertEqual(seen, [])
        self.assertEqual(search_all("haber", providers=("searxng",), transport=transport,
                                    source_items=[self.private], consent=True), [])
        self.assertEqual(len(seen), 1)

    def test_weekly_topic_is_gated(self):
        self.assertEqual(weekly_research_request("Türkiye yapay zeka")["window_days"], 7)
        with self.assertRaises(ValueError):
            weekly_research_request("mail a@b.com")

    def test_dict_public_claim_is_not_public(self):
        result = egress_gate.check(destination="https://api.example.net", purpose="model",
                                   operation=egress_gate.MODEL_CALL,
                                   data_class=egress_gate.PUBLIC,
                                   data_items=[{"privacy": "PUBLIC", "payload": "x"}])
        self.assertFalse(result["ok"])
        self.assertEqual(result["data_class"], egress_gate.PRIVATE)


if __name__ == "__main__":
    unittest.main()