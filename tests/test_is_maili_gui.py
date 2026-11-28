"""Açılışta iş maili hazırlığı GUI'ye bağlı; testler tetiklemez (T54)."""
import threading
import time
import unittest
from unittest import mock

import gui


class IsMailiAcilisGui(unittest.TestCase):
    def test_hazirlik_arka_planda_cagrilir(self):
        olay = threading.Event()
        with mock.patch("modules.pc_autonomy_queue.startup_prepare",
                        side_effect=lambda: olay.set()):
            gui._start_work_mail()
            self.assertTrue(olay.wait(5), "startup_prepare çağrılmadı")

    def test_hata_uygulamayi_dusurmez(self):
        with mock.patch("modules.pc_autonomy_queue.startup_prepare",
                        side_effect=RuntimeError("patladı")), \
             mock.patch.object(gui, "_record_failure") as kayit:
            gui._start_work_mail()
            for _ in range(50):
                if kayit.called:
                    break
                time.sleep(0.02)
        self.assertTrue(kayit.called)


if __name__ == '__main__':
    unittest.main()
