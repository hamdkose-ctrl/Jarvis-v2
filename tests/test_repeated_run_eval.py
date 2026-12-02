"""Tekrar koşu değerlendirmesi: aynı test/iş birkaç kez koşulunca sonuç değişiyor mu (Faz 5)."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from modules import repeated_run_eval as ev


class RepeatedRunEvalTest(unittest.TestCase):

    def test_imza_sureyi_yok_sayar(self):
        first = "Ran 5 tests in 0.123s\nOK\n"
        second = "Ran 5 tests in 9.876s\nOK\n"
        self.assertEqual(ev.signature(first), ev.signature(second))

    def test_imza_hatayi_ayirt_eder(self):
        self.assertNotEqual(ev.signature("FAIL: test_x\nRan 1 test in 0.1s\nFAILED\n"),
                            ev.signature("Ran 1 test in 0.1s\nOK\n"))

    def test_karsilastirma_kararli_ve_kirik(self):
        stable = ev.compare([{"ok": True, "signature": "a", "seconds": 1.0},
                             {"ok": True, "signature": "a", "seconds": 2.0}])
        self.assertTrue(stable["stable"])
        flaky = ev.compare([{"ok": True, "signature": "a", "seconds": 1.0},
                            {"ok": False, "signature": "b", "seconds": 1.0}])
        self.assertFalse(flaky["stable"])
        self.assertEqual(flaky["differing"], [2])
        broken = ev.compare([{"ok": False, "signature": "x", "seconds": 1.0}] * 2)
        self.assertTrue(broken["stable"])
        self.assertFalse(broken["ok"])

    def _temp_suite(self, root, body):
        tests = root / "tests"
        tests.mkdir()
        (tests / "test_tmp_run.py").write_text(body, encoding="utf-8")
        return tests

    def test_gercek_kosum_kararli(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            tests = self._temp_suite(root, "import unittest\n\nclass T(unittest.TestCase):\n"
                                           "    def test_ok(self):\n        self.assertTrue(True)\n")
            first = ev.run_once("test_tmp_run.py", tests_dir=tests, python=sys.executable)
            second = ev.run_once("test_tmp_run.py", tests_dir=tests, python=sys.executable)
            self.assertTrue(first["ok"], first)
            self.assertEqual(first["signature"], second["signature"])
            self.assertTrue(ev.compare([first, second])["stable"])

    def test_gercek_kosum_hatayi_bildirir(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            tests = self._temp_suite(root, "import unittest\n\nclass T(unittest.TestCase):\n"
                                           "    def test_kotu(self):\n        self.assertEqual(1, 2)\n")
            run = ev.run_once("test_tmp_run.py", tests_dir=tests, python=sys.executable)
            self.assertFalse(run["ok"])
            self.assertIn("test_kotu", run["tail"])


if __name__ == "__main__":
    unittest.main()
