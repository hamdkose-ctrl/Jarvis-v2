"""Açılış iş maili kancası yalnız GUI'de kalmasın; **giriş noktası** tetikler, bağlam değil."""
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import main
from modules import pc_autonomy_queue as paq


class AcilisKancasi(unittest.TestCase):
    def setUp(self):
        paq._startup_basladi = False

    def tearDown(self):
        paq._startup_basladi = False
        main._context_instance = None

    def test_hazirlik_arka_planda_cagrilir(self):
        olay = threading.Event()
        with mock.patch.object(paq, 'startup_prepare', side_effect=lambda: olay.set()):
            paq.startup_prepare_once()
            self.assertTrue(olay.wait(5), 'startup_prepare çağrılmadı')

    def test_ikinci_cagri_tekrar_baslatmaz(self):
        sayac = []
        olay = threading.Event()

        def sahte():
            sayac.append(1)
            olay.set()

        with mock.patch.object(paq, 'startup_prepare', side_effect=sahte):
            paq.startup_prepare_once()
            self.assertTrue(olay.wait(5))
            paq.startup_prepare_once()
            time.sleep(0.2)
        self.assertEqual(len(sayac), 1)

    def test_giris_noktasi_hazirligi_tetikler(self):
        olay = threading.Event()
        sahte_motor = SimpleNamespace(main=lambda ui=None: 'calisti')
        with mock.patch.object(main, '_context', lambda: sahte_motor), \
             mock.patch.object(paq, 'startup_prepare', side_effect=lambda: olay.set()):
            self.assertEqual(main.main(), 'calisti')
            self.assertTrue(olay.wait(5), 'main() hazırlığı tetiklemedi')

    def test_baglam_kurmak_uygulama_baslatmaz(self):
        # Testler motor bağlamını kuruyor: kanca buradan tetiklenirse CI'da
        # gerçek Outlook açılır. Kanca giriş noktasında, bağlamda değil.
        class SahteMotor:
            pass

        with mock.patch('modules.engine_runtime.EngineContext', SahteMotor), \
             mock.patch('modules.engine_background._scheduled_brief', lambda *a, **k: None), \
             mock.patch('modules.task_queue.set_daily_notify', lambda f: None), \
             mock.patch.object(paq, 'startup_prepare') as hazirlik:
            main._context()
            time.sleep(0.3)
        self.assertFalse(hazirlik.called)


if __name__ == '__main__':
    unittest.main()
