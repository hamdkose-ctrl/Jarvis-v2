"""Startup failures and corrupt records use isolated files, no hardware/providers."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
import config
import launcher



class StartupRecordTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enterContext(patch.object(config, 'KEY_FILE', self.root/'legacy.txt'))

    def test_dependency_timeout_stops_without_repair_or_start(self):
        with patch.object(launcher.guard, 'recover') as recover, patch.object(launcher.guard, 'pending', return_value=None), patch.object(launcher.guard, 'current_python', return_value='python'), patch.object(launcher.subprocess, 'run', side_effect=subprocess.TimeoutExpired('imports', 30)) as run, patch.object(launcher.subprocess, 'call') as call:
            self.assertEqual(launcher.check_installation(self.root), 2)
            self.assertEqual(run.call_args.kwargs['timeout'], launcher.DEPENDENCY_TIMEOUT)
            recover.assert_called_once_with(self.root.resolve()); call.assert_not_called()

    def test_pending_candidate_is_not_repaired(self):
        with patch.object(launcher.guard, 'recover'), patch.object(launcher.guard, 'pending', return_value={'status':'awaiting_start'}), patch.object(launcher.subprocess, 'run') as run:
            self.assertEqual(launcher.check_installation(self.root), 0)
            run.assert_not_called()

    def test_unreadable_legacy_key_and_status_are_safe(self):
        with patch.dict(config.os.environ, {}, clear=True), patch.object(Path, 'read_text', side_effect=PermissionError('denied')):
            self.assertEqual(config.get_api_key(), '')
            self.assertFalse(config.legacy_key_protected())

    def test_bad_utf8_key_is_preserved(self):
        config.KEY_FILE.write_bytes(b'\xff\xfe')
        with patch.dict(config.os.environ, {}, clear=True):
            self.assertEqual(config.get_api_key(), '')
            self.assertFalse(config.legacy_key_protected())
        self.assertEqual(config.KEY_FILE.read_bytes(), b'\xff\xfe')

    def test_failed_legacy_migration_keeps_readable_key_and_file(self):
        config.KEY_FILE.write_text('test-legacy-value', encoding='utf-8')
        with patch.dict(config.os.environ, {}, clear=True), patch.object(config, '_privacy', return_value=Mock(unprotect=lambda value:value)), patch.object(config, 'save_api_key', side_effect=OSError('disk unavailable')):
            self.assertEqual(config.get_api_key(), 'test-legacy-value')
        self.assertEqual(config.KEY_FILE.read_text(), 'test-legacy-value')

    def test_config_import_survives_unreadable_legacy_file(self):
        original = Path.read_text
        def read(path, *args, **kwargs):
            if path.name == 'gemini_key.txt': raise PermissionError('denied')
            return original(path, *args, **kwargs)
        spec = importlib.util.spec_from_file_location('isolated_resilient_config', config.__file__)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(config.os.environ, {'JARVIS_DATA_DIR':str(self.root)}, clear=True), patch.object(Path, 'read_text', read):
            spec.loader.exec_module(module)
        self.assertEqual(module.API_KEY, '')
