"""`unread_head_info`: liste hatası sessizce None, ERROR üretmez."""
import unittest
from unittest.mock import patch

from modules import google_api


class BaslikBilgisi(unittest.TestCase):
    def test_liste_hatasi_none_ve_tek_kayit(self):
        # Geniş yakalama tanılama yazmak zorunda (mimari kural); gürültüyü
        # `diagnostics.record_failure` hız sınırı keser, çağıran değil.
        with patch.object(google_api, 'unread_head', side_effect=RuntimeError('HttpError 503')), \
             patch.object(google_api, '_record_failure') as kayit:
            self.assertIsNone(google_api.unread_head_info())
        kayit.assert_called_once()

    def test_kimlik_yoksa_none(self):
        with patch.object(google_api, 'unread_head', return_value=None):
            self.assertIsNone(google_api.unread_head_info())

    def test_get_hatasi_none_ve_hata_kaydi_var(self):
        svc = type('Svc', (), {'users': lambda *a: type('U', (), {
            'messages': lambda *a: type('M', (), {'get': lambda *a, **k: type('G', (), {
                'execute': lambda *a: (_ for _ in ()).throw(RuntimeError('HttpError 500'))})()})()})()})()
        with patch.object(google_api, 'unread_head', return_value='X1'), \
             patch.object(google_api, '_service', return_value=svc), \
             patch.object(google_api, '_record_failure') as kayit:
            self.assertIsNone(google_api.unread_head_info())
        kayit.assert_called_once()


if __name__ == '__main__':
    unittest.main()
