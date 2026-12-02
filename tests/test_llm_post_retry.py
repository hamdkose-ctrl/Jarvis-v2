"""Bağlantı hatasında sınırlı tekrar: tek kopma tüm isteği öldürmesin."""
import unittest
from unittest import mock

import requests

from modules import failure_policy, llm


class BaglantiTekrariTests(unittest.TestCase):
    def test_ilk_hata_sonra_basari(self):
        ok = mock.Mock(status_code=200)
        with mock.patch.object(llm.requests, "post", side_effect=[requests.ConnectionError("x"), ok]) as post, \
            mock.patch.object(failure_policy, "backoff_sleep", return_value=1.0) as uyku:
            self.assertIs(llm._post_with_retry("http://x"), ok)
        self.assertEqual(post.call_count, 2)
        self.assertEqual(uyku.call_count, 1)
    
    def test_sinir_asilmaz(self):
        with mock.patch.object(llm.requests, "post", side_effect=requests.ConnectionError("x")) as post, \
            mock.patch.object(failure_policy, "backoff_sleep", return_value=1.0), \
            mock.patch.object(failure_policy, "MAX_RETRIES", 2):
            with self.assertRaises(requests.ConnectionError):
                llm._post_with_retry("http://x")
        self.assertEqual(post.call_count, 2)
    
    def test_http_hatasi_tekrar_edilmez(self):
        bad = mock.Mock(status_code=500)
        with mock.patch.object(llm.requests, "post", return_value=bad) as post, \
            mock.patch.object(failure_policy, "backoff_sleep", return_value=1.0):
            self.assertIs(llm._post_with_retry("http://x"), bad)
        self.assertEqual(post.call_count, 1)


if __name__ == "__main__":
    unittest.main()
