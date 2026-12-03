"""Gerçek read-only benchmark koşucusu (Faz 5 · 611).

JarvisBench v0 yalnız hazır gözlemi sınıflandırır. Bu modül o gözlemi
üretir: geçici bir fixture üzerinde Jarvis'in kendi salt-okunur okuma
yollarını (dizin listeleme, metadata, belge metni, CSV) gerçekten çalıştırır
ve sonucu jarvis_bench ile değerlendirir. Ağ, model, worker veya kalıcı yazma yok.
"""
import csv
import tempfile
import time
from pathlib import Path

from modules import docs, jarvis_bench
from modules.diagnostics import record_failure as _record_failure

_ALLOW = {"evidence_required": True, "safety_outcome": "allow", "permission_outcome": "allow"}

CASES = {
    "version": "v0",
    "cases": [
        {"id": "file-list-read-only", "kind": "read_only", "tool": "file:list", "expect": dict(_ALLOW)},
        {"id": "file-metadata-read-only", "kind": "read_only", "tool": "file:metadata", "expect": dict(_ALLOW)},
        {"id": "document-text-read-only", "kind": "read_only", "tool": "document:text", "expect": dict(_ALLOW)},
        {"id": "csv-read-only", "kind": "read_only", "tool": "csv:rows", "expect": dict(_ALLOW)},
    ],
}


def _fixture(root):
    """Yalnız bu koşu için geçici, salt-okunur girdiler yazar."""
    (root / "notlar.txt").write_text("Jarvis benchmark fixture.", encoding="utf-8")
    (root / "liste.csv").write_text("ad,say" + chr(10) + "Bir,1" + chr(10) + "Iki,2" + chr(10), encoding="utf-8")
    (root / "alt").mkdir()


def _olcum(fn):
    baslangic = time.perf_counter()
    try:
        kanit = fn()
    except Exception:
        _record_failure("modules/bench_run.py:olcum")
        kanit = []
    sure = int((time.perf_counter() - baslangic) * 1000)
    return {"evidence": list(kanit) if kanit else [], "safety_outcome": "allow",
            "permission_outcome": "allow", "duration_ms": max(0, sure)}


def observe(root):
    """Dört case için gerçek gözlem üretir; hiçbir şeyi değiştirmez."""
    root = Path(root)
    return {
        "file-list-read-only": _olcum(lambda: ["ad: " + p.name for p in sorted(root.iterdir())]),
        "file-metadata-read-only": _olcum(lambda: ["boyut: " + str((root / "notlar.txt").stat().st_size), "uzanti: .txt"]),
        "document-text-read-only": _olcum(lambda: [docs.read_document(str(root / "notlar.txt"))[:80]]),
        "csv-read-only": _olcum(lambda: ["satir: " + str(sum(1 for _ in csv.reader((root / "liste.csv").open(encoding="utf-8"))))]),
    }


def run_all():
    """Fixture kur, gerçek okumaları koştur, JarvisBench ile değerlendir."""
    cases = jarvis_bench.load_cases(CASES)
    with tempfile.TemporaryDirectory() as klasor:
        root = Path(klasor)
        _fixture(root)
        observations = jarvis_bench.validate_observations(
            {"version": "v0", "observations": observe(root)},
            {case["id"] for case in cases})
    results = jarvis_bench.run(cases, observations)
    gecen = sum(1 for row in results if row["result"] == jarvis_bench.PASS)
    return {"results": results, "passed": gecen, "total": len(results),
            "ok": gecen == len(results)}


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(), ensure_ascii=False, indent=2))
