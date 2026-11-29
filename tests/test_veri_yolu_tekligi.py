"""Veri yolu tekliği: modüller `~/.jarvis` yolunu kendi başına türetmesin (T71)."""
import re
import unittest
from pathlib import Path

import config
from modules import memory_gate, pc_autonomy, pc_autonomy_queue, pc_files

MODUL = Path(__file__).resolve().parents[1] / "modules"
DESEN = re.compile(r"Path\.home\(\)\s*/\s*['\"]\.jarvis")

# Bu beş yol bilerek OS hesabı düzeyinde: iki ayrı Jarvis kurulumu aynı fiziksel
# kaynağı (tarayıcı profili, masaüstü, dosya, sağlayıcı okuması, etkileşim)
# paylaşırken çakışmayı engelliyorlar. Veri klasörüne taşınmaları yarışı bozar.
OS_HESABI = {
    "browser_agent.py", "desktop_agent.py", "file_resource_guard.py",
    "scheduler_resource_gate.py", "interactive_resource_gate.py",
}


class VeriYoluTekligi(unittest.TestCase):
    def test_modul_kendi_home_yolunu_turetmez(self):
        ihlal = []
        for dosya in sorted(MODUL.glob("*.py")):
            if dosya.name in OS_HESABI:
                continue
            for no, satir in enumerate(dosya.read_text(encoding="utf-8").splitlines(), 1):
                if DESEN.search(satir):
                    ihlal.append(f"{dosya.name}:{no}")
        self.assertEqual(ihlal, [], "Bunlar config.DATA_DIR kullanmalı: " + ", ".join(ihlal))

    def test_ortak_durum_dosyalari_veri_klasorunde(self):
        for yol in (pc_autonomy.REPORT_DIR, pc_autonomy_queue.QUEUE_FILE,
                    pc_files.SANDBOX, memory_gate.PIN_FILE):
            self.assertIn(str(config.DATA_DIR), str(yol))


if __name__ == "__main__":
    unittest.main()
