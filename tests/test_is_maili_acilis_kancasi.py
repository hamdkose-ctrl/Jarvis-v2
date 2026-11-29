"""Açılış iş maili kancası yalnız GUI'de kalmasın: motor bağlamı kurulunca bir kez tetiklenir."""
import threading
import time
import unittest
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

    def test_motor_baglami_hazirligi_tetikler(self):
        class SahteMotor:
            pass

        olay = threading.Event()
        with mock.patch('modules.engine_runtime.EngineContext', SahteMotor), \
             mock.patch('modules.engine_background._scheduled_brief', lambda *a, **k: None), \
             mock.patch('modules.task_queue.set_daily_notify', lambda f: None), \
             mock.patch.object(paq, 'startup_prepare', side_effect=lambda: olay.set()):
            main._context()
            self.assertTrue(olay.wait(5), 'bağlam kurulunca hazırlık çağrılmadı')


if __name__ == '__main__':
    unittest.main()
