"""Effect/Risk Matrix sözleşmesi; ağ, yazma veya yan etki yok."""
import unittest

from modules import core_policy, effect_risk, privacy


class EffectRiskTests(unittest.TestCase):
    def test_read_is_free_and_reversible(self):
        result = effect_risk.assess({"kind": "read", "label": "pencere"})
        self.assertEqual(result["effect"], effect_risk.READ)
        self.assertEqual(result["risk"], effect_risk.NONE)
        self.assertTrue(result["reversible"])
        self.assertFalse(result["requires_approval"])

    def test_local_sandbox_write_is_low_risk(self):
        path = str(effect_risk.SANDBOX / "not.txt")
        result = effect_risk.assess({"kind": "save", "path": path})
        self.assertEqual(result["effect"], effect_risk.LOCAL_WRITE)
        self.assertEqual(result["risk"], effect_risk.LOW)
        self.assertTrue(result["reversible"])

    def test_write_outside_sandbox_is_critical(self):
        result = effect_risk.assess({"kind": "save", "path": "C:/Windows/a.txt"})
        self.assertEqual(result["risk"], effect_risk.CRITICAL)
        self.assertIn("deneme klasörüne", result["reason"])

    def test_send_is_external_high_risk_and_needs_approval(self):
        result = effect_risk.assess({"kind": "send", "label": "rapor"})
        self.assertEqual(result["effect"], effect_risk.OUTBOUND)
        self.assertEqual(result["risk"], effect_risk.HIGH)
        self.assertTrue(result["external"])
        self.assertTrue(result["requires_approval"])

    def test_delete_is_destructive_and_needs_approval(self):
        result = effect_risk.assess({"kind": "delete", "label": "arsiv"})
        self.assertEqual(result["effect"], effect_risk.DESTRUCTIVE)
        self.assertEqual(result["risk"], effect_risk.HIGH)
        self.assertFalse(result["reversible"])

    def test_credential_label_is_critical(self):
        for label in ("şifre alanı", "banka hesabı", "sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4"):
            with self.subTest(label=label):
                result = effect_risk.assess({"kind": "type", "label": label})
                self.assertEqual(result["effect"], effect_risk.CREDENTIAL)
                self.assertEqual(result["risk"], effect_risk.CRITICAL)
                self.assertFalse(result["requires_approval"])

    def test_pii_email_and_iban_are_not_credentials(self):
        self.assertFalse(privacy.has_credential("ahmet@example.org"))
        for label in ("ahmet@example.org", "TR330006100519786457841326"):
            with self.subTest(label=label):
                result = effect_risk.assess({"kind": "send", "label": label})
                self.assertEqual(result["effect"], effect_risk.OUTBOUND)
                self.assertNotEqual(result["risk"], effect_risk.CRITICAL)

    def test_search_is_external_medium_without_approval(self):
        result = effect_risk.assess({"kind": "search_query", "label": "plan"})
        self.assertEqual(result["effect"], effect_risk.OUTBOUND)
        self.assertEqual(result["risk"], effect_risk.MEDIUM)
        self.assertTrue(result["external"])
        self.assertFalse(result["requires_approval"])

    def test_unknown_effect_is_medium_and_does_not_ask(self):
        result = effect_risk.assess({"kind": "bilinmeyen", "label": "x"})
        self.assertEqual(result["effect"], effect_risk.UNKNOWN)
        self.assertEqual(result["risk"], effect_risk.MEDIUM)
        self.assertFalse(result["requires_approval"])

    def test_credential_in_headers_is_critical(self):
        result = effect_risk.assess({"kind": "send", "label": "rapor",
                                     "headers": {"Authorization": "Bearer AbCdEf1234567890AbCdEf12"}})
        self.assertEqual(result["effect"], effect_risk.CREDENTIAL)
        self.assertEqual(result["risk"], effect_risk.CRITICAL)

    def test_core_policy_exposes_same_assessment(self):
        action = {"kind": "click", "label": "Sil"}
        expected = effect_risk.assess(action)
        result = core_policy.decide(action)
        self.assertEqual(result["verdict"], "ask")
        for key in ("effect", "risk", "reversible", "external", "requires_approval"):
            self.assertEqual(result[key], expected[key])

    def test_core_policy_verdicts_are_preserved(self):
        self.assertEqual(core_policy.decide({"kind": "read", "label": "pencere"})["verdict"], "free")
        self.assertEqual(core_policy.decide({"kind": "click", "label": "Ödeme yap"})["verdict"], "ask")
        self.assertEqual(core_policy.decide({"kind": "type", "label": "şifre alanı"})["verdict"], "forbid")
        self.assertEqual(core_policy.decide({"kind": "save", "path": "C:/Windows/a.txt"})["verdict"], "forbid")
