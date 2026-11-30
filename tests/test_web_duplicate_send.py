"""Arayüz yeniden gönderimi: zaten alınmış istek hata sayılmaz."""
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from modules import requests_state
from web_chat import WebChat


class DuplicateSendTests(unittest.TestCase):
    """nx.js api() ağ hatasında aynı rid ile yeniden dener; bu "hata" değildir."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        for name, value in [("_journal", Path(folder.name) / "requests.json"), ("_records", {})]:
            patcher = patch.object(requests_state, name, value)
            patcher.start(); self.addCleanup(patcher.stop)
        self.owner = "hamdi"
        self.engine = Mock()
        self.engine.submit = Mock(return_value=False)
        profile = SimpleNamespace(name="Hamdi", slug=self.owner)
        runtime = SimpleNamespace(engine=self.engine, _p=lambda: profile,
                                  slugify=lambda name: self.owner)
        self.chat = WebChat(); self.chat._runtime = runtime

    def test_same_rid_after_queue_is_acknowledged_not_an_error(self):
        requests_state.register(self.owner, "rid-1")
        self.assertTrue(self.chat.send("merhaba", "rid-1"))
        self.engine.submit.assert_called_once()

    def test_unknown_rid_still_raises_so_real_rejections_are_not_hidden(self):
        with self.assertRaises(ValueError):
            self.chat.send("merhaba", "rid-2")

    def test_a_finished_request_is_still_known(self):
        requests_state.register(self.owner, "rid-3")
        with requests_state.activate(self.owner, "rid-3"):
            pass
        self.assertTrue(self.chat.send("merhaba", "rid-3"))

    def test_empty_text_is_not_mistaken_for_a_retry(self):
        requests_state.register(self.owner, "rid-4")
        with self.assertRaises(ValueError):
            self.chat.send("   ", "rid-4")
