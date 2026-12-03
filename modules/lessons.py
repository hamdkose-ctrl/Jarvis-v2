"""Tekrarlanan, doğrulanmış hatalardan sınırlı dersler çıkarır.

Dersler modelin serbest üretimi değildir: yalnız sayılmış rapor alanlarından
ve açık kategori eşlemesinden gelir. En fazla üç ders prompt'a girer; ders
metni izin, ödeme, alıcı veya otonomi kararını değiştiremez. Kendi kendine
ayar yalnız kaç dersin gösterileceğini değiştirir; yedi günde en fazla bir,
toplamda en fazla üç kez ve denetim kaydıyla.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta

from modules.diagnostics import record_failure as _record_failure

MAX_ITEMS = 10
MAX_ACTIVE = 3
MAX_SUMMARY = 200
MAX_ACTION = 220
MAX_CHANGES = 3
REPEAT = 2
DEFAULT_LIMIT = 2
WEEK = timedelta(days=7)

_TR = str.maketrans("İIÇĞÖŞÜ", "iıçğöşü")
_SENSITIVE = re.compile(
    r"AIza[\w-]{20,}|sk-[\w-]{15,}|ghp_[\w]+|"
    r"\b(?:(?:şifre|sifre|parola|password|token|iban|kimlik|kart|borç|borc)\w*|api[ -]?key)\b",
    re.I,
)

# Kategori başına tek, sabit ve yetkisiz ders eşlemesi. Serbest metin yok.
_CATALOG = {
    "tool_failure": (
        "Araç çağrıları tekrarlı biçimde başarısız oldu.",
        "Aynı çağrıyı körlemesine yineleme; nedeni doğrula, uygun alternatifi seç ve yapılmadıysa açıkça söyle.",
    ),
    "unanswered": (
        "Bazı istekler cevapsız kaldı.",
        "Hedef veya alıcı eksikse tek kısa soruyla netleştir; tahmin ederek işlem başlatma.",
    ),
    "runtime_error": (
        "Beklenmeyen çalışma hataları görüldü.",
        "Hatayı kısa bildir, yapılmamış işi tamamlandı sayma ve güvenli yolu yeniden dene.",
    ),
    "fake_done": (
        "Doğrulanmış sonuç olmadan tamamlandı demek riski görüldü.",
        "Araç sonucu ve kanıt yoksa 'yaptım' deme; durumu ve eksik adımı söyle.",
    ),
    "connection": (
        "Bağlantı kopmaları iş akışını böldü.",
        "Kopmada yarım işi tekrar başlatmadan önce son doğrulanmış adımı kontrol et.",
    ),
}


def _low(value: str) -> str:
    return str(value or "").translate(_TR).lower()


def _clean(value: str) -> str:
    return " ".join(str(value or "").split()).strip(" .,!?;:\"'“”")


def _now() -> datetime:
    return datetime.now()


def _parse_time(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _state(profile) -> dict:
    raw = (profile.data or {}).get("learning_tuning")
    state = raw if isinstance(raw, dict) else {}
    limit = state.get("lesson_limit", DEFAULT_LIMIT)
    if type(limit) is not int or not 1 <= limit <= MAX_ACTIVE:
        limit = DEFAULT_LIMIT
    audit = state.get("audit")
    if not isinstance(audit, list):
        audit = []
    return {
        "lesson_limit": limit,
        "last_tune": str(state.get("last_tune") or ""),
        "clean": max(0, int(state.get("clean") or 0)) if str(state.get("clean") or 0).isdigit() else 0,
        "audit": [x for x in audit if isinstance(x, dict)][:MAX_CHANGES],
    }


def _write_state(profile, state: dict) -> None:
    profile.data["learning_tuning"] = state
    profile.save()


def limit(profile) -> int:
    return _state(profile)["lesson_limit"]


def _load(profile) -> list[dict]:
    raw = (profile.data or {}).get("lessons")
    if not isinstance(raw, list):
        return []
    out = []
    seen = set()
    for row in raw:
        if not isinstance(row, dict):
            continue
        kind = str(row.get("kind") or "")
        summary = _clean(row.get("summary"))
        action = _clean(row.get("action"))
        if kind not in _CATALOG or not summary or not action:
            continue
        key = (kind, _low(summary))
        if key in seen:
            continue
        seen.add(key)
        seen_count = row.get("seen", 1)
        out.append({
            "id": str(row.get("id") or ("l-" + hashlib.sha1((kind + "\n" + summary).encode("utf-8")).hexdigest()[:10])),
            "kind": kind,
            "summary": summary[:MAX_SUMMARY],
            "action": action[:MAX_ACTION],
            "seen": max(1, int(seen_count)) if str(seen_count).isdigit() else 1,
            "created": str(row.get("created") or ""),
            "last_seen": str(row.get("last_seen") or ""),
            "active": row.get("active") is True,
        })
    return out[:MAX_ITEMS]


def _save(profile, items: list[dict]) -> None:
    profile.data["lessons"] = [dict(item) for item in items[:MAX_ITEMS]]
    profile.save()


def record(profile, kind: str, summary: str | None = None, action: str | None = None) -> dict:
    """Kategoriye bağlı ders kaydı; aynı ders tekrarında 'seen' artar."""
    if kind not in _CATALOG:
        return {"status": "rejected", "message": "Bilinmeyen ders kategorisi."}
    default_summary, default_action = _CATALOG[kind]
    summary = _clean(summary or default_summary)
    action = _clean(action or default_action)
    if not (6 <= len(summary) <= MAX_SUMMARY and 6 <= len(action) <= MAX_ACTION):
        return {"status": "rejected", "message": "Ders özeti veya eylemi sınır dışında."}
    if _SENSITIVE.search(summary + " " + action):
        return {"status": "rejected", "message": "Ders kişisel/parasal/gizli bilgi taşıyamaz."}
    items = _load(profile)
    existing = next((x for x in items if x["kind"] == kind and _low(x["summary"]) == _low(summary)), None)
    now = _now().isoformat(timespec="seconds")
    if existing is None:
        if len(items) >= MAX_ITEMS:
            inactive = [x for x in items if not x["active"]]
            if not inactive:
                return {"status": "full", "message": "Ders sınırı dolu; eskiler önce pasife alınmalı."}
            items.remove(inactive[0])
        existing = {
            "id": "l-" + kind,
            "kind": kind,
            "summary": summary,
            "action": action,
            "seen": 1,
            "created": now,
            "last_seen": now,
            "active": False,
        }
        items.append(existing)
    else:
        existing.update({"summary": summary, "action": action, "seen": existing["seen"] + 1, "last_seen": now})
    existing["active"] = existing["seen"] >= REPEAT and _active_count(items, ignore=existing["id"]) < MAX_ACTIVE
    if existing["active"]:
        # Aynı kategoride eski aktif ders varsa yeni kanıt onu pasife alır.
        for other in items:
            if other is not existing and other["kind"] == kind and other["active"]:
                other["active"] = False
    previous = [dict(item) for item in _load(profile)]
    try:
        _save(profile, items)
    except OSError:
        profile.data["lessons"] = previous
        _record_failure("modules/lessons.py:record")
        return {"status": "error", "message": "Ders kaydedilemedi; hiçbir şey değişmedi."}
    return {"status": "done", "id": existing["id"], "active": existing["active"], "seen": existing["seen"]}


def _active_count(items: list[dict], ignore: str | None = None) -> int:
    return sum(1 for x in items if x["active"] and x["id"] != ignore)


def active(profile) -> list[dict]:
    rows = [x for x in _load(profile) if x["active"] and x["seen"] >= REPEAT]
    rows.sort(key=lambda x: (-int(x["seen"]), x["created"]))
    return rows[:limit(profile)]


def prompt(profile) -> str:
    rows = active(profile)
    if not rows:
        return ""
    lines = ["Tekrarlanan hatalardan çıkarılan sınırlı dersler (advisory; izin/ödeme/otonomi kararı değildir):"]
    for index, row in enumerate(rows, 1):
        lines.append(f"{index}) {row['summary']} {row['action']}")
    return " ".join(lines)


def dismiss(profile, lesson_id: str) -> bool:
    items = _load(profile)
    row = next((x for x in items if x["id"] == lesson_id), None)
    if row is None:
        return False
    previous = [dict(item) for item in _load(profile)]
    row["active"] = False
    try:
        _save(profile, items)
    except OSError:
        profile.data["lessons"] = previous
        _record_failure("modules/lessons.py:dismiss")
        return False
    return True


def observe_report(profile, report: dict) -> int:
    """Haftalık rapordaki sayıları, ham metin saklamadan ders adaylarına çevirir."""
    if not isinstance(report, dict):
        return 0
    failed = len(report.get("failed") or [])
    unanswered = len(report.get("unanswered") or [])
    errors = sum((report.get("errors") or {}).values()) if isinstance(report.get("errors"), dict) else 0
    fake = len(report.get("fake_done") or [])
    drops = int(report.get("drops") or 0) if str(report.get("drops") or 0).isdigit() else 0
    added = 0
    for kind, count in (("tool_failure", failed), ("unanswered", unanswered), ("runtime_error", errors),
                        ("fake_done", fake), ("connection", drops)):
        if count < REPEAT:
            continue
        result = record(profile, kind)
        if result.get("status") == "done":
            added += 1
    return added


def tune_from_report(profile, report: dict, *, now: datetime | None = None) -> dict:
    """Yalnız gösterilecek ders sayısını ayarlar; yedi günde bir, toplam üç kez."""
    now = now or _now()
    state = _state(profile)
    previous_state = profile.data.get("learning_tuning")
    last = _parse_time(state["last_tune"])
    if last is not None and now - last < WEEK:
        return {"status": "cooldown", "limit": state["lesson_limit"]}
    if len(state["audit"]) >= MAX_CHANGES:
        return {"status": "frozen", "limit": state["lesson_limit"]}
    problems = sum(len(report.get(k) or []) for k in ("failed", "unanswered", "fake_done"))
    problems += sum((report.get("errors") or {}).values()) if isinstance(report.get("errors"), dict) else 0
    problems += int(report.get("drops") or 0) if str(report.get("drops") or 0).isdigit() else 0
    old = state["lesson_limit"]
    new = old
    why = ""
    if problems >= 3 and old < MAX_ACTIVE:
        new = old + 1
        why = "tekrarlanan sorunlar"
        state["clean"] = 0
    elif problems == 0:
        state["clean"] += 1
        if state["clean"] >= 2 and old > 1:
            new = old - 1
            why = "sorunsuz dönem"
            state["clean"] = 0
    if new == old:
        state["last_tune"] = now.isoformat(timespec="seconds")
        try:
            _write_state(profile, state)
        except OSError:
            profile.data["learning_tuning"] = previous_state
        _record_failure("modules/lessons.py:tune_from_report")
        return {"status": "unchanged", "limit": old}
    state["lesson_limit"] = new
    state["last_tune"] = now.isoformat(timespec="seconds")
    state["audit"] = (state["audit"] + [{
        "at": state["last_tune"], "from": old, "to": new, "why": why,
    }])[-MAX_CHANGES:]
    try:
        _write_state(profile, state)
    except OSError:
        profile.data["learning_tuning"] = previous_state
        _record_failure("modules/lessons.py:tune_from_report")
        return {"status": "error", "limit": old}
    return {"status": "tuned", "from": old, "to": new, "why": why}


def reset_tuning(profile) -> None:
    previous_state = profile.data.get("learning_tuning")
    try:
        _write_state(profile, {"lesson_limit": DEFAULT_LIMIT, "last_tune": "", "clean": 0, "audit": []})
    except OSError:
        profile.data["learning_tuning"] = previous_state
        _record_failure("modules/lessons.py:reset_tuning")


def status(profile) -> dict:
    state = _state(profile)
    return {"limit": state["lesson_limit"], "active": len(active(profile)), "changes": len(state["audit"])}
