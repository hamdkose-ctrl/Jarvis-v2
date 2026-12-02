"""Aynı değerlendirmeyi birkaç kez koşup sonucun değişip değişmediğini ölçer (Faz 5).

Tek koşu "geçti" demek yeterli değil: aynı test/iş ikinci kez koşulduğunda da aynı
sonucu vermeli. Bu modül koşuları sırayla çalıştırır, her koşunun çıktısından süre
satırlarını atarak kararlı bir imza üretir ve koşular arasında fark olup olmadığını
söyler. Hiçbir ağ veya model çağrısı yapmaz.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_TIMEOUT = 1800
_DURATION = re.compile(r"^Ran \d+ tests? in [0-9.]+s\s*$", re.MULTILINE)
_FAILURE = re.compile(r"^(FAIL|ERROR):\s*(.+)$", re.MULTILINE)


def signature(output: str) -> str:
    """Çıktının süreden bağımsız özeti; aynı sonuç aynı imzayı verir."""
    text = (output or "").replace("\r\n", "\n").replace("\r", "\n")
    text = _DURATION.sub("Ran N tests in <sure>s", text)
    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def failure_line(output: str) -> str:
    """Rapora girecek tek satır: ilk FAIL/ERROR, yoksa son dolu satır."""
    match = _FAILURE.search(output or "")
    if match:
        return (match.group(1) + ": " + match.group(2)).strip()[:160]
    lines = [line.strip() for line in (output or "").splitlines() if line.strip()]
    return (lines[-1] if lines else "")[:160]


def run_once(pattern: str, *, tests_dir, python=None, timeout: int = DEFAULT_TIMEOUT) -> dict:
    """Bir test kalıbını bir kez koşar; karar, süre, imza ve hata satırı döner."""
    tests_dir = Path(tests_dir)
    command = [python or sys.executable, "-X", "utf8", "-m", "unittest", "discover",
               "-s", str(tests_dir), "-p", str(pattern)]
    started = time.monotonic()
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, cwd=str(tests_dir.parent))
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": "timeout", "seconds": round(time.monotonic() - started, 1),
                "signature": "timeout", "tail": "sure siniri asildi"}
    except OSError:
        return {"ok": False, "code": "start", "seconds": round(time.monotonic() - started, 1),
                "signature": "start", "tail": "kosu baslatilamadi"}
    output = (proc.stdout or "") + (proc.stderr or "")
    return {"ok": proc.returncode == 0, "code": str(proc.returncode),
            "seconds": round(time.monotonic() - started, 1),
            "signature": signature(output), "tail": failure_line(output)}


def compare(runs: list[dict]) -> dict:
    """Koşular aynı kararı ve aynı imzayı verdiyse kararlı sayılır."""
    first = runs[0] if runs else {}
    differing = [index + 1 for index, run in enumerate(runs)
                 if run.get("signature") != first.get("signature") or bool(run.get("ok")) != bool(first.get("ok"))]
    return {"runs": len(runs), "stable": not differing,
            "ok": bool(first.get("ok")) and not differing,
            "differing": differing}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Ayni test kalibini N kez kosup kararliligi olcer.")
    parser.add_argument("--pattern", required=True, help="unittest kalibi, or. test_pii_smoke.py")
    parser.add_argument("--repeat", type=int, default=3, help="kosu sayisi (varsayilan 3)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="kosu basina saniye")
    parser.add_argument("--tests", default=str(Path(__file__).resolve().parents[1] / "tests"))
    parser.add_argument("--json", default="", help="sonucu bu dosyaya JSON yaz")
    args = parser.parse_args(argv)
    if args.repeat < 2:
        parser.error("--repeat en az 2 olmali; tek kosu karsilastirilamaz.")
    runs = []
    for index in range(args.repeat):
        run = run_once(args.pattern, tests_dir=Path(args.tests), timeout=args.timeout)
        runs.append(run)
        print(f"{index + 1}/{args.repeat}: ok={run['ok']} {run['seconds']}s imza={run['signature']} {run['tail']}")
    verdict = compare(runs)
    if verdict["stable"] and verdict["ok"]:
        print(f"SONUC: {verdict['runs']}/{verdict['runs']} ayni, hepsi gecti (kararli).")
    elif verdict["stable"]:
        print(f"SONUC: {verdict['runs']}/{verdict['runs']} ayni ama kirmizi (kararli kirik).")
    else:
        print(f"SONUC: sonuclar farkli; sapan kosular: {verdict['differing']} (kararsiz).")
    if args.json:
        Path(args.json).write_text(json.dumps({"runs": runs, "verdict": verdict}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    return 0 if verdict["stable"] and verdict["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
