"""Açılış iş maili kancası yalnız GUI'de kalmasın: motor bağlamı kurulunca tetiklenir."""
import threading
import time
import unittest
from unittest import mock

import main


def _bekle(olay, saniye=5.0):
    return olay.wait(saniye)


class AcilisKancasi(unittest.TestCase):
    def setUp(self):
        main._acilis_hazirligi_basladi = False

    def tearDown(self):
        main._acilis_hazirligi_basladi = False
        main._context_instance = None

    def test_hazirlik_arka_planda_cagrilir(self):
        olay = threading.Event()
        with mock.patch('modules.pc_autonomy_queue.startup_prepare',
                        side_effect=lambda: olay.set()):
            main._acilis_hazirligi()
            self.assertTrue(_bekle(olay), 'startup_prepare çağrılmadı')

    def test_ikinci_cagri_tekrar_baslatmaz(self):
        sayac = []
        olay = threading.Event()

        def sahte():
            sayac.append(1)
            olay.set()

        with mock.patch('modules.pc_autonomy_queue.startup_prepare', side_effect=sahte):
            main._acilis_hazirligi()
            self.assertTrue(_bekle(olay))
            main._acilis_hazirligi()
            time.sleep(0.2)
        self.assertEqual(len(sayac), 1)

    def test_motor_baglami_hazirligi_tetikler(self):
        olay = threading.Event()
        class SahteMotor:
            pass

        with mock.patch('modules.engine_runtime.EngineContext', SahteMotor), \
             mock.patch('modules.engine_background._scheduled_brief', lambda *a, **k: None), \
             mock.patch('modules.task_queue.set_daily_notify', lambda f: None), \
             mock.patch('modules.pc_autonomy_queue.startup_prepare',
                        side_effect=lambda: olay.set()):
            main._context()
            self.assertTrue(_bekle(olay), 'bağlam kurulunca hazırlık çağrılmadı')

    def test_hata_uygulamayi_dusurmez(self):
        kayit = threading.Event()
        with mock.patch('modules.pc_autonomy_queue.startup_prepare',
                        side_effect=RuntimeError('patladı')), \
             mock.patch('modules.diagnostics.record_failure',
                        side_effect=lambda *a: kayit.set()):
            main._acilis_hazirligi()
            self.assertTrue(_bekle(kayit), 'hata kaydedilmedi')


if __name__ == '__main__':
    unittest.main()
