"""Açılışta iş maili hazırlığı: GUI ve giriş noktası **aynı** tek-kez kancasını paylaşır."""
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import gui
import main
from modules import pc_autonomy_queue as paq


class IsMailiAcilisGui(unittest.TestCase):
    def setUp(self):
        paq._startup_basladi = False

    def tearDown(self):
        paq._startup_basladi = False
        main._context_instance = None

    def test_hazirlik_arka_planda_cagrilir(self):
        olay = threading.Event()
        with mock.patch("modules.pc_autonomy_queue.startup_prepare",
                        side_effect=lambda: olay.set()):
            gui._start_work_mail()
            self.assertTrue(olay.wait(5), "startup_prepare çağrılmadı")

    def test_hata_uygulamayi_dusurmez(self):
        with mock.patch("modules.pc_autonomy_queue.startup_prepare_once",
                        side_effect=RuntimeError("patladı")), \
             mock.patch.object(gui, "_record_failure") as kayit:
            gui._start_work_mail()
        self.assertTrue(kayit.called)

    def test_gui_ve_giris_noktasi_outlook_u_tek_kez_acar(self):
        # T66 incelemesi: GUI kendi thread ini açıyordu; ikinci kanca da aynı
        # anda `ensure_open` a girip Outlook u iki kez açabiliyordu.
        acilan = []
        olay = threading.Event()

        def ac():
            acilan.append(1)
            olay.set()

        sahte_motor = SimpleNamespace(main=lambda ui=None: "calisti")
        with mock.patch("modules.outlook.ensure_open", side_effect=ac), \
             mock.patch.object(main, "_context", lambda: sahte_motor):
            gui._start_work_mail()
            main.main()
            self.assertTrue(olay.wait(5))
            time.sleep(0.2)
        self.assertEqual(acilan, [1])


if __name__ == "__main__":
    unittest.main()
