"""Hata satırı, hatanın hangi kullanıcı turuna ait olduğunu söylemeli (Faz 5: korelasyon).

Bugün `İşlem başarısız: ...` satırı tur kimliği taşımıyordu; canlı günlükte bir ERROR
görüldüğünde hangi tura ait olduğu yalnız zaman damgasından tahmin edilebiliyordu.
"""
import unittest

from modules import diagnostics


class RequestIdInFailureTest(unittest.TestCase):

    def setUp(self):
        diagnostics._recent.clear()
        diagnostics.set_request_id("")

    def _fail(self, context):
        try:
            raise RuntimeError("gizli ayrinti")
        except RuntimeError:
            diagnostics.record_failure(context)

    def test_tur_kimligi_hata_satirinda_gorunur(self):
        diagnostics.set_request_id("rid-abc123")
        with self.assertLogs("jarvis", level="ERROR") as logs:
            self._fail("tests/test_diagnostics_request_id.py:bir")
        self.assertIn("rid=rid-abc123", logs.output[0])

    def test_kimlik_yoksa_rid_yazilmaz(self):
        with self.assertLogs("jarvis", level="ERROR") as logs:
            self._fail("tests/test_diagnostics_request_id.py:iki")
        self.assertNotIn("rid=", logs.output[0])

    def test_kimlik_temizlenir(self):
        diagnostics.set_request_id("a b!<c>")
        self.assertEqual(diagnostics.request_id(), "abc")
        diagnostics.set_request_id("")
        self.assertEqual(diagnostics.request_id(), "")


if __name__ == "__main__":
    unittest.main()
