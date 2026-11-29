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
        # Tanı çağrıları testte toplanır; üretim yolu gibi davranan sahte bir
        # defter kullanılır (gerçek defter dosyaya yazar).
        self.kayit = []
        self.enterContext(mock.patch.object(outlook, '_record_failure',
                                    lambda yer: self.kayit.append(yer)))
        # Tek uçuş durumu testler arasında taşınmaz.
        self.enterContext(mock.patch.object(outlook, '_UCUS',
                                    {"suruyor": False, "basladi": 0.0, "nesil": 0}))
        self.takil = threading.Event()
        self.addCleanup(self._oku_bitti)     # LIFO: önce bitmesini bekle,
        self.addCleanup(self.takil.set)      # sonra (önce) işçiyi bırak

    def _oku_bitti(self):
        # Askıdaki işçi test biterken hâlâ yaşıyorsa yorumlayıcı kapanışında
        # stderr'e yazmaya çalışıp gürültü çıkarıyordu; bitmesini bekle.
        son = time.monotonic() + 2.0
        while outlook._UCUS["suruyor"] and time.monotonic() < son:
            time.sleep(0.01)

    def test_yavas_okuma_zaman_asimina_ugrar(self):
        def yavas():
            self.takil.wait(5)
            return {'count': 1}

        self.enterContext(mock.patch.object(outlook, '_ozet_oku', yavas))
        self.enterContext(mock.patch.object(outlook, '_OKUMA_ZAMAN_ASIMI', 0.15))
        basla = time.monotonic()
        self.assertEqual(outlook.unread_summary(), {})
        gecen = time.monotonic() - basla
        self.assertLess(gecen, 2.0, 'zaman aşımı tik süresini kısaltmadı')
        self.assertTrue(any('timeout' in str(c) for c in self.kayit))

    def test_hizli_okuma_gecer(self):
        self.enterContext(mock.patch.object(outlook, '_ozet_oku', lambda: {'count': 2, 'id': 'x'}))
        self.assertEqual(outlook.unread_summary(), {'count': 2, 'id': 'x'})
        self.assertFalse(outlook._UCUS["suruyor"])

    def test_hata_yukari_iletilir_ve_kaydedilir(self):
        def patla():
            raise OSError('COM yok')

        self.enterContext(mock.patch.object(outlook, '_ozet_oku', patla))
        self.assertEqual(outlook.unread_summary(), {})
        self.assertTrue(any('worker' in str(c) for c in self.kayit))

    def test_takili_okuma_varken_ikincisi_baslatilmaz(self):
        # Takılı bir COM çağrısı varken her tik yeni bir iş parçacığı bırakırsa
        # takılma büyür; ikinci okuma hiç başlamamalı ve boş dönmeli.
        cagri = []

        def yavas():
            cagri.append(1)
            self.takil.wait(5)
            return {'count': 9}

        self.enterContext(mock.patch.object(outlook, '_ozet_oku', yavas))
        self.enterContext(mock.patch.object(outlook, '_OKUMA_ZAMAN_ASIMI', 0.5))
        self.assertEqual(outlook.unread_summary(), {})      # ilki zaman aşımına uğradı
        basla = time.monotonic()
        self.assertEqual(outlook.unread_summary(), {})      # ikincisi hiç başlamadı
        self.assertLess(time.monotonic() - basla, 0.25, 'ikinci çağrı beklemede kaldı')
        self.assertEqual(len(cagri), 1)
        self.assertTrue(any('busy' in str(c) for c in self.kayit))

    def test_bayat_okuma_yenisine_izin_verir(self):
        # Bütçenin üç katını aşan okuma bayat sayılır: aksi hâlde takılmış bir
        # Outlook okuma yolunu süreç sonuna kadar kapatırdı.
        cagri = []

        def yavas():
            cagri.append(1)
            self.takil.wait(5)
            return {'count': 9}

        self.enterContext(mock.patch.object(outlook, '_ozet_oku', yavas))
        self.enterContext(mock.patch.object(outlook, '_OKUMA_ZAMAN_ASIMI', 0.05))
        self.assertEqual(outlook.unread_summary(), {})
        time.sleep(0.3)            # 3 × 0.05 sn = 0.15 sn eşiği geçildi
        self.assertEqual(outlook.unread_summary(), {})
        self.assertEqual(len(cagri), 2)

    def test_is_parcacigi_baslamazsa_durum_geri_alinir(self):
        # `can't start new thread`: işçi hiç çalışmazsa bekleme durumu asılı
        # kalmamalı, yoksa okuma yolu süreç sonuna kadar kapanırdı.
        self.enterContext(mock.patch.object(outlook.threading, 'Thread',
                                            side_effect=RuntimeError('thread yok')))
        self.assertEqual(outlook.unread_summary(), {})     # çağıran yutar, tik sürer
        self.assertFalse(outlook._UCUS["suruyor"])
        self.assertTrue(any('unread_summary' in str(c) for c in self.kayit))

    def test_bayatlama_sinirli(self):
        # Her bayatlama takılı bir COM işçisi bırakır; sınırsız olmamalı.
        cagri = []

        def yavas():
            cagri.append(1)
            self.takil.wait(5)
            return {'count': 9}

        self.enterContext(mock.patch.object(outlook, '_ozet_oku', yavas))
        self.enterContext(mock.patch.object(outlook, '_OKUMA_ZAMAN_ASIMI', 0.05))
        for _ in range(outlook._AZAMI_NESIL):
            self.assertEqual(outlook.unread_summary(), {})
            time.sleep(0.2)          # bütçenin üç katı geçildi: bayat
        basla = time.monotonic()
        self.assertEqual(outlook.unread_summary(), {})
        self.assertLess(time.monotonic() - basla, 0.1, 'sınır aşıldıktan sonra beklendi')
        self.assertEqual(len(cagri), outlook._AZAMI_NESIL)
        self.assertTrue(any('busy' in str(c) for c in self.kayit))

    def test_okuma_bitince_durum_bosaltilir(self):
        self.enterContext(mock.patch.object(outlook, '_ozet_oku', lambda: {'count': 3}))
        self.assertEqual(outlook.unread_summary(), {'count': 3})
        self.assertEqual(outlook.unread_summary(), {'count': 3})
        self.assertFalse(outlook._UCUS["suruyor"])


if __name__ == '__main__':
    unittest.main()