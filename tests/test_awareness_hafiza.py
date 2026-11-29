"""Uyanıklık hafızası: süreç yeniden başlayınca aynı olay tekrar duyurulmaz."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import awareness_state, pc_autonomy_queue

_AYARLAR = {"watch_enabled": True, "watch_quiet_start": 0, "watch_quiet_end": 1}


class _Runtime:
    def __init__(self, settings):
        self.profile = type("P", (), {"settings": settings})()
        self.log = type("L", (), {"info": staticmethod(lambda *a, **k: None)})()


class Hafiza(unittest.TestCase):
    def setUp(self):
        self._dizin = tempfile.TemporaryDirectory()
        self.yol = Path(self._dizin.name) / "awareness-state.json"
        self.enterContext(patch.dict(os.environ, {"JARVIS_AWARENESS_STATE": str(self.yol)}))
        self.enterContext(patch.object(pc_autonomy_queue, "_SEEN", set()))
        self.enterContext(patch.object(pc_autonomy_queue, "_LAST_SPOKEN", {}))
        self.enterContext(patch.object(pc_autonomy_queue, "_AWARENESS_KALICI", False))

    def tearDown(self):
        self._dizin.cleanup()

    def _tik(self):
        with patch("config.load_settings", return_value=_AYARLAR), \
             patch("modules.pc_autonomy_queue.foreground_window", return_value=""), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: {"unread_mail": 3}), \
             patch("modules.voice_runtime.announce_active", return_value=True):
            return pc_autonomy_queue.watch_tick(_Runtime(_AYARLAR), hour=12)

    def test_yok_dosya_bos_doner(self):
        self.assertEqual(awareness_state.load(), {"seen": [], "last": {}})

    def test_kaydet_yukle_gidis_donus(self):
        awareness_state.save(["unread_mail:3", "window:Chrome"], {"text": "3 okunmamış mail", "at": 100.5})
        veri = awareness_state.load()
        self.assertEqual(veri["seen"], ["unread_mail:3", "window:Chrome"])
        self.assertEqual(veri["last"], {"text": "3 okunmamış mail", "at": 100.5})

    def test_bozuk_dosya_bos_doner_ve_tani_birakir(self):
        self.yol.write_text("{bozuk", encoding="utf-8")
        with patch("modules.awareness_state._record_failure") as tani:
            self.assertEqual(awareness_state.load(), {"seen": [], "last": {}})
        tani.assert_called_once()

    def test_restart_ayni_olayi_tekrar_duyurmaz(self):
        # 1. süreç: bildirim söylenir, durum diske yazılır.
        pc_autonomy_queue.restore_awareness()
        ilk = self._tik()
        self.assertEqual(len(ilk), 1)
        self.assertTrue(self.yol.exists())
        # 2. süreç: aynı olay; diskten gelen `seen` sayesinde susar.
        pc_autonomy_queue._SEEN.clear()
        pc_autonomy_queue._LAST_SPOKEN.clear()
        pc_autonomy_queue._AWARENESS_KALICI = False
        self.assertTrue(pc_autonomy_queue.restore_awareness())
        self.assertEqual(self._tik(), [])

    def test_son_bildirim_restart_sonrasi_gorunur(self):
        pc_autonomy_queue.restore_awareness()
        self._tik()
        once = dict(pc_autonomy_queue._LAST_SPOKEN)
        self.assertIn("at", once)
        pc_autonomy_queue._LAST_SPOKEN.clear()
        pc_autonomy_queue.restore_awareness()
        self.assertEqual(pc_autonomy_queue.announce_state()["at"], once["at"])
        with patch("config.load_settings", return_value=_AYARLAR), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: {"unread_mail": 3}), \
             patch("modules.browser_readonly.tabs_brief", return_value=0):
            rapor = pc_autonomy_queue.observation_report(_AYARLAR)
        self.assertIn("son bildirim", rapor)

    def test_kalici_kip_kapaliyken_dosya_yazilmaz(self):
        self._tik()
        self.assertFalse(self.yol.exists())

    def test_gui_acilista_hafizayi_yukler(self):
        import gui
        with patch.object(pc_autonomy_queue, "restore_awareness") as yukle, \
             patch.object(pc_autonomy_queue, "startup_prepare_once"):
            gui._start_work_mail()
        self.assertTrue(yukle.called)

    def test_giris_noktasi_hafizayi_yukler(self):
        import main
        from types import SimpleNamespace
        with patch.object(pc_autonomy_queue, "restore_awareness") as yukle, \
             patch.object(pc_autonomy_queue, "startup_prepare_once"), \
             patch.object(main, "_context", lambda: SimpleNamespace(main=lambda ui=None: "ok")):
            main.main()
        self.assertTrue(yukle.called)

    def test_dosya_uzun_listede_kirpilir(self):
        awareness_state.save([f"olay:{i}" for i in range(900)], {"text": "x", "at": 1.0})
        self.assertEqual(len(awareness_state.load()["seen"]), 400)

    def test_yazilamayan_yol_cokertmez(self):
        # Ebeveyni dosya olan bir yol: mkdir/replace OSError verir, çağrı düşmez.
        engel = Path(self._dizin.name) / "engel"
        engel.write_text("dolu", encoding="utf-8")
        with patch.dict(os.environ, {"JARVIS_AWARENESS_STATE": str(engel / "x.json")}):
            with patch("modules.awareness_state._record_failure") as tani:
                awareness_state.save(["a"], {})
        tani.assert_called()


if __name__ == "__main__":
    unittest.main()
