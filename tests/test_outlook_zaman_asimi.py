"""COM okuması zaman aşımına bağlı olsun: takılan Outlook uyanıklık tikini kilitlemesin."""
import threading
import time
import unittest
from unittest import mock

from modules import outlook


class ZamanAsimi(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(outlook.sys, 'platform', 'win32'))
        self.enterContext(mock.patch.object(outlook, 'installed', lambda: True))
        self.enterContext(mock.patch.object(outlook, 'running', lambda: True))
        # Tek uçuş kilidi testler arasında taşınmaz.
        self.enterContext(mock.patch.object(outlook, '_OKUMA_KILIDI', threading.Lock()))
        self.enterContext(mock.patch.object(outlook, "_record_failure", lambda *a: None))

    def _birak(self, olay):
        # Askıdaki okuma iş parçacığı test biterken hâlâ yaşıyorsa, yorumlayıcı
        # kapanışında stderr'e yazmaya çalışıp gürültü çıkarıyordu; bırakıp bekle.
        olay.set()
        for _ in range(200):
            if not any(t.name == "outlook-okuma" and t.is_alive()
                       for t in threading.enumerate()):
                return
            time.sleep(0.01)

    def test_yavas_okuma_zaman_asimina_ugrar(self):
        takil = threading.Event()
        self.addCleanup(self._birak, takil)

        def yavas():
            takil.wait(5)
            return {'count': 1}

        kayit = []
        self.enterContext(mock.patch.object(outlook, '_ozet_oku', yavas))
        self.enterContext(mock.patch.object(outlook, '_OKUMA_ZAMAN_ASIMI', 0.15))
        self.enterContext(mock.patch.object(outlook, '_record_failure', lambda yer: kayit.append(yer)))
        basla = time.monotonic()
        self.assertEqual(outlook.unread_summary(), {})
        gecen = time.monotonic() - basla
        self.assertLess(gecen, 2.0, 'zaman aşımı tik süresini kısaltmadı')
        self.assertTrue(any('timeout' in str(c) for c in kayit))

    def test_hizli_okuma_gecer(self):
        self.enterContext(mock.patch.object(outlook, '_ozet_oku', lambda: {'count': 2, 'id': 'x'}))
        self.assertEqual(outlook.unread_summary(), {'count': 2, 'id': 'x'})

    def test_hata_yukari_iletilir_ve_kaydedilir(self):
        def patla():
            raise OSError('COM yok')

        kayit = []
        self.enterContext(mock.patch.object(outlook, '_ozet_oku', patla))
        self.enterContext(mock.patch.object(outlook, '_record_failure', lambda yer: kayit.append(yer)))
        self.assertEqual(outlook.unread_summary(), {})
        self.assertTrue(any("unread_summary" in str(c) for c in kayit))

    def test_takili_okuma_varken_ikincisi_baslatilmaz(self):
        # Takılı bir COM çağrısı varken her tik yeni bir iş parçacığı bırakırsa
        # takılma büyür; ikinci okuma hiç başlamamalı ve boş dönmeli.
        takil = threading.Event()
        self.addCleanup(self._birak, takil)
        cagri = []

        def yavas():
            cagri.append(1)
            takil.wait(5)
            return {'count': 9}

        kayit = []
        self.enterContext(mock.patch.object(outlook, '_ozet_oku', yavas))
        self.enterContext(mock.patch.object(outlook, '_OKUMA_ZAMAN_ASIMI', 0.2))
        self.enterContext(mock.patch.object(outlook, '_record_failure', lambda yer: kayit.append(yer)))
        self.assertEqual(outlook.unread_summary(), {})      # ilki zaman aşımına uğradı
        self.assertEqual(outlook.unread_summary(), {})      # ikincisi hiç başlamadı
        self.assertEqual(len(cagri), 1)
        self.assertTrue(any('busy' in str(c) for c in kayit))

    def test_okuma_bitince_kilit_birakilir(self):
        self.enterContext(mock.patch.object(outlook, '_ozet_oku', lambda: {'count': 3}))
        self.assertEqual(outlook.unread_summary(), {'count': 3})
        self.assertEqual(outlook.unread_summary(), {'count': 3})
        self.assertFalse(outlook._OKUMA_KILIDI.locked())


if __name__ == '__main__':
    unittest.main()