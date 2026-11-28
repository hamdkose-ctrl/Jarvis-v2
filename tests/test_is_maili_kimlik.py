"""İş maili kimliği: aynı gönderen+konu ikinci mail yine duyurulsun."""
import hashlib
import unittest
from unittest.mock import patch

from modules import awareness_watch

STATE = {'work_mail_subject': 'Toplantı notları', 'work_mail_from': 'Furkan Ekici',
         'work_mail_unread': 2, 'hour': 14, 'quiet_start': 23, 'quiet_end': 7}


def _marker(state):
    items = awareness_watch.candidates(state, seen=set(), hour=14)
    return [i for i in items if i.get('kind') == 'workmail']


class IsMailiKimligi(unittest.TestCase):
    def test_ayni_gonderen_ayni_konu_farkli_kimlik_ikinci_kez_duyurulur(self):
        birinci = _marker({**STATE, 'work_mail_id': 'A1'})
        ikinci = _marker({**STATE, 'work_mail_id': 'A2'})
        self.assertEqual(len(birinci), 1)
        self.assertEqual(len(ikinci), 1)
        self.assertNotEqual(birinci[0]['key'], ikinci[0]['key'])

    def test_ayni_kimlik_tekrar_duyurulmaz(self):
        a = _marker({**STATE, 'work_mail_id': 'A1'})
        b = _marker({**STATE, 'work_mail_id': 'A1'})
        self.assertEqual(a[0]['key'], b[0]['key'])

    def test_kimlik_yoksa_eski_davranis(self):
        items = _marker(STATE)
        beklenen = hashlib.sha1('workmail:Furkan Ekici|Toplantı notları'.encode('utf-8')).hexdigest()[:12]
        self.assertEqual(items[0]['key'], beklenen)


class OzetteKimlik(unittest.TestCase):
    def test_entry_id_ozete_girer(self):
        from modules import outlook
        oge = type('Oge', (), {'SenderName': 'Furkan', 'Subject': 'RE: Toplantı', 'EntryID': 'E1'})()
        items = type('Items', (), {'Count': 1, 'Sort': lambda *a: None,
                                   'Restrict': lambda *a: items, 'Item': lambda *a: oge})()
        inbox = type('Inbox', (), {'Items': items})()
        with patch.object(outlook, 'installed', return_value=True), \
             patch.object(outlook, 'running', return_value=True), \
             patch.object(outlook, '_inbox', return_value=inbox):
            ozet = outlook.unread_summary()
        self.assertEqual(ozet['id'], 'E1')
        self.assertEqual(ozet['subject'], 'Toplantı')


if __name__ == '__main__':
    unittest.main()