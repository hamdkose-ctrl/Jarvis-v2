import unittest

from modules import completion_verifier


def report(status="done", steps=None):
    return {"status": status, "text": "", "steps": [] if steps is None else steps}


class CompletionVerifierTests(unittest.TestCase):
    def test_bitmis_adimlar_tamam_sayilir(self):
        verdict = completion_verifier.verify(report(steps=[{"status": "done"}]))
        self.assertEqual(verdict["state"], completion_verifier.COMPLETE)

    def test_bos_adim_listesi_tamamlanmis_sayilmaz(self):
        verdict = completion_verifier.verify(report(steps=[]))
        self.assertEqual(verdict["state"], completion_verifier.INCOMPLETE)

    def test_bitmemis_adim_tamami_bozar(self):
        verdict = completion_verifier.verify(report(steps=[{"status": "done"}, {"status": "stop"}]))
        self.assertEqual(verdict["state"], completion_verifier.INCOMPLETE)
        self.assertIn("2. adım", verdict["reason"])

    def test_gecersiz_adim_kaydi_reddedilir(self):
        verdict = completion_verifier.verify(report(steps=["adım"]))
        self.assertEqual(verdict["state"], completion_verifier.INCOMPLETE)

    def test_bitmemis_rapor_kapsam_disi(self):
        verdict = completion_verifier.verify(report(status="paused", steps=[]))
        self.assertEqual(verdict["state"], completion_verifier.NOT_APPLICABLE)

    def test_enforce_sahte_doneyi_durdurur(self):
        original = report(steps=[])
        result = completion_verifier.enforce(original)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["completion"]["state"], completion_verifier.INCOMPLETE)
        self.assertTrue(result["blocker"])
        self.assertEqual(original["status"], "done")

    def test_enforce_gercek_doneyi_bozmaz(self):
        result = completion_verifier.enforce(report(steps=[{"status": "done"}]))
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["completion"]["state"], completion_verifier.COMPLETE)

    def test_gecersiz_rapor_reddedilir(self):
        with self.assertRaises(ValueError):
            completion_verifier.enforce(None)


if __name__ == "__main__":
    unittest.main()
