"""Dışa çıkış (egress) sözleşmesi: hedef + amaç + veri sınıfı + işlem + izin.

Bu modül sağlayıcı seçmez ve kendi başına ağ çağrısı yapmaz. Yalnız tek bir
outbound işlemin sözleşmeye uygunluğunu değerlendirir; karar fail-closed:

* Sınıfsız veya tanınmayan veri PRIVATE sayılır.
* RESTRICTED (secret/credential/parola) hiçbir dış hedefe çıkmaz.
* PRIVATE veri yalnız yerel hedefe veya açık izinle dış hedefe çıkar.
* PUBLIC etiketi ``privacy_sources.mark_public`` ile üretilmiş olmalıdır;
  düz metin/dict etiketi PUBLIC sayılmaz.
* Kaynak izi (taint) korunur: PUBLIC + PRIVATE birleşimi PRIVATE, secret ile
  birleşimi RESTRICTED olur.

Log/denetim tarafı için ``redact_for_log`` kullanılır; credential hiçbir
rapor/URL/query/header içine yazılmaz.
"""
from __future__ import annotations

from typing import Any, Iterable

from modules import privacy, privacy_sources
from modules.diagnostics import record_failure as _record_failure

PUBLIC = "PUBLIC"
CONVERSATION = "CONVERSATION"
PRIVATE = "PRIVATE"
RESTRICTED = "RESTRICTED"
CLASSES = (PUBLIC, CONVERSATION, PRIVATE, RESTRICTED)
_RANK = {PUBLIC: 0, CONVERSATION: 1, PRIVATE: 2, RESTRICTED: 3}

MODEL_CALL = "model_call"
HTTP_REQUEST = "http_request"
SEARCH_QUERY = "search_query"
FORM_SUBMIT = "form_submit"
UPLOAD = "upload"
MESSAGE_SEND = "message_send"
WEBHOOK = "webhook"
API_WRITE = "api_write"
OPERATIONS = frozenset({MODEL_CALL, HTTP_REQUEST, SEARCH_QUERY, FORM_SUBMIT,
                        UPLOAD, MESSAGE_SEND, WEBHOOK, API_WRITE})

_LOCAL_HOSTS = frozenset({"ollama", "local", "localhost", "127.0.0.1", "::1"})
_AUTH_HEADERS = frozenset({"authorization", "proxy-authorization", "cookie",
                           "x-api-key", "api-key", "x-auth-token", "x-access-token"})


class EgressDenied(ValueError):
    """Tek bir egress işlemi politika nedeniyle reddedildi."""

    def __init__(self, reason_code: str, reason: str, data_class: str = PRIVATE):
        super().__init__(reason)
        self.reason_code = str(reason_code)
        self.reason = str(reason)
        self.data_class = data_class if data_class in CLASSES else PRIVATE


def _deny(code: str, reason: str, data_class: str) -> dict:
    return {"ok": False, "reason_code": str(code), "reason": str(reason),
            "data_class": data_class if data_class in CLASSES else PRIVATE}


def _allow(data_class: str, *, local: bool = False) -> dict:
    return {"ok": True, "reason_code": None, "reason": "Egress sözleşmeye uygun.",
            "data_class": data_class, "local": bool(local)}


def strictest(*classes: str) -> str:
    """Birden çok kaynağın en kısıtlayıcı sınıfını döndürür."""
    values = [value for value in classes if value in _RANK]
    if not values:
        return PRIVATE
    return max(values, key=lambda value: _RANK[value])


def _is_local(destination: str) -> bool:
    text = str(destination or "").strip().casefold()
    if not text:
        return False
    if "://" in text:
        from urllib.parse import urlsplit
        try:
            host = (urlsplit(text).hostname or "").casefold()
        except ValueError:
            return False
        return host in _LOCAL_HOSTS or host.startswith("127.")
    return text in _LOCAL_HOSTS or text.startswith("127.")


def _has_secret(text: object) -> bool:
    if not isinstance(text, str) or not text:
        return False
    try:
        return privacy.redact(text, force=True) != text
    except Exception:
        _record_failure("modules/egress_gate.py:_has_secret")
        return True


def _scan_payload(value: Any, *, depth: int = 0) -> bool:
    """Gizli değer veya credential anahtarı taşıyan herhangi bir parça var mı?"""
    if depth > 6:
        return True
    if isinstance(value, str):
        return _has_secret(value)
    if isinstance(value, (bytes, bytearray)):
        try:
            return _has_secret(bytes(value).decode("utf-8", "replace"))
        except Exception:
            _record_failure("modules/egress_gate.py:_scan_payload")
            return True
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).strip().casefold() in _AUTH_HEADERS:
                return True
            if _scan_payload(item, depth=depth + 1):
                return True
        return False
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(_scan_payload(item, depth=depth + 1) for item in value)
    return False


def _item_payload(item: object) -> object:
    if type(item) is privacy_sources.Labeled:
        return item.payload
    return item


