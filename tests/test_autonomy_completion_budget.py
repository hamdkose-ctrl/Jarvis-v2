import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import budget_ledger, pc_autonomy, run_receipt


def plan(*steps):
    return {"status": "ok", "steps": [(text, "pc_click", {"window": "not defteri", "target": text})
                                      for text in steps]}


class AutonomyCompletionBudgetWiring(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_basari_raporu_tamamlanma_ve_butce_tasir(self):
        with patch.object(pc_autonomy.pc_task, "plan", return_value=plan("kaydet")), \
                patch.object(pc_autonomy.pc_task.pc_hands, "click",
                             return_value={"status": "done", "text": "ok"}):
            result = pc_autonomy.execute("not defterinde kaydet düğmesine bas")
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["completion"]["state"], "complete")
        self.assertEqual(result["budget"]["profile"], "medium")
        self.assertTrue(run_receipt.verify(result))

    def test_bos_plan_tamamlandi_sayilmaz(self):
        with patch.object(pc_autonomy.pc_task, "plan", return_value={"status": "ok", "steps": []}), \
                patch.object(pc_autonomy.pc_task.pc_hands, "click") as click:
            result = pc_autonomy.execute("komut")
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["completion"]["state"], "incomplete")
        self.assertTrue(result["blocker"])
        self.assertEqual(click.call_count, 0)

    def test_dolmus_defter_adim_baslatmaz(self):
        root = Path(self.tmp.name)
        ledger = budget_ledger.start("test", "small", root=root, now=1000.0)
        for index in range(4):
            self.assertTrue(ledger.spend(now=1000.0 + index))
        with patch.object(pc_autonomy.pc_task, "plan", return_value=plan("kaydet")), \
                patch.object(pc_autonomy.pc_task.pc_hands, "click") as click:
            result = pc_autonomy.execute("komut", ledger=ledger)
        self.assertEqual(result["status"], "budget")
        self.assertIn("Bütçe defteri doldu", result["text"])
        self.assertEqual(click.call_count, 0)
        self.assertTrue(run_receipt.verify(result))


if __name__ == "__main__":
    unittest.main()
