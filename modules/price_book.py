"""Sağlayıcı fiyat defteri: yalnız kullanıcının yazdığı fiyatla maliyet tahmini.

Jarvis sağlayıcının faturasını görmez. Fiyat uydurmak yerine kullanıcı
`fiyat.json` dosyasına 1 milyon token başına mikrodolar (1 $ = 1.000.000)
yazar; fiyat tanımlı değilse maliyet "bilinmiyor" kalır.

Dosya biçimi::

    {"gemini/flash": {"in": 3500, "out": 10500}}

Bu örnek 1M giriş token için 0,0035 $, 1M çıktı token için 0,0105 $ demektir.
"""
import json
from pathlib import Path

from modules.diagnostics import record_failure as _record_failure

_LIMIT_BYTES = 200_000
_PRICE_KEYS = ("in", "out")


def _path():
    from config import DATA_DIR
    return DATA_DIR / "fiyat.json"


def load():
    """Geçerli fiyat kayıtları; dosya yoksa/bozuksa boş sözlük (uydurma yok)."""
    try:
        path = _path()
        if not path.exists() or path.is_symlink() or path.stat().st_size > _LIMIT_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _record_failure("modules/price_book.py:load")
        return {}
    if not isinstance(data, dict):
        return {}
    clean = {}
    for key, value in data.items():
        if not (isinstance(key, str) and "/" in key) or not isinstance(value, dict):
            continue
        if set(value) != set(_PRICE_KEYS):
            continue
        if any(type(value[k]) is not int or value[k] < 0 for k in _PRICE_KEYS):
            continue
        clean[key.strip()] = {k: value[k] for k in _PRICE_KEYS}
    return clean


def estimate(rows, prices=None):
    """Satırlardan maliyet tahmini: (mikrodolar, fiyatlı, fiyatsız) döndürür.

    Yalnız sağlayıcının token bildirdiği satırlar hesaplanır. Token yoksa
    satır "fiyatsız" sayılmaz; hiç ölçülmemiş çağrı maliyete de girmez.
    """
    prices = load() if prices is None else prices
    total = 0
    priced = 0
    unpriced = 0
    for row in rows if isinstance(rows, (list, tuple)) else ():
        if not isinstance(row, dict):
            continue
        usage = row.get("usage")
        if not isinstance(usage, dict):
            continue
        cin = usage.get("input_tokens")
        cout = usage.get("output_tokens")
        if type(cin) is not int and type(cout) is not int:
            continue
        price = prices.get(f'{row.get("p")}/{row.get("m")}')
        if price is None:
            unpriced += 1
            continue
        if type(cin) is int and cin > 0:
            total += cin * price["in"] // 1_000_000
        if type(cout) is int and cout > 0:
            total += cout * price["out"] // 1_000_000
        priced += 1
    return total, priced, unpriced


def cost_line(rows, prices=None):
    """Özet için tek satır; fiyat defteri boşsa None (gürültü yok)."""
    prices = load() if prices is None else prices
    if not prices:
        return None
    total, priced, unpriced = estimate(rows, prices)
    if not priced:
        return ('Maliyet hesaplanamadı: `fiyat.json` dosyasında bu sağlayıcı/model için fiyat yok.')
    dolar = total / 1_000_000
    if 0 < dolar < 0.01:
        tutar = "<0,01 $"
    else:
        tutar = f"{dolar:,.2f}".replace(chr(44), chr(0)).replace(chr(46), chr(44)).replace(chr(0), chr(46)) + " $"
    ek = f' {unpriced} çağrı fiyatsız (tahmine girmedi).' if unpriced else ''
    return f"Maliyet (tahmini): {tutar}{ek}"
