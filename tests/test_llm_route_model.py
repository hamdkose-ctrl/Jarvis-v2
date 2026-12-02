"""Anahtarın gerçekten kimin anahtarı olduğu: model izindeki sağlayıcı/model adı."""
import unittest
from unittest import mock

from modules import llm


class RouteModelTests(unittest.TestCase):
    def setUp(self):
        llm.take_route()
    
    def tearDown(self):
        llm.take_route()
    
    def test_cevap_veren_model_isleme_gecer(self):
        with mock.patch("modules.llm._backend", return_value="gemini"):
            llm.note_route("Cevap: " + llm.provider_label("gemini") + "\u00b7 gemini-9", True)
            route = llm.take_route()
        self.assertEqual(llm.route_model(), "gemini-9")
        self.assertIn("gemini-9", str(route))
    
    def test_route_model_cevaptan_sonra_gecerli_kalir(self):
        llm.note_route("Cevap: Groq \u00b7 openai/gpt-oss-120b", True)
        llm.take_route()
        self.assertEqual(llm.route_model(), "openai/gpt-oss-120b")
    
    def test_cozulemeyen_iz_onceki_modeli_silmez(self):
        llm.note_route("Cevap: Groq \u00b7 openai/gpt-oss-120b", True)
        llm.take_route()
        llm.note_route("Yerel model yanit vermedi", False)
        self.assertEqual(llm.route_model(), "openai/gpt-oss-120b")


if __name__ == "__main__":
    unittest.main()
