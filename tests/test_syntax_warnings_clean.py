"""Depo Python kaynakları geçersiz kaçış dizisi (SyntaxWarning) taşımaz (T75)."""
import unittest
import warnings
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("modules", "scripts", "tests")


class SyntaxWarningsTests(unittest.TestCase):
    def test_no_invalid_escape_sequences(self):
        problems = []
        for base in SOURCES:
            for path in sorted((ROOT / base).rglob("*.py")):
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    try:
                        compile(path.read_text(encoding="utf-8"), str(path), "exec")
                    except SyntaxError as exc:
                        problems.append(f"{path.relative_to(ROOT).as_posix()}:{exc.lineno} {exc.msg}")
                        continue
                for warning in caught:
                    if issubclass(warning.category, SyntaxWarning):
                        problems.append(
                            f"{path.relative_to(ROOT).as_posix()}:{warning.lineno} {warning.message}")
        self.assertEqual(problems, [], "Geçersiz kaçış dizisi (ham dize kullan): " + "; ".join(problems))


if __name__ == "__main__":
    unittest.main()
