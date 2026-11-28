"""İş maili uyanıklığa bağlı; Outlook kapalıysa sessiz ve onu açmıyor (T52)."""
import unittest
from unittest.mock import patch

from modules import awareness_watch, outlook, pc_autonomy_queue


class IsMaili(unittest.TestCase):
    def setUp(self):
        pc_autonomy_queue._SEEN.clear()

    def test_ozet_konu_ve_gonderen_doner(self):
        with patch.object(outlook, "installed", return_value=True), \
             patch.object(outlook, "running", return_value=True), \
             patch.object(outlook, "_inbox") as kutu:
            oge = unittest.mock.MagicMock()
            oge.Count = 3
            oge.Item.return_value.SenderName = "Ali Yılmaz"
            oge.Item.return_value.Subject = "RE: Toplantı saati"
            kutu.return_value.Items.Restrict.return_value = oge
            ozet = outlook.unread_summary()
        self.assertEqual(ozet["count"], 3)
        self.assertEqual(ozet["sender"], "Ali Yılmaz")
        self.assertEqual(ozet["subject"], "Toplantı saati")

    def test_outlook_kapaliysa_acmaz_ve_bos_doner(self):
        with patch.object(outlook, "installed", return_value=True), \
             patch.object(outlook, "running", return_value=False), \
             patch.object(outlook, "_launch") as ac, \
             patch.object(outlook, "_inbox") as kutu:
            self.assertEqual(outlook.unread_summary(), {})
        self.assertFalse(ac.called)
        self.assertFalse(kutu.called)

    def test_uyaniklik_is_mailini_bildirir_ve_tekrarlamaz(self):
        state = {"work_mail_unread": 3, "work_mail_from": "Ali", "work_mail_subject": "Toplantı"}
        seen: set[str] = set()
        ilk = awareness_watch.candidates(state, seen=seen, hour=12, quiet=(0, 0))
        self.assertEqual([i["kind"] for i in ilk], ["workmail"])
        self.assertIn("Ali", ilk[0]["text"])
        self.assertIn("Toplantı", ilk[0]["text"])
        awareness_watch.mark_seen(ilk, seen)
        self.assertEqual(awareness_watch.candidates(state, seen=seen, hour=12, quiet=(0, 0)), [])

    def test_durum_is_maili_alanlarini_doldurur(self):
        with patch("modules.outlook.unread_summary",
                   return_value={"count": 2, "sender": "Veli", "subject": "Rapor"}), \
             patch("modules.google_api.connected", return_value=False):
            state = pc_autonomy_queue._inbox_and_calendar()
        self.assertEqual(state.get("work_mail_subject"), "Rapor")
        self.assertEqual(state.get("work_mail_unread"), 2)


if __name__ == '__main__':
    unittest.main()
