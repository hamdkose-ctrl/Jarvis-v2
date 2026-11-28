"""Açılışta Outlook bir kez açılır, tikte tekrar denenmez (T54)."""
import unittest
from unittest.mock import patch

from modules import outlook, pc_autonomy_queue


class IsMailiAcilis(unittest.TestCase):
    def test_kapaliysa_bir_kez_acar(self):
        with patch.object(outlook, "installed", return_value=True), \
             patch.object(outlook, "running", side_effect=[False, True]), \
             patch.object(outlook, "_launch") as ac:
            self.assertTrue(outlook.ensure_open())
        self.assertEqual(ac.call_count, 1)

    def test_aciksa_acmaz(self):
        with patch.object(outlook, "installed", return_value=True), \
             patch.object(outlook, "running", return_value=True), \
             patch.object(outlook, "_launch") as ac:
            self.assertTrue(outlook.ensure_open())
        self.assertFalse(ac.called)

    def test_kurulu_degilse_acmaz(self):
        with patch.object(outlook, "installed", return_value=False), \
             patch.object(outlook, "_launch") as ac:
            self.assertFalse(outlook.ensure_open())
        self.assertFalse(ac.called)

    def test_startup_prepare_ayar_kapaliysa_dokunmaz(self):
        with patch("config.load_settings", return_value={"outlook_autostart": False}), \
             patch.object(outlook, "ensure_open") as eo:
            self.assertEqual(pc_autonomy_queue.startup_prepare()["outlook"], "ayar_kapali")
        self.assertFalse(eo.called)

    def test_startup_prepare_acar_ve_raporlar(self):
        with patch("config.load_settings", return_value={}), \
             patch.object(outlook, "ensure_open", return_value=True):
            self.assertEqual(pc_autonomy_queue.startup_prepare()["outlook"], "acik")


if __name__ == '__main__':
    unittest.main()
