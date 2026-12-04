"""Çalışma yan paneli aramaları egress kapısına bağlıdır."""
import unittest
from unittest.mock import Mock, patch

from modules import studymedia


class StudyMediaEgressTests(unittest.TestCase):
    def test_credential_topic_never_reaches_wikimedia(self):
        with patch("requests.get") as get:
            result = studymedia._wiki_summary("sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2")
        self.assertEqual(result, {})
        get.assert_not_called()

    def test_pii_topic_never_reaches_youtube(self):
        with patch("requests.get") as get:
            result = studymedia._youtube("a@b.com", "KEY")
        self.assertEqual(result, [])
        get.assert_not_called()

    def test_ordinary_topic_reaches_wikimedia(self):
        search = Mock(); search.raise_for_status.return_value = None
        search.json.return_value = {"query": {"search": [{"title": "Caz"}]}}
        summary = Mock(); summary.raise_for_status.return_value = None
        summary.json.return_value = {"title": "Caz", "extract": "Caz bir müzik türüdür."}
        with patch("requests.get", side_effect=[search, summary]) as get:
            result = studymedia._wiki_summary("caz")
        self.assertEqual(result["title"], "Caz")
        self.assertEqual(get.call_count, 2)

    def test_ordinary_topic_reaches_youtube(self):
        response = Mock(); response.raise_for_status.return_value = None
        response.json.return_value = {"items": [{"id": {"videoId": "dQw4w9WgXcQ"},
            "snippet": {"title": "Caz", "channelTitle": "Kanal"}}]}
        with patch("requests.get", return_value=response) as get:
            result = studymedia._youtube("caz", "KEY")
        self.assertEqual(result[0]["id"], "dQw4w9WgXcQ")
        params = get.call_args.kwargs["params"]
        self.assertEqual(params["q"], "caz konu anlatımı")
        self.assertEqual(params["key"], "KEY")
