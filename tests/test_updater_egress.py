"""Güncelleme indirmeleri tek egress karar noktasından geçer."""
import unittest
from unittest.mock import MagicMock, patch

import updater


class UpdaterEgressTests(unittest.TestCase):
    def test_download_uses_egress_gate_before_transport(self):
        response = MagicMock()
        response.read.return_value = b"payload"
        response.__enter__.return_value = response
        with patch.object(updater.egress_gate, "require") as gate, \
             patch.object(updater.urllib.request, "urlopen", return_value=response) as get:
            self.assertEqual(updater._get("https://api.github.com/repos/x/y/zipball/abc"), b"payload")
        gate.assert_called_once()
        self.assertEqual(gate.call_args.kwargs["operation"], updater.egress_gate.HTTP_REQUEST)
        get.assert_called_once()

    def test_credential_in_url_is_denied_before_transport(self):
        with patch.object(updater.urllib.request, "urlopen") as get:
            with self.assertRaises(PermissionError):
                updater._get("https://api.github.com/repos/x/y?access_token=abc123")
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
