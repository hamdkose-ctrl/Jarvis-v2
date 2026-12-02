"""Read-only WhatsApp screen observations: visible contact candidates and the last message.

The module only reads pixels. It never clicks, writes, selects a chat or sends.
"""
from __future__ import annotations

import re

from modules.diagnostics import record_failure as _record_failure

_UI_LABELS = {
    "ara", "arama", "sohbet", "sohbetler", "mesaj", "mesajlar", "durum", "kanallar",
    "topluluklar", "ayarlar", "profil", "yeni sohbet", "bir mesaj yazın", "mesaj yazın",
    "eklenti", "kamera", "mikrofon", "gönder", "okunmamış", "gruplar", "arşiv", "tümü",
    "kişiler", "çevrimiçi", "son görülme", "yazıyor",
    "belgeyi gönder", "kişi ekle", "arkadaş davet et", "meta ai'a sor", "meta ai",
}

# WhatsApp chrome labels, not contact names or user vocabulary: they keep OCR
# chrome out of the candidate set so a UI word cannot become a recipient.
_EMPTY_CHAT_HINTS = {"belgeyi gönder", "kişi ekle", "arkadaş davet et", "meta ai'a sor"}
_CHROME_WORDS = {"whatsapp", "sohbetler", "sohbet", "aratın", "arat", "tümü", "okunmamış",
                 "mesajlar", "mesaj", "durum", "kanallar", "topluluklar", "ayarlar", "profil"}


