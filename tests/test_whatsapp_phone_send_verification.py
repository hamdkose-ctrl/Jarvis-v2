"""Numara yolunda Enter doğrulanmadan basılmıyor (T95).

Canlı bulgu (1 Aralık 00:29–00:30): WhatsApp penceresi öne gelmediğinde Enter başka
uygulamaya gidiyor; sohbet hiç açılmadığında da Jarvis "gönderme komutunu uyguladım"
diyordu. Numara yolu artık öne almayı ve yazma alanındaki metni doğrular.
"""
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

from modules import messaging, whatsapp_ui


class PhoneSendVerificationTests(unittest.TestCase):
    def _keyboard(self, pressed):
        keyboard = SimpleNamespace(
            press=lambda key: pressed.append(key),
            hotkey=mock.Mock(),
            FailSafeException=type("FailSafe", (Exception,), {}),
        )
        return keyboard

    def _send(self, opened, visible, pressed):
        keyboard = self._keyboard(pressed)
        with mock.patch.dict(sys.modules, pyautogui=keyboard), \
             mock.patch.object(messaging.os, "name", "nt"), \
             mock.patch.object(messaging.os, "startfile", create=True) as startfile, \
             mock.patch.object(messaging, "_find_window", return_value=True), \
             mock.patch.object(messaging, "_pause"), \
             mock.patch.object(whatsapp_ui, "show", return_value=opened), \
             mock.patch.object(whatsapp_ui, "compose_visible",
                               side_effect=(lambda text: False) if visible is False else (lambda text: visible)):
            result = messaging._send_whatsapp("Ahmet", "selam", "905321234567")
        startfile.assert_called_once()
        return result

    def test_enter_is_not_pressed_when_whatsapp_cannot_be_raised(self):
        pressed = []
        result = self._send({"status": "failed", "text": "öne alınamadı"}, True, pressed)
        self.assertEqual([], pressed)
        self.assertIn("Enter’a basmadım", result)
        self.assertIn("göndermedim", result)

    def test_enter_is_not_pressed_when_the_text_is_not_in_the_compose_box(self):
        pressed = []
        result = self._send({"status": "done", "text": "öne alındı"}, False, pressed)
        self.assertEqual([], pressed)
        self.assertIn("yazma alanında göremedim", result)
        self.assertNotIn("uyguladım", result)

    def test_enter_is_pressed_only_after_the_text_is_visible(self):
        pressed = []
        result = self._send({"status": "done", "text": "öne alındı"}, True, pressed)
        self.assertEqual(["enter"], pressed)
        self.assertIn("gönderme komutunu uyguladım", result)

    def test_an_unreadable_screen_does_not_block_a_raised_window(self):
        # OCR yoksa doğrulama "bilinmez"dir; pencere öne geldiyse eski davranış korunur.
        pressed = []
        result = self._send({"status": "done", "text": "öne alındı"}, None, pressed)
        self.assertEqual(["enter"], pressed)
        self.assertIn("teslimini doğrulayamıyorum", result)

    def test_the_window_is_raised_before_the_enter(self):
        order = []
        keyboard = self._keyboard([])
        keyboard.press = lambda key: order.append(key)
        with mock.patch.dict(sys.modules, pyautogui=keyboard), \
             mock.patch.object(messaging.os, "name", "nt"), \
             mock.patch.object(messaging.os, "startfile", create=True), \
             mock.patch.object(messaging, "_find_window", return_value=True), \
             mock.patch.object(messaging, "_pause"), \
             mock.patch.object(whatsapp_ui, "show",
                               side_effect=lambda: order.append("show") or {"status": "done", "text": ""}), \
             mock.patch.object(whatsapp_ui, "compose_visible",
                               side_effect=lambda text: order.append("verify") or True):
            messaging._send_whatsapp("Ahmet", "selam", "905321234567")
        self.assertEqual(["show", "verify", "enter"], order)


if __name__ == "__main__":
    unittest.main()