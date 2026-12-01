"""T105: ComputerWorker pilotu gerçek UIA sınırlarını taşımalı.

Canlı bulgu (1 Aralık 2026, 14:05): `desktop_uia.ps1` kontrol satırında `bounds` yoktu;
gerçek Not Defteri (3 kontrol) ve Hesap Makinesi (88 kontrol) gözlemlerinde `bounds` 0/3 ve
0/88 geldi. `computer_worker_contract.measure_uia` sınırları zorunlu tuttuğu için iş
`ComputerWorkerContractError: UIA sınırları geçersiz.` ile düştü — yani pilot hiçbir gerçek
uygulamada tamamlanamıyordu. Testler yalnız sahte `bounds` ile geçiyordu.
"""
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import desktop_agent, task_workers

PS1 = Path(desktop_agent.__file__).with_name("desktop_uia.ps1")


class ComputerWorkerBoundsTests(unittest.TestCase):

    def test_uia_adapteri_gercek_sinirlari_olcer(self):
        source = PS1.read_text(encoding="utf-8")
        self.assertIn("BoundingRectangle", source)
        self.assertIn("bounds=@($bounds)", source)

    def test_gozlem_sinirlari_makbuza_tasir(self):
        snapshot = {
            "hwnd": 1, "pid": 2, "app": "notepad", "title": "Adsız - Not Defteri",
            "controls": [{"id": "1", "type": "Edit", "name": "Metin düzenleme",
                          "bounds": [10, 20, 300, 200]}],
        }
        observation = desktop_agent._read_only_observation(snapshot)
        self.assertEqual(observation["controls"][0]["bounds"], [10, 20, 300, 200])

    def test_sinirsiz_gozlem_uydurmaz_fail_closed_kalir(self):
        observation = {"window": {"app": "notepad", "title": "Adsız - Not Defteri"},
                       "controls": [{"automation_id": "", "name": "Metin", "type": "Edit",
                                     "bounds": None}]}
        task = {"id": "obs-1", "agent": "computer",
                "input": {"app": "notepad", "operation": "observe"},
                "execution": {"job_id": "job-1"}}
        with patch("modules.desktop_agent.run", return_value={
                "state": "done", "read_only": True, "observation": observation}):
            with self.assertRaises(ValueError) as caught:
                task_workers.computer_task("kullanici", task)
        self.assertIn("sınırları geçersiz", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
