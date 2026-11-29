"""Mail kimliği ile sayaç aynı kapsamı (INBOX) kullansın."""
import unittest
from unittest.mock import patch

from modules import google_api


class SahteListe:
    def __init__(self, kayit, sonuc):
        self.kayit = kayit
        self.sonuc = sonuc

    def list(self, **kw):
        self.kayit.append(kw)
        return self

    def get(self, **kw):
        return self

    def execute(self):
        return self.sonuc


class SahteServis:
    def __init__(self, kayit, sonuc):
        self.liste = SahteListe(kayit, sonuc)
        self._users = self

    def users(self):
        return self

    def messages(self):
        return self.liste


class KimlikKapsami(unittest.TestCase):
    def test_kimlik_sorgusu_inbox_kapsaminda(self):
        kayit = []
        with patch.object(google_api, "_service",
                          lambda *a, **k: SahteServis(kayit, {"messages": [{"id": "m1"}]})):
            kimlik = google_api.unread_head()
        self.assertEqual(kimlik, "m1")
        self.assertEqual(kayit[0]["q"], "is:unread in:inbox")

    def test_mesaj_yoksa_none(self):
        with patch.object(google_api, "_service",
                          lambda *a, **k: SahteServis([], {})):
            self.assertIsNone(google_api.unread_head())


if __name__ == '__main__':
    unittest.main()
