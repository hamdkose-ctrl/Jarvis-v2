"""413 sonrası iki kademeli kırpma: ilk kırpma yetmezse agresif kırpma."""
import unittest
from unittest import mock

from modules import llm
from modules import usage_meter as gercek


def _ok(text="cevap"):
    resp = mock.Mock(status_code=200, text="", headers={})
    resp.json.return_value = {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}
    return resp


def _too_big():
    resp = mock.Mock(status_code=413, text="Request too large for model.", headers={})
    resp.json.return_value = {"error": {"code": "request_too_large", "message": "Request too large"}}
    return resp


class AgresifKirpmaTests(unittest.TestCase):
    def _calistir(self, cevaplar):
        msgs = [{"role": "user", "content": f"adim {i} C:\\x\\dosya{i}.txt"} for i in range(12)]
        with mock.patch.object(llm.requests, "post", side_effect=cevaplar) as post, \
            mock.patch.object(llm, "user_groq_key", return_value="k"), \
            mock.patch.object(llm, "_limited", return_value=None), \
            mock.patch.object(llm, "usage_meter", mock.Mock(size=gercek.size)) as meter:
            metin = llm._groq(msgs, "sistem", 100)
        govdeler = [c.kwargs.get("json", {}).get("messages") for c in post.call_args_list]
        kayitlar = [(c.args[4], c.args[2]) for c in meter.record.call_args_list if len(c.args) > 4]
        return metin, govdeler, kayitlar
    
    def test_ikinci_413te_agresif_kirpma_denenir(self):
        metin, govdeler, kayitlar = self._calistir([_too_big(), _too_big(), _ok()])
        self.assertEqual(metin, "cevap")
        self.assertEqual(len(govdeler), 3)
        self.assertLessEqual(len(govdeler[-1]), 3)
        etiketler = [k[0] for k in kayitlar]
        self.assertIn("413-trim-agresif", etiketler)
    
    def test_kota_satirinda_gonderilen_boyut_var(self):
        _, _, kayitlar = self._calistir([_too_big(), _too_big(), _ok()])
        boyut = dict(kayitlar)
        self.assertGreater(boyut["413-trim"], 0)
        self.assertGreater(boyut["413-trim-agresif"], 0)
        self.assertLess(boyut["413-trim-agresif"], boyut["413-trim"])
    
    def test_agresif_sonrasi_hala_413se_tipli_hata(self):
        with self.assertRaises(llm.failure_policy.ProviderRequestLimitError) as caught:
            self._calistir([_too_big(), _too_big(), _too_big()])
        self.assertEqual(caught.exception.limit_kind, "request_size")


if __name__ == "__main__":
    unittest.main()
