"""Telefon bildirimi gövdesi egress kapısına bağlıdır."""
import unittest
from unittest.mock import Mock, patch

from modules import notify


class NotifyEgressTests(unittest.TestCase):
    def test_credential_message_never_reaches_ntfy(self):
        with patch("requests.post") as post:
            result = notify.send("jarvis-test", "Jarvis", "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2")
        self.assertFalse(result)
        post.assert_not_called()

    def test_ordinary_message_reaches_ntfy_once(self):
        response = Mock(status_code=200)
        with patch("requests.post", return_value=response) as post:
            result = notify.send("jarvis-test", "Jarvis", "Hatırlatma: toplantı")
        self.assertTrue(result)
        self.assertEqual(post.call_args.kwargs["json"]["message"], "Hatırlatma: toplantı")

    def test_pii_message_is_allowed_after_user_consent(self):
        response = Mock(status_code=200)
        with patch("requests.post", return_value=response) as post:
            result = notify.send("jarvis-test", "Jarvis", "a@b.com adresine yaz")
        self.assertTrue(result)
        self.assertEqual(post.call_args.kwargs["json"]["message"], "a@b.com adresine yaz")
