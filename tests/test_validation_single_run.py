"""Release-suite exclusion across processes and exact-source PASS caching."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from modules import validation_lock


class SingleRunTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.root = Path(self._folder.name) / "jarvis-data"
        self.root.mkdir()
        self.home = Path(self._folder.name) / "profile"
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch.dict(os.environ, {"JARVIS_DATA_DIR": str(self.root)}))

    def test_second_caller_gets_no_verdict_instead_of_a_race(self):
        with validation_lock.only_one_run() as owned:
            self.assertTrue(owned)
            with validation_lock.only_one_run() as also_owned:
                self.assertFalse(also_owned)

    def test_released_claim_lets_the_next_caller_run(self):
        with validation_lock.only_one_run() as owned:
            self.assertTrue(owned)
        with validation_lock.only_one_run() as owned:
            self.assertTrue(owned)

    def _child_claim(self):
        code = """
import os
import sys
from pathlib import Path
from unittest.mock import patch
from modules import validation_lock

with patch.object(Path, 'home', return_value=Path(sys.argv[1])):
    with validation_lock.only_one_run() as owned:
        os._exit(0 if owned else 3)
"""
        return subprocess.run(
            [sys.executable, "-c", code, str(self.home)],
            cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "JARVIS_DATA_DIR": str(self.root.parent / "other-data")},
            capture_output=True, text=True, timeout=15,
        )

    def test_separate_data_roots_use_the_same_os_claim(self):
        with validation_lock.only_one_run() as owned:
            self.assertTrue(owned)
            child = self._child_claim()
            self.assertEqual(child.returncode, 3, child.stderr)

    def test_process_exit_releases_its_claim(self):
        child = self._child_claim()
        self.assertEqual(child.returncode, 0, child.stderr)
        with validation_lock.only_one_run() as owned:
            self.assertTrue(owned)

    def test_only_a_pass_is_remembered(self):
        key = "a" * 64
        validation_lock.remember_verdict(key, False, "kırmızı")
        self.assertIsNone(validation_lock.cached_verdict(key))
        validation_lock.remember_verdict(key, True, "yeşil")
        self.assertIn("yeşil", validation_lock.cached_verdict(key) or "")

    def test_tree_digest_changes_with_any_source_byte(self):
        project = Path(self._folder.name) / "project"
        (project / "modules").mkdir(parents=True)
        source = project / "modules" / "x.py"
        source.write_text("A = 1\n", encoding="utf-8")
        before = validation_lock.tree_digest(project, "python")
        source.write_text("A = 2\n", encoding="utf-8")
        self.assertNotEqual(before, validation_lock.tree_digest(project, "python"))

    def test_tree_digest_binds_the_interpreter(self):
        project = Path(self._folder.name) / "project"
        project.mkdir()
        (project / "x.py").write_text("A = 1\n", encoding="utf-8")
        self.assertNotEqual(validation_lock.tree_digest(project, "py-a"),
                            validation_lock.tree_digest(project, "py-b"))


class CachedSuiteTests(unittest.TestCase):
    """The suite itself must honour the cache and never invent a verdict."""

    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.root = Path(self._folder.name) / "jarvis-data"
        self.root.mkdir()
        patcher = patch.dict(os.environ, {"JARVIS_DATA_DIR": str(self.root)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_remembered_pass_skips_the_identical_exam(self):
        from modules import validation
        project = Path(self._folder.name) / "project"
        (project / "tests").mkdir(parents=True)
        (project / "tests" / "x.py").write_text("A = 1\n", encoding="utf-8")
        key = validation_lock.tree_digest(project, str(sys_executable()))
        validation_lock.remember_verdict(key, True, "önceki yeşil koşum")
        ok, log = validation.run_checks(project)
        self.assertTrue(ok)
        self.assertIn("önceki yeşil koşum", log)
        self.assertIn("sınav tekrarlanmadı", log)

    def test_successful_validation_records_the_tree_verdict(self):
        from modules import validation

        key = "b" * 64
        finished = SimpleNamespace(returncode=0, stdout="Ran 1 test", stderr="")
        commands = [("Python testleri", ["python", "-m", "unittest"])]
        with patch.object(validation.subprocess, "run", return_value=finished):
            ok, _ = validation._run_commands(self.root, commands, "python", [], key, False)
        self.assertTrue(ok)
        self.assertIn("Ran 1 test", validation_lock.cached_verdict(key) or "")

    def test_busy_machine_reports_no_verdict_not_a_failure(self):
        from modules import validation
        project = Path(self._folder.name) / "project"
        (project / "tests").mkdir(parents=True)
        for name in list(validation.JS_GROUPS):
            (project / "tests" / (name + ".js")).write_text("//\n", encoding="utf-8")
        for name in list(validation.SMOKE_GROUPS):
            (project / "tests" / (name + ".py")).write_text("\n", encoding="utf-8")
        (project / "webui").mkdir()
        from contextlib import contextmanager

        @contextmanager
        def busy(**kwargs):
            yield False

        with patch.object(validation_lock, "only_one_run", busy):
            ok, log = validation.run_checks(project)
        self.assertFalse(ok)
        self.assertIn("INCONCLUSIVE", log)


def sys_executable():
    import sys
    return str(sys.executable)


if __name__ == "__main__":
    unittest.main()
