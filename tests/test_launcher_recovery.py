import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import launcher


class LauncherRecoveryTests(unittest.TestCase):
    """Uygulama beklenmedik kodla çıkarsa launcher onu ayağa kaldırmalı (T97)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / 'project'
        self.project.mkdir()
        (self.project / 'gui.py').write_text('pass', encoding='utf-8')
        self.data = Path(self.tmp.name) / 'data'
        self.data.mkdir()
        env = patch.dict(os.environ, {'JARVIS_DATA_DIR': str(self.data)})
        env.start()
        self.addCleanup(env.stop)
        for name, value in (('recover', None), ('pending', None),
                            ('current_python', 'python')):
            patcher = patch.object(launcher.guard, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _run(self, codes):
        calls = []

        def fake(cmd, cwd=None):
            calls.append((cmd, cwd))
            return codes[min(len(calls), len(codes)) - 1]

        with patch.object(launcher.subprocess, 'call', side_effect=fake), \
                patch.object(launcher.time, 'sleep') as sleep:
            code = launcher.supervise(self.project, 'python')
        return code, calls, sleep

    def test_crash_is_restarted_and_logged(self):
        code, calls, sleep = self._run([1, 0])
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 2)
        self.assertEqual(sleep.call_count, 1)
        log = (self.data / 'jarvis.log').read_text(encoding='utf-8')
        self.assertRegex(log, r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} INFO Jarvis çıktı \(kod=1,.+deneme=1/4\)')

    def test_graceful_quit_is_not_restarted(self):
        code, calls, sleep = self._run([0])
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        sleep.assert_not_called()

    def test_updated_candidate_crash_is_logged_and_restarted(self):
        """Onaylanan yeni sürüm de çökerse çıkışı loglanır ve kurtarma sürer (T99)."""
        item = {'status': 'awaiting_start', 'id': 'guncelleme-1'}
        child = Mock()
        child.poll.return_value = None
        child.wait.return_value = 1
        with patch.object(launcher.guard, 'pending', return_value=item), \
                patch.object(launcher.guard, 'confirm') as onay, \
                patch.object(launcher, '_markers_ready', return_value=True), \
                patch.object(launcher.subprocess, 'Popen', return_value=child), \
                patch.object(launcher.subprocess, 'call', return_value=0) as cagri, \
                patch.object(launcher.time, 'sleep'):
            kod = launcher.supervise(self.project, 'python', timeout=5, stable=0)
        self.assertEqual(kod, 0)
        self.assertTrue(onay.called)
        self.assertEqual(cagri.call_count, 1)
        log = (self.data / 'jarvis.log').read_text(encoding='utf-8')
        self.assertIn('Güncellenmiş Jarvis çıktı (kod=1)', log)

    def test_restart_limit_is_bounded(self):
        code, calls, _ = self._run([1, 1, 1, 1])
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), launcher.RESTART_LIMIT + 1)
        self.assertIsNotNone(calls[0][1])
        log = (self.data / 'jarvis.log').read_text(encoding='utf-8')
        self.assertIn('otomatik kurtarma durduruldu', log)


if __name__ == '__main__':
    unittest.main()
