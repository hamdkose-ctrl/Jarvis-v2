"""Mail cevabını tek satıra indiren küçük biçimlendiriciler (T102).

Neden ayrı modül: Gmail ve Outlook aynı kuralları kullanmalı. Canlı bulgu (1 Aralık
2026): "kaç mail var?" sorusuna 57 sayısı + 5 ham başlık dökülüyordu (500+ karakter,
GitHub bildirimleri). Kullanıcı yalnız sayıyı istedi; liste istenirse en çok üç satır,
aynı gönderen tek satırda gruplu gelir. Konudaki URL ve commit kodu sesli okunuşu
bozuyordu; ikisi de atılır.
"""
from __future__ import annotations

import re

_URL = re.compile(r"https?://\S+", re.I)
_DEPO = re.compile(r"^\[[^\]]{1,60}\]\s*")
_KOD = re.compile(r"\s*\((?:[0-9a-f]{7,}|#\d+)\)\s*$", re.I)


def kisa_konu(konu: str, sinir: int = 60) -> str:
    """Konuyu tek satıra indir: URL, [depo] öneki ve sondaki commit kodu atılır."""
    metin = _URL.sub("bağlantı", str(konu or "").strip())
    metin = _DEPO.sub("", metin).strip()
    metin = _KOD.sub("", metin).strip()
    if len(metin) <= sinir:
        return metin
    return metin[:sinir].rstrip() + "…"


def satirlar(kayitlar, limit: int = 3) -> list[str]:
    """(gönderen, konu) çiftlerini gönderene göre gruplar; en çok `limit` satır döner."""
    gruplar: list[list] = []
    for gonderen, konu in kayitlar:
        for grup in gruplar:
            if grup[0] == gonderen:
                grup[2] += 1
                break
        else:
            gruplar.append([gonderen, kisa_konu(konu), 1])
    return [f"{g[0]}: {g[1]}" + (f" (+{g[2] - 1})" if g[2] > 1 else "")
            for g in gruplar[:limit]]
