"""Uyanıklık hafızası: görülen olaylar ve son söylenen bildirim süreç yeniden
başlayınca kaybolmaz.

Canlı kusur (29 Kasım): `_SEEN` ve `_LAST_SPOKEN` yalnız bellekteydi. Uygulama her
açılışta aynı maili yeniden duyuruyordu ("34 okunmamış mail" üst üste) ve
"ne görüyorsun?" sorusu, önceki süreçte söylenmiş bildirimleri yok sayıp "henüz
bildirim yok" diyordu.

Dosya tek ve küçüktür (`~/.jarvis/awareness-state.json`); testler
`JARVIS_AWARENESS_STATE` ile kendi yollarını verir. Bozuk/yok dosya hata değil:
boş kabul edilir, tanı yazılır.

Saklanan biçim:

    {"seen": {"<parmak izi>": <zaman damgası>}, "last": {"text": str, "at": float}}

`seen` zaman damgalıdır: tavan (400) dolduğunda **en eski** düşer. Yalnız sıralı
liste tutmak, karma sırasına göre rastgele parmak izlerinin kalmasına ve tam da
düzeltmek istediğimiz hatanın (mail her açılışta tekrar) geri gelmesine yol açıyordu.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
import threading
from pathlib import Path

from config import DATA_DIR
from modules.diagnostics import record_failure as _record_failure

_MAX_SEEN = 400          # parmak izleri sınırsız büyümesin
_VARSAYILAN = DATA_DIR / "awareness-state.json"
_KILIT = threading.Lock()


def path() -> Path:
    """Durum dosyası; testler `JARVIS_AWARENESS_STATE` ile yönlendirir."""
    override = os.environ.get("JARVIS_AWARENESS_STATE")
    return Path(override) if override else _VARSAYILAN


def _sayi(deger):
    """Sonlu sayı mı? True/metin/NaN/taşan değer kabul edilmez."""
    if isinstance(deger, bool) or not isinstance(deger, (int, float)):
        return None
    sayi = float(deger)
    return sayi if math.isfinite(sayi) else None


def load() -> dict:
    """`{"seen": {key: ts}, "last": {"text", "at"}}`; yoksa/bozuksa boş."""
    yol = path()
    try:
        raw = yol.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"seen": {}, "last": {}}
    except (OSError, ValueError):
        # ValueError: bozuk kodlama (UnicodeDecodeError). Dosya bozuk diye
        # kalıcılığı sonsuza kadar kapatma: boş kabul et, sonraki yazım üzerine yazsın.
        _record_failure("modules/awareness_state.py:load")
        return {"seen": {}, "last": {}}
    try:
        veri = json.loads(raw)
    except ValueError:
        _record_failure("modules/awareness_state.py:load:json")
        return {"seen": {}, "last": {}}
    if not isinstance(veri, dict):
        return {"seen": {}, "last": {}}
    ham_seen = veri.get("seen")
    seen: dict = {}
    if isinstance(ham_seen, list):
        # Eski biçim (düz liste): zamanı bilinmiyor; en eski sayılıp önce düşsün.
        for anahtar in ham_seen:
            if isinstance(anahtar, str) and anahtar:
                seen[anahtar[:200]] = 0.0
    if isinstance(ham_seen, dict):
        for anahtar, ts in ham_seen.items():
            zaman = _sayi(ts)
            if isinstance(anahtar, str) and anahtar and zaman is not None:
                seen[anahtar[:200]] = zaman
    son: dict = {}
    ham_son = veri.get("last")
    if isinstance(ham_son, dict) and _sayi(ham_son.get("at")) is not None:
        son = {"at": _sayi(ham_son["at"]), "text": str(ham_son.get("text") or "")[:160]}
    return {"seen": seen, "last": son}


def save(seen, last) -> None:
    """Durumu atomik yazar; yazamazsa tanı bırakır, çağrıyı düşürmez."""
    kayitlar: dict = {}
    if isinstance(seen, dict):
        for anahtar, zaman in seen.items():
            sayi = _sayi(zaman)
            if isinstance(anahtar, str) and anahtar and sayi is not None:
                kayitlar[anahtar[:200]] = sayi
    # Tavan: en **eski** düşer; karma sırasına göre değil.
    fazla = len(kayitlar) - _MAX_SEEN
    if fazla > 0:
        for anahtar, _ in sorted(kayitlar.items(), key=lambda ikili: ikili[1])[:fazla]:
            kayitlar.pop(anahtar, None)
    veri = {
        "seen": kayitlar,
        "last": {k: last[k] for k in ("text", "at") if k in (last or {})},
    }
    gecici = None
    with _KILIT:
        try:
            yol = path()
            yol.parent.mkdir(parents=True, exist_ok=True)
            fd, ad = tempfile.mkstemp(dir=str(yol.parent), prefix=".awareness-", suffix=".tmp")
            gecici = Path(ad)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(veri, f, ensure_ascii=False)
                    f.flush()
                    os.fsync(f.fileno())
            except OSError:
                # fdopen/yazım düştü: fd sızmasın, geçici dosya kalmasın.
                try:
                    os.close(fd)
                except OSError:
                    _record_failure("modules/awareness_state.py:save:fd")
                raise
            os.replace(gecici, yol)
        except OSError:
            _record_failure("modules/awareness_state.py:save")
            if gecici is not None:
                try:
                    gecici.unlink(missing_ok=True)
                except OSError:
                    _record_failure("modules/awareness_state.py:save:temizlik")
