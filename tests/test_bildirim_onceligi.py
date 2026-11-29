"""Kota sırası: zaman-kritik takvim uyarısı mailin arkasında kalmasın."""
import unittest

from modules import awareness_watch


def _adaylar(state):
    return awareness_watch.candidates(state, seen=set(), hour=12, quiet=(0, 0))


class Oncelik(unittest.TestCase):
    def test_mail_ve_yakin_toplanti_ayni_tikte_takvim_once(self):
        adaylar = _adaylar({'unread_mail': 3, 'mail_head': 'M1', 'mail_head_subject': 'Fatura',
                            'next_event_minutes': 5, 'next_event_id': 'E1'})
        self.assertEqual(adaylar[0]['kind'], 'calendar')
        self.assertIn('5 dakika', adaylar[0]['text'])

    def test_is_maili_mailin_onunde(self):
        adaylar = _adaylar({'unread_mail': 2, 'mail_head': 'M1',
                            'work_mail_subject': 'Rapor', 'work_mail_from': 'Furkan'})
        self.assertEqual(adaylar[0]['kind'], 'workmail')

    def test_tek_aday_varsa_degismez(self):
        adaylar = _adaylar({'unread_mail': 2, 'mail_head': 'M1'})
        self.assertEqual([a['kind'] for a in adaylar], ['mail'])


if __name__ == '__main__':
    unittest.main()
