"""Ses kapalıyken "konuşuldu" sayılmasın: `speaking_allowed` + `_announce`."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules import pc_autonomy_queue, voice_runtime


def _lane(speak):
    soylenen = []
    lane = SimpleNamespace(
        runtime=SimpleNamespace(flags={'speak': speak}, pc_profile=lambda: SimpleNamespace(
            slug='hamdi', data={'prefs': {'voice': 'tr_erkek', 'rate': 0}}), emit=lambda *a: None),
        say=lambda *a, **k: soylenen.append(a),
    )
    return lane, soylenen


class AnnounceDurumu(unittest.TestCase):
    def test_ses_kapaliyken_konusulabilir_false(self):
        lane, _ = _lane(False)
        with patch.object(voice_runtime, "active", return_value=lane):
            self.assertFalse(voice_runtime.speaking_allowed())

    def test_ses_acikken_konusulabilir_true(self):
        lane, _ = _lane(True)
        with patch.object(voice_runtime, "active", return_value=lane):
            self.assertTrue(voice_runtime.speaking_allowed())

    def test_sessizlikte_announce_ele_alindi_der_ama_konusmaz(self):
        lane, soylenen = _lane(False)
        with patch.object(voice_runtime, "active", return_value=lane):
            self.assertTrue(voice_runtime.announce_active("deneme"))
        self.assertEqual(soylenen, [])

    def test_sessizlikte_announce_bildirim_kaydetmez(self):
        with patch("config.load_settings", return_value={}), \
             patch.object(voice_runtime, "speaking_allowed", return_value=False):
            self.assertFalse(pc_autonomy_queue._announce("deneme"))


if __name__ == '__main__':
    unittest.main()
