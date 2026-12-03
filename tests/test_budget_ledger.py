import json
import tempfile
import unittest
from pathlib import Path

from modules import budget_ledger


class BudgetLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_start_sinirlari_ve_dosya_adini_yazar(self):
        ledger = budget_ledger.start("owner@example", "small", root=self.root, now=1000.0)
        snapshot = ledger.snapshot(now=1000.0)
        self.assertEqual(snapshot["profile"], "small")
        self.assertEqual(snapshot["steps"], 4)
        self.assertEqual(snapshot["remaining_steps"], 4)
        self.assertEqual(snapshot["remaining_seconds"], 360)
        self.assertTrue(ledger.path.exists())
        self.assertNotIn("owner", ledger.path.name)

    def test_adim_harcamasi_kalicidir(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        self.assertTrue(ledger.spend(now=1000.0))
        self.assertTrue(ledger.spend(seconds=2.5, now=1001.0))
        loaded = budget_ledger.load(self.root, "owner")
        self.assertEqual(loaded.spent_steps, 2)
        self.assertEqual(loaded.spent_seconds, 3.5)
        self.assertEqual(loaded.remaining_steps(), 2)

    def test_adim_siniri_dolunca_grace_bir_kez_acilir(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        for index in range(4):
            self.assertTrue(ledger.spend(now=1000.0 + index))
        self.assertFalse(ledger.can_step(now=1004.0))
        self.assertTrue(ledger.can_step(now=1004.0, use_grace=True))
        self.assertTrue(ledger.spend(now=1004.0, use_grace=True))
        self.assertFalse(ledger.can_step(now=1005.0, use_grace=True))
        self.assertEqual(ledger.grace_used, 1)

    def test_sure_siniri_asilinca_adim_reddedilir(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        self.assertTrue(ledger.can_step(now=1360.0))
        self.assertFalse(ledger.can_step(now=1361.0))
        self.assertFalse(ledger.spend(now=1361.0))
        self.assertEqual(ledger.spent_steps, 0)

    def test_harcanan_saniye_raporda_gorunur(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        self.assertTrue(ledger.spend(seconds=5.0, now=1040.0))
        self.assertEqual(ledger.snapshot(now=1040.0)["spent_seconds"], 45.0)
        self.assertEqual(ledger.snapshot(now=1040.0)["remaining_seconds"], 315.0)

    def test_gecersiz_profil_ve_sahip_reddedilir(self):
        with self.assertRaises(ValueError):
            budget_ledger.start("owner", "huge", root=self.root)
        with self.assertRaises(ValueError):
            budget_ledger.start("", "small", root=self.root)

    def test_bozuk_defter_yuklenmez(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        payload = json.loads(ledger.path.read_text(encoding="utf-8"))
        payload["schema"] = "baska.v1"
        ledger.path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(ValueError):
            budget_ledger.load(self.root, "owner")

    def test_baska_sahibin_defteri_kabul_edilmez(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        payload = json.loads(ledger.path.read_text(encoding="utf-8"))
        payload["owner"] = "baskasi"
        ledger.path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(ValueError):
            budget_ledger.load(self.root, "owner")

    def test_sayaclar_negatif_olamaz(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        with self.assertRaises(ValueError):
            ledger.spend(seconds=-1, now=1000.0)

    def test_tahrif_edilmis_sayac_yuklenmez(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        payload = json.loads(ledger.path.read_text(encoding="utf-8"))
        payload["spent_steps"] = 99
        ledger.path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(ValueError):
            budget_ledger.load(self.root, "owner")
    def test_record_sure_asilsa_da_adimi_yazar(self):
        ledger = budget_ledger.start("owner", "small", root=self.root, now=1000.0)
        ledger.record(seconds=400.0, now=1400.0)
        self.assertEqual(ledger.spent_steps, 1)
        self.assertEqual(ledger.spent_seconds, 360.0)
        self.assertEqual(ledger.snapshot(now=1400.0)["remaining_seconds"], 0.0)

if __name__ == "__main__":
    unittest.main()
