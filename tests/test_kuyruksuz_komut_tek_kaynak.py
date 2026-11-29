"""Kuyruksuz komut listesi ile `submit()` davranışı ayrışmasın."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules import engine_queue


class KuyrugaAlindi(RuntimeError):
    """Kuyruksuz komut yanlışlıkla kuyruğa girerse."""


def _runtime():
    class Requests:
        @staticmethod
        def register(*a, **k):
            raise KuyrugaAlindi('kuyruga alindi')

        @staticmethod
        def cancel_foreground(owner):
            return ('none', None)

    return SimpleNamespace(
        _tr_lower=lambda s: s.replace('I', 'ı').replace('İ', 'i').lower(),
        voice=SimpleNamespace(stop_speaking=lambda: None, take_remainder=lambda: '',
                              speak=lambda text: None),
        pc_profile=lambda: SimpleNamespace(name='Hamdi'),
        _get_profile=lambda name: SimpleNamespace(),
        _emit_for=lambda *a, **k: None,
        slugify=lambda name: 'hamdi',
        secrets=SimpleNamespace(token_hex=lambda n: 'a' * (n * 2)),
        requests_state=Requests(),
    )


class TekKaynak(unittest.TestCase):
    def _gonder(self, metin):
        with patch('modules.pc_guide.stop', lambda owner: None):
            return engine_queue.submit(_runtime(), metin)

    def test_listedeki_her_komut_kuyruga_girmez(self):
        for komut in sorted(engine_queue._QUEUE_FREE_COMMANDS):
            with self.subTest(komut=komut):
                self.assertFalse(self._gonder(komut))

    def test_sira_adi_ise_kuyruga_girer(self):
        # Test düzeneği gerçekten ölçüyor mu: sıradan bir komut kuyruk kaydına ulaşmalı.
        with self.assertRaises(KuyrugaAlindi):
            self._gonder('yarın hava nasıl')

    def test_liste_disi_komut_kuyruksuz_sayilmaz(self):
        self.assertFalse(engine_queue.queue_free_request('yarın hava nasıl'))
        for komut in sorted(engine_queue._QUEUE_FREE_COMMANDS):
            self.assertTrue(engine_queue.queue_free_request(komut))


if __name__ == '__main__':
    unittest.main()
