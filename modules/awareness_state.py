"""Uyanıklık hafızası: görülen olaylar ve son söylenen bildirim süreç yeniden
başlayınca kaybolmaz.

Canlı kusur (29 Kasım): `_SEEN` ve `_LAST_SPOKEN` yalnız bellekteydi. Uygulama her
açılışta aynı maili yeniden duyuruyordu ("34 okunmamış mail" üst üste) ve
"ne görüyorsun?" sorusu, dün söylenmiş bildirimleri yok sayıp "henüz bildirim yok"
diyordu.

Dosya tek ve küçüktür (`~/.jarvis/awareness-state.json`); testler
`JARVIS_AWARENESS_STATE` ile kendi yollarını verir. Bozuk/yok dosya hata değil:
boş kabul edilir, tanı yazılır.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path

from modules.diagnostics import record_failure as _record_failure

_MAX_SEEN = 400          # parmak izleri sınırsız büyümesin
_VARSAYILAN = Path.home() / ".jarvis" / "awareness-state.json"
_KILIT = threading.Lock()


def path() -> Path:
    """Durum dosyası; testler `JARVIS_AWARENESS_STATE` ile yönlendirir."""
    override = os.environ.get("JARVIS_AWARENESS_STATE")
    return Path(override) if override else _VARSAYILAN


def load() -> dict:
    """`{"seen": [...], "last": {...}}`; dosya yoksa/bozuksa boş döner."""
    yol = path()
    try:
        raw = yol.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"seen": [], "last": {}}
    except OSError:
        _record_failure("modules/awareness_state.py:load")
        return {"seen": [], "last": {}}
    try:
        veri = json.loads(raw)
    except ValueError:
        # Bozuk dosya sessizce yutulmaz: tanı yazılır, boş kabul edilir.
        _record_failure("modules/awareness_state.py:load:json")
        return {"seen": [], "last": {}}
    if not isinstance(veri, dict):
        return {"seen": [], "last": {}}
    seen = [s for s in (veri.get("seen") or []) if isinstance(s, str)]
    last = veri.get("last") if isinstance(veri.get("last"), dict) else {}
    return {"seen": seen[-_MAX_SEEN:], "last": last}


def save(seen, last) -> None:
    """Durumu atomik yazar; yazamazsa tanı bırakır, çağrıyı düşürmez."""
    yol = path()
    temiz_seen = [str(s)[:200] for s in seen][-_MAX_SEEN:]
    veri = {
        "seen": temiz_seen,
        "last": {k: last[k] for k in ("text", "at") if k in last},
    }
    gecici = None
    with _KILIT:
        try:
            yol.parent.mkdir(parents=True, exist_ok=True)
            fd, ad = tempfile.mkstemp(dir=str(yol.parent), prefix=".awareness-", suffix=".tmp")
            gecici = Path(ad)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(veri, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(gecici, yol)
        except OSError:
            _record_failure("modules/awareness_state.py:save")
            if gecici is not None:
                try:
                    gecici.unlink(missing_ok=True)
                except OSError:
                    _record_failure("modules/awareness_state.py:save:temizlik")
