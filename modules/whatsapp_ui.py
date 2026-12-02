"""WhatsApp masaüstü arayüzü: isimle sohbet arama.

Neden ayrı modül: `messaging.send_whatsapp` yalnız **kayıtlı numara** ile çalışır
(`whatsapp://send?phone=...`). Kullanıcının WhatsApp'ta kayıtlı ama telefon rehberinde
olmayan kişiler ("Bitanem" gibi) için numara yok → mesaj gitmiyordu (canlı bulgu
26 Kasım 14:13). Bu modül arayüzden arar.

Güvenlik sınırı (kaldırılan eski GUI yolundan farkı):
- Arama **yalnız arar ve sonuçları gösterir**; kişi seçmez.
- Yazma/gönderme `confirm=True` olmadan **yapılmaz**; onayı kullanıcı verir.
- Enter, yazılan metin **ekranda görüldükten sonra** basılır; görülmezse gönderilmez
  (canlı bulgu 1 Aralık 00:30: odak arama kutusundayken yapıştırma hiçbir yere düşmedi,
  Jarvis yine de "gönderme komutunu uyguladım" dedi).
"""
from __future__ import annotations

import time
from pathlib import Path

from config import DATA_DIR

try:                      # pywin32: öne alma reddini tanımak için (yoksa sınıflandırma yok)
    import pywintypes as _pywintypes
    _PENCERE_REDDI: tuple[type[BaseException], ...] = (_pywintypes.error,)
except ImportError:       # pywin32 yoksa her hata kaydedilir (yanlış sessizleştirme yok)
    _PENCERE_REDDI = ()

from modules.diagnostics import record_failure as _record_failure

TITLE = "WhatsApp"
WINDOW_CLASS = "WinUIDesktopWin32WindowClass"
_PAUSE = 0.35


def window() -> dict | None:
    """WhatsApp ana penceresini bulur (tepside saklı olabilir; görünürlük şart değil).

    WhatsApp GDI+ yardımcı penceresi "GDI+ Window (WhatsApp.Root.exe)" başlığıyla
    görünür ve sohbet penceresi değildir. Onu seçmek `_window_rect` hatasına ve
    tıklamaların boşa gitmesine yol açıyordu; yalnız bilinen ana sınıf ya da tam
    başlık kabul edilir. Birden çok eşleşmede en büyük pencere kazanır.
    """
    try:
        import win32gui
    except Exception:
        _record_failure("modules/whatsapp_ui.py:window")
        return None
    found: list[dict] = []

    def visit(handle, _):
        title = win32gui.GetWindowText(handle) or ""
        try:
            klass = win32gui.GetClassName(handle)
        except Exception:
            _record_failure("modules/whatsapp_ui.py:window:class")
            klass = ""
        main = klass == WINDOW_CLASS or title.strip() == TITLE
        if not main or "GDI+" in title:
            return True
        try:
            area = win32gui.IsWindowVisible(handle) and 1 or 0
            left, top, right, bottom = win32gui.GetWindowRect(handle)
            area = max(area, (right - left) * (bottom - top))
        except Exception:
            _record_failure("modules/whatsapp_ui.py:window:rect")
            area = 0
        found.append({"handle": handle, "title": title, "_area": area})
        return True

    win32gui.EnumWindows(visit, None)
    if not found:
        return None
    best = max(found, key=lambda item: item.get("_area", 0))
    return {"handle": best["handle"], "title": best["title"]}


def _foreground() -> int:
    import win32gui
    return int(win32gui.GetForegroundWindow() or 0)


def _beklenen_ret(hata: BaseException) -> bool:
    """Öne alma Windows tarafından **engellendiğinde** pywin32 hata atar.

    Canlı (1 Aralık 2026): arka plandaki süreçte `SetForegroundWindow`
    `(0, 'SetForegroundWindow', 'No error message is available')` atıyor. Bu,
    işletim sisteminin bilinçli engellemesidir; ajan diğer iki yolu denemeye devam
    eder. Beklenen bu ret tanı kaydı üretmez; gerçek arızalar üretmeye devam eder.
    """
    args = getattr(hata, "args", ())
    return len(args) >= 2 and args[0] == 0 and args[1] == "SetForegroundWindow"


