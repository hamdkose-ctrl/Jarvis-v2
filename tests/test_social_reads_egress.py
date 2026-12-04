"""Sosyal medya okumaları tek egress karar noktasından geçer."""
import unittest
from unittest.mock import patch

from modules import social_reads


class _Json:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


class SocialReadsEgressTests(unittest.TestCase):
    def test_get_uses_egress_gate_before_transport(self):
        with patch.object(social_reads.egress_gate, "require") as gate, \
             patch("requests.get", return_value=_Json({"ok": True})) as get:
            self.assertEqual(social_reads._get("https://graph.facebook.com/v19.0/me", {}),
                             {"ok": True})
        gate.assert_called_once()
        self.assertEqual(gate.call_args.kwargs["operation"], social_reads.egress_gate.HTTP_REQUEST)
        get.assert_called_once()

    def test_credential_in_url_is_denied_before_transport(self):
        with patch("requests.get") as get:
            with self.assertRaises(PermissionError):
                social_reads._get("https://graph.facebook.com/v19.0/me?access_token=abc123", {})
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
