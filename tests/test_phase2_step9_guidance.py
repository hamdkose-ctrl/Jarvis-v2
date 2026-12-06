import unittest

from modules.guidance_advisor import guide


class GuidanceAdvisorTests(unittest.TestCase):
    def test_guidance_is_stepwise_and_practical(self):
        result = guide(
            objective="İlk sürümü güvenli biçimde hazırlamak",
            steps=[
                {
                    "action": "Kapsamı yaz",
                    "why": "Belirsizliği azaltır",
                    "risks": ["Kapsamın büyümesi"],
                    "watchouts": ["Tek hedef seç"],
                },
                {
                    "action": "Küçük test ekle",
                    "why": "Davranışı ölçer",
                    "risks": ["Testin eksik kalması"],
                    "watchouts": ["Başarısız testi kaydet"],
                },
            ],
        )
        self.assertEqual(result["schema"], "guidance.v1")
        self.assertEqual(result["steps"][0]["order"], 1)
        self.assertIn("why", result["steps"][1])

if __name__ == "__main__":
    unittest.main()
