"""Cloudflare sohbet gövdesi egress kapısına bağlıdır."""
import unittest
from unittest.mock import Mock, patch

from modules import cloudflare_chat


def _response(text="yanıt"):
    response = Mock(status_code=200)
    response.json.return_value = {"result": {"response": text, "finish_reason": "stop"}}
    return response


class CloudflareChatEgressTests(unittest.TestCase):
    def _chat(self, message):
        with patch.object(cloudflare_chat, "user_cloudflare_account", return_value="acct"), \
             patch.object(cloudflare_chat, "user_cloudflare_token", return_value="token"), \
             patch.object(cloudflare_chat.usage_meter, "observe_response"), \
             patch.object(cloudflare_chat.usage_meter, "record"):
            return message

    def test_credential_prompt_is_refused_before_transport(self):
        with patch.object(cloudflare_chat, "user_cloudflare_account", return_value="acct"), \
             patch.object(cloudflare_chat, "user_cloudflare_token", return_value="token"), \
             patch.object(cloudflare_chat.requests_state, "check"), \
             patch("requests.post") as post:
            with self.assertRaises(cloudflare_chat.CloudflareChatError) as caught:
                cloudflare_chat.chat([{"role": "user", "content": "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2"}], slug="ali")
        self.assertEqual(caught.exception.reason_code, "EGRESS_DENIED")
        post.assert_not_called()

    def test_pii_prompt_is_allowed_after_user_request(self):
        with patch.object(cloudflare_chat, "user_cloudflare_account", return_value="acct"), \
             patch.object(cloudflare_chat, "user_cloudflare_token", return_value="token"), \
             patch.object(cloudflare_chat.requests_state, "check"), \
             patch.object(cloudflare_chat.usage_meter, "observe_response"), \
             patch.object(cloudflare_chat.usage_meter, "record"), \
             patch("requests.post", return_value=_response()) as post:
            self.assertEqual(cloudflare_chat.chat([{"role": "user", "content": "a@b.com adresine yaz"}], slug="ali"), "yanıt")
        self.assertEqual(post.call_count, 1)

    def test_ordinary_prompt_reaches_transport_once(self):
        with patch.object(cloudflare_chat, "user_cloudflare_account", return_value="acct"), \
             patch.object(cloudflare_chat, "user_cloudflare_token", return_value="token"), \
             patch.object(cloudflare_chat.requests_state, "check"), \
             patch.object(cloudflare_chat.usage_meter, "observe_response"), \
             patch.object(cloudflare_chat.usage_meter, "record"), \
             patch("requests.post", return_value=_response()) as post:
            self.assertEqual(cloudflare_chat.chat([{"role": "user", "content": "merhaba"}], slug="ali"), "yanıt")
        self.assertEqual(post.call_count, 1)
