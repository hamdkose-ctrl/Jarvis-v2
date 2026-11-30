"""Hızlı yol (belge-only) ajan doküman testlerini atlamaz (T88)."""
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github' / 'workflows' / 'testler-windows.yml'


def _steps():
    veri = yaml.safe_load(WORKFLOW.read_text(encoding='utf-8'))
    return veri['jobs']['testler-windows']['steps']


class FastLaneDocTestsTestleri(unittest.TestCase):
    def test_hizli_yolda_ajan_dokuman_testleri_kosar(self):
        eslesen = [s for s in _steps()
                   if "steps.sinif.outputs.agir == 'false'" in str(s.get('if', ''))
                   and 'test_agents_' in str(s.get('run', ''))]
        self.assertEqual(len(eslesen), 1, 'hızlı yolda ajan doküman testi adımı yok')

    def test_tam_paket_adimi_bozulmadi(self):
        adimlar = [s for s in _steps() if s.get('name') == 'Tam doğrulama (Python, JavaScript ve smoke)']
        self.assertEqual(len(adimlar), 1)
        self.assertEqual(adimlar[0]['if'], "steps.sinif.outputs.agir != 'false'")


if __name__ == '__main__':
    unittest.main()
