"""T108/T109: sıcak Edge bağlantısının durumu tek INFO satırıyla, yalnız değişince.

T107 süre aşımını sessizleştirdi; canlıda "gerçekten kuruldu mu" ölçülemiyordu. Bekçi her
4 saniyede denediği için her denemeyi yazmak satır yağmuru olurdu; bu yüzden yalnız durum
değişince yazılır ve arıza sayacı (`_record_failure`) şişmez.
"""
import unittest
from unittest import mock

from modules import voice_edge_warm as warm


class PrewarmVisibilityTest(unittest.TestCase):

    def setUp(self):
        warm._LAST_WARM = None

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

    def test_ayni_durum_tekrar_yazilmaz(self):
        with mock.patch.object(warm._WARM, "warm", return_value=False):
            with mock.patch.object(warm._log, "info") as info:
                warm.prewarm()
                warm.prewarm()
                warm._log_warm_state(False)
        info.assert_called_once()

    def test_durum_degisince_yeniden_yazilir(self):
        with mock.patch.object(warm._WARM, "warm", side_effect=[False, True]):
            with mock.patch.object(warm._log, "info") as info:
                warm.prewarm()
                warm.prewarm()
        self.assertEqual(info.call_count, 2)


if __name__ == "__main__":
    unittest.main()
