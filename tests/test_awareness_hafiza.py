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
        self.enterContext(patch.object(pc_autonomy_queue, "_SEEN_TS", {}))
        self.enterContext(patch.object(pc_autonomy_queue, "_LAST_SPOKEN", {}))
        self.enterContext(patch.object(pc_autonomy_queue, "_AWARENESS_KALICI", False))
        self.enterContext(patch.object(pc_autonomy_queue, "_AWARENESS_YUKLENDI", False))
        self.enterContext(patch.object(pc_autonomy_queue, "_BEKLEYEN", {}))

    def tearDown(self):
        self._dizin.cleanup()

    def _tik(self, durum=None, ses=True):
        with patch("config.load_settings", return_value=_AYARLAR), \
             patch("modules.pc_autonomy_queue.foreground_window", return_value=""), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: durum or {}), \
             patch("modules.voice_runtime.announce_active", return_value=ses):
            return pc_autonomy_queue.watch_tick(_Runtime(_AYARLAR), hour=12)

    def _yeniden_basla(self):
        pc_autonomy_queue._SEEN.clear()
        pc_autonomy_queue._SEEN_TS.clear()
        pc_autonomy_queue._LAST_SPOKEN.clear()
        pc_autonomy_queue._AWARENESS_YUKLENDI = False
        return pc_autonomy_queue.restore_awareness()

    def test_yok_dosya_bos_doner(self):
        self.assertEqual(awareness_state.load(), {"seen": {}, "last": {}})

    def test_kaydet_yukle_gidis_donus(self):
        awareness_state.save({"aaa": 5.0, "bbb": 6.0}, {"text": "3 okunmamış mail", "at": 100.5})
        veri = awareness_state.load()
        self.assertEqual(veri["seen"], {"aaa": 5.0, "bbb": 6.0})
        self.assertEqual(veri["last"], {"text": "3 okunmamış mail", "at": 100.5})

    def test_bozuk_dosya_bos_doner_ve_tani_birakir(self):
        self.yol.write_text("{bozuk", encoding="utf-8")
        with patch("modules.awareness_state._record_failure") as tani:
            self.assertEqual(awareness_state.load(), {"seen": {}, "last": {}})
        tani.assert_called_once()

    def test_bozuk_kodlama_kaliciligi_kapatmaz(self):
        self.yol.write_bytes(b"\xff\xfe{bozuk")
        with patch("modules.awareness_state._record_failure") as tani:
            self.assertEqual(awareness_state.load(), {"seen": {}, "last": {}})
        tani.assert_called_once()
        # Bozuk dosya yüzünden kalıcılık kapanmamalı: sonraki yazım üzerine yazar.
        awareness_state.save({"aaa": 1.0}, {})
        self.assertEqual(awareness_state.load()["seen"], {"aaa": 1.0})

    def test_bozuk_son_bildirim_saati_raporu_dusurmez(self):
        awareness_state.save({}, {"text": "x", "at": "2026-11-29T14:00:00"})
        self.assertEqual(awareness_state.load()["last"], {})
        with patch.object(pc_autonomy_queue, "_LAST_SPOKEN", {"text": "x", "at": 1e30}), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: {}), \
             patch("modules.browser_readonly.tabs_brief", return_value=0):
            rapor = pc_autonomy_queue.observation_report({"watch_enabled": False})
        self.assertIn("henüz bildirim yok", rapor)

    def test_eski_duz_liste_bicimi_okunur(self):
        self.yol.write_text(json.dumps({"seen": ["aaa", "bbb"], "last": {}}), encoding="utf-8")
        self.assertEqual(set(awareness_state.load()["seen"]), {"aaa", "bbb"})

    def test_tavan_en_eskiyi_dusurur(self):
        awareness_state.save({f"k{i:03d}": float(i) for i in range(600)}, {})
        kalan = awareness_state.load()["seen"]
        self.assertEqual(len(kalan), 400)
        self.assertIn("k599", kalan)
        self.assertNotIn("k000", kalan)

    def test_restart_ayni_maili_tekrar_duyurmaz(self):
        durum = {"unread_mail": 3, "mail_head": "id-1"}
        self.assertFalse(pc_autonomy_queue.restore_awareness())
        self.assertEqual(len(self._tik(durum)), 1)
        self.assertTrue(self.yol.exists())
        self._yeniden_basla()
        self.assertEqual(self._tik(durum), [])

    def test_restart_sayiya_dayali_mail_parmak_izini_saklamaz(self):
        # Başlık yokken parmak izi yalnız sayıdır: sayı aynı kalıp mail değişince
        # bildirimi sonsuza kadar yutmasın diye kalıcı saklanmaz.
        durum = {"unread_mail": 3}
        pc_autonomy_queue.restore_awareness()
        self.assertEqual(len(self._tik(durum)), 1)
        self.assertEqual(awareness_state.load()["seen"], {})
        self._yeniden_basla()
        self.assertEqual(len(self._tik(durum)), 1)

    def test_pencere_degisimi_kalici_sayilmaz(self):
        pc_autonomy_queue.restore_awareness()
        durum = {"window": "Hesap Makinesi"}
        self.assertTrue(self._tik(durum))
        self.assertEqual(awareness_state.load()["seen"], {})

    def test_son_bildirim_restart_sonrasi_gorunur(self):
        durum = {"unread_mail": 3, "mail_head": "id-1"}
        pc_autonomy_queue.restore_awareness()
        self._tik(durum)
        once = dict(pc_autonomy_queue._LAST_SPOKEN)
        self.assertIn("at", once)
        self._yeniden_basla()
        self.assertEqual(pc_autonomy_queue.announce_state()["at"], once["at"])
        with patch("modules.browser_readonly.tabs_brief", return_value=0), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: {}):
            rapor = pc_autonomy_queue.observation_report(_AYARLAR)
        self.assertIn("son bildirim", rapor)

    def test_ses_hatasindan_sonra_kaynak_bosalsa_da_yeniden_denenir(self):
        # Kaynak (mail bir kez gelir) boşalsa bile bekleyen aday tekrar denenir.
        durum = {"unread_mail": 3, "mail_head": "id-1"}
        pc_autonomy_queue.restore_awareness()
        self.assertEqual(len(self._tik(durum, ses=False)), 1)
        self.assertEqual(len(self._tik({}, ses=True)), 1)
        self.assertEqual(pc_autonomy_queue._BEKLEYEN, {})
        self.assertEqual(self._tik({}, ses=True), [])

    def test_bekleyen_suresi_dolunca_dusurulur(self):
        durum = {"unread_mail": 3, "mail_head": "id-1"}
        pc_autonomy_queue.restore_awareness()
        with patch("config.load_settings", return_value=_AYARLAR), \
             patch("modules.pc_autonomy_queue.foreground_window", return_value=""), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: durum), \
             patch("modules.voice_runtime.announce_active", return_value=False):
            pc_autonomy_queue.watch_tick(_Runtime(_AYARLAR), hour=12, now=1000.0)
        self.assertTrue(pc_autonomy_queue._BEKLEYEN)
        self.assertEqual(self._tik({}, ses=True), [])
        self.assertEqual(pc_autonomy_queue._BEKLEYEN, {})

    def test_bekleyenler_tik_basina_tek_konusma(self):
        # İnceleme turu 2: ses düzelince 20 bekleyen bildirim birden konuşuluyordu.
        from modules import awareness_watch
        pc_autonomy_queue.restore_awareness()
        for i in range(3):
            item = awareness_watch._item("mail", f"mail {i}", f"m{i}")
            pc_autonomy_queue._BEKLEYEN[item["key"]] = (item, 1060.0)
        with patch("config.load_settings", return_value=_AYARLAR), \
             patch("modules.pc_autonomy_queue.foreground_window", return_value=""), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: {}), \
             patch("modules.voice_runtime.announce_active", return_value=True) as say:
            items = pc_autonomy_queue.watch_tick(_Runtime(_AYARLAR), hour=12, now=1000.0)
        self.assertEqual(say.call_count, 1)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(pc_autonomy_queue._BEKLEYEN), 2)

    def test_basarisiz_deneme_suresi_uzatmaz(self):
        # Süre ilk denemede sabitlenir; her başarısızlık süreyi uzatırsa eski
        # bildirim kalıcı olarak tavanı işgal eder.
        durum = {"unread_mail": 3, "mail_head": "id-1"}
        pc_autonomy_queue.restore_awareness()
        with patch("config.load_settings", return_value=_AYARLAR), \
             patch("modules.pc_autonomy_queue.foreground_window", return_value=""), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: durum), \
             patch("modules.voice_runtime.announce_active", return_value=False):
            pc_autonomy_queue.watch_tick(_Runtime(_AYARLAR), hour=12, now=1000.0)
        son = next(iter(pc_autonomy_queue._BEKLEYEN.values()))[1]
        self.assertEqual(son, 1900.0)
        with patch("config.load_settings", return_value=_AYARLAR), \
             patch("modules.pc_autonomy_queue.foreground_window", return_value=""), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: {}), \
             patch("modules.voice_runtime.announce_active", return_value=False):
            pc_autonomy_queue.watch_tick(_Runtime(_AYARLAR), hour=12, now=1100.0)
        self.assertEqual(next(iter(pc_autonomy_queue._BEKLEYEN.values()))[1], 1900.0)
        self.assertEqual(self._tik({}, ses=True), [])
        self.assertEqual(pc_autonomy_queue._BEKLEYEN, {})

    def test_takvim_metni_bekletilmez(self):
        # "5 dakika sonra" bekletilirse toplantı başladıktan sonra söylenir.
        durum = {"next_event_minutes": 5, "next_event_id": "e1"}
        pc_autonomy_queue.restore_awareness()
        with patch("config.load_settings", return_value=_AYARLAR), \
             patch("modules.pc_autonomy_queue.foreground_window", return_value=""), \
             patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: durum), \
             patch("modules.voice_runtime.announce_active", return_value=False):
            items = pc_autonomy_queue.watch_tick(_Runtime(_AYARLAR), hour=12, now=1000.0)
        self.assertEqual(len(items), 1)
        self.assertEqual(pc_autonomy_queue._BEKLEYEN, {})
        self.assertEqual(self._tik({}, ses=True), [])

    def test_ses_hatasinda_olay_goruldu_sayilmaz(self):
        # Canlı kusur (ses kapalı/hata): olay "görüldü" yazılıp bir daha
        # duyurulmuyordu; disk hafızasıyla bu kalıcı oluyordu.
        durum = {"unread_mail": 3, "mail_head": "id-1"}
        pc_autonomy_queue.restore_awareness()
        self.assertEqual(len(self._tik(durum, ses=False)), 1)
        self.assertEqual(pc_autonomy_queue._SEEN, set())
        self.assertFalse(self.yol.exists())
        # Ses geri gelince aynı olay yine denenir ve söylenir.
        self.assertEqual(len(self._tik(durum, ses=True)), 1)
        self.assertTrue(pc_autonomy_queue._SEEN)
        self.assertTrue(self.yol.exists())
        # Söylendikten sonra tekrar duyurulmaz.
        self.assertEqual(self._tik(durum, ses=True), [])

    def test_ikinci_restore_bellekteki_daha_yeni_degeri_ezmez(self):
        pc_autonomy_queue.restore_awareness()
        pc_autonomy_queue._LAST_SPOKEN.update({"text": "yeni", "at": 999.0})
        self.assertFalse(pc_autonomy_queue.restore_awareness())
        self.assertEqual(pc_autonomy_queue._LAST_SPOKEN["at"], 999.0)

    def test_kalici_kip_kapaliyken_dosya_yazilmaz(self):
        self._tik({"unread_mail": 3, "mail_head": "id-1"})
        self.assertFalse(self.yol.exists())

    def test_yazilamayan_yol_cokertmez(self):
        # Ebeveyni dosya olan bir yol: mkdir/replace OSError verir, çağrı düşmez.
        engel = Path(self._dizin.name) / "engel"
        engel.write_text("dolu", encoding="utf-8")
        with patch.dict(os.environ, {"JARVIS_AWARENESS_STATE": str(engel / "x.json")}):
            with patch("modules.awareness_state._record_failure") as tani:
                awareness_state.save({"a": 1.0}, {})
        tani.assert_called()
        # Geçici dosya sızıntısı yok.
        self.assertEqual([p.name for p in Path(self._dizin.name).glob(".awareness-*")], [])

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


if __name__ == "__main__":
    unittest.main()
