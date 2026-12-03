import unittest
from datetime import datetime, timedelta

from unittest.mock import patch

from modules import learning, lessons


class Profile:
    def __init__(self, slug="hamdi"):
        self.slug = slug
        self.name = slug.title()
        self.data = {"rules": [], "facts": [], "prefs": {}}
        self.saved = 0

    def save(self):
        self.saved += 1


def _empty_report():
    return {"sessions": 0, "commands": 0, "misheard": [], "failed": [], "unanswered": [],
            "errors": {}, "fake_done": [], "drops": 0, "false_wakes": 0, "low_mic": 0, "learned": 0}


class LessonTests(unittest.TestCase):
    def test_lesson_needs_repetition_before_it_is_active(self):
        profile = Profile()
        first = lessons.record(profile, "tool_failure")
        self.assertFalse(first["active"])
        second = lessons.record(profile, "tool_failure")
        self.assertTrue(second["active"])
        self.assertEqual(lessons.prompt(profile).count("1)"), 1)

    def test_lesson_prompt_is_advisory_and_bounded(self):
        profile = Profile()
        for kind in ("tool_failure", "unanswered", "runtime_error", "fake_done"):
            lessons.record(profile, kind)
            lessons.record(profile, kind)
        prompt = lessons.prompt(profile)
        self.assertIn("advisory", prompt)
        self.assertIn("izin/ödeme/otonomi", prompt)
        self.assertLessEqual(prompt.count(") "), lessons.MAX_ACTIVE)

    def test_sensitive_lesson_text_is_rejected(self):
        profile = Profile()
        result = lessons.record(profile, "tool_failure", "Kart numarası 1234 ile ödeme", "Şifreyi sakla")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(lessons.active(profile), [])

    def test_same_category_replaces_older_active_lesson(self):
        profile = Profile()
        for _ in range(2):
            lessons.record(profile, "tool_failure")
        for _ in range(2):
            result = lessons.record(profile, "tool_failure", "Farklı araç hatası", "Alternatifi dene")
        self.assertEqual(result["status"], "done")
        active = [x for x in lessons.active(profile) if x["kind"] == "tool_failure"]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["summary"], "Farklı araç hatası")

    def test_weekly_report_stores_counts_not_raw_text(self):
        profile = Profile()
        report = {
            "failed": [("gizli müşteri", "hata")] * 2,
            "unanswered": ["gizli istek"] * 2,
            "errors": {"boom": 3},
            "fake_done": [],
            "drops": 0,
        }
        self.assertEqual(lessons.observe_report(profile, report), 3)
        self.assertEqual(lessons.observe_report(profile, report), 3)
        stored = str(profile.data["lessons"])
        self.assertNotIn("gizli", stored)
        self.assertEqual(len(lessons.active(profile)), lessons.limit(profile))

    def test_self_tuning_changes_only_lesson_limit_and_is_rate_limited(self):
        profile = Profile()
        start = datetime(2026, 1, 1, 12, 0)
        first = lessons.tune_from_report(profile, {**_empty_report(), "failed": [1, 2, 3]}, now=start)
        self.assertEqual((first["status"], first["to"]), ("tuned", 3))
        again = lessons.tune_from_report(profile, {**_empty_report(), "failed": [1, 2, 3]}, now=start + timedelta(days=1))
        self.assertEqual(again["status"], "cooldown")
        self.assertEqual(lessons.limit(profile), 3)
        self.assertEqual(len(profile.data["learning_tuning"]["audit"]), 1)

    def test_self_tuning_is_frozen_after_three_changes(self):
        profile = Profile()
        profile.data["learning_tuning"] = {"lesson_limit": 3, "audit": [{"at": "x"}, {"at": "y"}, {"at": "z"}]}
        result = lessons.tune_from_report(profile, {**_empty_report(), "failed": [1, 2, 3]}, now=datetime(2026, 3, 1))
        self.assertEqual(result["status"], "frozen")
        self.assertEqual(lessons.limit(profile), 3)

    def test_reset_tuning_restores_default_and_clears_audit(self):
        profile = Profile()
        lessons.tune_from_report(profile, {**_empty_report(), "failed": [1, 2, 3]}, now=datetime(2026, 1, 1))
        lessons.reset_tuning(profile)
        self.assertEqual(lessons.limit(profile), lessons.DEFAULT_LIMIT)
        self.assertEqual(lessons.status(profile)["changes"], 0)

    def test_learning_prompt_carries_active_lesson_but_toggle_hides_it(self):
        profile = Profile()
        for _ in range(2):
            lessons.record(profile, "tool_failure")
        self.assertIn("Tekrarlanan hatalardan", learning.rules_prompt(profile, "test"))
        profile.data["prefs"]["learn_from_chat"] = False
        self.assertEqual(learning.rules_prompt(profile, "test"), "")

    def test_learning_report_feeds_lessons_without_raw_text(self):
        profile = Profile()
        report = {**_empty_report(), "failed": [("gizli müşteri", "hata"), ("ikinci", "hata")]}
        with patch.object(learning, "report_data", return_value=report):
            self.assertTrue(learning.report(save=False, profile=profile).startswith("JARVIS GELİŞİM RAPORU"))
            self.assertTrue(learning.report(save=False, profile=profile).startswith("JARVIS GELİŞİM RAPORU"))
        self.assertEqual(len(lessons.active(profile)), 1)
        self.assertNotIn("gizli", str(profile.data["lessons"]))

    def test_save_failure_does_not_leave_in_memory_ghost(self):
        class Broken(Profile):
            def save(self):
                raise OSError("disk yok")

        profile = Broken()
        result = lessons.record(profile, "tool_failure")
        self.assertEqual(result["status"], "error")
        self.assertEqual(profile.data.get("lessons", []), [])

    def test_other_user_never_sees_lesson(self):
        first, second = Profile("hamdi"), Profile("ayse")
        for _ in range(2):
            lessons.record(first, "tool_failure")
        self.assertNotEqual(lessons.prompt(first), "")
        self.assertEqual(lessons.prompt(second), "")


if __name__ == "__main__":
    unittest.main()
