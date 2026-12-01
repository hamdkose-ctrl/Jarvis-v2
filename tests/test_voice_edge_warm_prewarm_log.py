"""T108: sıcak Edge bağlantısının sonucu tek INFO satırıyla görünür.

T107 süre aşımını sessizleştirdi; canlıda "gerçekten kuruldu mu" ölçülemiyordu. Artık
`prewarm()` sonucu ERROR değil INFO olarak yazılır (arıza sayacı şişmez, ölçüm kalır).
"""
import unittest
from unittest import mock

from modules import voice_edge_warm as warm


class PrewarmVisibilityTest(unittest.TestCase):

    def test_basari_info_olarak_yazilir(self):
        with mock.patch.object(warm._WARM, "warm", return_value=True):
            with self.assertLogs("jarvis", level="INFO") as logs:
                self.assertTrue(warm.prewarm())
        self.assertIn("hazir", logs.output[0])

    def test_basarisizlik_info_ve_false(self):
        with mock.patch.object(warm._WARM, "warm", return_value=False):
            with mock.patch.object(warm, "_record_failure") as record:
                with self.assertLogs("jarvis", level="INFO") as logs:
                    self.assertFalse(warm.prewarm())
        self.assertIn("kurulamadi", logs.output[0])
        record.assert_not_called()


if __name__ == "__main__":
    unittest.main()
