"""Core güvenlik şeması (A10): tek izin karar noktası.

Kullanıcı kararı: "Brain anlar, Core izin verir, el yapar." Bugün risk kontrolü,
sandbox sınırı ve bütçe ayrı modüllerde dağılmıştı; burada tek karara indirilir.

`decide(action)` → serbest | ask | forbid. Yan etki yaratmaz, izin vermez; yalnız
mevcut sahiplerin (onay akışı, sandbox) kararını tek yerde toplar.
"""
from __future__ import annotations

from pathlib import Path

from config import DATA_DIR
from modules import effect_risk

RISKY = ("sil", "kaldır", "ödeme", "gönder", "onayla", "paylaş", "yayınla", "iptal", "sıfırla")
FORBIDDEN = ("şifre", "password", "banka", "kredi kartı", "cvv", "pin kodu")
SANDBOX = DATA_DIR / "sandbox"


def _fold(text: str) -> str:
    table = str.maketrans("ıİşŞçÇğĞüÜöÖ", "iissccgguuoo")
    return " ".join(str(text or "").casefold().translate(table).split())


def decide(action: dict) -> dict:
    """Eylem için tek karar: Effect/Risk Matrix + {'verdict': free|ask|forbid}."""
    assessment = effect_risk.assess(action)
    verdict = ("forbid" if assessment["risk"] == effect_risk.CRITICAL
               else "ask" if assessment["requires_approval"] else "free")
    return {**assessment, "verdict": verdict, "reason": assessment["reason"]}


def _inside_sandbox(path: str) -> bool:
    try:
        return Path(path).expanduser().resolve().is_relative_to(SANDBOX.resolve())
    except (OSError, ValueError):
        from modules.diagnostics import record_failure as _record_failure
        _record_failure("modules/core_policy.py:_inside_sandbox")
        return False


def allow_write(path: str) -> bool:
    return _inside_sandbox(path)
