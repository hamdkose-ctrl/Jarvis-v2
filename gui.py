"""Jarvis başlatıcısı: anahtar ve güncelleme kontrolünden sonra Komut Merkezi (web arayüzü) açılır.

Çalıştır:  python gui.py        (komut satırı sürümü: python main.py)
Eski Tk pencere arayüzü (pages/pages2/panel/chatview/theme) 2026-10-05 kaldırıldı.
"""
from modules.diagnostics import record_failure as _record_failure
import os
import sys
from modules import console_encoding
# Yönlendirilmiş Windows stdout'u cp1254 olabilir; model/araç metni emoji taşırsa
# print() turu düşürüyordu. Kodlamayı süreç başında sabitle (canlı bulgu 30 Kasım).
console_encoding.enable()
import threading
import tkinter as tk
from modules import startup_metrics
from pathlib import Path
from tkinter import messagebox

# Anahtarsız da Komut Merkezi açılır. Anahtar aktif profilin Ayarlar ekranından
# eklenir; global/legacy anahtar sorarak kullanıcıyı boş bir hesaba yönlendirme.

# Tek kopya kilidi güncelleme ve motor yüklenmeden önce alınır.
if __name__ == "__main__":
    try:
        import instance
        instance.take_over()
    except Exception:                     # noqa: BLE001
        _record_failure('gui.py:<module>')
        raise SystemExit(1)

# GitHub ana dalı açılışı bloklamaz; kontrol arka planda yalnız bildirim üretir.
def _check_updates_background() -> None:
    try:
        import updater
        update = updater.check(apply_now=False)
        if update:
            print("[Güncelleme]", update)
    except Exception as exc:              # noqa: BLE001 - güncelleme olmazsa eski sürümle devam
        _record_failure('gui.py:_check_updates_background')
        print(f"[Uyarı] Güncelleme denetlenemedi: {type(exc).__name__}")


def _start_update_check() -> None:
    if __name__ == "__main__" and "--guncellemesiz" not in sys.argv:
        threading.Thread(target=_check_updates_background, name='jarvis-update-check', daemon=True).start()


def _start_work_mail() -> None:
    """Açılışta bir kez: iş maili açıksa Outlook'u açar (T54/T66).

    Tek sahip `pc_autonomy_queue.startup_prepare_once()`: bayrak orada. GUI ile
    giriş noktası (`main.main`) aynı kancayı paylaşır; iki bağımsız thread aynı
    anda `outlook.ensure_open()`'a girip Outlook'u iki kez açmaz. Başarısız
    olursa sessiz: kullanıcıya hata gösterilmez, motor düşmez.
    """
    try:
        from modules import pc_autonomy_queue
        pc_autonomy_queue.startup_prepare_once()
        pc_autonomy_queue.restore_awareness()
    except Exception:  # noqa: BLE001 - açılış yardımcısı asla uygulamayı düşürmez
        _record_failure('gui.py:_start_work_mail')


# Komut Merkezi (web arayüzü) tek arayüzdür. Açılamazsa nedeni gösterilir; eski yedek pencere yoktur.
def main() -> None:
    startup_metrics.mark('web_import_start')
    try:
        import web
        startup_metrics.mark('web_imported')
    except Exception as exc:              # noqa: BLE001
        _record_failure('gui.py:main')
        import traceback
        detail = __import__("modules.diagnostics", fromlist=["failure_detail"]).failure_detail()
        try:
            (Path.home() / ".jarvis" / "baslatma_hatasi.log").write_text(detail, encoding="utf-8")
        except OSError:
            pass
        print(detail)
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("Jarvis", f"Jarvis açılamadı: {type(exc).__name__}: {exc}\n\n"
                                 f"Ayrıntı: {Path.home() / '.jarvis' / 'baslatma_hatasi.log'}")
            root.destroy()
        except Exception:                 # noqa: BLE001
            _record_failure('gui.py:main')
            pass
        sys.exit(1)
    _start_update_check()
    _start_work_mail()
    startup_metrics.mark('web_main_start')
    web.main()


if __name__ == "__main__":
    main()