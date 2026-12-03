import unittest

from modules import learning, procedures


class Profile:
    def __init__(self, slug="hamdi"):
        self.slug = slug
        self.name = slug.title()
        self.data = {"rules": [], "procedures": []}
        self.saved = 0

    def save(self):
        self.saved += 1


class ProcedureTests(unittest.TestCase):
    def test_procedure_is_bounded_and_deduplicated(self):
        profile = Profile()
        first = procedures.learn(profile, "Rapor hazırlama", ["Kaynakları topla", "Taslağı yaz"])
        second = procedures.learn(profile, "Rapor hazırlama", ["Kaynakları topla", "Taslağı yaz", "PDF kaydet"])
        self.assertEqual(first["status"], "done")
        self.assertEqual(second["action"], "updated")
        rows = procedures.all(profile)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["steps"][-1], "PDF kaydet")
        self.assertEqual(procedures.all(profile)[0]["id"], rows[0]["id"])

    def test_only_matching_procedure_enters_prompt(self):
        profile = Profile()
        procedures.learn(profile, "Rapor hazırlama", ["Kaynakları topla", "Taslağı yaz"])
        self.assertEqual(procedures.prompt(profile, "hava nasıl"), "")
        text = procedures.prompt(profile, "rapor kaynaklarını topla")
        self.assertIn("Rapor hazırlama", text)
        self.assertIn("izin", text)
        self.assertNotIn("hava", text)

    def test_explicit_rule_text_becomes_procedure_not_flat_rule(self):
        profile = Profile()
        answer = learning.add_rule(
            profile,
            "Prosedür: Bülten hazırlama | önce haberleri topla, sonra taslağı yaz, en son gönder",
        )
        self.assertIn("Prosedürü öğrendim", answer)
        self.assertEqual(profile.data["rules"], [])
        self.assertEqual(procedures.all(profile)[0]["steps"], ["haberleri topla", "taslağı yaz", "gönder"])

    def test_plain_rule_stays_plain(self):
        profile = Profile()
        learning.add_rule(profile, "Cevaplarını kısa tut")
        self.assertEqual(len(profile.data["rules"]), 1)
        self.assertEqual(procedures.all(profile), [])

    def test_sensitive_procedure_is_rejected(self):
        profile = Profile()
        result = procedures.learn(profile, "Giriş", ["Şifreyi yaz", "Panele gir"])
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(procedures.all(profile), [])

    def test_capacity_is_explicit_and_forget_works(self):
        profile = Profile()
        for index in range(procedures.MAX_ITEMS):
            result = procedures.learn(profile, f"Prosedür {index} işi", ["Adımı uygula", "Sonucu doğrula"])
            self.assertEqual(result["status"], "done")
        full = procedures.learn(profile, "Fazladan prosedür", ["Adımı uygula", "Sonucu doğrula"])
        self.assertEqual(full["status"], "full")
        self.assertTrue(procedures.forget(profile, 1))
        self.assertEqual(len(procedures.all(profile)), procedures.MAX_ITEMS - 1)
        self.assertEqual(procedures.clear(profile), procedures.MAX_ITEMS - 1)
        self.assertEqual(procedures.all(profile), [])

    def test_usage_counter_is_separate_from_content(self):
        profile = Profile()
        item = procedures.learn(profile, "Rapor hazırlama", ["Kaynakları topla", "Taslağı yaz"])
        self.assertTrue(procedures.record_use(profile, item["id"], ok=True))
        self.assertTrue(procedures.record_use(profile, item["id"], ok=False))
        row = procedures.all(profile)[0]
        self.assertEqual((row["uses"], row["failures"]), (1, 1))

    def test_save_failure_does_not_leave_in_memory_ghost(self):
        class Broken(Profile):
            def save(self):
                raise OSError("disk yok")

        profile = Broken()
        result = procedures.learn(profile, "Rapor hazırlama", ["Kaynakları topla", "Taslağı yaz"])
        self.assertEqual(result["status"], "error")
        self.assertEqual(profile.data.get("procedures", []), [])

    def test_other_user_never_sees_procedure(self):
        first, second = Profile("hamdi"), Profile("ayse")
        procedures.learn(first, "Rapor hazırlama", ["Kaynakları topla", "Taslağı yaz"])
        self.assertEqual(procedures.prompt(second, "rapor kaynakları"), "")


if __name__ == "__main__":
    unittest.main()
