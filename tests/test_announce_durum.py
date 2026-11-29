"""`announce_active` gerçeği söylesin: ses kapalıysa konuşulmuş sayılmaz."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules import voice_runtime


def _lane(speak):
    soylenen = []
    lane = SimpleNamespace(
        runtime=SimpleNamespace(flags={'speak': speak}, pc_profile=lambda: SimpleNamespace(
            slug='hamdi', data={'prefs': {'voice': 'tr_erkek', 'rate': 0}}), emit=lambda *a: None),
        say=lambda *a, **k: soylenen.append(a),
    )
    return lane, soylenen


class AnnounceDurumu(unittest.TestCase):
    def test_ses_kapaliyken_false_ve_konusma_yok(self):
        lane, soylenen = _lane(False)
        with patch.object(voice_runtime, "active", return_value=lane):
            self.assertFalse(voice_runtime.announce_active("deneme"))
        self.assertEqual(soylenen, [])

    def test_ses_acikken_true_ve_konusma_var(self):
        lane, soylenen = _lane(True)
        with patch.object(voice_runtime, "active", return_value=lane):
            self.assertTrue(voice_runtime.announce_active("deneme"))
        self.assertEqual(len(soylenen), 1)


if __name__ == '__main__':
    unittest.main()
