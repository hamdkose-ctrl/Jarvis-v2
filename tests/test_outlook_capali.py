"""Outlook açık görünüp COM örneği yokken uyanıklık tikinde sessiz kalır (T98)."""
import unittest
from unittest.mock import patch

from modules import outlook

MK_E_UNAVAILABLE = -2147221021


class ComOrnegiYok(unittest.TestCase):
    def test_com_yoksa_bos_doner_ve_hata_kaydetmez(self):
        """"Outlook açık" görünse de COM örneği yoksa mail yok sayılır; ERROR yazılmaz."""
        with patch.object(outlook, "installed", return_value=True), \
             patch.object(outlook, "running", return_value=True), \
             patch("comtypes.client.GetActiveObject",
                   side_effect=OSError(MK_E_UNAVAILABLE, "Operation unavailable")), \
             patch.object(outlook, "_record_failure") as hata:
            self.assertEqual(outlook.unread_summary(), {})
        self.assertEqual(hata.call_args_list, [])

    def test_beklenmeyen_okuma_hatasi_yine_kaydedilir(self):
        """Gerçek COM/okuma arızası tanı kaydı üretmeye devam eder."""
        with patch.object(outlook, "installed", return_value=True), \
             patch.object(outlook, "running", return_value=True), \
             patch.object(outlook, "_ozet_oku", side_effect=RuntimeError("bozuk")), \
             patch.object(outlook, "_record_failure") as hata:
            self.assertEqual(outlook.unread_summary(), {})
        yerler = [c.args[0] for c in hata.call_args_list]
        self.assertIn("modules/outlook.py:_zaman_asimli:worker", yerler)
        self.assertIn("modules/outlook.py:unread_summary", yerler)


if __name__ == "__main__":
    unittest.main()
