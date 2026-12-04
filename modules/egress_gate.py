"""Dışa çıkış (egress) sözleşmesi: hedef + amaç + veri sınıfı + işlem + izin.

Bu modül sağlayıcı seçmez ve kendi başına ağ çağrısı yapmaz. Yalnız tek bir
outbound işlemin sözleşmeye uygunluğunu değerlendirir; karar fail-closed:

* Sınıfsız veya tanınmayan veri PRIVATE sayılır.
* RESTRICTED yalnız credential/secret/parola içindir; hiçbir dış hedefe çıkmaz.
* PRIVATE kişisel veri (e-posta, telefon, IBAN, kart, T.C. no ve özel kaynak
  içeriği) yalnız yerel hedefe veya açık izinle dış hedefe çıkar.
* Hedef allowlist ile sınırlanabilir; liste dışı hedef ağ çağrısından önce reddedilir.
* PUBLIC etiketi ``privacy_sources.mark_public`` ile üretilmiş olmalıdır;
  düz metin/dict etiketi PUBLIC sayılmaz.
* Kaynak izi (taint) korunur: PUBLIC + PRIVATE birleşimi PRIVATE, secret ile
  birleşimi RESTRICTED olur.
* Gizlilik modu burada da uygulanır: `yerel` hiçbir uzak çağrıya izin vermez;
  `gizli` web işlemlerini kapatır, model çağrısını maskeli metin sözleşmesine
  bırakır.

Log/denetim tarafı için `redact_for_log` kullanılır; credential hiçbir
rapor/URL/query/header içine yazılmaz. Son 30 karar `recent` ile yalnız
bellekten okunur; tam URL, sorgu ve istek gövdesi saklanmaz.
"""
from __future__ import annotations

import threading
from collections import deque
from datetime import datetime
from typing import Any, Iterable
from urllib.parse import urlsplit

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
_AUDIT_MAX = 30
_AUDIT = deque(maxlen=_AUDIT_MAX)
_AUDIT_LOCK = threading.Lock()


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


def _privacy_mode_denial(*, operation: str, data_class: str, local: bool) -> dict | None:
    """Gizlilik modunu tek çıkış noktasında uygular; yerel hedefler serbesttir."""
    if local:
        return None
    try:
        mode = privacy.mode()
    except Exception:
        _record_failure("modules/egress_gate.py:_privacy_mode_denial")
        return _deny("EGRESS_PRIVACY_MODE_UNKNOWN",
                     "Gizlilik modu okunamadı; dış çağrı reddedildi.", data_class)
    if mode == "normal":
        return None
    if mode == "yerel":
        return _deny("EGRESS_PRIVACY_MODE_LOCAL",
                     "Yalnızca yerel modda dış çağrı kapalı.", data_class)
    if mode == "gizli" and operation == MODEL_CALL:
        # Gizli mod bulut metnini maskeler; model çağrısı mevcut sözleşmede açık kalır.
        return None
    if mode == "gizli":
        return _deny("EGRESS_PRIVACY_MODE_WEB",
                     "Gizli modda web işlemleri kapalı.", data_class)
    return _deny("EGRESS_PRIVACY_MODE_UNKNOWN",
                 "Bilinmeyen gizlilik modu; dış çağrı reddedildi.", data_class)


def _text_class(text: object) -> str:
    """Tek bir metnin sınıfı: credential -> RESTRICTED, diğer kişisel veri -> PRIVATE."""
    if not isinstance(text, str) or not text:
        return CONVERSATION
    try:
        if privacy.has_credential(text):
            return RESTRICTED
        if privacy.redact(text, force=True) != text:
            return PRIVATE
    except Exception:
        _record_failure("modules/egress_gate.py:_text_class")
        return RESTRICTED
    return CONVERSATION


