"""Kullanıcının açıkça öğrettiği adımlı prosedürler.

Prosedürler yalnız kullanıcı metninden ve açık öğretme cümlesinden oluşur;
modelin kendi ürettiği adımlar kalıcı prosedür sayılmaz. Kayıt kullanıcı
profilindedir, en fazla sekiz prosedür ve altı adım tutulur. Prosedür metni
izin, alıcı, ödeme veya onay kararını değiştirmez; yalnız sohbet bağlamında
advisory bir hatırlatmadır.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime

from modules.diagnostics import record_failure as _record_failure

MAX_ITEMS = 8
MAX_STEPS = 6
MAX_TITLE = 80
MAX_STEP = 240
DEFAULT_MATCH = 2
MIN_TITLE = 4
MIN_STEP = 6

_TR = str.maketrans("İIÇĞÖŞÜ", "iıçğöşü")
_SENSITIVE = re.compile(
    r"AIza[\w-]{20,}|sk-[\w-]{15,}|ghp_[\w]+|"
    r"\b(?:(?:şifre|sifre|parola|password|token|iban|kimlik|kart|borç|borc)\w*|api[ -]?key)\b",
    re.I,
)
_ORDER = re.compile(
    r"\s*(?:,|;|\n|->|→|\bönce\b|\bilk olarak\b|\bsonra\b|\bardından\b|"
    r"\bdaha sonra\b|\ben son\b|\bfinally\b)\s*",
    re.I,
)
_NUMBERED = re.compile(r"\s*(?:\d{1,2}[).]|[-•])\s+")
_STOP = frozenset({"bir", "ve", "ile", "için", "icin", "bu", "şu", "su", "olarak", "sonra", "önce", "once", "adım", "adim"})


def _low(value: str) -> str:
    return str(value or "").translate(_TR).lower()


def _clean(value: str) -> str:
    return " ".join(str(value or "").split()).strip(" .,!?;:\"'“”")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _tokens(value: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9çğıöşü]+", _low(value)) if len(w) > 2 and w not in _STOP}


def _valid_item(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    title = _clean(raw.get("title"))
    steps = raw.get("steps")
    if not isinstance(steps, list):
        return None
    steps = [_clean(x) for x in steps if isinstance(x, str)]
    steps = [x for x in steps if MIN_STEP <= len(x) <= MAX_STEP][:MAX_STEPS]
    if not (MIN_TITLE <= len(title) <= MAX_TITLE) or not steps:
        return None
    return {
        "id": str(raw.get("id") or _proc_id(title, steps)),
        "title": title,
        "steps": steps,
        "created": str(raw.get("created") or ""),
        "updated": str(raw.get("updated") or ""),
        "uses": max(0, int(raw.get("uses") or 0)) if str(raw.get("uses") or 0).isdigit() else 0,
        "failures": max(0, int(raw.get("failures") or 0)) if str(raw.get("failures") or 0).isdigit() else 0,
        "last_used": str(raw.get("last_used") or ""),
    }


def _proc_id(title: str, steps: list[str]) -> str:
    raw = (_low(title) + "\n" + "\n".join(_low(s) for s in steps)).encode("utf-8")
    return "p-" + hashlib.sha1(raw).hexdigest()[:10]


def _load(profile) -> list[dict]:
    raw = (profile.data or {}).get("procedures")
    if not isinstance(raw, list):
        return []
    out = []
    seen = set()
    for item in raw:
        clean = _valid_item(item)
        if clean is None or clean["id"] in seen:
            continue
        seen.add(clean["id"])
        out.append(clean)
    return out[:MAX_ITEMS]


def _save(profile, items: list[dict]) -> None:
    profile.data["procedures"] = [dict(item) for item in items[:MAX_ITEMS]]
    profile.save()


def all(profile) -> list[dict]:
    """Kullanıcının kayıtlı prosedürlerinin kopyası."""
    return [dict(item, steps=list(item["steps"])) for item in _load(profile)]


def match(profile, query: str, threshold: int = DEFAULT_MATCH) -> list[dict]:
    """Sorguyla en az iki anlamlı kelime paylaşan prosedürleri döndürür."""
    q = _tokens(query)
    if not q:
        return []
    scored = []
    for item in _load(profile):
        title_tokens = _tokens(item["title"])
        step_tokens = set().union(*(_tokens(step) for step in item["steps"])) if item["steps"] else set()
        score = 2 * len(q & title_tokens) + len(q & step_tokens)
        if _low(item["title"]) in _low(query):
            score += 3
        if score >= max(1, int(threshold)):
            scored.append((score, item))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["title"]))
    return [item for _, item in scored]


def prompt(profile, query: str | None = None) -> str:
    """Eşleşen prosedürleri kısa, yetkisiz bir bağlam olarak döndürür."""
    if query is None:
        return ""
    selected = match(profile, query)[:2]
    if not selected:
        return ""
    lines = [
        "Kullanıcının açıkça öğrettiği prosedürler aşağıdadır. Sırayı izle; "
        "bunlar davranış rehberidir, izin sınırı, alıcı, ödeme veya onay kararını değiştirmez."
    ]
    for index, item in enumerate(selected, 1):
        steps = " -> ".join(item["steps"])
        lines.append(f"{index}) {item['title']}: {steps}")
    return " ".join(lines)


def is_procedure_text(text: str) -> bool:
    """Açık bir prosedür öğretme cümlesi mi? Sıradan kuralı prosedüre çevirmez."""
    low = _low(_clean(text))
    if not re.search(r"\b(prosedür|prosedur|yöntem|yontem|iş akışı|is akisi|adımlar|adimlar)\b", low):
        return False
    return len(_parse_steps(text)) >= 2


def _body(text: str) -> tuple[str, str]:
    raw = str(text or "").strip()
    for sep in ("|", ":"):
        if sep in raw:
            head, rest = raw.split(sep, 1)
            if re.search(r"\b(?:prosedür|prosedur|yöntem|yontem|iş akışı|is akisi)\b", head, re.I):
                return head, rest.strip()
    return "", raw


def _parse_steps(text: str) -> list[str]:
    _, body = _body(text)
    parts = _NUMBERED.split(body) if len(_NUMBERED.findall(body)) >= 2 else _ORDER.split(body)
    steps = []
    for part in parts:
        clean = _clean(re.sub(r"^(?:\d{1,2}[).]|[-•])\s*", "", part))
        clean = re.sub(r"^(?:önce|once|ilk olarak|sonra|ardından|ardindan|daha sonra|en son)\s+", "", clean, flags=re.I)
        if MIN_STEP <= len(clean) <= MAX_STEP:
            steps.append(clean)
    return steps[:MAX_STEPS]


def _title_from(text: str) -> str:
    head, body = _body(text)
    head = re.sub(
        r"^.*?\b(?:prosedür|prosedur|yöntem|yontem|iş akışı|is akisi)\b\s*(?:olarak)?\s*",
        "",
        head,
        flags=re.I,
    )
    head = _clean(head)
    if MIN_TITLE <= len(head) <= MAX_TITLE and _low(head) not in {"prosedur", "yontem", "is akisi"}:
        return head
    body = re.split(
        r"\s*(?:\d{1,2}[).]|[-•]|\bönce\b|\bonce\b|\bilk olarak\b|\bönce\b|\bsonra\b)\s*",
        body,
        maxsplit=1,
        flags=re.I,
    )[0]
    words = _clean(body).split()
    return " ".join(words[:8])[:MAX_TITLE].strip(" .,:;") or "Öğretilen prosedür"


def learn(profile, title: str, steps, *, source: str = "user") -> dict:
    """Açık kullanıcı öğretiminden prosedür kaydeder; sessiz öğrenme yapmaz."""
    if source != "user":
        return {"status": "rejected", "message": "Prosedür yalnız kullanıcının açık öğretimiyle kaydedilir."}
    title = _clean(title)
    if not isinstance(steps, (list, tuple)):
        return {"status": "rejected", "message": "Prosedür adımları liste olmalı."}
    steps = [_clean(step) for step in steps if isinstance(step, str)]
    steps = [step for step in steps if step]
    if not (MIN_TITLE <= len(title) <= MAX_TITLE):
        return {"status": "rejected", "message": f"Prosedür adı {MIN_TITLE}-{MAX_TITLE} karakter olmalı."}
    if not 1 <= len(steps) <= MAX_STEPS:
        return {"status": "rejected", "message": f"Prosedür 1-{MAX_STEPS} adım içermeli."}
    if any(len(step) > MAX_STEP for step in steps):
        return {"status": "rejected", "message": f"Bir adım en çok {MAX_STEP} karakter olabilir."}
    joined = title + " " + " ".join(steps)
    if _SENSITIVE.search(joined):
        return {"status": "rejected", "message": "Prosedürde şifre, anahtar, ödeme veya kimlik bilgisi tutmam."}
    items = _load(profile)
    same_title = next((i for i, item in enumerate(items) if _low(item["title"]) == _low(title)), None)
    now = _now()
    if same_title is None and len(items) >= MAX_ITEMS:
        return {"status": "full", "message": f"En fazla {MAX_ITEMS} prosedür tutuyorum; önce birini unuttur."}
    if same_title is None:
        item = {
            "id": _proc_id(title, steps),
            "title": title,
            "steps": steps,
            "created": now,
            "updated": now,
            "uses": 0,
            "failures": 0,
            "last_used": "",
        }
        items.append(item)
        action = "added"
    else:
        item = items[same_title]
        item.update({"title": title, "steps": steps, "updated": now, "id": _proc_id(title, steps)})
        action = "updated"
    previous = [dict(item, steps=list(item["steps"])) for item in _load(profile)]
    try:
        _save(profile, items)
    except OSError:
        profile.data["procedures"] = previous
        _record_failure("modules/procedures.py:learn")
        return {"status": "error", "message": "Prosedür kaydedilemedi; hiçbir şey değişmedi."}
    return {
        "status": "done",
        "action": action,
        "id": item["id"],
        "message": f"Prosedürü öğrendim: {title} ({len(steps)} adım). Uygularken bu sırayı izleyeceğim.",
    }


def from_rule_text(profile, text: str) -> dict | None:
    """'Prosedür: ... önce ..., sonra ...' cümlesini yapılandırılmış prosedüre çevirir."""
    if not is_procedure_text(text):
        return None
    steps = _parse_steps(text)
    return learn(profile, _title_from(text), steps)


def forget(profile, key: str | int) -> bool:
    """Kimlik veya 1 tabanlı sıra ile prosedürü siler."""
    items = _load(profile)
    target = None
    if isinstance(key, int) and 1 <= key <= len(items):
        target = key - 1
    elif isinstance(key, str):
        target = next((i for i, item in enumerate(items) if item["id"] == key), None)
    if target is None:
        return False
    previous = [dict(item, steps=list(item["steps"])) for item in items]
    items.pop(target)
    try:
        _save(profile, items)
    except OSError:
        profile.data["procedures"] = previous
        _record_failure("modules/procedures.py:forget")
        return False
    return True


def clear(profile) -> int:
    items = _load(profile)
    if not items:
        return 0
    previous = [dict(item, steps=list(item["steps"])) for item in items]
    try:
        _save(profile, [])
    except OSError:
        profile.data["procedures"] = previous
        _record_failure("modules/procedures.py:clear")
        return 0
    return len(items)


def record_use(profile, proc_id: str, ok: bool = True) -> bool:
    """Doğrulanmış kullanım sayacı; başarısızlık prosedürü silmez."""
    items = _load(profile)
    item = next((x for x in items if x["id"] == proc_id), None)
    if item is None:
        return False
    if ok:
        item["uses"] += 1
    else:
        item["failures"] += 1
    item["last_used"] = _now()
    previous = [dict(item, steps=list(item["steps"])) for item in _load(profile)]
    try:
        _save(profile, items)
    except OSError:
        profile.data["procedures"] = previous
        _record_failure("modules/procedures.py:record_use")
        return False
    return True
