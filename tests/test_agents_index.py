"""Alan rehberleri ana belgeden erişilebilir olmalı; başlık ve bölüm sayısı sözleşme değildir."""
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"\]\((docs/agents/[^)\s]+\.md)(?:#[^)\s]+)?\)")


class AgentsIndexTests(unittest.TestCase):
    def test_agents_index_links_all_area_notes(self):
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        links = LINK_RE.findall(agents)
        listed = set(links)
        actual = {
            path.relative_to(ROOT).as_posix()
            for path in (ROOT / "docs" / "agents").glob("*.md")
        }
        self.assertTrue(actual, "Alan rehberleri bulunamadı.")
        self.assertEqual(listed, actual,
                         f"Alan bağlantıları: eksik={sorted(actual - listed)}, fazla={sorted(listed - actual)}")
        for relpath in actual:
            with self.subTest(path=relpath):
                self.assertTrue((ROOT / relpath).read_text(encoding="utf-8").strip(),
                                "Alan rehberi boş.")


if __name__ == "__main__":
    unittest.main()
