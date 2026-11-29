"""Açık tarayıcı sekmeleri salt okunur listelenir; adres jetonları dışarı çıkmaz."""
import http.client
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from modules import browser_readonly as readonly
from modules import pc_autonomy_queue


class _Sunucu(BaseHTTPRequestHandler):
    kayitlar: list = []

    def do_GET(self):
        govde = json.dumps(self.kayitlar).encode() if self.path == "/json/list" else b"[]"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def log_message(self, *args):
        pass


class AcikSekmeler(unittest.TestCase):
    def setUp(self):
        _Sunucu.kayitlar = [
            {"type": "page", "url": "https://mail.example/box?token=abc", "title": "Gelen kutusu"},
            {"type": "page", "url": "https://haber.example/x#bolum", "title": "Haber"},
            {"type": "service_worker", "url": "https://mail.example/sw.js", "title": "sw"},
        ]
        self.sunucu = ThreadingHTTPServer(("127.0.0.1", 0), _Sunucu)
        self.enterContext(self.sunucu)
        threading.Thread(target=self.sunucu.serve_forever, daemon=True).start()
        self.addCleanup(self.sunucu.shutdown)
        self.uc = "http://127.0.0.1:%d" % self.sunucu.server_address[1]
        # Tanı defteri dosyaya yazmasın (test çıktısı temiz kalsın).
        self.enterContext(mock.patch.object(readonly, "_TARAMA", {"at": 0.0, "sayi": 0}))

    def test_sekmeler_listelenir_ve_jeton_atilir(self):
        sonuc = readonly.open_tabs(self.uc)
        self.assertEqual(sonuc["state"], "observed")
        self.assertEqual([t["url"] for t in sonuc["tabs"]],
                         ["https://mail.example/box", "https://haber.example/x"])
        self.assertEqual(sonuc["tabs"][0]["title"], "Gelen kutusu")

    def test_yabanci_adres_reddedilir(self):
        with self.assertRaises(readonly.ReadonlyBrowserError):
            readonly.open_tabs("http://example.com:9222")

    def test_yanit_yoksa_kullanilamaz_doner(self):
        sonuc = readonly.open_tabs("http://127.0.0.1:9", timeout=0.2)   # dinleyen yok
        self.assertEqual(sonuc, {"state": "unavailable", "reason": "cdp_yok"})

    def test_sekme_sayisi_onbelleklenir(self):
        # Rapor her sorulduğunda ağa çıkmasın: 20 sn içinde tekrar ölçülmez.
        cagri = []

        def sahte(*a, **k):
            cagri.append(1)
            return {"state": "observed", "tabs": [{"title": "a", "url": "https://a.example"}]}

        self.enterContext(mock.patch.object(readonly, "open_tabs", sahte))
        self.assertEqual(readonly.tabs_brief(now=100.0), 1)
        self.assertEqual(readonly.tabs_brief(now=110.0), 1)
        self.assertEqual(len(cagri), 1)
        self.assertEqual(readonly.tabs_brief(now=125.0), 1)
        self.assertEqual(len(cagri), 2)

    def test_gozlem_raporu_sekme_sayisini_yazar(self):
        self.enterContext(mock.patch.object(readonly, "tabs_brief", lambda *a, **k: 1))
        self.enterContext(mock.patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: {}))
        rapor = pc_autonomy_queue.observation_report({})
        self.assertIn("tarayıcıda 1 sekme", rapor)

    def test_tarayici_yoksa_rapor_susar(self):
        self.enterContext(mock.patch.object(readonly, "tabs_brief", lambda *a, **k: 0))
        self.enterContext(mock.patch.object(pc_autonomy_queue, "_inbox_and_calendar", lambda: {}))
        rapor = pc_autonomy_queue.observation_report({})
        self.assertNotIn("sekme", rapor)

