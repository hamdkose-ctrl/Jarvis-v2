"""Yedek modele gecis kaydi: kalici ve geri dondurulebilir."""
import unittest
from unittest import mock

from modules import llm


class YedekKaydiTests(unittest.TestCase):
    def setUp(self):
        self._kayit = dict(llm._fallback_states)
        self._zaman = mock.patch.object(llm.time, "time", return_value=1000.0)
        self._zaman.start()
        llm._fallback_states.clear()
    
    def tearDown(self):
        self._zaman.stop()
        llm._fallback_states.clear()
        llm._fallback_states.update(self._kayit)
    
    def test_canli_istenen_model_ve_siparis_korunur(self):
        llm._remember_fallback(("hamdi", ("a", "b", "c")), 2)
        self.assertEqual(llm._fallback_states[("hamdi", ("a", "b", "c"))], (2, 1000.0))
    
    def test_siparis_degisince_durum_sifirlanir(self):
        llm._fallback_states[("hamdi", ("a", "b"))] = (1, 500.0)
        llm._fallback_states[("hamdi", ("x", "y"))] = (1, 500.0)
        llm._remember_fallback(("hamdi", ("a", "b", "c")), 2)
        self.assertEqual(sorted(llm._fallback_states), [("hamdi", ("a", "b", "c"))])
    
    def test_kullanici_kaydi_digerine_sizmaz(self):
        llm._remember_fallback(("hamdi", ("a", "b")), 1)
        self.assertNotIn(("ebru", ("a", "b")), llm._fallback_states)


if __name__ == "__main__":
    unittest.main()