def _payload_class(value: Any, *, depth: int = 0) -> str:
    """Özyinelemeli sınıf: credential/secret varsa RESTRICTED, PII varsa PRIVATE."""
    if depth > 6:
        return RESTRICTED
    if isinstance(value, str):
        return _text_class(value)
    if isinstance(value, (bytes, bytearray)):
        try:
            return _text_class(bytes(value).decode("utf-8", "replace"))
        except Exception:
            _record_failure("modules/egress_gate.py:_payload_class")
            return RESTRICTED
    if isinstance(value, dict):
        current = CONVERSATION
        for key, item in value.items():
            if str(key).strip().casefold() in _AUTH_HEADERS:
                return RESTRICTED
            current = strictest(current, _payload_class(item, depth=depth + 1))
            if current == RESTRICTED:
                return RESTRICTED
        return current
    if isinstance(value, (list, tuple, set, frozenset)):
        current = CONVERSATION
        for item in value:
            current = strictest(current, _payload_class(item, depth=depth + 1))
            if current == RESTRICTED:
                return RESTRICTED
        return current
    return CONVERSATION


def _item_payload(item: object) -> object:
    if type(item) is privacy_sources.Labeled:
        return item.payload
    return item


def classify(items: Iterable[object] = (), *, fallback: str = CONVERSATION) -> str:
    """Kaynaklardan veri sınıfı; secret varsa RESTRICTED, aksi hâlde en kısıtlayıcı."""
    rows = list(items)
    if not rows:
        return fallback if fallback in CLASSES else PRIVATE
    current = fallback if fallback in CLASSES else PRIVATE
    for item in rows:
        current = strictest(current, _payload_class(_item_payload(item)))
        if current == RESTRICTED:
            return RESTRICTED
    try:
        route = privacy_sources.classify(rows)
    except Exception:
        _record_failure("modules/egress_gate.py:classify")
        return PRIVATE
    route_class = PUBLIC if route is privacy_sources.RouteClass.PUBLIC else PRIVATE
    return strictest(current, route_class)


def _evaluate(*, destination: str, purpose: str, operation: str,
              data_class: str = PRIVATE, data_items: Iterable[object] = (),
              text: object = None, url: object = None, body: object = None,
              headers: object = None,
              permission=None, provider_policy=None,
              destination_allowlist: Iterable[str] | None = None) -> dict:
    """Tek outbound işlemi değerlendirir; sonucu sözlük olarak döndürür."""
    wanted = str(operation or "")
    if wanted not in OPERATIONS:
        return _deny("EGRESS_OPERATION_INVALID", "Egress işlem türü geçersiz.", PRIVATE)
    if not str(destination or "").strip():
        return _deny("EGRESS_DESTINATION_MISSING", "Egress hedefi boş.", PRIVATE)
    if not str(purpose or "").strip():
        return _deny("EGRESS_PURPOSE_MISSING", "Egress amacı boş.", PRIVATE)
    current = data_class if data_class in CLASSES else PRIVATE
    dest_class = _text_class(destination)
    if dest_class == RESTRICTED:
        return _deny("EGRESS_SECRET_IN_PAYLOAD", "Hedef adresi gizli değer taşıyor.", PRIVATE)
    current = strictest(current, dest_class)
    if destination_allowlist is not None:
        try:
            allowed = {str(item).strip().rstrip("/") for item in destination_allowlist}
        except Exception:
            _record_failure("modules/egress_gate.py:_evaluate_allowlist")
            return _deny("EGRESS_DESTINATION_ALLOWLIST_INVALID",
                         "Egress hedef allowlist'i okunamadı.", current)
        if str(destination).strip().rstrip("/") not in allowed:
            return _deny("EGRESS_DESTINATION_NOT_ALLOWED",
                         "Hedef izinli egress listesinde değil.", current)
    if data_items:
        current = strictest(current, classify(data_items, fallback=current))
    current = strictest(current, _payload_class(text), _payload_class(url),
                        _payload_class(body))
    if headers is not None:
        header_class = _payload_class(headers)
        if header_class == RESTRICTED:
            return _deny("EGRESS_CREDENTIAL_HEADER", "Credential/secret header dışarı çıkamaz.",
                         strictest(current, RESTRICTED))
        current = strictest(current, header_class)
    if permission is not None and not isinstance(permission, bool) and not callable(permission):
        return _deny("EGRESS_PERMISSION_INVALID", "Egress izni bool veya callable olmalı.",
                     current)
    if current == RESTRICTED:
        return _deny("EGRESS_RESTRICTED", "RESTRICTED veri hiçbir dış hedefe çıkamaz.", current)
    local = _is_local(destination)
    mode_denial = _privacy_mode_denial(operation=wanted, data_class=current, local=local)
    if mode_denial is not None:
        return mode_denial
    if current == PRIVATE and not local:
        if permission is None:
            return _deny("EGRESS_PRIVATE_CONSENT_REQUIRED",
                         "PRIVATE veri için açık izin yok.", current)
        try:
            allowed = bool(permission() if callable(permission) else permission)
        except Exception:
            _record_failure("modules/egress_gate.py:_evaluate")
            return _deny("EGRESS_PERMISSION_INVALID", "Egress izni doğrulanamadı.", current)
        if not allowed:
            return _deny("EGRESS_PRIVATE_CONSENT_REQUIRED",
                         "PRIVATE veri için açık izin yok.", current)
    if provider_policy is not None:
        try:
            policy = provider_policy() if callable(provider_policy) else provider_policy
        except Exception:
            _record_failure("modules/egress_gate.py:_evaluate")
            return _deny("EGRESS_POLICY_INVALID", "Sağlayıcı politikası doğrulanamadı.", current)
        if not isinstance(policy, dict) or policy.get("ok") is not True:
            code = policy.get("reason_code") if isinstance(policy, dict) else None
            reason = policy.get("reason") if isinstance(policy, dict) else None
            return _deny(code or "EGRESS_POLICY_DENIED",
                         reason or "Sağlayıcı politikası izin vermiyor.", current)
    return _allow(current, local=local)


