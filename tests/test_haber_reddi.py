"""Haber reddi sistem arızası sayılmamalı (canlı günlük kirliliği, 28 Kasım)."""
from datetime import date
import unittest
from unittest.mock import patch

from modules import news_pipeline


def _sayfa(published):
    return {"url": "https://www.aa.com.tr/tr/haber/x", "title": "Yapay zeka yatırımı",
            "text": ("Türkiye yapay zeka ekosemi için yeni yatırım programı açıklandı. "
                     "Program üniversiteler ve teknoloji şirketleri arasında ortak projeleri destekleyecek."),
            "published": published}


class HaberReddi(unittest.TestCase):
    """Politika reddi (eski/gelecek tarih, konu dışı) ERROR üretmez; gerçek hata üretir."""

    SATIR = {"url": "https://www.aa.com.tr/tr/haber/x", "title": "Yapay zeka", "summary": "",
            "source": "Test", "category": "teknoloji", "verification": "discovery_only"}

    def _verify(self, published, okuyucu=None):
        okuyucu = okuyucu or (lambda _page: _sayfa(published))
        with patch.object(news_pipeline, "article_reader", side_effect=okuyucu), \
             patch.object(news_pipeline, "_record_failure") as kayit2:
            sonuc = news_pipeline.verify(dict(self.SATIR), request="yapay zeka",
                                         fetcher=lambda _url: b"page",
                                         today=date(2026, 10, 28), days=7)
        return sonuc, kayit2

    def test_eski_haber_hata_olarak_yazilmaz(self):
        sonuc, kayit = self._verify("2026-09-01")
        self.assertNotEqual(sonuc.get("verification"), "verified")
        self.assertIn("pencere", sonuc.get("reason", "").casefold())
        self.assertFalse(kayit.called)

    def test_gelecek_tarihli_haber_hata_olarak_yazilmaz(self):
        sonuc, kayit = self._verify("2027-01-01")
        self.assertNotEqual(sonuc.get("verification"), "verified")
        self.assertFalse(kayit.called)

    def test_gercek_okuma_hatasi_kaydedilir(self):
        def patlat(_page):
            raise RuntimeError("sayfa okunamadı")
        sonuc, kayit = self._verify("2026-10-27", okuyucu=patlat)
        self.assertNotEqual(sonuc.get("verification"), "verified")
        self.assertTrue(kayit.called)

    def test_red_sinifi_valueerror_uyumlu(self):
        self.assertTrue(issubclass(news_pipeline._Rejected, ValueError))


if __name__ == '__main__':
    unittest.main()