def _ensure_visible(handle: int) -> None:
    """Restore a tray/minimized window that still reports a tiny off-screen rect.

    Live 2 Aralık: WhatsApp was restored by name but its main window stayed at
    (-25600,-25600) with a 159x27 rect. Every OCR crop and click was therefore
    empty. A real restore is part of raising the window, not a separate caller.
    """
    import win32gui
    import win32con
    try:
        left, top, right, bottom = win32gui.GetWindowRect(handle)
        if right - left >= 300 and bottom - top >= 300:
            return
        win32gui.ShowWindow(handle, win32con.SW_RESTORE)
        time.sleep(0.15)
        left, top, right, bottom = win32gui.GetWindowRect(handle)
        if right - left >= 300 and bottom - top >= 300:
            return
        width = min(1000, int(win32gui.GetSystemMetrics(0) * 0.7))
        height = min(800, int(win32gui.GetSystemMetrics(1) * 0.8))
        win32gui.MoveWindow(handle, 80, 80, max(300, width), max(300, height), True)
    except Exception:
        _record_failure("modules/whatsapp_ui.py:_ensure_visible")


def _raise_window(handle: int) -> bool:
    """Pencereyi öne almayı dener; **gerçekten** öne geldiyse True.

    Canlı kusur (26 Kasım 17:5x): arka plandaki süreç `SetForegroundWindow` çağırınca
    Windows sessizce engelliyor ve ajan "WhatsApp penceresi öne alınamadı" diyordu.
    Tek deneme yerine sırayla üç yol denenir ve sonuç `GetForegroundWindow` ile doğrulanır.
    """
    import win32con
    import win32gui
    try:
        win32gui.ShowWindow(handle, win32con.SW_RESTORE)
    except Exception:
        _record_failure("modules/whatsapp_ui.py:_raise_window:show")
    _ensure_visible(handle)
    for attempt in range(2):
        try:
            win32gui.SetForegroundWindow(handle)
        except _PENCERE_REDDI as hata:
            if not _beklenen_ret(hata):
                _record_failure("modules/whatsapp_ui.py:_raise_window:setfg")
        except Exception:
            _record_failure("modules/whatsapp_ui.py:_raise_window:setfg")
        if _foreground() == handle:
            return True
        try:
            import win32api
            import win32process
            current = win32api.GetCurrentThreadId()
            front = _foreground()
            front_thread = win32process.GetWindowThreadProcessId(front)[0]
            if front_thread and front_thread != current:
                win32process.AttachThreadInput(current, front_thread, True)
                try:
                    win32gui.BringWindowToTop(handle)
                    win32gui.SetForegroundWindow(handle)
                finally:
                    win32process.AttachThreadInput(current, front_thread, False)
        except _PENCERE_REDDI as hata:
            if not _beklenen_ret(hata):
                _record_failure("modules/whatsapp_ui.py:_raise_window:attach")
        except Exception:
            _record_failure("modules/whatsapp_ui.py:_raise_window:attach")
        if _foreground() == handle:
            return True
        try:
            switch = getattr(win32gui, "SwitchToThisWindow", None)
            if switch is None:
                import ctypes
                switch = ctypes.windll.user32.SwitchToThisWindow
            switch(handle, True)
        except Exception:
            _record_failure("modules/whatsapp_ui.py:_raise_window:switch")
        if _foreground() == handle:
            return True
        time.sleep(0.25 * (attempt + 1))
    return _foreground() == handle


def show() -> dict:
    """Pencereyi öne alır (tepside kapalıysa geri yükler)."""
    info = window()
    if not info:
        return {"status": "no_window", "text": "WhatsApp penceresini bulamadım; açık mı?"}
    if not _raise_window(info["handle"]):
        return {"status": "failed", "text": "WhatsApp penceresi öne alınamadı; hiçbir şey yazmadım."}
    time.sleep(_PAUSE)
    return {"status": "done", "text": "WhatsApp öne alındı."}


_CASE_SUFFIXES = ("lerden", "lardan", "den", "dan", "ten", "tan", "nin", "nın", "nun", "nün",
                  "ye", "ya", "ne", "na", "ni", "nı", "nu", "nü", "e", "a", "i", "ı", "u", "ü")
_FILLERS = {"bir", "bu", "şu", "su", "o", "ve", "ile"}
_HONORIFICS = {"hanim", "hanım", "bey", "abi", "abla", "teyze", "amca", "hocam"}