def check(*, destination: str, purpose: str, operation: str,
          data_class: str = PRIVATE, data_items: Iterable[object] = (),
          text: object = None, url: object = None, body: object = None,
          headers: object = None,
          permission=None, provider_policy=None,
          destination_allowlist: Iterable[str] | None = None,
          audit: bool = True) -> dict:
    """Değerlendirir ve son kararı kısa, redakte edilmiş oturum izine yazar.

    `audit=False` yalnız yüksek frekanslı, içeriksiz bağlantı yoklamaları
    içindir: karar yine uygulanır, fakat son-30 halkasını doldurmaz.
    """
    result = _evaluate(destination=destination, purpose=purpose, operation=operation,
                       data_class=data_class, data_items=data_items, text=text,
                       url=url, body=body, headers=headers, permission=permission,
                       provider_policy=provider_policy,
                       destination_allowlist=destination_allowlist)
    if audit:
        _remember(destination=destination, purpose=purpose, operation=operation, result=result)
    return result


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


def _audit_text(value: object, limit: int) -> str:
    return redact_for_log(value)[:limit]


def _audit_destination(destination: object) -> str:
    """Hedefin yalnız ana makine adını bırakır; yol, sorgu ve kimlik yazılmaz."""
    raw = str(destination or "").strip()
    if "://" in raw:
        try:
            host = urlsplit(raw).hostname or ""
        except ValueError:
            host = ""
    else:
        host = raw.split("/", 1)[0].split("?", 1)[0]
    return _audit_text(host, 80) or "[hedef yok]"


def _remember(*, destination: object, purpose: object, operation: object,
              result: dict) -> None:
    """Son kararı yalnız bellekte tutar; istek gövdesi, sorgu ve credential yoktur."""
    try:
        row = {
            "at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "operation": _audit_text(operation, 40),
            "destination": _audit_destination(destination),
            "purpose": _audit_text(purpose, 80),
            "data_class": result.get("data_class") if result.get("data_class") in CLASSES else PRIVATE,
            "ok": bool(result.get("ok")),
            "local": bool(result.get("local")),
            "reason_code": _audit_text(result.get("reason_code") or "", 64),
            "reason": _audit_text(result.get("reason") or "", 120),
        }
        with _AUDIT_LOCK:
            _AUDIT.append(row)
    except Exception:
        _record_failure("modules/egress_gate.py:_remember")


def recent(limit: int = 20) -> list[dict]:
    """Son egress kararlarını yeniden eskiye döndürür; yalnız bu oturumun belleği."""
    try:
        wanted = int(limit)
    except (TypeError, ValueError):
        wanted = 20
    wanted = max(1, min(wanted, _AUDIT_MAX))
    with _AUDIT_LOCK:
        rows = list(_AUDIT)[-wanted:]
    return [dict(row) for row in reversed(rows)]
