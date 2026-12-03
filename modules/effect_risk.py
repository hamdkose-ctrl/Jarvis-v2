"""Core Effect/Risk Matrix: bir eylemin etkisini ve risk sınıfını tek yerde belirler.

Bu modül karar vermez, ağ çağrısı yapmaz ve yan etki üretmez. Yalnız `core_policy`
gibi karar sahiplerine yapılandırılmış bir değerlendirme sunar. Risk sınıfı Brain
tarafından değil bu matris tarafından belirlenir.

`assessment` alanları: `effect`, `risk`, `reversible`, `external`,
`requires_approval`, `reason`.
"""
from __future__ import annotations

from pathlib import Path

from config import DATA_DIR
from modules import privacy
from modules.diagnostics import record_failure as _record_failure

READ = "read"
LOCAL_WRITE = "local_write"
UI = "ui"
OUTBOUND = "outbound"
DESTRUCTIVE = "destructive"
CREDENTIAL = "credential"
UNKNOWN = "unknown"
EFFECTS = (READ, LOCAL_WRITE, UI, OUTBOUND, DESTRUCTIVE, CREDENTIAL, UNKNOWN)

NONE = "none"
LOW = "low"
MEDIUM = "medium"
HIGH = "high"
CRITICAL = "critical"
RISKS = (NONE, LOW, MEDIUM, HIGH, CRITICAL)

SANDBOX = DATA_DIR / "sandbox"

RISKY = ("sil", "kaldır", "ödeme", "gönder", "onayla", "paylaş", "yayınla",
         "iptal", "sıfırla", "temizle")
FORBIDDEN = ("şifre", "password", "banka", "kredi kartı", "cvv", "pin kodu")
_DESTRUCTIVE_WORDS = ("sil", "kaldır", "iptal", "sıfırla", "temizle", "format")
_DESTRUCTIVE_KINDS = ("delete", "remove", "sil", "kaldır", "reset", "format")
_OUTBOUND_KINDS = ("send", "message", "mail", "email", "publish", "share", "post",
                   "webhook", "upload", "form_submit", "api_write", "payment",
                   "submit", "yayınla", "paylaş", "gönder", "ödeme")
_QUERY_KINDS = ("search_query", "search", "model_call", "model", "http_request",
                "http", "fetch")
_UI_KINDS = ("click", "type", "press", "select", "fill", "tıkla", "yaz", "bas", "seç")
_LOCAL_WRITE_KINDS = ("save", "write", "move", "copy", "rename", "organize", "create",
                      "mkdir", "kaydet", "yaz", "taşı", "kopyala",
                      "yeniden adlandır", "düzenle", "oluştur")
_READ_KINDS = ("read", "open", "list", "search", "oku", "aç", "listele", "ara",
               "http_get", "model")


def _fold(text: object) -> str:
    table = str.maketrans("ıİşŞçÇğĞüÜöÖ", "iissccgguuoo")
    return " ".join(str(text or "").casefold().translate(table).split())


def _inside_sandbox(path: object) -> bool:
    try:
        return Path(str(path)).expanduser().resolve().is_relative_to(SANDBOX.resolve())
    except (OSError, ValueError):
        _record_failure("modules/effect_risk.py:_inside_sandbox")
        return False


def _assessment(effect: str, risk: str, *, reversible: bool, external: bool,
                requires_approval: bool, reason: str) -> dict:
    return {"effect": effect if effect in EFFECTS else UNKNOWN,
            "risk": risk if risk in RISKS else CRITICAL,
            "reversible": bool(reversible),
            "external": bool(external),
            "requires_approval": bool(requires_approval),
            "reason": str(reason)}


def _has_word(text: str, words: tuple[str, ...]) -> bool:
    return any(word in text for word in (_fold(item) for item in words))


def _credential_probe(action: dict) -> str:
    return " ".join(str(action.get(key) or "")
                    for key in ("label", "target", "destination", "text", "body", "url", "headers"))


def _classify(kind: str, label: str) -> tuple[str, str, bool, bool]:
    if _has_word(kind, _DESTRUCTIVE_KINDS):
        return DESTRUCTIVE, HIGH, False, False
    if _has_word(kind, _OUTBOUND_KINDS):
        return OUTBOUND, HIGH, False, True
    if _has_word(kind, _QUERY_KINDS):
        if "search" in kind or "search_query" in kind:
            return OUTBOUND, MEDIUM, True, True
        return READ, NONE, True, False
    if _has_word(kind, _UI_KINDS):
        return UI, MEDIUM, True, False
    if _has_word(kind, _LOCAL_WRITE_KINDS):
        return LOCAL_WRITE, LOW, True, False
    if _has_word(kind, _READ_KINDS):
        return READ, NONE, True, False
    return UNKNOWN, MEDIUM, True, False


def assess(action: dict) -> dict:
    """Bir eylem için etki/risk değerlendirmesi döndürür; yan etki üretmez."""
    action = action if isinstance(action, dict) else {}
    kind = _fold(action.get("kind") or action.get("capability") or "")
    label = _fold(action.get("label") or action.get("target") or "")
    text = f"{kind} {label}".strip()
    path = action.get("path")
    if _has_word(text, FORBIDDEN) or privacy.has_credential(_credential_probe(action)):
        return _assessment(CREDENTIAL, CRITICAL, reversible=False, external=False,
                          requires_approval=False,
                          reason="Kimlik bilgisi/parola dış etkiye giremez.")
    if path and not _inside_sandbox(path):
        return _assessment(LOCAL_WRITE, CRITICAL, reversible=False, external=False,
                          requires_approval=False,
                          reason="Yazma yalnız deneme klasörüne (~/.jarvis/sandbox).")
    effect, risk, reversible, external = _classify(kind, label)
    if risk != CRITICAL and _has_word(text, _DESTRUCTIVE_WORDS):
        effect, risk, reversible, external = DESTRUCTIVE, HIGH, False, external
    elif risk != CRITICAL and _has_word(text, RISKY):
        effect, risk, reversible, external = OUTBOUND, HIGH, False, True
    if risk == HIGH:
        reason = "Geri alınamaz dış etki: önce onay." if external else "Geri alınamaz etki: önce onay."
    elif effect == READ:
        reason = "Okuma veya geri alınabilir adım."
    elif effect == LOCAL_WRITE:
        reason = "Deneme klasöründe geri alınabilir yazma."
    elif effect == UI:
        reason = "Arayüz etkisi; geri alınabilir adım."
    elif effect == OUTBOUND:
        reason = "Dışa sorgu; veri sınıfı egress kapısında denetlenir."
    else:
        reason = "Bilinmeyen etki; onay istenmez."
    return _assessment(effect, risk, reversible=reversible, external=external,
                      requires_approval=risk == HIGH, reason=reason)