def _strip_suffix(word: str) -> str:
    """Tek kelimeden hâl ekini atar (kısa adı bozmadan)."""
    for suffix in _CASE_SUFFIXES:
        keep = 4 if len(suffix) == 1 else 3
        if len(word) - len(suffix) >= keep and word.endswith(suffix):
            return word[: len(word) - len(suffix)]
    return word


def search_variants(name: str) -> list[str]:
    """Arama adayları: **tam ad korunur**, ek atması yalnız sonradan denenir.

    Kullanıcı kuralı (26 Kasım): "'bitaneme' derken 'bitanem'e demek istiyorum."
    Ama "Fatma" gibi adlar da bozulmamalı. Bu yüzden sıra: tam ad → sondaki ek atılmış
    hâli → son kelime → son kelimenin ek atılmış hâli. Hangisi sonuç verirse o kullanılır;
    böylece ek atması **aday doğrulamasıyla** yapılır, körlemesine değil.
    """
    from modules.pc_hands import _fold
    # Kesme işareti ek sınırıdır: "Zeynep'e" → "zeynep" (ayrı kelime yapmaz).
    raw = str(name or "").split("'")[0] if "'" in str(name or "") else str(name or "")
    text = _fold(raw)
    words = [w for w in text.split() if w and w not in _FILLERS]
    words = [w for w in words if w not in _HONORIFICS]
    if not words:
        return []
    full = " ".join(words)
    last = words[-1]
    candidates = [full, " ".join(words[:-1] + [_strip_suffix(last)]) if len(words) > 1 else _strip_suffix(full),
                  last, _strip_suffix(last)]
    out: list[str] = []
    for item in candidates:
        item = item.strip()
        if len(item) >= 2 and item not in out:
            out.append(item)
    return out


def search_query(name: str) -> str:
    """İlk (en güvenilir) arama adayı: tam ad. Ek atması `search_variants` ile yapılır."""
    variants = search_variants(name)
    return variants[0] if variants else ""


def _window_rect() -> tuple[int, int, int, int] | None:
    """WhatsApp penceresinin ekran dikdörtgeni; pencere yoksa/ölçülemezse None."""
    found = window()
    if not found:
        return None
    try:
        import win32gui
        left, top, right, bottom = win32gui.GetWindowRect(found["handle"])
    except Exception:
        _record_failure("modules/whatsapp_ui.py:_window_rect")
        return None
    if right - left < 200 or bottom - top < 200:
        return None
    # DPI: win32 koordinatı 96 dpi'ye sanallaştırılırken ekran görüntüsü fiziksel piksel
    # olabilir. Ölçülen canlı hata (1 Aralık): 800x600 sanal pencere, 1500 px ekranda
    # yazma şeridini kesiyordu. Oranı ekran genişliğinden hesapla.
    try:
        import ctypes
        from PIL import ImageGrab
        logical_w = ctypes.windll.user32.GetSystemMetrics(0)
        physical_w = ImageGrab.grab().size[0]
        if logical_w and physical_w > logical_w:
            scale = physical_w / logical_w
            left, top, right, bottom = (round(v * scale) for v in (left, top, right, bottom))
    except Exception:
        _record_failure("modules/whatsapp_ui.py:_window_rect:dpi")
    return (max(0, left), max(0, top), right, bottom)


def _screen_text() -> str | None:
    """WhatsApp penceresindeki yazıyı okur; okuyamazsa None (bilinmez, boş değil).

    Tüm ekran değil pencere okunur: arkadaki tarayıcı metni "mesaj yazıldı" sanılmasın
    (1 Aralık ölçümü: tarayıcıdaki "mesaj/yazın" kelimeleri kısa bir mesajı doğruladı)."""
    try:
        from modules import pc_vision
        words = pc_vision.read_screen(bbox=_window_rect())
    except Exception:
        _record_failure("modules/whatsapp_ui.py:_screen_text")
        return None
    return " ".join(str(row.get("text") or "") for row in words)


