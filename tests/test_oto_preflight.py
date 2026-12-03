import unittest
from unittest import mock

from modules import oto_preflight


class OtoPreflightTests(unittest.TestCase):
    def test_tum_on_yatirimlar_hazir(self):
        report = oto_preflight.run()
        self.assertEqual(report["schema"], "oto_preflight.v1")
        self.assertEqual(report["state"], "passed", report)
        self.assertEqual(report["counts"], {"passed": 10, "failed": 0})
        self.assertEqual([row["id"] for row in report["checks"]],
                         ["completion", "wake", "receipt", "idempotency",
                          "budget", "control", "egress", "degradation", "approval", "visibility"])

    def test_basarisiz_kontrol_kosuyu_durdurmaz(self):
        def fail():
            raise ValueError("kanit yok")
        checks = oto_preflight._CHECKS[:-1] + (("visibility", "asgari görünürlük", fail),)
        with mock.patch.object(oto_preflight, "_CHECKS", checks):
            report = oto_preflight.run()
        self.assertEqual(report["state"], "failed")
        self.assertEqual(report["counts"], {"passed": 9, "failed": 1})
        self.assertEqual(report["checks"][-1]["reason"], "ValueError: kanit yok")

    def test_render_gizli_veri_tasimaz(self):
        report = {"schema": "oto_preflight.v1", "state": "passed",
                  "checks": [{"id": "x", "title": "kontrol", "state": "passed", "reason": ""}],
                  "counts": {"passed": 1, "failed": 0}}
        text = oto_preflight.render(report)
        self.assertIn("OTO ön yatırım hazırlığı: passed", text)
        self.assertIn("Geçen: 1 / 1", text)

    def test_uyanma_eski_ve_tekrar_ayrilir(self):
        from modules import runtime_event
        seen = set()
        runtime_event.accept(oto_preflight._event(), oto_preflight._subscription(), seen)
        with self.assertRaises(runtime_event.DuplicateEventError):
            runtime_event.accept(oto_preflight._event(), oto_preflight._subscription(), seen)

    def test_makbuz_sahip_uyusmazligini_reddeder(self):
        import tempfile
        from pathlib import Path
        from modules import execution_record
        job = oto_preflight._job()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            execution_record.path_for(root, job["id"]).write_bytes(execution_record.encode(job))
            with self.assertRaises(PermissionError):
                execution_record.load(root, "baska", job["id"])

    def test_efekt_makbuzu_once_niyet_ister(self):
        from modules import effect_journal
        journal = effect_journal.Journal()
        with self.assertRaises(effect_journal.ContractViolation):
            journal.record_receipt({"schema": "effect_receipt.v1", "effect_id": "e",
                                    "provider_receipt_ref": "r", "verified": True})

    def test_bozulma_is_durumunu_degistirmez(self):
        from modules import llm, model_free_delivery
        job = {"id": "x", "owner": "preflight", "state": "running", "steps": [], "outputs": {}}
        model_free_delivery.attach(job, llm.LocalModelError("yok"))
        self.assertEqual(job["state"], "running")
        self.assertIn("modele ulaşamıyorum", job["blocker"])

    def test_onay_suresi_ve_parmak_izi_sabit(self):
        from modules import goal_approval
        self.assertEqual(goal_approval.TTL_SECONDS, 120)
        self.assertEqual(goal_approval.digest({"a": 1, "b": 2}),
                         goal_approval.digest({"b": 2, "a": 1}))


if __name__ == "__main__":
    unittest.main()
