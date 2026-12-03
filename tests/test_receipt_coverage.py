"""Makbuz kapsamı: dış etki niyetlerinin kaçında doğrulanmış makbuz var (Faz 5 · 626)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import effect_journal, receipt_coverage


def _niyet(eid, job="is-1"):
    return {"schema": "effect_intent.v1", "effect_id": eid, "owner": "alice",
            "job_id": job, "command_id": "cmd-1", "capability_id": "publish",
            "capability_version": "1", "input_digest": "a" * 64}


def _makbuz(eid):
    return {"schema": "effect_receipt.v1", "effect_id": eid,
            "provider_receipt_ref": "ref-1", "verified": True}


class MakbuzKapsami(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.root = self.dir / "isler"
        self.root.mkdir()
        self.patch = patch.object(receipt_coverage, "_paths",
                                  side_effect=lambda owner: sorted(self.root.glob("*.effects.json")))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def _yaz(self, ad, niyetler, makbuzlu=()):
        journal = effect_journal.PersistentJournal(self.root / (ad + ".effects.json"))
        for eid in niyetler:
            journal.record_intent(_niyet(eid, ad))
        for eid in makbuzlu:
            journal.record_receipt(_makbuz(eid))

    def test_hic_etki_yoksa_satir_yok(self):
        self.assertIsNone(receipt_coverage.line("alice"))
        self.assertEqual(receipt_coverage.scan("alice")["intents"], 0)

    def test_makbuzlu_niyetler_sayilir(self):
        self._yaz("is-1", ("e1", "e2"), ("e1",))
        toplam = receipt_coverage.scan("alice")
        self.assertEqual((toplam["jobs"], toplam["intents"], toplam["receipts"]), (1, 2, 1))
        self.assertEqual(toplam["pending"], [{"job": "is-1", "pending": 1}])
        self.assertEqual(toplam["ratio"], 0.5)

    def test_satir_metni_bekleyeni_yazar(self):
        self._yaz("is-1", ("e1", "e2"), ("e1",))
        metin = receipt_coverage.line("alice")
        self.assertIn("2 dış etki niyetinden 1 tanesinde", metin)
        self.assertIn("%50", metin)
        self.assertIn("1 bekliyor", metin)

    def test_bozuk_dosya_taramayi_dusurmez(self):
        self._yaz("is-1", ("e1",), ("e1",))
        (self.root / "bozuk.effects.json").write_text("{", encoding="utf-8")
        toplam = receipt_coverage.scan("alice")
        self.assertEqual(toplam["broken"], 1)
        self.assertEqual(toplam["intents"], 1)
        self.assertIn("bozuk dosya", receipt_coverage.line("alice"))

    def test_tum_makbuzlar_tam_kapsam(self):
        self._yaz("is-1", ("e1",), ("e1",))
        self.assertEqual(receipt_coverage.scan("alice")["ratio"], 1.0)
        self.assertNotIn("bekliyor", receipt_coverage.line("alice"))

    def test_saglik_raporunda_makbuz_satiri_gorunur(self):
        from modules import llm, service_health
        token = llm._key_context.set("alice")
        self.addCleanup(llm._key_context.reset, token)
        with patch.object(service_health, "DATA_DIR", self.dir):
            with patch.object(receipt_coverage, "line", return_value="Makbuz kapsamı: deneme."):
                metin = service_health.report("alice")
        self.assertIn("Makbuz kapsamı: deneme.", metin)


if __name__ == "__main__":
    unittest.main()
