"""YouTube araması egress kapısına bağlıdır; credential/PII sorgusu çıkmaz."""
import unittest
from unittest.mock import Mock, patch

from modules import media


class MediaEgressTests(unittest.TestCase):
    def test_credential_query_never_fetches_or_opens(self):
        with patch("requests.get") as get, patch.object(media.webbrowser, "open") as opened:
            result = media.youtube("sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2")
        self.assertFalse(result.ok)
        get.assert_not_called()
        opened.assert_not_called()

    def test_pii_query_is_refused_before_transport(self):
        with patch("requests.get") as get, patch.object(media.webbrowser, "open") as opened:
            result = media.youtube("a@b.com")
        self.assertFalse(result.ok)
        get.assert_not_called()
        opened.assert_not_called()

    def test_ordinary_query_opens_first_watch_result(self):
        response = Mock(text='"videoId":"dQw4w9WgXcQ"')
        with patch("requests.get", return_value=response) as get, \
             patch.object(media.webbrowser, "open", return_value=True) as opened:
            result = media.youtube("caz")
        self.assertIn("caz", result)
        get.assert_called_once()
        opened.assert_called_once_with("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    def test_ordinary_query_falls_back_to_search_page(self):
        response = Mock(text="")
        with patch("requests.get", return_value=response), \
             patch.object(media.webbrowser, "open", return_value=True) as opened:
            result = media.youtube("caz")
        self.assertIn("aramasını açıyorum", result)
        opened.assert_called_once_with("https://www.youtube.com/results?search_query=caz")
