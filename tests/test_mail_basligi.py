"""Mail bildirimi hangi mail olduğunu söylemeli (T51)."""
import unittest

from modules import awareness_watch, google_api


class MailBasligi(unittest.TestCase):
    def test_baslik_varsa_konu_soylenir(self):
        state = {"unread_mail": 68, "mail_head": "1a22", "mail_head_subject": "Güvenlik uyarısı",
                 "mail_head_from": "Google"}
        aday = awareness_watch.candidates(state, seen=set(), hour=12, quiet=(0, 0))[0]
        self.assertEqual(aday["kind"], "mail")
        self.assertIn("Güvenlik uyarısı", aday["text"])
        self.assertIn("Google", aday["text"])

    def test_baslik_yoksa_sayi_metni_korunur(self):
        state = {"unread_mail": 68, "mail_head": "1a22"}
        aday = awareness_watch.candidates(state, seen=set(), hour=12, quiet=(0, 0))[0]
        self.assertIn("68 okunmamış mail var", aday["text"])

    def test_ayni_mail_tekrar_soylenmez(self):
        state = {"unread_mail": 68, "mail_head": "1a22", "mail_head_subject": "Konu"}
        seen: set[str] = set()
        ilk = awareness_watch.candidates(state, seen=seen, hour=12, quiet=(0, 0))
        awareness_watch.mark_seen(ilk, seen)
        self.assertEqual(awareness_watch.candidates(state, seen=seen, hour=12, quiet=(0, 0)), [])

    def test_kisa_ad_epostayi_ayiklar(self):
        self.assertEqual(google_api._kisa_ad('"Ali Yılmaz" <ali@ornek.com>'), "Ali Yılmaz")
        self.assertEqual(google_api._kisa_ad("ali@ornek.com"), "ali@ornek.com")
        self.assertEqual(google_api._kisa_ad("<ali@ornek.com>"), "ali@ornek.com")


if __name__ == '__main__':
    unittest.main()
