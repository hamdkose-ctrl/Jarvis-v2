"""Tekrar kosu degerlendirmesi (Faz 5).

Kullanim: python -X utf8 scripts/repeated_run_eval.py --pattern test_pii_smoke.py --repeat 3
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules import repeated_run_eval  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(repeated_run_eval.main())
