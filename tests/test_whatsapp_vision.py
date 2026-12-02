"""Read-only WhatsApp vision: visible candidates and honest last-message reads."""
import unittest
from unittest import mock

from modules import whatsapp_vision


class LineGrouping(unittest.TestCase):
    def test_words_on_one_visual_row_are_joined_in_x_order(self):
        words = [
            {"text": "Tanem", "x": 80, "y": 100},
            {"text": "Bi", "x": 20, "y": 102},
            {"text": "Fatma", "x": 20, "y": 140},
        ]
        rows = whatsapp_vision._lines_from_words(words)
        self.assertEqual([row["text"] for row in rows], ["Bi Tanem", "Fatma"])


class VisibleCandidates(unittest.TestCase):
    def test_visible_names_are_candidates_not_a_selection(self):
        lines = [{"text": "Sohbetler", "x": 10, "y": 60},
                 {"text": "q Aratın veya yeni sohbet", "x": 10, "y": 90},
                 {"text": "Bi Tanem 22:56", "x": 10, "y": 100},
                 {"text": "Fatma", "x": 10, "y": 140}]
        with mock.patch.object(whatsapp_vision, "_window", return_value=(0, 0, 1000, 800)), \
             mock.patch.object(whatsapp_vision, "_lines_from_words", return_value=lines):
            names = whatsapp_vision.visible_contact_names()
        self.assertIn("Bi Tanem", names)
        self.assertIn("Bi", names)
        self.assertIn("Fatma", names)
        self.assertFalse(any("Sohbetler" in name or "Aratın" in name for name in names))
        self.assertEqual(len(names), len(set(name.casefold() for name in names)))

    def test_no_window_means_no_candidates(self):
        with mock.patch.object(whatsapp_vision, "_window", return_value=None):
            self.assertEqual(whatsapp_vision.visible_contact_names(), [])


class LastMessage(unittest.TestCase):
    def _read(self, lines, *, show=True, rect=(0, 0, 1000, 800)):
        marker = [{"text": "Sohbetler", "x": 10, "y": 60}]
        with mock.patch("modules.whatsapp_ui.show", return_value={"status": "done" if show else "no_window", "text": "yok"}), \
             mock.patch.object(whatsapp_vision, "_window", return_value=rect), \
             mock.patch.object(whatsapp_vision, "_left_lines", return_value=marker), \
             mock.patch.object(whatsapp_vision, "_chat_lines", return_value=lines):
            return whatsapp_vision.read_last_message()

    def test_last_incoming_message_is_returned_with_direction(self):
        result = self._read([
            {"text": "Merhaba", "x": 300, "y": 300},
            {"text": "Yarın görüşürüz", "x": 300, "y": 340},
        ])
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["text"], "Yarın görüşürüz")
        self.assertEqual(result["direction"], "incoming")

    def test_last_outgoing_message_is_returned_with_direction(self):
        result = self._read([{"text": "Tamam", "x": 700, "y": 340}])
        self.assertEqual((result["status"], result["direction"], result["text"]), ("done", "outgoing", "Tamam"))

    def test_ui_labels_are_not_mistaken_for_a_message(self):
        result = self._read([{"text": "Bir mesaj yazın", "x": 300, "y": 700}])
        self.assertEqual(result["status"], "empty")
        self.assertEqual(result["text"], "")

    def test_empty_chat_actions_are_not_messages(self):
        result = self._read([{"text": "Belgeyi gönder Kişi ekle Arkadaş davet et Meta AI'a sor",
                              "x": 300, "y": 400}])
        self.assertEqual(result["status"], "no_chat")
        self.assertEqual(result["text"], "")

    def test_ocr_clock_suffix_is_not_part_of_the_message(self):
        result = self._read([{"text": "Ok 22:56", "x": 300, "y": 340}])
        self.assertEqual(result["text"], "Ok")

    def test_unreadable_screen_is_honest(self):
        result = self._read([], rect=None)
        self.assertEqual(result["status"], "unreadable")
        self.assertEqual(result["text"], "")

    def test_pixels_from_another_window_are_not_read_as_whatsapp(self):
        with mock.patch("modules.whatsapp_ui.show", return_value={"status": "done", "text": ""}), \
             mock.patch.object(whatsapp_vision, "_window", return_value=(0, 0, 1000, 800)), \
             mock.patch.object(whatsapp_vision, "_left_lines", return_value=[{"text": "Chrome"}]), \
             mock.patch.object(whatsapp_vision, "_chat_lines", return_value=[{"text": "bir mail", "x": 300, "y": 300}]):
            result = whatsapp_vision.read_last_message()
        self.assertEqual(result["status"], "unreadable")
        self.assertEqual(result["text"], "")

    def test_missing_window_is_honest(self):
        result = self._read([], show=False)
        self.assertEqual(result["status"], "no_window")
        self.assertIn("bulamadım", result["detail"])

    def test_text_opens_the_recent_chat_when_none_is_open(self):
        results = iter((
            {"status": "no_chat", "text": "", "detail": ""},
            {"status": "done", "text": "Ok", "direction": "incoming", "detail": ""},
        ))
        with mock.patch.object(whatsapp_vision, "read_last_message", side_effect=lambda: next(results)), \
             mock.patch("modules.whatsapp_ui.open_last_chat",
                        return_value={"status": "done", "text": "açtım", "name": "Bi Tanem"}) as opened:
            text = whatsapp_vision.read_last_text()
        opened.assert_called_once_with()
        self.assertIn("Bi Tanem", text)
        self.assertIn("Ok", text)

    def test_text_never_falls_back_to_mail(self):
        with mock.patch.object(whatsapp_vision, "read_last_message", return_value={"status": "empty", "text": ""}):
            text = whatsapp_vision.read_last_text()
        self.assertIn("WhatsApp", text)
        self.assertNotIn("mail", text.lower())
        self.assertNotIn("e-posta", text.lower())


if __name__ == "__main__":
    unittest.main()
