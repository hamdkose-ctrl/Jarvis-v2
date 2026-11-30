"""Geçici DATA_DIR açan test sınıfları log tutucusunu kapatmalı (T86).

EngineContext kök logger'a `DATA_DIR/jarvis.log` tutucusu takar ve kapatmaz.
Testte DATA_DIR geçici klasör olduğu için tutucu açık kalırsa Windows klasörü
silemez: `PermissionError: [WinError 32] ...\\jarvis.log`. Bu dosya, aynı
deseni kullanan sınıfların temizliğini tek yerden doğrular.
"""
import logging
import unittest
from pathlib import Path


class TempLogCleanupTests(unittest.TestCase):
    def assert_releases_temp_log(self, case):
        root = logging.getLogger()
        before = list(root.handlers)
        try:
            root.handlers[:] = []
            case.setUp()
            added = [h for h in root.handlers if h not in before]
            self.assertEqual(len(added), 1, 'EngineContext tek log tutucusu açmalı')
            log_path = Path(str(getattr(added[0], 'baseFilename', '')))
            case.doCleanups()
            self.assertFalse(log_path.exists(), 'geçici log dosyası silinebilmeliydi')
        finally:
            root.handlers[:] = before

    def test_b4d_research_releases_temp_log(self):
        from test_brain_b4d_research import ResearchEndToEndTests
        self.assert_releases_temp_log(ResearchEndToEndTests('runTest'))

    def test_notes_final_authority_releases_temp_log(self):
        from test_brain_notes_final_authority import NotesFinalAuthorityTests
        self.assert_releases_temp_log(NotesFinalAuthorityTests('runTest'))


if __name__ == '__main__':
    unittest.main()