def classify(items: Iterable[object] = (), *, fallback: str = CONVERSATION) -> str:
    """Kaynaklardan veri sınıfı; secret varsa RESTRICTED, aksi hâlde en kısıtlayıcı."""
    rows = list(items)
    if not rows:
        return fallback if fallback in CLASSES else PRIVATE
    if any(_scan_payload(_item_payload(item)) for item in rows):
        return RESTRICTED
    try:
        route = privacy_sources.classify(rows)
    except Exception:
        _record_failure("modules/egress_gate.py:classify")
        return PRIVATE
    return PUBLIC if route is privacy_sources.RouteClass.PUBLIC else PRIVATE


def check(*, destination: str, purpose: str, operation: str,
          data_class: str = PRIVATE, data_items: Iterable[object] = (),
          text: object = None, url: object = None, body: object = None,
          headers: object = None,
          permission=None, provider_policy=None) -> dict:
    """Tek outbound işlemi değerlendirir; sonucu sözlük olarak döndürür."""
    wanted = str(operation or "")
    if wanted not in OPERATIONS:
        return _deny("EGRESS_OPERATION_INVALID", "Egress işlem türü geçersiz.", PRIVATE)
    if not str(destination or "").strip():
        return _deny("EGRESS_DESTINATION_MISSING", "Egress hedefi boş.", PRIVATE)
    if not str(purpose or "").strip():
        return _deny("EGRESS_PURPOSE_MISSING", "Egress amacı boş.", PRIVATE)
    if _has_secret(destination) or _scan_payload(destination):
        return _deny("EGRESS_SECRET_IN_PAYLOAD", "Hedef adresi gizli değer taşıyor.", PRIVATE)
    current = data_class if data_class in CLASSES else PRIVATE
    if permission is not None and not isinstance(permission, bool) and not callable(permission):
        return _deny("EGRESS_PERMISSION_INVALID", "Egress izni bool veya callable olmalı.", PRIVATE)
    if data_items:
        current = strictest(current, classify(data_items, fallback=current))
    if any(_has_secret(piece) or _scan_payload(piece)
           for piece in (text, url, body)):
        current = RESTRICTED
    if headers is not None and _scan_payload(headers):
        return _deny("EGRESS_CREDENTIAL_HEADER", "Credential/secret header dışarı çıkamaz.",
                     strictest(current, RESTRICTED))
    if current == RESTRICTED:
        return _deny("EGRESS_RESTRICTED", "RESTRICTED veri hiçbir dış hedefe çıkamaz.", current)
    local = _is_local(destination)
    if current == PRIVATE and not local:
        if permission is None:
            return _deny("EGRESS_PRIVATE_CONSENT_REQUIRED",
                         "PRIVATE veri için açık izin yok.", current)
        try:
            allowed = bool(permission() if callable(permission) else permission)
        except Exception:
            _record_failure("modules/egress_gate.py:check")
            return _deny("EGRESS_PERMISSION_INVALID", "Egress izni doğrulanamadı.", current)
        if not allowed:
            return _deny("EGRESS_PRIVATE_CONSENT_REQUIRED",
                         "PRIVATE veri için açık izin yok.", current)
    if provider_policy is not None:
        try:
            policy = provider_policy() if callable(provider_policy) else provider_policy
        except Exception:
            _record_failure("modules/egress_gate.py:check")
            return _deny("EGRESS_POLICY_INVALID", "Sağlayıcı politikası doğrulanamadı.", current)
        if not isinstance(policy, dict) or policy.get("ok") is not True:
            code = policy.get("reason_code") if isinstance(policy, dict) else None
            reason = policy.get("reason") if isinstance(policy, dict) else None
            return _deny(code or "EGRESS_POLICY_DENIED",
                         reason or "Sağlayıcı politikası izin vermiyor.", current)
    return _allow(current, local=local)


def require(**kwargs) -> dict:
    result = check(**kwargs)
    if not result.get("ok"):
        raise EgressDenied(result.get("reason_code") or "EGRESS_DENIED",
                           result.get("reason") or "Egress reddedildi.",
                           result.get("data_class") or PRIVATE)
    return result


def check_search(query: object, *, provider: str, source_items: Iterable[object] = (),
                 consent: bool = False) -> dict:
    """Arama motoru sorgusu bir egress işlemidir; private/secret sorgu sızmaz."""
    data_class = classify(source_items, fallback=CONVERSATION)
    return check(destination=provider, purpose="arama", operation=SEARCH_QUERY,
                 data_class=data_class, text=query, permission=consent)


def require_search(query: object, *, provider: str, source_items: Iterable[object] = (),
                   consent: bool = False) -> dict:
    result = check_search(query, provider=provider, source_items=source_items, consent=consent)
    if not result.get("ok"):
        raise EgressDenied(result.get("reason_code") or "EGRESS_DENIED",
                           result.get("reason") or "Arama sorgusu dışarı çıkamaz.",
                           result.get("data_class") or PRIVATE)
    return result


def redact_for_log(text: object) -> str:
    """Log/denetim için credential ve kişisel veriyi maskeler."""
    try:
        return privacy.redact(str(text or ""), force=True)
    except Exception:
        _record_failure("modules/egress_gate.py:redact_for_log")
        return "[gizli değer gizlendi]"
