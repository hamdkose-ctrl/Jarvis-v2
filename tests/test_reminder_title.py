"""A verified reminder stores its exact typed title, including punctuation."""
import unittest

from test_brain_b3c2 import Pipeline


class SavedEventTests(Pipeline):
    def test_verified_reminder_preserves_the_user_title(self):
        for text, title in (
            ("yarın 14:30'da dişçiyi hatırlat", "dişçiyi"),
            ("yarın 10'da Ahmet'e mesaj atmayı hatırlat", "Ahmet'e mesaj atmayı"),
        ):
            with self.subTest(text=text):
                self.ctx.profile.data["events"] = []
                self.ctx._session().pending_event_title = None
                when = self.tomorrow(10) if "Ahmet" in text else self.tomorrow(14)[:-2] + "30"
                entry, output, feedback, handler = self.through_brain(
                    text, self.reminder(title, when))
                self.assertEqual(entry.understanding.capability_hint, "reminder.propose")
                self.assertEqual(feedback.result_status, "handled")
                self.assertEqual([e["title"] for e in self.ctx.profile.data["events"]], [title])
                handler.assert_not_called()


if __name__ == "__main__":
    unittest.main()