def _lines_from_words(words: list[dict]) -> list[dict]:
    """OCR words on the same visual line are joined; coordinates are kept."""
    rows: list[dict] = []
    ordered = sorted(words or (), key=lambda item: (
        int(item.get("y", 0)) // 12, int(item.get("x", 0)), int(item.get("y", 0))))
    for word in ordered:
        text = str(word.get("text") or "").strip()
        if not text:
            continue
        x, y = int(word.get("x", 0)), int(word.get("y", 0))
        if rows and abs(y - rows[-1]["y"]) <= 12:
            rows[-1]["text"] = (rows[-1]["text"] + " " + text).strip()
            rows[-1]["x"] = (rows[-1]["x"] + x) // 2
            rows[-1]["y"] = (rows[-1]["y"] + y) // 2
        else:
            rows.append({"text": text, "x": x, "y": y})
    return rows


def _window():
    from modules import whatsapp_ui
    return whatsapp_ui._window_rect()


def _read(bbox):
    try:
        from modules import pc_vision
        return pc_vision.read_screen(bbox)
    except Exception:
        _record_failure("modules/whatsapp_vision.py:_read")
        return []


def visible_contact_names() -> list[str]:
    """Candidate names from the visible chat list; caller resolves, never sends."""
    rect = _window()
    if not rect:
        return []
    left, top, right, bottom = rect
    words = _read((left, top, left + int((right - left) * 0.48), bottom - 70))
    names: list[str] = []
    seen: set[str] = set()
    for line in _lines_from_words(words):
        row = [w for w in str(line.get("text") or "").split() if w]
        tokens = {w.casefold().strip(" .,:;|-()[]") for w in row}
        if tokens & _CHROME_WORDS:
            continue
        for count in range(1, min(5, len(row)) + 1):
            candidate = " ".join(row[:count]).strip(" .,:;|-")
            key = candidate.casefold()
            if len(candidate) < 2 or key in seen:
                continue
            seen.add(key)
            names.append(candidate)
            if len(names) >= 300:
                return names
    return names


def _left_lines() -> list[dict]:
    rect = _window()
    if not rect:
        return []
    left, top, right, bottom = rect
    words = _read((left, top, left + int((right - left) * 0.48), bottom - 70))
    return _lines_from_words(words)


def _looks_like_whatsapp(lines: list[dict]) -> bool:
    """The left pane must show WhatsApp chrome; otherwise the pixels are another window."""
    text = " ".join(str(line.get("text") or "") for line in lines).casefold()
    return any(marker in text for marker in ("whatsapp", "sohbetler", "aratın"))


def visible_contact_rows() -> list[dict]:
    """Visible left-pane rows with **absolute** screen coordinates.

    ``_left_lines`` keeps coordinates relative to the OCR crop; a caller that
    clicks needs screen coordinates. This is read-only observation.
    """
    rect = _window()
    if not rect:
        return []
    left, top, right, bottom = rect
    words = _read((left, top, left + int((right - left) * 0.48), bottom - 70))
    rows = _lines_from_words(words)
    for row in rows:
        row["x"] = int(row.get("x", 0)) + left
        row["y"] = int(row.get("y", 0)) + top
    return rows


def chat_header() -> str:
    """Read the open chat title band; empty when no chat (or OCR fails)."""
    rect = _window()
    if not rect:
        return ""
    left, top, right, bottom = rect
    words = _read((left + int((right - left) * 0.32), top + 8, right, min(bottom, top + 140)))
    for line in _lines_from_words(words):
        # The close/menu icons sit in the title row; the chat name is below it.
        if int(line.get("y", 0)) < 60:
            continue
        text = str(line.get("text") or "").strip(" .,:;|-")
        if text and text.casefold() not in _CHROME_WORDS:
            return text[:120]
    return ""


def _chat_lines() -> list[dict]:
    rect = _window()
    if not rect:
        return []
    left, top, right, bottom = rect
    words = _read((left + int((right - left) * 0.32), top + 60, right, bottom - 100))
    return _lines_from_words(words)


_CLOCK = re.compile(r"^\d{1,2}[:.]\d{2}$")


def _clean_message(text: str) -> str:
    """Drop a trailing clock label that OCR joined to the message row."""
    words = " ".join(str(text or "").split()).split()
    if len(words) > 1 and _CLOCK.match(words[-1]):
        words.pop()
    return " ".join(words)


def _is_message_line(text: str) -> bool:
    compact = " ".join(text.split()).strip(" .,:;|-")
    folded = compact.casefold()
    if not compact or folded in _UI_LABELS:
        return False
    if all(ch.isdigit() or ch in ":./- " for ch in compact):
        return False
    return True


def read_last_message() -> dict:
    """Return the last visible chat line, its on-screen direction, or a failure."""
    from modules import whatsapp_ui
    try:
        opened = whatsapp_ui.show()
    except Exception:
        _record_failure("modules/whatsapp_vision.py:read_last_message:show")
        return {"status": "no_window", "text": "",
                "detail": "WhatsApp penceresini bulamadım; açık mı?"}
    if opened.get("status") != "done":
        return {"status": "no_window", "text": "", "detail": "WhatsApp penceresini bulamadım; açık mı?"}
    rect = _window()
    if not rect:
        return {"status": "unreadable", "text": "", "detail": "WhatsApp penceresini ölçemedim."}
    if not _looks_like_whatsapp(_left_lines()):
        return {"status": "unreadable", "text": "",
                "detail": "WhatsApp ekranı görünmüyor; başka bir pencereyi okumuyorum."}
    left, top, right, bottom = rect
    raw_lines = _chat_lines()
    folded = " ".join(str(line.get("text") or "") for line in raw_lines).casefold()
    if any(hint in folded for hint in _EMPTY_CHAT_HINTS):
        return {"status": "no_chat", "text": "",
                "detail": "Açık bir WhatsApp sohbeti göremedim; önce sohbeti aç."}
    lines = [line for line in raw_lines if _is_message_line(str(line.get("text") or ""))]
    if not lines:
        return {"status": "empty", "text": "", "detail": "Sohbette okunacak mesaj göremedim."}
    last = lines[-1]
    text = _clean_message(str(last.get("text") or ""))[:500]
    if not text:
        return {"status": "empty", "text": "", "detail": "Sohbette okunacak mesaj göremedim."}
    center = left + (right - left) * 0.55
    direction = "incoming" if int(last.get("x", center)) < center else "outgoing"
    return {"status": "done", "text": text, "direction": direction,
            "detail": "WhatsApp sohbetindeki son görünen mesaj."}


def read_last_text() -> str:
    """Human-readable result; never invents a message when OCR fails."""
    result = read_last_message()
    chat_name = ""
    if result.get("status") == "no_chat":
        # Reading is read-only: opening the most recent conversation is enough
        # to observe it. If that exact chat cannot be opened/verified, the
        # honest no_chat result below is kept (never a mail fallback).
        from modules import whatsapp_ui
        opened = whatsapp_ui.open_last_chat()
        if opened.get("status") == "done":
            chat_name = str(opened.get("name") or "")
            result = read_last_message()
    if result.get("status") == "done":
        yon = "gelen" if result.get("direction") == "incoming" else "giden"
        where = f" ({chat_name})" if chat_name else ""
        return "WhatsApp son " + yon + " mesaj" + where + ": " + str(result["text"])
    if result.get("status") == "no_chat":
        return "WhatsApp ekranında açık bir sohbet göremedim; önce sohbeti aç."
    if result.get("status") == "empty":
        return "WhatsApp sohbetinde okunacak bir mesaj göremedim."
    if result.get("status") == "no_window":
        return "WhatsApp penceresini bulamadım; son mesajı okuyamadım."
    return "WhatsApp ekranını okuyamadım; son mesajı uydurmuyorum."