def _text_visible(body: str, screen: str) -> bool:
    """Metin ekranda görünüyor mu? OCR küçük yazıda kelime düşürebilir; tam eşitlik
    değil, 4+ harfli kelimelerin en az %60'ı aranır. Hiç yapıştırılmamış metinde oran 0."""
    from modules.pc_hands import _fold
    import re

    def _words(value: str) -> list[str]:
        return [w for w in re.findall(r"[0-9a-zçğıöşü]+", _fold(value)) if len(w) >= 4]

    haystack = " " + " ".join(_words(screen)) + " "
    wanted = _words(body)
    if not wanted:
        probe = _fold(body).strip()
        return bool(probe) and probe in _fold(screen)
    hits = sum(1 for word in wanted if " " + word + " " in haystack)
    return hits / len(wanted) >= 0.6


def _screen_visible(body: str) -> bool | None:
    screen = _screen_text()
    return None if screen is None else _text_visible(body, screen)


def _compose_text() -> str | None:
    """Pencerenin alt şeridi (yazma alanı) — sohbet geçmişindeki kelimeler sayılmasın."""
    rect = _window_rect()
    if not rect:
        return None
    left, top, right, bottom = rect
    try:
        from modules import pc_vision
        words = pc_vision.read_screen(bbox=(left, max(top, bottom - 140), right, bottom))
    except Exception:
        _record_failure("modules/whatsapp_ui.py:_compose_text")
        return None
    return " ".join(str(row.get("text") or "") for row in words)


def _compose_visible(body: str) -> bool | None:
    """Yazma alanında mı? Alt şerit okunamazsa tüm pencereye düşer (göndermeyi kilitlemesin)."""
    band = _compose_text()
    if band and band.strip():
        return _text_visible(body, band)
    return _screen_visible(body)


def compose_visible(text: str) -> bool | None:
    """Yazma alanındaki metni ekrandan doğrular; None = ekran okunamadı (bilinmez)."""
    return _compose_visible(text)


def _no_results_on_screen() -> bool:
    """WhatsApp "sonuç yok" durumunu ekrandan okur (aday doğrulaması)."""
    screen = _screen_text()
    if screen is None:
        return False
    from modules.pc_hands import _fold
    folded = _fold(screen.casefold())
    return "bulunamadi" in folded or "no chats found" in folded or "sonuc yok" in folded


def open_search(name: str) -> dict:
    """Arama kutusuna adı yazar (Ctrl+F + yapıştır). Kişi seçmez, mesaj göndermez.

    Adaylar sırayla denenir: tam ad → ek atılmış → son kelime. "Sonuç yok" görülürse
    bir sonraki adaya geçilir; böylece "Fatma" bozulmaz, "bitaneme" ise "bitanem"e düşer.
    """
    variants = search_variants(name)
    if not variants:
        return {"status": "empty", "text": "Kimi arayacağımı anlayamadım; adı söyler misin?"}
    opened = show()
    if opened["status"] != "done":
        return opened
    used = ""
    for query in variants:
        try:
            import pyautogui
            from modules.pc_hands import write_clipboard
            pyautogui.hotkey("ctrl", "f")
            time.sleep(_PAUSE)
            pyautogui.hotkey("ctrl", "a")
            write_clipboard(query)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(1.1)
        except Exception:
            _record_failure("modules/whatsapp_ui.py:open_search")
            return {"status": "failed", "text": "WhatsApp'ta arama yapamadım."}
        used = query
        if not _no_results_on_screen():
            break
    return {"status": "done", "text": f"WhatsApp'ta “{used}” arattım.",
            "next": "Ekrandaki sonuçlardan hangisi doğru kişi? Onaylamadan mesaj yazmam."}


# Left-pane labels are WhatsApp chrome, not contact names. They are only used
# to skip non-chat rows when opening the most recent conversation.
_LEFT_CHROME = {"sohbetler", "tümü", "tumü", "okunmamış", "okunmamis", "durum",
                "kanallar", "topluluklar", "ayarlar", "profil", "ortak gruplar",
                "kişisel mesajlarınız", "kisisel mesajlariniz", "belgeyi", "app"}


def _same_name(left: str, right: str) -> bool:
    from modules.contact_resolution import normalize
    a, b = normalize(left), normalize(right)
    if not a or not b:
        return False
    if a == b:
        return True
    # A very short OCR fragment ("Bi") is not proof that the full chat is open.
    return min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))


