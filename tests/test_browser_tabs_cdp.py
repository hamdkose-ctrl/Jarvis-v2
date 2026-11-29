"""Açık tarayıcı sekmeleri salt okunur listelenir; adres jetonları dışarı çıkmaz."""
import json
import threading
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


if __name__ == '__main__':
    unittest.main()