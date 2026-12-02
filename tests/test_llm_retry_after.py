"""429 sonrası bekleme süresi: Retry-After başlığı HTTP-tarihi olarak da gelebilir."""
"""

Groq/OpenAI uyumlu sağlayıcılar `Retry-After` için iki biçim kullanır: saniye
("12") veya HTTP-tarihi ("Wed, 02 Dec 2026 15:00:05 GMT"). Yalnız float denenince
tarih biçimi sessizce 60 saniyelik varsayılana düşüyordu: sunucu 5 saniye dediyse de
5 dakika dediyse de aynı süre beklenirdi (T127).
"""
import unittest
import time as saat
from datetime import datetime, timezone
from unittest import mock

from modules import llm


class RetryAfterBaslikTests(unittest.TestCase):
    def test_saniye_bicimi_korunur(self):
        self.assertEqual(llm._limit_seconds(False, "45"), 45)
    
    def test_bozuk_deger_varsayilana_doner(self):
        self.assertEqual(llm._limit_seconds(False, "yarin"), 60)
        self.assertEqual(llm._limit_seconds(True, "yarin"), 3600)
    
    def test_http_tarihi_saniyeye_cevrilir(self):
        kayit = datetime(2026, 12, 2, 15, 0, 0, tzinfo=timezone.utc).timestamp()
        with mock.patch.object(saat, "time", return_value=kayit - 20):
            self.assertEqual(llm._limit_seconds(False, "Wed, 02 Dec 2026 15:00:00 GMT"), 20)
    
    def test_gecmis_tarih_sifir_dilimde_tabana_duser(self):
        kayit = datetime(2026, 12, 2, 15, 0, 0, tzinfo=timezone.utc).timestamp()
        with mock.patch.object(saat, "time", return_value=kayit + 30):
            self.assertEqual(llm._limit_seconds(False, "Wed, 02 Dec 2026 15:00:00 GMT"), 5)

    def test_sifir_saniye_varsayilana_doner(self):
        self.assertEqual(llm._limit_seconds(False, "0"), 5)
    
    def test_cok_uzak_tarih_ust_sinirla_kirpilir(self):
        kayit = datetime(2026, 12, 2, 15, 0, 0, tzinfo=timezone.utc).timestamp()
        with mock.patch.object(saat, "time", return_value=kayit - 99999):
            self.assertEqual(llm._limit_seconds(False, "Wed, 02 Dec 2026 15:00:00 GMT"), 3600)


if __name__ == "__main__":
    unittest.main()
