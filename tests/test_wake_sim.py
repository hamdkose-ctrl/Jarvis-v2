import unittest

from modules import wake_sim


def event(ident, *, at=100.0, key="source", generation=1, version=2):
    return {"schema": "runtime_event.v1", "event_id": ident, "source_event_key": key,
            "source_generation": generation, "subject_version": version,
            "occurred_at": at, "kind": "timer", "payload": {"at": at}}


def subscription(*, after=50.0):
    return {"source_event_key": "source", "source_generation": 1,
            "subject_version": 2, "resume_token": "resume-1", "fresh_after": after}


class WakeSimulationTests(unittest.TestCase):
    def test_taze_olay_bir_kez_kabul(self):
        report = wake_sim.simulate([event("e1")], subscription())
        self.assertEqual(report["counts"]["accepted"], 1)
        self.assertEqual(report["seen"], ["e1"])
        self.assertEqual(report["state"], "running")

    def test_ayni_olay_yinelenen_sayilir(self):
        report = wake_sim.simulate([event("e1"), event("e1")], subscription())
        self.assertEqual(report["counts"]["accepted"], 1)
        self.assertEqual(report["counts"]["duplicate"], 1)

    def test_bayat_olay_kabul_edilmez(self):
        report = wake_sim.simulate([event("e1", at=10.0)], subscription())
        self.assertEqual(report["counts"]["accepted"], 0)
        self.assertEqual(report["counts"]["stale"], 1)
        self.assertEqual(report["seen"], [])

    def test_pause_sirasinda_olay_birikir_ve_kabul_edilmez(self):
        report = wake_sim.simulate([event("e1"), event("e2", at=101.0)], subscription(), paused=True)
        self.assertEqual(report["state"], "paused")
        self.assertEqual(report["counts"]["retained"], 2)
        self.assertEqual(report["counts"]["accepted"], 0)

    def test_pause_sirasinda_ayni_olay_tek_kez_birikir(self):
        report = wake_sim.simulate([event("e1"), event("e1")], subscription(), paused=True)
        self.assertEqual(report["counts"]["retained"], 1)
        self.assertEqual(len(report["retained"]), 1)

    def test_resume_birikeni_tek_degerlendirmeye_indirger(self):
        held = [event("old", at=90.0), event("new", at=100.0)]
        report = wake_sim.simulate([], subscription(), retained=held)
        self.assertEqual(report["counts"]["accepted"], 1)
        self.assertEqual(report["counts"]["coalesced"], 1)
        self.assertEqual(report["accepted"][0]["event_id"], "new")

    def test_biriktirme_siniri_en_yeniyi_tutar(self):
        rows = [event("e1", at=90.0), event("e2", at=100.0), event("e3", at=110.0)]
        report = wake_sim.simulate(rows, subscription(), paused=True, limit=2)
        self.assertEqual(report["counts"]["retained"], 2)
        self.assertEqual(report["counts"]["dropped"], 1)
        self.assertEqual([row["event_id"] for row in report["retained"]], ["e2", "e3"])

    def test_gorunmus_olay_pause_birikimine_girmez(self):
        report = wake_sim.simulate([event("e1")], subscription(), seen={"e1"}, paused=True)
        self.assertEqual(report["counts"]["retained"], 0)

    def test_gecersiz_olay_ve_sinir_reddedilir(self):
        with self.assertRaises(ValueError):
            wake_sim.simulate([{"event_id": "e1"}], subscription())
        with self.assertRaises(ValueError):
            wake_sim.simulate([event("e1")], subscription(), paused=True, limit=0)

    def test_ozet_olay_govdesi_yazmaz(self):
        report = wake_sim.simulate([event("gizli-event-id")], subscription())
        text = wake_sim.render(report)
        self.assertIn("1 kabul", text)
        self.assertNotIn("gizli-event-id", text)


if __name__ == "__main__":
    unittest.main()
