"""Credential/secret desenleri: PEM, JWT ve bağlantı dizeleri; yan etki yok."""
import unittest

from modules import egress_gate, privacy

PEM = (
    "-----BEGIN RSA PRIVATE KEY-----\n"
    "MIIEowIBAAKCAQEA1234567890abcdefghijklmnop\n"
    "-----END RSA PRIVATE KEY-----"
)
JWT = ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0."
       "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U")
CONNECTION = "postgresql://user:supersecret@db.example.com:5432/app"


class PrivacyCredentialTests(unittest.TestCase):
    def test_pem_private_key_is_credential_and_redacted(self):
        self.assertTrue(privacy.has_credential(PEM))
        redacted = privacy.redact(PEM, force=True)
        self.assertIn("[anahtar gizlendi]", redacted)
        self.assertNotIn("MIIEowIBAAKCAQEA", redacted)

    def test_jwt_is_credential_and_redacted(self):
        self.assertTrue(privacy.has_credential(JWT))
        redacted = privacy.redact(JWT, force=True)
        self.assertIn("[anahtar gizlendi]", redacted)
        self.assertNotIn("dozjgNryP4J3", redacted)

    def test_connection_string_password_is_credential(self):
        self.assertTrue(privacy.has_credential(CONNECTION))
        redacted = privacy.redact(CONNECTION, force=True)
        self.assertNotIn("supersecret", redacted)

    def test_pii_is_not_credential(self):
        self.assertFalse(privacy.has_credential("ahmet@example.org"))
        self.assertFalse(privacy.has_credential("TR330006100519786457841326"))

    def test_egress_gate_marks_jwt_and_pem_as_restricted(self):
        for text in (JWT, PEM):
            with self.subTest(kind=text.split("\n")[0]):
                result = egress_gate.check_search(text, provider="searxng", consent=True)
                self.assertFalse(result["ok"])
                self.assertEqual(result["data_class"], egress_gate.RESTRICTED)
