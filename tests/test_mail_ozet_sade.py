"""T102: mail cevabı soruya göre ve düzenli olsun — sayı tek satır, liste en çok 3 satır.

Canlı bulgu (1 Aralık 2026): "kaç mail var?" sorusuna cevap 57 sayısı + 5 ham mail
başlığı döküyordu (500+ karakter, GitHub bildirim karmaşası). Kullanıcı yalnız sayıyı
istedi; liste ancak açıkça istenirse ve gruplanmış olarak gelmeli.
"""
import unittest
from unittest import mock

from modules import mail_brief


class _Cagri:
    def __init__(self, veri):
        self.veri = veri

    def execute(self):
        return self.veri


class _Etiket:
    def __init__(self, sayi):
        self.sayi = sayi

    def get(self, **kwargs):
        return _Cagri({"messagesUnread": self.sayi})


class _Mesajlar:
    def __init__(self, kayitlar):
        self.kayitlar = kayitlar

    def list(self, **kwargs):
        return _Cagri({"messages": [{"id": str(i)} for i in range(len(self.kayitlar))]})

    def get(self, userId, id, format, metadataHeaders):
        gonderen, konu = self.kayitlar[int(id)]
        return _Cagri({"payload": {"headers": [
            {"name": "From", "value": gonderen},
            {"name": "Subject", "value": konu}]}})


class _Kullanicilar:
    def __init__(self, sayi, kayitlar):
        self._etiket = _Etiket(sayi)
        self._mesajlar = _Mesajlar(kayitlar)

    def labels(self):
        return self._etiket

    def messages(self):
        return self._mesajlar


class _Servis:
    def __init__(self, sayi, kayitlar):
        self._kullanicilar = _Kullanicilar(sayi, kayitlar)

    def users(self):
        return self._kullanicilar


BILDIRIM = ("[hamdkose-ctrl/Jarvis-v2] PR run failed: Windows testleri - T101: "
            "beklenen pencere one alma reddi ERROR yazmasin (fa9d7e5)")
KAYITLAR = [("hamdkose-ctrl <x@example.com>", BILDIRIM)] * 4 + [
    ("Atomm", "Atomm's Four-Hour Creative Rush!"),
    ("Biri", "Toplantı notu https://example.com/uzun/adres"),
]


class MailOzetTest(unittest.TestCase):

    def setUp(self):
        from modules import google_api
        self.google = google_api
        self.servis = _Servis(57, KAYITLAR)
        self.yama = mock.patch.multiple(
            google_api, _ready=lambda: None, _service=lambda *a, **k: self.servis)
        self.yama.start()
        self.addCleanup(self.yama.stop)

    def test_sayi_sorusu_tek_satir(self):
        cevap = self.google.unread_count_text()
        self.assertEqual(cevap, "57 okunmamış e-postan var.")

    def test_liste_en_cok_uc_satir_ve_gruplu(self):
        cevap = self.google.unread_mail()
        satirlar = cevap.splitlines()
        self.assertEqual(len(satirlar), 4, cevap)   # başlık + en çok 3 satır
        self.assertEqual(satirlar[0], "57 okunmamış e-postan var:")
        self.assertEqual(cevap.count("hamdkose-ctrl:"), 1)
        self.assertIn("(+3)", cevap)

    def test_ham_metin_yok(self):
        cevap = self.google.unread_mail()
        self.assertNotIn("https://", cevap)
        self.assertNotIn("fa9d7e5", cevap)
        self.assertNotIn("[hamdkose-ctrl/Jarvis-v2]", cevap)

    def test_sifir_mail(self):
        self.google._service = lambda *a, **k: _Servis(0, [])
        self.assertEqual(self.google.unread_mail(), "Okunmamış e-postan yok.")
        self.assertEqual(self.google.unread_count_text(), "Okunmamış e-postan yok.")

    def test_konu_temizligi(self):
        self.assertEqual(mail_brief.kisa_konu("[depo] Merhaba (abc1234)"), "Merhaba")
        self.assertEqual(mail_brief.kisa_konu("Bak https://x.y/z"), "Bak bağlantı")
        self.assertEqual(len(mail_brief.kisa_konu("a" * 90)), 61)


class MailYonlendirmeTest(unittest.TestCase):

    def test_count_kaynagi_sayiyi_dondurur(self):
        from modules import engine_tools, google_api
        with mock.patch.object(google_api, "unread_count_text",
                               return_value="57 okunmamış e-postan var."):
            self.assertEqual(engine_tools.mail_read_typed(None, "count"),
                             "57 okunmamış e-postan var.")

    def test_sozlesme_count_kaynagini_kabul_eder(self):
        from modules import brain_core_map
        self.assertEqual(brain_core_map._mail_read_args({"source": "count"}),
                         {"source": "count"})




class _Oge:
    def __init__(self, gonderen, konu):
        self.SenderName = gonderen
        self.Subject = konu


class _Ogeler:
    def __init__(self, ogeler):
        self._ogeler = ogeler
        self.Count = len(ogeler)

    def Restrict(self, sorgu):
        return self

    def Sort(self, alan, azalan):
        return None

    def Item(self, i):
        return self._ogeler[i - 1]


class _GelenKutusu:
    def __init__(self, ogeler):
        self.Items = _Ogeler(ogeler)


class OutlookOzetTest(unittest.TestCase):

    def test_is_maili_gruplu_ve_kisa(self):
        from modules import outlook
        ogeler = [_Oge("hamdkose-ctrl", "PR run failed: Windows testleri (abc1234)")] * 4 + [
            _Oge("Atomm", "Four-Hour Creative Rush!")]
        with mock.patch.object(outlook, "installed", lambda: True), \
             mock.patch.object(outlook, "running", lambda: True), \
             mock.patch.object(outlook, "_inbox", lambda: _GelenKutusu(ogeler)):
            cevap = outlook.unread_mail()
        satirlar = cevap.splitlines()
        self.assertEqual(satirlar[0], "5 okunmamış iş mailin var:")
        self.assertEqual(len(satirlar), 3)
        self.assertIn("hamdkose-ctrl: PR run failed: Windows testleri (+3)", cevap)
if __name__ == "__main__":
    unittest.main()
