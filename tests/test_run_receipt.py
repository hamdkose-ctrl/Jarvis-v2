import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from modules import pc_autonomy, run_receipt


class RunReceiptTests(unittest.TestCase):
    def test_makbuz_raporu_muhurler_ve_dogrular(self):
        report = {"status": "done", "steps": [{"step": "a"}, {"step": "b"}], "text": "tamam"}
        sealed = run_receipt.build(report, at=123.0)
        self.assertEqual(sealed["receipt"]["schema"], "run_receipt.v1")
        self.assertEqual(sealed["receipt"]["steps"], 2)
        self.assertEqual(sealed["receipt"]["status"], "done")
        self.assertEqual(sealed["receipt"]["at"], 123.0)
        self.assertTrue(run_receipt.verify(sealed))
        self.assertNotIn("receipt", report)

    def test_makbuz_rapor_degisince_reddeder(self):
        sealed = run_receipt.build({"status": "done", "steps": []}, at=1.0)
        sealed["text"] = "sonradan eklendi"
        with self.assertRaises(ValueError):
            run_receipt.verify(sealed)

    def test_makbuz_zaman_ve_adim_degisince_reddeder(self):
        sealed = run_receipt.build({"status": "done", "steps": [{"step": "a"}]}, at=1.0)
        sealed["receipt"]["at"] = 2.0
        with self.assertRaises(ValueError):
            run_receipt.verify(sealed)
        sealed = run_receipt.build({"status": "done", "steps": [{"step": "a"}]}, at=1.0)
        sealed["steps"].append({"step": "b"})
        with self.assertRaises(ValueError):
            run_receipt.verify(sealed)

    def test_bozuk_sekil_reddedilir(self):
        for value in (None, {}, {"receipt": {}}, {"receipt": {"schema": "x"}}):
            with self.assertRaises(ValueError):
                run_receipt.verify(value)

    def test_pc_otonomi_raporu_makbuzla_yazilir(self):
        report = {"status": "done", "steps": [{"step": "a"}], "command": "test"}
        with tempfile.TemporaryDirectory() as temp:
            with mock.patch.object(pc_autonomy, "REPORT_DIR", Path(temp)):
                sealed = pc_autonomy._finish(dict(report))
            self.assertTrue(sealed["receipt"]["digest"])
            saved = json.loads(Path(sealed["report"]).read_text(encoding="utf-8"))
            self.assertTrue(run_receipt.verify(saved))
            self.assertEqual(saved["receipt"]["steps"], 1)

    def test_makbuz_ozeti_rapor_yolunu_kapsamaz(self):
        report = {"status": "done", "steps": [], "report": "C:/bir/yol.json"}
        sealed = run_receipt.build(report, at=1.0)
        sealed["report"] = "C:/baska/yol.json"
        self.assertTrue(run_receipt.verify(sealed))


if __name__ == "__main__":
    unittest.main()
