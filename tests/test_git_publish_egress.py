"""GitHub yayın API gövdesi egress kapısına bağlıdır."""
import unittest
from unittest.mock import Mock, patch

import updater
from modules import git_publish


def _response(payload=b'{"ok": true}'):
    response = Mock()
    response.read.return_value = payload
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    return response


class GitPublishEgressTests(unittest.TestCase):
    def test_credential_payload_is_refused_before_token_or_transport(self):
        with patch.object(git_publish.urllib.request, "urlopen") as open_, \
             patch.object(updater, "_token") as token:
            with self.assertRaises(PermissionError):
                git_publish._api("POST", "/git/refs", {"content": "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2"})
        open_.assert_not_called()
        token.assert_not_called()

    def test_ordinary_write_reaches_transport_once(self):
        with patch.object(updater, "_token", return_value="TOKEN"), \
             patch.object(git_publish.urllib.request, "urlopen", return_value=_response()) as open_:
            result = git_publish._api("POST", "/git/refs", {"ref": "refs/heads/test"})
        self.assertEqual(result, {"ok": True})
        self.assertEqual(open_.call_count, 1)

    def test_pii_payload_is_allowed_after_explicit_publish(self):
        with patch.object(updater, "_token", return_value="TOKEN"), \
             patch.object(git_publish.urllib.request, "urlopen", return_value=_response()) as open_:
            result = git_publish._api("POST", "/git/refs", {"content": "a@b.com"})
        self.assertEqual(result, {"ok": True})
        self.assertEqual(open_.call_count, 1)

    def test_get_is_an_http_read_not_a_write(self):
        with patch.object(updater, "_token", return_value="TOKEN"), \
             patch.object(git_publish.urllib.request, "urlopen", return_value=_response()) as open_:
            git_publish._api("GET", "/repos/x")
        self.assertEqual(open_.call_count, 1)
