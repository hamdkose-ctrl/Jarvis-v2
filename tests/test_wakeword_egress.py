"""Uyandırma modeli indirmeleri egress kapısından geçer."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from modules import wakeword_models


class WakewordEgressTests(unittest.TestCase):
    def test_download_uses_gate_before_opener(self):
        response = MagicMock()
        response.read.side_effect = [b"model", b""]
        response.__enter__.return_value = response
        opener = MagicMock(return_value=response)
        with tempfile.TemporaryDirectory() as td, \
             patch.object(wakeword_models.egress_gate, "require") as gate:
            pending = wakeword_models._download(
                "https://example.org/model.onnx", Path(td) / "model.onnx", opener)
            self.assertTrue(pending.exists())
            pending.unlink()
        gate.assert_called_once()
        self.assertEqual(gate.call_args.kwargs["operation"], wakeword_models.egress_gate.HTTP_REQUEST)

    def test_credential_in_url_is_denied_before_opener(self):
        opener = MagicMock()
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(PermissionError):
                wakeword_models._download(
                    "https://example.org/model.onnx?access_token=abc123",
                    Path(td) / "model.onnx", opener)
        opener.assert_not_called()


if __name__ == "__main__":
    unittest.main()
