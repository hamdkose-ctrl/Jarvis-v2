"""Academic source language detection for the shared Research Worker."""
import unittest

from modules import research_providers


class AcademicLanguageTests(unittest.TestCase):
    def test_academic_wording_is_detected_in_inflected_forms(self):
        for text in ("Yapay zeka makaleleri araştır", "yapay zeka makalesi bul",
                     "makaleleri özetle", "arxiv de transformer", "bilimsel çalışma",
                     "tezi özetle", "literatür taraması"):
            self.assertTrue(research_providers.academic_requested(text), text)

    def test_news_and_daily_requests_are_not_academic(self):
        for text in ("yapay zeka haberleri", "günlük haberler", "hava nasıl",
                     "sesi 20 yap", "ekran görüntüsü al"):
            self.assertFalse(research_providers.academic_requested(text), text)


if __name__ == "__main__":
    unittest.main()
