"""Sıkıştırma kalitesi ölçümü: uzun sohbet kısaltılınca hangi bilgiler kalıyor?

Jarvis 413 aldığında `modules/llm.trim_for_request_limit` gövdeyi sistem mesajı + son
birkaç mesaja indirir. Bu modül kırpmayı **ölçer**: metinden sayı, yol ve kod şeklindeki
"tutanak" bilgileri çıkarır, kırpma öncesi ve sonrasında kaçının kaldığına bakar. Kayıp
örneklerin metni saklanmaz; yalnız kategori sayıları tutulur.

Sonuç: `tam` (hepsi kaldı), `kismi` (yarısından fazlası), `zayif` (yarısından azı),
`bos` (ölçülecek bilgi yok), `atlandi` (sıkıştırıcı kırpma yapmadı / hata verdi).
"""
from __future__ import annotations

import re

from modules.diagnostics import record_failure as _record_failure

_NUM = re.compile(r"\b\d[\d.,:]*\b")
_PATH = re.compile(r"[A-Za-z]:\\[^\s\"']+|~/[^\s\"']+|\s/[\w.-]+/[^\s\"']+")
_CODE = re.compile(r"(?<!\w)(?:[A-Z]{2,}-\d+|#\d+|T\d{2,4}|pid\s?\d+)(?!\w)")


def extract(text: str) -> list[tuple[str, str]]:
    """Metinden (kategori, değer) çiftleri çıkarır: sayı, yol, kod."""
    try:
        data = str(text or "")
    except (TypeError, ValueError):
        return []
    found = []
    for kind, pattern in (("yol", _PATH), ("kod", _CODE), ("sayi", _NUM)):
        for hit in pattern.findall(data):
            value = hit.strip().rstrip(".,:;")
            if value:
                found.append((kind, value))
    return found


def evaluate(messages: list, compressor, *, keep: int = 4) -> dict:
    """Mesajları `compressor(messages, keep=keep)` ile sıkıştırıp bilgi kaybını ölçer.
    
    Sıkıştırıcı `None` dönerse (kırpma gerekmedi) sonuç `atlandi`; bu "kayıp yok" değil,
    "ölçüm yapılmadı" demektir.
    """
    rows = [m for m in (messages or []) if isinstance(m, dict)]
    text_before = " ".join(str(m.get("content") or "") for m in rows)
    try:
        shrunk = compressor([dict(m) for m in rows], keep=keep)
    except (KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
        _record_failure("modules/compression_eval.py:evaluate")
        return {"verdict": "atlandi", "reason": type(exc).__name__, "ratio": None}
    if shrunk is None:
        return {"verdict": "atlandi", "reason": "kucultme_gerekmedi", "ratio": None}
    text_after = " ".join(str(m.get("content") or "") for m in shrunk if isinstance(m, dict))
    return compare_facts(extract(text_before), extract(text_after))


def compare_facts(before: list, after: list) -> dict:
    """Bilgi listelerini karşılaştırır; aynı değer ikinci kez sayılmaz."""
    total = len(before)
    pool = list(after)
    kept = 0
    lost = {}
    for kind, value in before:
        if (kind, value) in pool:
            pool.remove((kind, value))
            kept += 1
        else:
            lost[kind] = lost.get(kind, 0) + 1
    if total == 0:
        return {"verdict": "bos", "kept": 0, "total": 0, "ratio": None, "lost": {}}
    ratio = round(kept / total, 3)
    verdict = "tam" if kept == total else ("kismi" if ratio >= 0.5 else "zayif")
    return {"verdict": verdict, "kept": kept, "total": total, "ratio": ratio,
        "before": _counts(before), "after": _counts(after), "lost": lost}


def _counts(facts: list) -> dict:
    out = {}
    for kind, _value in facts:
        out[kind] = out.get(kind, 0) + 1
    return out


def _lost_text(lost: dict) -> str:
    if not lost:
        return "yok"
    return ", ".join(f"{kind} {count}" for kind, count in sorted(lost.items()))


def summarize(result: dict) -> str:
    """Tek satırlık Türkçe özet; ölçüm yapılmadıysa bunu açıkça söyler."""
    data = result or {}
    verdict = data.get("verdict")
    if verdict == "atlandi":
        return "Sıkıştırma: ölçüm atlandı (" + str(data.get("reason") or "bilinmiyor") + ")"
    if verdict == "bos":
        return "Sıkıştırma: ölçülecek sayı/yol/kod yok"
    total, kept = data.get("total", 0), data.get("kept", 0)
    yuzde = int(round(100 * (data.get("ratio") or 0)))
    return (f"Sıkıştırma: %{yuzde} bilgi korundu ({kept}/{total}); durum {verdict}; "
        f"kayıp " + _lost_text(data.get("lost") or {}))
