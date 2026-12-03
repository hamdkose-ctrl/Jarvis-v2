"""Bilgi koruyan kırpma: tutanak seçimi, boyut sınırı ve tabanla kıyas."""
import unittest

from modules import context_trim as ct


def _s(*texts):
    return [{"role": "system", "content": "sistem"}] + [{"role": "user", "content": t} for t in texts]


class ContextTrimTests(unittest.TestCase):
    def test_kirpma_gerekmezse_none(self):
        self.assertIsNone(ct.trim_preserving(_s("a", "b", "c"), keep=4))
    
    def test_sistem_mesaji_ilk_sirada_kalir(self):
        sonuc = ct.trim_preserving(_s("1", "2", "3", "4", "5", "6"), keep=2)
        self.assertEqual(sonuc[0]["role"], "system")
    
    def test_kaybolacak_yol_geri_eklenir(self):
        msgs = _s(r"rapor C:\x\onemli.txt", "selam", "adim 1", "adim 2", "adim 3", "adim 4")
        sonuc = ct.trim_preserving(msgs, keep=2, max_extra=2)
        metin = " ".join(str(r.get("content") or "") for r in sonuc)
        self.assertIn("onemli.txt", metin)
    
    def test_tutunaksiz_eski_mesaj_eklenmez(self):
        msgs = _s("sadece sohbet", "selam", "adim 1", "adim 2", "adim 3", "adim 4")
        sonuc = ct.trim_preserving(msgs, keep=2)
        self.assertEqual(len(sonuc), 3)
    
    def test_sonuc_her_zaman_orijinalden_kucuk(self):
        for adet in (6, 7, 8, 12):
            msgs = _s(*[f"not {i} ve C:\\x\\d{i}.txt" for i in range(adet)])
            sonuc = ct.trim_preserving(msgs, keep=3, max_extra=5)
            self.assertLess(len(sonuc), len(msgs), adet)
    
    def test_sira_bozulmaz(self):
        msgs = _s(r"eski C:\x\a.txt", "orta", "son 1", "son 2", "son 3")
        sonuc = ct.trim_preserving(msgs, keep=2, max_extra=1)
        icerik = [str(r.get("content") or "") for r in sonuc]
        self.assertEqual(icerik[-1], "son 3")
        self.assertLess(icerik.index("eski C:\\x\\a.txt") if "eski C:\\x\\a.txt" in icerik else 99, len(icerik))
    
    def test_koruyan_kirpma_tabandan_az_kaybeder(self):
        msgs = _s(*[f"not {i} ve C:\\x\\dosya{i}.txt" if i % 2 else f"adim {i}" for i in range(1, 13)])
        kiyas = ct.compare_trim(msgs, keep=3)
        self.assertIsNotNone(kiyas["baseline"])
        self.assertGreaterEqual(kiyas["preserving"]["ratio"], kiyas["baseline"]["ratio"])
        self.assertLessEqual(len(ct.trim_preserving(msgs, keep=3)), 8)


if __name__ == "__main__":
    unittest.main()