def _row_for(name: str, rows: list[dict], top: int) -> dict | None:
    """First visible chat row whose leading words are exactly this name."""
    from modules.contact_resolution import normalize
    key = normalize(name)
    if not key:
        return None
    for row in sorted(rows, key=lambda item: int(item.get("y", 0))):
        if int(row.get("y", 0)) < top + 110:
            continue
        words = [w for w in str(row.get("text") or "").split() if w]
        for count in range(1, min(6, len(words)) + 1):
            if normalize(" ".join(words[:count])) == key:
                return row
    return None


def _target_name(name: str, visible: list[str]) -> str | None:
    """Resolve a mention against the names actually on screen, failing closed."""
    from modules import contact_resolution
    found = contact_resolution.resolve(name, visible)
    if found.get("status") == "unique":
        return str(found.get("match") or "")
    return None


def open_chat(name: str) -> dict:
    """Open one exact chat from WhatsApp search; never writes or sends.

    The search result is selected only when its leading name matches the
    resolved contact and the chat header confirms that chat afterwards.
    """
    from modules import whatsapp_vision
    variants = search_variants(name)
    if not variants:
        return {"status": "empty", "text": "Kimi açacağımı anlayamadım; adı söyler misin?"}
    opened = show()
    if opened["status"] != "done":
        return opened
    header = whatsapp_vision.chat_header()
    if header and _same_name(header, name):
        return {"status": "done", "text": f"WhatsApp sohbeti zaten açık: “{header}”.", "name": header}
    searched = open_search(name)
    if searched.get("status") != "done":
        return searched
    rows = whatsapp_vision.visible_contact_rows()
    visible = whatsapp_vision.visible_contact_names()
    target_name = _target_name(name, visible)
    if target_name is None:
        return {"status": "needs_user",
                "text": "Aradığın kişiyi ekranda tek ve net eşleşmeyle bulamadım; sohbeti açmadım."}
    rect = _window_rect()
    if not rect:
        return {"status": "no_window", "text": "WhatsApp penceresini ölçemedim; sohbeti açmadım."}
    target = _row_for(target_name, rows, rect[1])
    if target is None:
        return {"status": "needs_user",
                "text": f"WhatsApp’ta “{target_name}” sonucunu göremedim; sohbeti açmadım."}
    try:
        import pyautogui
        pyautogui.click(int(target["x"]), int(target["y"]))
        time.sleep(0.8)
    except Exception:
        _record_failure("modules/whatsapp_ui.py:open_chat")
        return {"status": "failed", "text": "Sohbeti açamadım; hiçbir şey yazmadım."}
    header = whatsapp_vision.chat_header()
    if header and _same_name(header, target_name):
        return {"status": "done", "text": f"WhatsApp’ta “{header}” sohbetini açtım.", "name": header}
    return {"status": "failed",
            "text": f"“{target_name}” sohbetini açtığımı ekrandan doğrulayamadım; mesaj yazmadım."}


def open_last_chat() -> dict:
    """Open the most recent visible conversation; read-only, never sends."""
    from modules import whatsapp_vision
    opened = show()
    if opened["status"] != "done":
        return opened
    header = whatsapp_vision.chat_header()
    if header:
        return {"status": "done", "text": f"Açık sohbet: “{header}”.", "name": header}
    screen = _screen_text()
    if not screen or not any(word in screen.casefold() for word in ("whatsapp", "sohbetler", "aratın")):
        return {"status": "unreadable", "text": "WhatsApp ekranı görünmüyor; başka bir pencereyi okumuyorum."}
    try:
        import pyautogui
        pyautogui.press("esc")
        time.sleep(0.4)
    except Exception:
        _record_failure("modules/whatsapp_ui.py:open_last_chat:esc")
        return {"status": "failed", "text": "WhatsApp aramasını kapatamadım; sohbeti açmadım."}
    rect = _window_rect()
    if not rect:
        return {"status": "no_window", "text": "WhatsApp penceresini ölçemedim; sohbeti açmadım."}
    rows = whatsapp_vision.visible_contact_rows()
    target = None
    for row in sorted(rows, key=lambda item: int(item.get("y", 0))):
        if int(row.get("y", 0)) < rect[1] + 150:
            continue
        words = {w.casefold().strip(" .,:;|-()[]") for w in str(row.get("text") or "").split()}
        if words & _LEFT_CHROME or len(" ".join(words)) < 2:
            continue
        target = row
        break
    if target is None:
        return {"status": "needs_user", "text": "Açık bir sohbet göremedim; sohbeti elle aç."}
    try:
        import pyautogui
        pyautogui.click(int(target["x"]), int(target["y"]))
        time.sleep(0.8)
    except Exception:
        _record_failure("modules/whatsapp_ui.py:open_last_chat:click")
        return {"status": "failed", "text": "Sohbeti açamadım."}
    header = whatsapp_vision.chat_header()
    if not header:
        return {"status": "failed", "text": "Açtığım sohbeti ekrandan doğrulayamadım."}
    return {"status": "done", "text": f"WhatsApp’ta “{header}” sohbetini açtım.", "name": header}