class _Proxy(BaseHTTPRequestHandler):
    """Vekil sunucu taklidi: isteği kendisi yanıtlar, hedefe gitmez."""

    def do_GET(self):
        govde = json.dumps([{"type": "page", "url": "https://proxy.example/x",
                            "title": "proxy"}]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def log_message(self, *args):
        pass


class _Yonlendiren(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(302)
        self.send_header("Location", "http://192.0.2.1/json/list")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


class _Damlatan(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "100000")
        self.end_headers()
        try:
            for _ in range(100):
                self.wfile.write(b" " * 1000)
                self.wfile.flush()
                time.sleep(0.05)
        except OSError:
            return

    def log_message(self, *args):
        pass


class _DamlatanBaslik(BaseHTTPRequestHandler):
    def do_GET(self):
        self.wfile.write(b"HTTP/1.1 200 OK\r\n")
        self.wfile.flush()
        try:
            for _ in range(60):
                self.wfile.write(b"X-Dolu: 1\r\n")
                self.wfile.flush()
                time.sleep(0.05)
        except OSError:
            return

    def log_message(self, *args):
        pass


class Guvenlik(unittest.TestCase):
    def _sun(self, isleyici):
        sunucu = ThreadingHTTPServer(("127.0.0.1", 0), isleyici)
        self.enterContext(sunucu)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        self.addCleanup(sunucu.shutdown)
        return "http://127.0.0.1:%d" % sunucu.server_address[1]

    def test_ortam_vekili_kullanilmaz(self):
        # HTTP_PROXY ayarlıysa urlopen isteği vekile yollar: loopback denetimi
        # fiilen bağlanılan hedefi garanti etmezdi.
        vekil = self._sun(_Proxy)
        self.enterContext(mock.patch.dict("os.environ", {"HTTP_PROXY": vekil,
                                            "http_proxy": vekil}))
        sonuc = readonly.open_tabs("http://127.0.0.1:1", timeout=0.3)
        self.assertEqual(sonuc, {"state": "unavailable", "reason": "cdp_yok"})

    def test_yonlendirme_uzaga_cikamaz(self):
        kok = self._sun(_Yonlendiren)
        sonuc = readonly.open_tabs(kok, timeout=0.5)
        # `blocked`: denetim yönlendirmeyi reddetti. Eski davranışta urlopen
        # 302'yi izleyip uzak adrese gidiyordu (burada: unavailable/timeout).
        self.assertEqual(sonuc, {"state": "blocked", "reason": "cdp_reddedildi"})

    def test_damlatan_yanit_butceyi_asamaz(self):
        kok = self._sun(_Damlatan)
        basla = time.monotonic()
        sonuc = readonly.open_tabs(kok, timeout=0.4)
        gecen = time.monotonic() - basla
        self.assertEqual(sonuc.get("state"), "unavailable")
        self.assertLess(gecen, 2.5, f'bütçe aşıldı: {gecen:.2f} sn')

    def test_bozuk_durum_satiri_kullanilamaz_doner(self):
        # BadStatusLine OSError/ValueError değil; yakalanmazsa rapor arıza kaydı basar.
        self.enterContext(mock.patch.object(
            readonly, "_OPENER",
            mock.Mock(open=mock.Mock(side_effect=http.client.BadStatusLine("GARBAGE")))))
        sonuc = readonly.open_tabs("http://127.0.0.1:1", timeout=0.3)
        self.assertEqual(sonuc, {"state": "unavailable", "reason": "cdp_yok"})

    def test_yavas_baslik_da_butceyi_asamaz(self):
        # B1: yalnız gövde değil, başlık damlatması da toplam bütçeye tabi.
        kok = self._sun(_DamlatanBaslik)
        basla = time.monotonic()
        sonuc = readonly.open_tabs(kok, timeout=0.4)
        gecen = time.monotonic() - basla
        self.assertIn(sonuc.get("state"), {"unavailable"})
        self.assertLess(gecen, 2.5, f'başlık bütçeyi aştı: {gecen:.2f} sn')

    def test_kimlik_bilgili_adres_reddedilir(self):
        with self.assertRaises(readonly.ReadonlyBrowserError):
            readonly.cdp_endpoint("http://kullanici:parola@127.0.0.1:9222")
        with self.assertRaises(readonly.ReadonlyBrowserError):
            readonly.cdp_endpoint("http://[::1")

    def test_sekme_adresinden_kimlik_atilir(self):
        self.assertEqual(readonly._sade_url("https://kullanici:parola@ornek.example/x?jeton=1"),
                         "https://ornek.example/x")

if __name__ == '__main__':
    unittest.main()