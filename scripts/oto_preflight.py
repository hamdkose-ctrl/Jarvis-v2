"""Run the deterministic OTO pre-investment readiness checks."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules import oto_preflight  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="OTO ön yatırım hazırlık denetimi")
    parser.add_argument("--json", action="store_true", help="makine okunur rapor")
    args = parser.parse_args()
    report = oto_preflight.run()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        print(oto_preflight.render(report))
    return 0 if report["state"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
