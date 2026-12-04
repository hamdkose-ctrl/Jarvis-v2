"""Egress kararları kısa, redakte edilmiş oturum izinde görünür."""
import json
import unittest
from unittest import mock

from modules import egress_gate


class EgressAuditTests(unittest.TestCase):
    def setUp(self):
        with egress_gate._AUDIT_LOCK:
            egress_gate._AUDIT.clear()
        mode = mock.patch.object(egress_gate.privacy, "mode", return_value="normal")
        mode.start()
        self.addCleanup(mode.stop)

    def test_allowed_and_denied_decisions_are_visible_newest_first(self):
        allowed = egress_gate.check(destination="https://api.example.net/v1", purpose="okuma",
                                    operation=egress_gate.HTTP_REQUEST,
                                    data_class=egress_gate.PUBLIC)
        denied = egress_gate.check(destination="https://api.example.net/v1", purpose="yazma",
                                   operation=egress_gate.API_WRITE,
                                   data_class=egress_gate.PRIVATE)
        self.assertTrue(allowed["ok"])
        self.assertFalse(denied["ok"])
        rows = egress_gate.recent()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["purpose"], "yazma")
        self.assertEqual(rows[0]["reason_code"], "EGRESS_PRIVATE_CONSENT_REQUIRED")
        self.assertFalse(rows[0]["ok"])
        self.assertEqual(rows[1]["purpose"], "okuma")
        self.assertTrue(rows[1]["ok"])
        self.assertEqual(rows[0]["destination"], "api.example.net")

    def test_secret_and_full_url_are_not_stored(self):
        secret = "sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        result = egress_gate.check(
            destination=f"https://user:{secret}@collector.example.net/private?token={secret}",
            purpose="deneme", operation=egress_gate.HTTP_REQUEST,
            data_class=egress_gate.PUBLIC)
        self.assertFalse(result["ok"])
        blob = json.dumps(egress_gate.recent(), ensure_ascii=False)
        self.assertNotIn(secret, blob)
        self.assertNotIn("/private", blob)
        self.assertNotIn("token=", blob)
        self.assertIn("collector.example.net", blob)

    def test_ring_is_bounded_and_limit_is_capped(self):
        for index in range(35):
            egress_gate.check(destination="https://api.example.net", purpose=f"p{index}",
                              operation=egress_gate.HTTP_REQUEST,
                              data_class=egress_gate.PUBLIC)
        rows = egress_gate.recent(100)
        self.assertEqual(len(rows), egress_gate._AUDIT_MAX)
        self.assertEqual(rows[0]["purpose"], "p34")
        self.assertEqual(rows[-1]["purpose"], "p5")

    def test_require_records_exactly_one_denial(self):
        with self.assertRaises(egress_gate.EgressDenied):
            egress_gate.require(destination="https://api.example.net", purpose="özel",
                                operation=egress_gate.MODEL_CALL,
                                data_class=egress_gate.PRIVATE)
        rows = egress_gate.recent()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["operation"], egress_gate.MODEL_CALL)
        self.assertFalse(rows[0]["ok"])


if __name__ == "__main__":
    unittest.main()