PENDING_FILE = DATA_DIR / "bellek" / "whatsapp-bekleyen.json"


def _pending_path():
    return PENDING_FILE


def remember_pending(name: str, text: str) -> None:
    """Onay bekleyen mesajı saklar (kişi + metin)."""
    import json
    path = _pending_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"name": name, "text": text}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        _record_failure("modules/whatsapp_ui.py:remember_pending")


def pending() -> dict | None:
    import json
    try:
        data = json.loads(_pending_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception:
        _record_failure("modules/whatsapp_ui.py:pending")
        return None
    return data if isinstance(data, dict) and data.get("text") else None


def clear_pending() -> None:
    try:
        _pending_path().unlink(missing_ok=True)
    except Exception:
        _record_failure("modules/whatsapp_ui.py:clear_pending")


def send_pending(*, confirm: bool = False) -> dict:
    """Onay verilirse bekleyen mesajı yazar ve gönderir."""
    data = pending()
    if not data:
        return {"status": "empty", "text": "Bekleyen bir WhatsApp mesajı yok."}
    if not confirm:
        return {"status": "needs_confirm",
                "text": f"“{data['name']}” için “{data['text']}” mesajını göndereyim mi?"}
    # The earlier search only showed results; on confirmation the exact chat
    # is opened and verified before any paste. If it cannot be verified, no
    # text is written and the pending message stays intact.
    opened = open_chat(str(data["name"]))
    if opened.get("status") != "done":
        return opened
    result = send_text(str(data["text"]), confirm=True)
    if result["status"] == "done":
        clear_pending()
    return result


def send_text(text: str, *, confirm: bool = False) -> dict:
    """Onaylıysa mesajı yazar ve gönderir; onay yoksa hiçbir şey yapmaz."""
    body = str(text or "").strip()
    if not body:
        return {"status": "empty", "text": "Mesaj boş."}
    if not confirm:
        return {"status": "needs_confirm",
                "text": f"“{body}” mesajını göndereyim mi? Onay vermeden göndermem."}
    opened = show()
    if opened["status"] != "done":
        return opened
    try:
        import pyautogui
        from modules.pc_hands import write_clipboard
        # Odak arama kutusunda kalabiliyor (canlı bulgu): önce yazma alanına tıkla.
        rect = _window_rect()
        if rect:
            left, _top, right, bottom = rect
            pyautogui.click(left + int((right - left) * 0.55), bottom - 35)
            time.sleep(0.25)
        write_clipboard(body)
        time.sleep(0.15)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.45)
    except Exception:
        _record_failure("modules/whatsapp_ui.py:send_text")
        return {"status": "failed", "text": "Mesajı yazamadım; göndermedim."}
    # Canlı bulgu (1 Aralık 00:30): odak arama kutusundayken yapıştırma hiçbir yere
    # düşmediği hâlde "gönderme komutunu uyguladım" dendi. Enter ancak metin ekranda
    # görüldükten sonra basılır; görülmezse gönderilmez.
    visible = _compose_visible(body)
    if visible is None:
        return {"status": "needs_user",
                "text": "Mesajı yazdım mı ekrandan doğrulayamadım; Enter’a basmadım. "
                        "Sohbet kutusunda metni görüyorsan kendin gönder."}
    if not visible:
        return {"status": "failed",
                "text": "Mesajı WhatsApp’ın yazma alanına yazamadım; göndermedim. "
                        "Sohbeti açıp “gönder” de."}
    try:
        pyautogui.press("enter")
    except Exception:
        _record_failure("modules/whatsapp_ui.py:send_text")
        return {"status": "failed", "text": "Mesajı yazdım ama Enter’a basamadım; göndermedim."}
    return {"status": "done",
            "text": "Mesajı yazdım ve Enter’a bastım; teslimi doğrulayamıyorum."}
