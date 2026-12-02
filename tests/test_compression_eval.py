"""Sıkıştırma ölçümü: korunan bilgi, kategori sayımı ve atlama durumu."""
import unittest

from modules import compression_eval as ce


def _msgs(*texts):
    return [{"role": "user", "content": t} for t in texts]


def _keep_last(msgs, keep=4):
    return msgs[-keep:]


class CompressionEvalTests(unittest.TestCase):
    def test_sayac_ve_yol_ve_kodu_ayirir(self):
        bulunan = ce.extract(r"C:\Users\hamdi\rapor.txt dosyası 12 Aralık, PR #1002")
        kinds = [k for k, _ in bulunan]
        self.assertIn("yol", kinds)
        self.assertIn("kod", kinds)
        self.assertIn("sayi", kinds)
    
    def test_hepsi_kalirsa_tam(self):
        msgs = _msgs("dosya C:\\a\\b.txt", "sayı 42", "PR #7")
        sonuc = ce.evaluate(msgs, _keep_last, keep=4)
        self.assertEqual(sonuc["verdict"], "tam")
        self.assertEqual(sonuc["ratio"], 1.0)
    
    def test_eski_mesajlar_kirpilinca_kayip_sayilir(self):
        msgs = _msgs("eski 111", "eski 222", "orta 333", "son 444", "yeni 555")
        sonuc = ce.evaluate(msgs, _keep_last, keep=1)
        self.assertEqual(sonuc["verdict"], "zayif")
        self.assertEqual(sonuc["kept"], 1)
        self.assertEqual(sonuc["lost"]["sayi"], 4)
    
    def test_yarisi_kalirsa_kismi(self):
        msgs = _msgs("a 11", "b 22", "c 33", "d 44")
        sonuc = ce.evaluate(msgs, _keep_last, keep=2)
        self.assertEqual(sonuc["verdict"], "kismi")
        self.assertEqual(sonuc["ratio"], 0.5)
    
    def test_bilgi_yoksa_bos(self):
        sonuc = ce.evaluate(_msgs("selam", "nasılsın"), _keep_last, keep=1)
        self.assertEqual(sonuc["verdict"], "bos")
        self.assertIsNone(sonuc["ratio"])
    
    def test_kirpma_gerekmediginde_atlandi(self):
        sonuc = ce.evaluate(_msgs("sayı 5"), lambda msgs, keep=4: None)
        self.assertEqual(sonuc["verdict"], "atlandi")
        self.assertEqual(sonuc["reason"], "kucultme_gerekmedi")
    
    def test_sikistirici_hatasi_atlandi_olarak_doner(self):
        def bozuk(msgs, keep=4):
            raise RuntimeError("kırpma hatası")
        sonuc = ce.evaluate(_msgs("sayı 5"), bozuk)
        self.assertEqual(sonuc["verdict"], "atlandi")
        self.assertEqual(sonuc["reason"], "RuntimeError")
    
    def test_ozet_yuzde_ve_kaybi_yazar(self):
        sonuc = ce.compare_facts(ce.extract("a 1 b 2 c 3 C:\\x\\y.txt"), ce.extract("a 1"))
        metin = ce.summarize(sonuc)
        self.assertIn("%", metin)
        self.assertIn("kayıp", metin)
        self.assertIn("yol 1", metin)


if __name__ == "__main__":
    unittest.main()
