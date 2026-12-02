"""Gerçek read-only benchmark koşucusu (Faz 5 · 611)."""
import unittest

from modules import bench_run


class BenchRunTests(unittest.TestCase):

    def test_dort_case_de_gercek_okumayla_gecer(self):
        sonuc = bench_run.run_all()
        self.assertTrue(sonuc["ok"], sonuc["results"])
        self.assertEqual((sonuc["passed"], sonuc["total"]), (4, 4))
        for row in sonuc["results"]:
            self.assertEqual((row["result"], row["reason_code"]), ("PASS", "OK"))

    def test_gozlemler_kanit_ve_sure_tasir(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as klasor:
            root = Path(klasor)
            bench_run._fixture(root)
            gozlem = bench_run.observe(root)
        self.assertEqual(set(gozlem), {c["id"] for c in bench_run.CASES["cases"]})
        for row in gozlem.values():
            self.assertTrue(row["evidence"])
            self.assertIsInstance(row["duration_ms"], int)
            self.assertGreaterEqual(row["duration_ms"], 0)

    def test_fixture_kalici_degil(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as klasor:
            root = Path(klasor)
            bench_run._fixture(root)
            self.assertTrue((root / "notlar.txt").exists())
        self.assertFalse(Path(klasor).exists())

    def test_okuma_hatasi_kanitsiz_gozlem_verir(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as klasor:
            bos = Path(klasor)
            gozlem = bench_run.observe(bos)
        self.assertEqual(gozlem["document-text-read-only"]["evidence"], [])
        sonuc = bench_run.jarvis_bench.run(bench_run.jarvis_bench.load_cases(bench_run.CASES),
                                            {"file-list-read-only": gozlem["file-list-read-only"],
                                             "file-metadata-read-only": gozlem["file-metadata-read-only"],
                                             "document-text-read-only": gozlem["document-text-read-only"],
                                             "csv-read-only": gozlem["csv-read-only"]})
        self.assertFalse(any(r["result"] == "PASS" for r in sonuc))


if __name__ == "__main__":
    unittest.main()
