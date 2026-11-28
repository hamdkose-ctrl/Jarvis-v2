"""Sıcak Edge bağlantısı bekçisi: arızada geri çekilme (log yağmuru düzeltmesi)."""
import unittest

from modules import voice_edge_warm


class BekciGeriCekilme(unittest.TestCase):
    def test_basari_ilk_araliga_doner(self):
        self.assertEqual(voice_edge_warm._next_delay(300.0, True, 4.0), 4.0)

    def test_ariza_katlanir(self):
        self.assertEqual(voice_edge_warm._next_delay(4.0, False, 4.0), 8.0)
        self.assertEqual(voice_edge_warm._next_delay(8.0, False, 4.0), 16.0)

    def test_ust_sinir_asilmaz(self):
        delay = 4.0
        for _ in range(20):
            delay = voice_edge_warm._next_delay(delay, False, 4.0)
            self.assertLessEqual(delay, voice_edge_warm._MAX_RETRY_DELAY)
        self.assertEqual(delay, voice_edge_warm._MAX_RETRY_DELAY)

    def test_dort_saniyelik_aralik_korunur(self):
        self.assertEqual(voice_edge_warm._next_delay(0.0, False, 4.0), 4.0)


if __name__ == '__main__':
    unittest.main()
