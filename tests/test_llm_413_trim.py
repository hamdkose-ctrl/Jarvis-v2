"""413 sonrası kırpma: istek yolunun bilgi koruyan kırpmayı kullandığını doğrular."""
import unittest

from modules import llm


def _sohbet(*texts):
    return [{"role": "system", "content": "sistem"}] + [{"role": "user", "content": t} for t in texts]


class KirpmaYoluTests(unittest.TestCase):
    def test_yol_tasiyan_eski_mesaj_korunur(self):
        msgs = _sohbet(r"rapor C:\x\onemli.txt", "selam", "adim 1", "adim 2", "adim 3", "adim 4")
        sonuc = llm._trim_after_413(msgs)
        self.assertIsNotNone(sonuc)
        metin = " ".join(str(r.get("content") or "") for r in sonuc)
        self.assertIn("onemli.txt", metin)
    
    def test_kirpma_gerekmezse_none(self):
        self.assertIsNone(llm._trim_after_413(_sohbet("a", "b")))
    
    def test_sonuc_kucuk_ve_sistem_ilk(self):
        msgs = _sohbet(*[f"not {i}" for i in range(1, 10)])
        sonuc = llm._trim_after_413(msgs, keep=3)
        self.assertLess(len(sonuc), len(msgs))
        self.assertEqual(sonuc[0]["role"], "system")


if __name__ == "__main__":
    unittest.main()
