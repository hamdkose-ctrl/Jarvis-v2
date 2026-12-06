"""Retired authority and single Core target guards."""
import importlib.util
import re
import unittest
from pathlib import Path

import test_brain_closeout_a  # noqa: F401  (shared test stubs)
from modules import brain_core_map

MODULES = Path(__file__).resolve().parent.parent / "modules"


def _referencing(pattern):
    found = set()
    for path in MODULES.glob("*.py"):
        if re.search(pattern, path.read_text(encoding="utf-8")):
            found.add(path.name)
    return found


class CallerZeroGuards(unittest.TestCase):
    """PR10c: emeklilik fizikseldir. Silinen ikinci yetki yolları geri gelemez; yeni bir çağıran
    bu kilitleri anında kırar."""

    RETIRED_AUTHORITY_SOURCES = ("router.py", "work_modes.py", "freshness.py", "chat_translation.py")
    RETIRED_AUTHORITY_NAMES = ("router", "work_modes", "freshness", "chat_translation")

    def test_file_operations_have_one_core_target(self):
        # Final file cutover: normal Brain file operations use one Core file_action; old doc_* are gone.
        intents = {i for i, _ in brain_core_map.CORE_INTENTS.values()}
        self.assertIn("file_action", intents)
        self.assertFalse(intents & {"doc_summary", "doc_insight", "doc_convert", "doc_translate"})

    def test_retired_authority_files_are_physically_removed(self):
        for name in self.RETIRED_AUTHORITY_SOURCES:
            self.assertFalse((MODULES / name).exists(), name)
        for module in self.RETIRED_AUTHORITY_NAMES:
            self.assertIsNone(importlib.util.find_spec("modules." + module), module)

    def test_no_production_source_references_a_retired_authority(self):
        pattern = (r"import (?:modules\.)?(?:router|work_modes|freshness|chat_translation)\b|"
                   r"\bintent_router\.classify\(|\brouter\.classify\(|reference_context\(|_resolve_doc\(")
        self.assertEqual(_referencing(pattern), set())

    def test_doc_intents_have_no_producer_anywhere(self):
        self.assertEqual(_referencing(r'"doc_(?:summary|insight|convert|translate)"'), set())

    def test_legacy_classifier_call_sites_are_gone(self):
        self.assertEqual(_referencing(r"intent_router\.classify\(|router\.classify\("), set())


if __name__ == "__main__":
    unittest.main()
