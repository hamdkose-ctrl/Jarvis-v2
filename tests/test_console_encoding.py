"""Konsol kodlaması: yönlendirilmiş Windows stdout'u cp1254 iken emoji print() turu düşürmemeli.

Canlı bulgu (30 Kasım 2026 22:06): Jarvis arayüzünde cevabın ortasında
"'charmap' codec can't encode character '\U0001f4a4' in position 0" hatası göründü;
launcher alt süreci DEVNULL'a yazdığı için stdout cp1254 ile açılıyor ve model/araç
metni emoji taşıdığında `print()` `UnicodeEncodeError` atıyordu.
"""
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import console_encoding

ROOT = Path(__file__).resolve().parents[1]


class ConsoleEncodingTests(unittest.TestCase):
    def _stream(self, encoding="cp1254"):
        buffer = io.BytesIO()
        return buffer, io.TextIOWrapper(buffer, encoding=encoding)

    def test_redirected_cp1254_stream_cannot_write_an_emoji_before_enable(self):
        _buffer, stream = self._stream()
        with self.assertRaises(UnicodeEncodeError):
            stream.write("\U0001f4a4 uyari")

    def test_enable_makes_the_same_stream_write_emoji_as_utf8(self):
        buffer, stream = self._stream()
        with patch.object(sys, "stdout", stream), patch.object(sys, "stderr", stream):
            changed = console_encoding.enable()
        self.assertEqual(["stdout", "stderr"], changed)
        stream.write("\U0001f4a4 uyari")
        stream.flush()
        self.assertIn("\U0001f4a4 uyari", buffer.getvalue().decode("utf-8"))
        stream.detach()

    def test_streams_without_reconfigure_are_skipped_silently(self):
        plain = io.StringIO()
        with patch.object(sys, "stdout", plain), patch.object(sys, "stderr", plain):
            self.assertEqual([], console_encoding.enable())
        self.assertTrue(plain.getvalue() == "")

    def _child(self, code):
        import os
        import subprocess
        env = dict(os.environ, PYTHONIOENCODING="cp1254", PYTHONPATH=str(ROOT))
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                              capture_output=True, timeout=60)

    def test_the_same_child_process_crashes_without_the_fix(self):
        # Kırmızı kanıt: düzeltme olmadan cp1254 akışta emoji print() süreci düşürür.
        proc = self._child("print('\U0001f4a4 ok')")
        self.assertNotEqual(0, proc.returncode)
        self.assertIn("charmap", proc.stderr.decode("utf-8", "replace"))

    def test_the_child_process_survives_with_the_fix(self):
        proc = self._child(
            "from modules import console_encoding; console_encoding.enable(); "
            "print('\U0001f4a4 ok')")
        self.assertEqual(0, proc.returncode, proc.stderr.decode("utf-8", "replace"))
        self.assertIn("\U0001f4a4 ok", proc.stdout.decode("utf-8"))

    def test_entry_points_fix_the_encoding_before_the_first_print(self):
        for name in ("gui.py", "main.py"):
            with self.subTest(entry=name):
                lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
                call = next(i for i, line in enumerate(lines)
                            if line.strip() == "console_encoding.enable()")
                prints = [i for i, line in enumerate(lines)
                          if line.lstrip().startswith("print(")]
                if prints:
                    self.assertLess(call, min(prints))


if __name__ == "__main__":
    unittest.main()