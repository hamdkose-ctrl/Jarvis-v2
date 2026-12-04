"""Yazı tipi indirmeleri egress kapısından geçer."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import web


class WebFontEgressTests(unittest.TestCase):
    def setUp(self):
        self.css = ("/* latin */\n@font-face { font-family: 'X'; "
                    "src: url(https://fonts.gstatic.com/x.woff2) format('woff2'); }")

    def test_font_assets_use_gate_before_network(self):
        with tempfile.TemporaryDirectory() as td, \
             patch.object(web, "FONT_DIR", Path(td)), \
             patch.object(web.egress_gate, "require") as gate, \
             patch("requests.get", side_effect=[SimpleNamespace(text=self.css),
                                                SimpleNamespace(content=b"woff")]) as get:
            web._fonts_ready.clear()
            web._fetch_fonts()
            out = Path(td) / "fonts.css"
            self.assertTrue(out.exists())
            self.assertIn("/fonts/f00-latin.woff2", out.read_text(encoding="utf-8"))
        self.assertEqual(gate.call_count, 2)
        self.assertEqual(get.call_count, 2)

    def test_denied_font_falls_back_without_network(self):
        with tempfile.TemporaryDirectory() as td, \
             patch.object(web, "FONT_DIR", Path(td)), \
             patch.object(web.egress_gate, "require",
                          side_effect=web.egress_gate.EgressDenied("EGRESS_DENIED", "reddedildi")), \
             patch("requests.get") as get:
            web._fonts_ready.clear()
            web._fetch_fonts()
            self.assertFalse((Path(td) / "fonts.css").exists())
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
