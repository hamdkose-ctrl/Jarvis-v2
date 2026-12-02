"""A/B çalışan ölçümü: karar sırası, hata sayımı ve beraberlik."""
import unittest

from modules import worker_ab_eval


def _row(ok=True, ms=0, tokens=(0, 0)):
 return {"ok": ok, "ms": ms, "tokens": tokens}


class WorkerAbEvalTests(unittest.TestCase):
 def test_cok_basari_once_kazanir(self):
  a = [_row(True, 900), _row(True, 950), _row(True, 990)]
  b = [_row(True, 10), _row(True, 12), _row(False)]
  sonuc = worker_ab_eval.compare(a, b)
  self.assertEqual(sonuc["verdict"], "a")
  self.assertEqual(sonuc["reason"], "ok")
  self.assertEqual(sonuc["b"]["errors"], 1)

 def test_basari_esitse_hiz_kazanir(self):
  a = [_row(True, 100), _row(True, 120), _row(True, 300)]
  b = [_row(True, 300), _row(True, 320), _row(True, 340)]
  sonuc = worker_ab_eval.compare(a, b)
  self.assertEqual(sonuc["verdict"], "a")
  self.assertEqual(sonuc["reason"], "p50_ms")
  self.assertEqual(sonuc["a"]["p50_ms"], 120)

 def test_hiz_esitse_az_token_kazanir(self):
  a = [_row(True, 200, (10, 5)), _row(True, 200, (10, 5))]
  b = [_row(True, 200, (40, 10)), _row(True, 200, (40, 10))]
  sonuc = worker_ab_eval.compare(a, b)
  self.assertEqual(sonuc["verdict"], "a")
  self.assertEqual(sonuc["reason"], "tokens")

 def test_tam_esitlik_berabere(self):
  a = [_row(True, 150, (5, 5))]
  b = [_row(True, 150, (5, 5))]
  sonuc = worker_ab_eval.compare(a, b)
  self.assertEqual(sonuc["verdict"], "esit")
  self.assertEqual(sonuc["reason"], "esit")

 def test_olculmemis_sure_karsilastirmayi_uydurmaz(self):
  a = [_row(True, 0)]
  b = [_row(True, 4000)]
  sonuc = worker_ab_eval.compare(a, b)
  self.assertEqual(sonuc["reason"], "esit")
  self.assertIsNone(sonuc["a"]["p50_ms"])

 def test_runner_hatasi_basarisiz_is_sayilir(self):
  def kos(spec, case):
   if spec == "bozuk":
    raise RuntimeError("ağ yok")
   return {"ok": True, "ms": 50, "tokens": (3, 3)}
  sonuc = worker_ab_eval.run_pair(kos, ["bir", "iki"], a="saglam", b="bozuk")
  self.assertEqual(sonuc["verdict"], "a")
  self.assertEqual(sonuc["b"]["errors"], 2)
  self.assertEqual(sonuc["a"]["ok"], 2)

 def test_ozet_kazanan_ve_beraberligi_yazar(self):
  kazanan = worker_ab_eval.compare([_row(True, 80)], [_row(False)])
  self.assertIn("A önde", worker_ab_eval.summary(kazanan))
  berabere = worker_ab_eval.compare([_row(True, 80)], [_row(True, 80)])
  self.assertIn("berabere", worker_ab_eval.summary(berabere))


if __name__ == "__main__":
 unittest.main()
