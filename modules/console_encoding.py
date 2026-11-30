"""Süreç standart çıktısını UTF-8'e sabitler.

Windows'ta launcher alt süreci `subprocess.DEVNULL` ile başlatıyor; yönlendirilmiş
stdout bu durumda sistem kod sayfasıyla (ölçüldü: cp1254) açılıyor. Model ya da araç
metni emoji/kutu karakteri taşıdığında `print()` `UnicodeEncodeError: 'charmap' codec
can't encode character ...` ile turu düşürüyordu (canlı bulgu 30 Kasım 22:06: turun
cevabı ekranda yarım kaldı, arayüz ham Python hatası gösterdi).

Bu modül açılışta stdout/stderr'i UTF-8 + `errors='replace'` olarak yeniden yapılandırır:
kodlama artık süreç ömrü boyunca akışın kendi kod sayfasına bağlı değildir. Araçların
çıktısı bozulsa bile tur düşmez; yalnız o karakter `?` olur.
"""
from __future__ import annotations

import sys
from typing import Iterable

_STREAMS = ("stdout", "stderr")


def enable(streams: Iterable[str] | None = None) -> list[str]:
    """Akışları UTF-8'e çevirir; yeniden yapılandırılamayan akışı sessizce atlar.

    Dönen liste gerçekten değiştirilen akış adlarıdır (tanı/test için).
    """
    changed: list[str] = []
    for name in tuple(streams or _STREAMS):
        stream = getattr(sys, name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            # Kapanmış ya da salt-okunur akış: turu düşürmenin anlamı yok.
            continue
        changed.append(name)
    return changed
