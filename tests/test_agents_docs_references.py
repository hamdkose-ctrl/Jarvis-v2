"""docs/agents notları var olmayan kod yolunu güncelmiş gibi anlatmaz (T74)."""
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REF = re.compile(r"`((?:modules|webui|tests)/[\w./-]+\.(?:py|js))`")
RETIRED = ("kaldırıldı", "kaldırılması", "kaldırılan", "silindi", "silinen",
           "emekli", "tarihsel", "artık yok", "artık depoda yok")


def paragraphs(text):
    """(ilk satır numarası, paragraf) çiftleri; paragraf boş satırla biter."""
    block, start = [], 1
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip():
            if not block:
                start = number
            block.append(line)
        elif block:
            yield start, "\n".join(block)
            block = []
    if block:
        yield start, "\n".join(block)


class AgentsDocsReferencesTests(unittest.TestCase):
    def test_missing_code_references_are_marked_as_retired(self):
        problems = []
        for doc in sorted((ROOT / "docs" / "agents").glob("*.md")):
            for start, block in paragraphs(doc.read_text(encoding="utf-8")):
                refs = REF.findall(block)
                missing = [path for path in refs if not (ROOT / path).exists()]
                if missing and not any(marker in block for marker in RETIRED):
                    problems.append(f"{doc.relative_to(ROOT).as_posix()}:{start} " + ", ".join(missing))
        self.assertEqual(problems, [],
                         "Güncelmiş gibi anlatılan var olmayan kod yolu: " + "; ".join(problems))


if __name__ == "__main__":
    unittest.main()
