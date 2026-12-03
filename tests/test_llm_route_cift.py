"""Ayni cevap iki kez yazilinca iz listesinde ciftlenmesin (T132)."""
import unittest

from modules import llm


class CiftlenmeTests(unittest.TestCase):
    def setUp(self):
        llm.take_route()
    
    def tearDown(self):
        llm.take_route()
    
    def _iz(self):
        return list(getattr(llm._route, "notes", []) or [])
    
    def test_ayni_cevap_tek_kayit(self):
        satir = "Cevap: Groq \u00b7 openai/gpt-oss-120b"
        llm.note_route(satir, True)
        llm.note_route(satir, True)
        self.assertEqual(self._iz(), [(satir, True)])
    
    def test_araya_gecis_girince_ikisi_de_kalir(self):
        satir = "Cevap: Groq \u00b7 openai/gpt-oss-120b"
        gecis = "Gemini yanit vermedi, siradakine gecildi"
        llm.note_route(satir, True)
        llm.note_route(gecis, False)
        llm.note_route(satir, True)
        self.assertEqual(self._iz(), [(satir, True), (gecis, False), (satir, True)])
    
    def test_take_route_yalniz_son_cevabi_verir(self):
        llm.note_route("Cevap: Groq \u00b7 a", True)
        llm.note_route("Cevap: Groq \u00b7 b", True)
        self.assertEqual(llm.take_route(), [("Cevap: Groq \u00b7 b", True)])


if __name__ == "__main__":
    unittest.main()
