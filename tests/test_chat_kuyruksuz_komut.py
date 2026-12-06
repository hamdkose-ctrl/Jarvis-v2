"""Kuyruğa girmeyen komutlar arayüzde hata gibi görünmemeli."""
import unittest
from types import SimpleNamespace

from modules import engine_queue
from web_chat import WebChat


class KuyruksuzKomut(unittest.TestCase):
    def _bridge(self, kabul):
        bridge = WebChat()
        bridge._runtime = SimpleNamespace(
            engine=SimpleNamespace(submit=lambda *a, **k: kabul),
            _p=lambda: SimpleNamespace(name='hamdi', slug='hamdi'),
        )
        return bridge

    def test_sesi_kes_hata_degil(self):
        bridge = self._bridge(False)
        for metin in ('sesini kes', 'Sesini kes!', 'konuşmayı kes', 'devamını oku',
                      'rehberi durdur', 'tüm istekleri iptal et', 'dur'):
            with self.subTest(metin=metin):
                self.assertFalse(bridge.send(metin))

    def test_gercek_red_hala_hata(self):
        bridge = self._bridge(False)
        with self.assertRaises(ValueError):
            bridge.send('bugünün planını özetle')

    def test_kabul_edilen_istek_true(self):
        bridge = self._bridge(True)
        self.assertTrue(bridge.send('merhaba'))

    def test_yardimci_submit_listesiyle_ayni(self):
        for metin in ('sus', 'yeter', 'sesini kes', 'konuşmayı kes', 'dur', 'stop',
                      'tüm istekleri iptal et', 'devamını oku', 'devamini oku',
                      'kalanı oku', 'kalanini oku', 'rehberi durdur'):
            self.assertTrue(engine_queue.queue_free_request(metin), metin)
        for metin in ('', 'merhaba', 'planı özetle', 'jarvis kapat'):
            self.assertFalse(engine_queue.queue_free_request(metin), metin)


if __name__ == '__main__':
    unittest.main()
