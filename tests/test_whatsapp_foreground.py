"""Windows öne alma engelini (beklenen ret) arıza gibi yazmıyor (T101)."""
import sys
import types
import unittest
from unittest.mock import patch

from modules import whatsapp_ui


class PencereEngeli(unittest.TestCase):
    def _kur(self, setfg, on_plan):
        gui = types.ModuleType("win32gui")
        gui.SetForegroundWindow = setfg
        gui.GetForegroundWindow = lambda: on_plan[0]
        gui.GetWindowRect = lambda h: (0, 0, 800, 600)
        gui.ShowWindow = lambda *a: None
        gui.BringWindowToTop = lambda *a: None
        gui.SwitchToThisWindow = lambda *a: None
        con = types.ModuleType("win32con")
        con.SW_RESTORE = 9
        api = types.ModuleType("win32api")
        api.GetCurrentThreadId = lambda: 1
        proc = types.ModuleType("win32process")
        proc.GetWindowThreadProcessId = lambda h: (2, 10)
        proc.AttachThreadInput = lambda *a: None
        return patch.dict(sys.modules, {"win32gui": gui, "win32con": con,
                                         "win32api": api, "win32process": proc})

    def test_engel_beklenen_ret_sayilir(self):
        import pywintypes

        def setfg(h):
            raise pywintypes.error(0, "SetForegroundWindow", "No error message is available")
        on_plan = [0]
        with self._kur(setfg, on_plan), patch.object(whatsapp_ui, "_record_failure") as kayit:
            self.assertFalse(whatsapp_ui._raise_window(10))
        self.assertFalse(kayit.called)

    def test_engel_yoksa_pencere_one_gelir(self):
        on_plan = [0]

        def setfg(h):
            on_plan[0] = h

        with self._kur(setfg, on_plan), patch.object(whatsapp_ui, "_record_failure") as kayit:
            self.assertTrue(whatsapp_ui._raise_window(10))
        self.assertFalse(kayit.called)

    def test_baska_hata_hala_kaydedilir(self):
        def setfg(h):
            raise ValueError("gerek ariza")
        on_plan = [0]
        with self._kur(setfg, on_plan), patch.object(whatsapp_ui, "_record_failure") as kayit:
            self.assertFalse(whatsapp_ui._raise_window(10))
        self.assertIn("modules/whatsapp_ui.py:_raise_window:setfg", [c.args[0] for c in kayit.call_args_list])


if __name__ == "__main__":
    unittest.main()
