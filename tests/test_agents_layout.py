"""Ana ajan rehberinin kısa kalması ve kaldırılmış haber kaynağının tarihsel kaydı."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 40_000


class AgentsLayoutTests(unittest.TestCase):
    def test_agents_md_stays_short(self):
        text = (ROOT / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertTrue(text.strip(), 'Ana ajan rehberi boş.')
        self.assertLess(len(text.encode('utf-8')), LIMIT,
                        'AGENTS.md büyüdü; alana özgü ayrıntıyı docs/agents/ altına taşı.')

    def test_gdelt_is_marked_historical_in_news_note(self):
        note = (ROOT / 'docs' / 'agents' / 'haber.md').read_text(encoding='utf-8')
        self.assertIn("GDELT Hamdi'nin kararıyla kaldırıldı", note)
        self.assertIn('Geçerli kural', note)


if __name__ == '__main__':
    unittest.main()
