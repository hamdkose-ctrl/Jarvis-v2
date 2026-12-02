"""Bilgi koruyan kırpma: 413 sonrası eski mesajları atmak yerine "tutanaklı" olanları tutar.

`modules/llm.trim_for_request_limit` hızlıdır ama son `keep` mesaj dışındaki her şeyi
atar; kullanıcının beş mesaj önce verdiği yol/sayı/kod sessizce kaybolur (T122 ölçümü:
%22 korunum). Bu modül aynı kırpmayı yapar, sonra **atılmak üzere olan** mesajlardan
içinde hâlâ korunmamış yol/kod/sayı bulunanları geri ekler (en fazla `max_extra` tane,
en yeniden eskiye). Metin saklanmaz, yalnız seçim yapılır.
"""
from __future__ import annotations

from modules.compression_eval import extract
from modules.diagnostics import record_failure as _record_failure


def _facts(text: str) -> set:
    """Tutanak sayılan bilgiler: yol ve kod. 1-2 haneli sayılar elenir ("adim 3" gürültüsü)."""
    return {pair for pair in extract(text) if not (pair[0] == "sayi" and len(pair[1]) <= 2)}


def _content(row) -> str:
    try:
        return str(row.get("content") or "")
    except (AttributeError, TypeError, ValueError):
        return ""


def trim_preserving(msgs: list, keep: int = 4, max_extra: int = 3) -> list | None:
    """Sistem mesajı + son `keep` mesaj; artı kaybolacak tutanağı olan en fazla `max_extra`
    eski mesaj. Kırpma gerekmiyorsa `None` (çağıran taraf kırpma yapmaz).
    """
    rows = [m for m in msgs if isinstance(m, dict)]
    system = rows[:1] if rows and rows[0].get("role") == "system" else []
    rest = rows[len(system):]
    if len(rest) <= keep:
        return None
    kept = rest[-keep:]
    known = set()
    for row in system + kept:
        known |= _facts(_content(row))
    # Sonuç her zaman orijinalden küçük olsun: en az bir mesaj düşer.
    limit = min(max(0, int(max_extra or 0)), max(0, len(rest) - keep - 1))
    extra = []
    for row in reversed(rest[:-keep]):
        if len(extra) >= limit:
            break
        fresh = _facts(_content(row)) - known
        if fresh:
            extra.append(row)
            known |= fresh
    extra.reverse()
    return system + extra + list(kept)


def compare_trim(messages: list, *, keep: int = 4, baseline=None) -> dict:
    """Aynı sohbet için taban kırpma ile bu modülün korunumunu yan yana ölçer."""
    from modules import compression_eval as ce
    if baseline is None:
        from modules.llm import trim_for_request_limit as baseline
    try:
        once = ce.evaluate(messages, baseline, keep=keep)
        sonra = ce.evaluate(messages, lambda msgs, keep=4: trim_preserving(msgs, keep=keep), keep=keep)
    except (KeyError, TypeError, ValueError, OSError, RuntimeError):
        _record_failure("modules/context_trim.py:compare_trim")
        return {"baseline": None, "preserving": None}
    return {"baseline": once, "preserving": sonra}
