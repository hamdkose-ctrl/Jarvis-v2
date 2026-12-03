"""Resolved pip kurulumu düşerse kullanılabilir paketleri tek tek kurar."""
from __future__ import annotations
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from release_guard import _record_failure

LOCK = ROOT / "requirements.lock.txt"
BUNDLE = ROOT / "requirements-bundle.txt"


def _expand(path, seen=None):
    seen = set() if seen is None else seen
    path = Path(path).resolve()
    if path in seen or not path.is_file():
        return
    seen.add(path)
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("-r "):
            child = line[3:].strip().strip('"').strip("'")
            yield from _expand(path.parent / child, seen)
            continue
        if line.startswith("-"):
            continue
        yield line


def specs(lock=LOCK, bundle=BUNDLE):
    found, seen = [], set()
    for path in (lock, bundle):
        for spec in _expand(path):
            key = spec.casefold()
            if key not in seen:
                seen.add(key)
                found.append(spec)
    return found


def _reason(completed):
    text = (completed.stderr or completed.stdout or "pip hatasi").strip()
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    return (lines[-1] if lines else "pip hatasi")[:220]


def install(items, *, run=None):
    """Her paketi ayrı dener; bir paketin hatası diğerlerini durdurmaz."""
    run = run or subprocess.run
    failures = []
    for spec in items:
        try:
            completed = run(
                [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                 "--no-input", "--progress-bar", "off", "-c", str(LOCK), spec],
                cwd=ROOT, capture_output=True, text=True, timeout=180,
            )
        except Exception as exc:
            _record_failure("scripts/kurulum_paketleri.py:install")
            failures.append((spec, type(exc).__name__))
            print("EKSIK:", spec, "-", type(exc).__name__, flush=True)
            continue
        if completed.returncode:
            reason = _reason(completed)
            failures.append((spec, reason))
            print("EKSIK:", spec, "-", reason, flush=True)
        else:
            print("OK:", spec, flush=True)
    return failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true", help="Yalnız paket listesini göster")
    args = parser.parse_args()
    items = specs()
    if args.list:
        print("\n".join(items), flush=True)
        return 0
    failures = install(items)
    if failures:
        print("%d paket atlandi; cekirdek dogrulamasi devam ediyor." % len(failures), flush=True)
        return 2
    print("Tum paketler kuruldu.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
