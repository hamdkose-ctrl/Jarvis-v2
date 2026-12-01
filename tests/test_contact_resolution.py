"""General contact resolution: observed names, no per-person spelling table."""
import unittest

from modules import contact_resolution


class Normalization(unittest.TestCase):
    def test_spacing_case_and_turkish_letters_fold_to_one_key(self):
        self.assertEqual(contact_resolution.normalize("  Bi Tanem "), "bitanem")
        self.assertEqual(contact_resolution.normalize("BİTANEM"), "bitanem")
        self.assertEqual(contact_resolution.normalize("Işıl"), "isil")


class Resolution(unittest.TestCase):
    def test_spoken_inflection_finds_the_observed_name(self):
        result = contact_resolution.resolve("bitaneme", ["Fatma", "Bi Tanem", "Mehmet Ali"])
        self.assertEqual(result["status"], "unique")
        self.assertEqual(result["match"], "Bi Tanem")
        self.assertGreaterEqual(result["score"], contact_resolution.UNIQUE_THRESHOLD)

    def test_exact_compact_match_wins(self):
        result = contact_resolution.resolve("Bitanem", ["Bi Tanem"])
        self.assertEqual((result["status"], result["match"]), ("unique", "Bi Tanem"))

    def test_visible_chat_names_can_supply_the_candidate(self):
        result = contact_resolution.resolve("bitaneme", ["Ayşe", "Bi Tanem"])
        self.assertEqual(result["match"], "Bi Tanem")

    def test_two_people_with_the_same_short_name_are_ambiguous(self):
        result = contact_resolution.resolve("Ayşe", ["Ayşe Yılmaz", "Ayşe Demir", "Mehmet"])
        self.assertEqual(result["status"], "ambiguous")
        self.assertIsNone(result["match"])
        self.assertIn("Ayşe Yılmaz", result["candidates"])

    def test_exact_name_wins_over_a_longer_prefix_candidate(self):
        result = contact_resolution.resolve("Ayşe", ["Ayşe", "Ayşe Yılmaz"])
        self.assertEqual((result["status"], result["match"]), ("unique", "Ayşe"))

    def test_unrelated_name_is_missing_not_guessed(self):
        result = contact_resolution.resolve("Zeynep", ["Fatma", "Mehmet Ali"])
        self.assertEqual(result["status"], "missing")
        self.assertIsNone(result["match"])

    def test_empty_or_short_mention_never_selects_anyone(self):
        for mention in ("", "   ", "a"):
            self.assertEqual(contact_resolution.resolve(mention, ["Ali", "Ayşe"])["status"], "missing")

    def test_full_mention_can_match_a_short_observed_name(self):
        result = contact_resolution.resolve("Ayşe Yılmaz", ["Ayşe", "Mehmet"])
        self.assertEqual((result["status"], result["match"]), ("unique", "Ayşe"))

    def test_a_typo_is_not_permission_to_pick_one_person(self):
        self.assertEqual(contact_resolution.resolve("Memet", ["Mehmet"])["status"], "missing")
        self.assertEqual(contact_resolution.resolve("Bitanen", ["Bi Tanem"])["status"], "missing")

    def test_duplicate_observed_spellings_are_one_person(self):
        result = contact_resolution.resolve("bitaneme", ["Bi Tanem", "bi tanem"])
        self.assertEqual((result["status"], result["match"]), ("unique", "Bi Tanem"))

    def test_result_never_contains_a_send_or_click(self):
        result = contact_resolution.resolve("bitaneme", ["Bi Tanem"])
        self.assertEqual(set(result), {"status", "match", "score", "candidates"})


if __name__ == "__main__":
    unittest.main()
