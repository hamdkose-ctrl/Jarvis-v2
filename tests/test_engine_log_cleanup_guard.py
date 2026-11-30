"""T91: EngineContext kuran her test modülü ortak kök-logger temizliğini kullanır.

`EngineContext` `DATA_DIR/jarvis.log` tutucusunu kök logger'a takar; temizlenmezse
Windows geçici klasörü silemez (WinError 32). Temizlik `tests/log_helpers.py`de tek yerde
durur; bu muhafız yeni bir test modülünün onu atlamasını engeller.
"""
import pathlib
import unittest


class EngineLogCleanupGuardTests(unittest.TestCase):
    def test_every_engine_context_test_module_uses_the_shared_cleanup(self):
        kok = pathlib.Path(__file__).parent
        eksik = []
        for yol in sorted(kok.glob("test_*.py")):
            metin = yol.read_text(encoding="utf-8")
            if "Engine" + "Context(" in metin and "log_helpers" not in metin:
                eksik.append(yol.name)
        self.assertEqual(eksik, [])


if __name__ == '__main__':
    unittest.main()
