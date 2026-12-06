"""Yeni arayüzün (nx) motor tarafı: Dosyalar ekranı, dosya işlemleri, Windows açılışında başlatma, arayüz ayarları.

web.Bridge bu fonksiyonları ince sarmalayıcılarla dışarı açar. Dosya yolları yalnızca kullanıcının kendi
klasörlerinde (İndirilenler, Masaüstü, Belgeler, Resimler, Jarvis Dosyaları) olabilir.
"""
from __future__ import annotations
from modules.diagnostics import record_failure as _record_failure

import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from config import DATA_DIR, load_settings, save_settings

HOME = Path.home()
FILES_DIR = HOME / "Documents" / "Jarvis Dosyaları"          # arayüzden yüklenen dosyalar buraya

CATS = {
    "pdf": {".pdf"},
    "word": {".docx", ".doc", ".odt", ".rtf"},
    "excel": {".xlsx", ".xlsm", ".xls", ".csv", ".ods"},
    "image": {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".heic"},
    "other": {".txt", ".md", ".pptx", ".ppt", ".dwg", ".dxf", ".json", ".xml", ".html", ".htm", ".log", ".zip"},
}
_ALL = set().union(*CATS.values())


_KNOWN_FOLDER_IDS = {      # Windows Known Folder kimlikleri (FOLDERID_*)
    "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "Documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "Downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "Pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
}


def known_folder(name: str) -> Path | None:
    """Windows'un bildirdiği gerçek klasör yolu (OneDrive yönlendirmesi, başka diske taşınmış, Türkçe ad). Windows dışında None."""
    guid = _KNOWN_FOLDER_IDS.get(name)
    if not guid or os.name != "nt":
        return None
    try:
        import ctypes
        import uuid
        from ctypes import wintypes
        raw = uuid.UUID(guid)
        class _GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
        g = _GUID(raw.time_low, raw.time_mid, raw.time_hi_version, (ctypes.c_ubyte * 8)(*raw.bytes[8:]))
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) != 0:
            return None
        try:
            path = Path(out.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(out)
        return path if path.is_dir() else None
    except Exception:
        _record_failure('modules/nxapi.py:known_folder')
        return None


def home_folder(name: str) -> Path | None:
    """Masaüstü/Belgeler/İndirilenler/Resimler (İngilizce ad: Desktop, Documents, Downloads, Pictures) klasörünün gerçek yolu:
    önce Windows'un bildirdiği, yoksa ana klasör ve OneDrive altındaki ad. Hiçbiri yoksa None."""
    kf = known_folder(name)
    if kf is not None and kf.is_dir():
        return kf
    for base in (HOME, HOME / "OneDrive"):
        if (base / name).is_dir():
            return base / name
    return None


def _roots() -> list[Path]:
    out = [FILES_DIR]
    for name in _KNOWN_FOLDER_IDS:                 # Windows'un söylediği gerçek klasörler, aynı kaynaktan izinli
        p = known_folder(name)
        if p is not None and p.resolve() not in {r.resolve() for r in out if r.exists()}:
            out.append(p)
    for c in ("Downloads", "İndirilenler", "Desktop", "Masaüstü", "Documents", "Belgeler", "Pictures", "Resimler",
              "OneDrive/Desktop", "OneDrive/Masaüstü", "OneDrive/Documents", "OneDrive/Belgeler"):
        p = HOME / c
        if p.is_dir() and p.resolve() not in {r.resolve() for r in out if r.exists()}:
            out.append(p)
    return out


def _cat(ext: str) -> str:
    return next((k for k, v in CATS.items() if ext in v), "other")


def upload_dir(owner: str | None = None) -> Path:
    """New UI uploads are profile-owned; historical shared files are not moved."""
    if owner is None:
        return FILES_DIR
    import re
    if not isinstance(owner,str) or not re.fullmatch(r'[a-z0-9]{1,128}',owner):
        raise ValueError('Dosya sahibi geçersiz.')
    base=FILES_DIR/'.profile-uploads'
    target=base/owner
    if FILES_DIR.is_symlink() or base.is_symlink() or target.is_symlink() or target.resolve()!=FILES_DIR.resolve()/'.profile-uploads'/owner:
        raise ValueError('Profil yükleme klasörü yönlendirilmiş.')
    return target


def profile_upload_allowed(path, owner=None) -> bool:
    """Fence the app's profile-upload namespace, not ordinary Windows files."""
    try:
        raw=Path(path).absolute()
        resolved=raw.resolve()
        lexical=FILES_DIR.absolute()/'.profile-uploads'
        private=FILES_DIR.resolve()/'.profile-uploads'
        if not (raw==lexical or lexical in raw.parents or resolved==private or private in resolved.parents):
            return True
        if owner is None:
            from modules import llm
            owner=llm.current_user()
        if not owner:
            return False
        target=upload_dir(owner)
        return resolved==target.resolve() or target.resolve() in resolved.parents
    except (OSError,ValueError,RuntimeError):
        return False


def chat_attachments(owner: str, values) -> tuple[dict[str, str], ...]:
    """Validate the files a chat composer attached, without accepting a text path.

    Only files already published in this owner's upload namespace are eligible.
    The returned canonical name comes from the stored file, not from the UI.
    """
    if values is None:
        return ()
    if not isinstance(values, (list, tuple)) or len(values) > 10:
        raise ValueError('En fazla 10 sohbet eki gönderilebilir.')
    root = upload_dir(owner).resolve()
    seen: set[Path] = set()
    rows: list[dict[str, str]] = []
    for item in values:
        if not isinstance(item, dict) or not {'path'} <= set(item) <= {'path', 'name'}:
            raise ValueError('Geçersiz sohbet eki.')
        raw = item.get('path')
        if not isinstance(raw, str) or not raw or len(raw) > 4096 or '\x00' in raw:
            raise ValueError('Geçersiz sohbet eki yolu.')
        try:
            path = Path(raw).absolute()
            if path.is_symlink():
                raise ValueError('Sohbet eki sembolik bağ olamaz.')
            resolved = path.resolve()
        except (OSError, RuntimeError):
            raise ValueError('Sohbet eki yolu doğrulanamadı.') from None
        if root not in resolved.parents:
            raise ValueError('Sohbet eki bu profilin yükleme alanında değil.')
        try:
            size = resolved.stat().st_size
        except OSError:
            raise ValueError('Sohbet eki erişilebilir değil.') from None
        if not resolved.is_file() or not 0 < size <= 200_000_000:
            raise ValueError('Sohbet eki boş, erişilemez veya 200 MB sınırını aşıyor.')
        if resolved in seen or not profile_upload_allowed(resolved, owner):
            raise ValueError('Sohbet eki yinelenmiş veya başka profile ait.')
        seen.add(resolved)
        rows.append({'name': resolved.name, 'path': str(resolved)})
    return tuple(rows)


def allowed(path: str | Path) -> Path | None:
    """Yol kullanıcının klasörlerinden birinde mi? Değilse None (arayüzden rastgele sistem dosyası açılmasın)."""
    if not profile_upload_allowed(path):
        return None
    try:
        p = Path(path).resolve()
        # A chat attachment is published into the signed-in owner's private
        # upload namespace. That namespace is not one of the ordinary Windows
        # file roots, but the owner has already chosen the exact file in the
        # native picker; Core may validate this path only for that owner.
        from modules import llm
        owner = llm.current_user()
        if owner:
            private = upload_dir(owner).resolve()
            if p == private or private in p.parents:
                return p
    except (OSError, ValueError, RuntimeError):
        return None
    for r in _roots():
        try:
            if r.exists() and (p == r.resolve() or r.resolve() in p.parents):
                return p
        except OSError:
            continue
    return None


_TR = {"Documents": "Belgeler", "Desktop": "Masaüstü", "Downloads": "İndirilenler", "Pictures": "Resimler"}


def _where(folder: Path) -> str:
    """Kısa, okunur konum: 'Jarvis Dosyaları › Proje', 'Masaüstü › jarvis V5'."""
    try:
        rel = folder.relative_to(FILES_DIR)
        if len(rel.parts)>=2 and rel.parts[0]=='.profile-uploads':
            return ' › '.join(('Jarvis Dosyaları','Profil yüklemeleri')+rel.parts[2:])
        return " › ".join(("Jarvis Dosyaları", "Ortak/eski dosyalar") + rel.parts)
    except ValueError:
        pass
    try:
        parts = [p for p in folder.relative_to(HOME).parts if p != "OneDrive"]
    except ValueError:
        return str(folder)
    return " › ".join(_TR.get(p, p) for p in parts) or "Ana klasör"


_FILE_CACHE_LOCK = threading.Lock()
_FILE_TTL = 45.0
_SCOPE_CACHE = {}  # key=(scope, roots, excludes); bounded shared snapshots
_SCAN_TOKENS = {}  # per-snapshot in-flight identity; older scans cannot overwrite newer ones


def invalidate_file_inventory():
    """A published local file effect invalidates snapshots and older in-flight scans.

    Ordinary chat still never scans; the next explicit file lookup refreshes.
    """
    with _FILE_CACHE_LOCK:
        _SCOPE_CACHE.clear()
        _SCAN_TOKENS.clear()


def _scan_files(roots=None, *, exclude=()) -> list[dict]:
    """Ağır kısım: tüm kökleri dolaşır, dosya satırlarını üretir. Sıralama/limit yok — önbelleğe ham gider."""
    seen, items = set(), []
    for root in (_roots() if roots is None else roots):
        for dirpath, dirnames, filenames in os.walk(root):
            depth = len(Path(dirpath).relative_to(root).parts)
            dirnames[:] = [d for d in dirnames if not d.startswith((".", "$", "node_modules", "__pycache__"))
                           and d not in ("AppData", "venv", ".venv")] if depth < 2 else []
            dirnames[:] = [d for d in dirnames if Path(dirpath,d) not in exclude]
            for fn in filenames:
                ext = Path(fn).suffix.lower()
                if ext not in _ALL or fn.startswith(("~$", ".")):
                    continue
                p = Path(dirpath) / fn
                try:
                    st = p.stat()
                    resolved = p.resolve()
                    private=FILES_DIR.resolve()/'.profile-uploads'
                    if private in resolved.parents and private not in root.resolve().parents:
                        continue
                    if not (root.resolve() in resolved.parents) or any(x == resolved or x in resolved.parents for x in exclude):
                        continue
                    key = str(resolved).lower()
                except (OSError, RuntimeError):
                    continue
                if key in seen:
                    continue
                seen.add(key)
                items.append({"path": str(p), "name": fn, "ext": ext.lstrip("."), "cat": _cat(ext),
                              "size": st.st_size, "mtime": st.st_mtime,
                              "folder": str(p.parent).replace(str(HOME), "~"),
                              "mine": root == FILES_DIR or FILES_DIR in root.parents, "where": _where(p.parent)})
                if len(items) >= 4000:
                    return items
    return items


def _scope_spec(scope,owner=None):
    if type(scope) is not int or scope not in (0,1,2,3,4,6):
        raise ValueError('Geçersiz dosya konumu.')
    roots = _roots()
    own=upload_dir(owner) if owner else None
    if scope == 0:
        candidates = ([own] if own else [])+[FILES_DIR]
    elif scope == 6:
        candidates = ([own] if own else [])+roots
    else:
        name = ('Desktop','Documents','Downloads','Pictures')[scope-1]
        translated = {'Desktop':'Masaüstü','Documents':'Belgeler','Downloads':'İndirilenler','Pictures':'Resimler'}[name]
        known = home_folder(name)
        candidates = [r for r in roots if r != FILES_DIR and
                      (r == known or r.name.casefold() in (name.casefold(), translated.casefold()))]
    # JARVIS uploads are a separate UI location even inside Documents.
    excluded = (FILES_DIR.resolve(),) if scope in (1,2,3,4) else ()
    key = (scope, tuple(str(r.resolve()) for r in candidates), excluded)
    return key,candidates,excluded,own


def cached_file_rows(owner=None):
    """Read only the fresh all-locations snapshot; never scan on ordinary chat."""
    key,_,_,_=_scope_spec(6,owner)
    with _FILE_CACHE_LOCK:
        cached=_SCOPE_CACHE.get(key)
        if cached is not None and time.monotonic()-cached[0]<_FILE_TTL:
            return [dict(row) for row in cached[1]]
    return None


def scoped_files(scope: int, query: str = '', *, force=False, owner=None) -> dict:
    """One inventory cache for Brain observations, both UIs, and paging."""
    key,candidates,excluded,own=_scope_spec(scope,owner)
    with _FILE_CACHE_LOCK:
        cached=_SCOPE_CACHE.get(key)
        if not force and cached is not None and time.monotonic()-cached[0]<_FILE_TTL:
            rows=cached[1]
            token=None
        else:
            token=object()
            _SCAN_TOKENS[key]=token
    if token is not None:
        try:
            rows=sorted(_scan_files(candidates,exclude=excluded),key=lambda r:(-r['mtime'],r.get('path','')))
            with _FILE_CACHE_LOCK:
                if _SCAN_TOKENS.get(key) is token:
                    _SCOPE_CACHE.pop(key,None)
                    _SCOPE_CACHE[key]=(time.monotonic(),rows)
                    while len(_SCOPE_CACHE)>24:
                        _SCOPE_CACHE.pop(next(iter(_SCOPE_CACHE)))
                elif key in _SCOPE_CACHE:
                    rows=_SCOPE_CACHE[key][1]
        finally:
            with _FILE_CACHE_LOCK:
                if _SCAN_TOKENS.get(key) is token:
                    _SCAN_TOKENS.pop(key,None)
    capped=len(rows)>=4000
    from modules.turkish_text import lower
    needle=lower(query.strip())
    return {'files':[dict(r) for r in rows if not needle or needle in lower(r['name'])],
            'dir':str(own or FILES_DIR),'scan_limited':capped}


def describe_file(path) -> dict | None:
    """Dosya listesindeki satırın aynısını tek dosya için üretir (içerik araması isabetleri için)."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return None
    ext = p.suffix.lower()
    return {"path": str(p), "name": p.name, "ext": ext.lstrip("."), "cat": _cat(ext), "size": st.st_size,
            "mtime": st.st_mtime, "folder": str(p.parent).replace(str(HOME), "~"),
            "mine": FILES_DIR in p.parents, "where": _where(p.parent)}


def list_files(limit: int = 400, force: bool = False, *, owner=None) -> dict:
    """Recovery UI keeps its list/count shape, not a second inventory."""
    data=scoped_files(6,force=force,owner=owner)
    return {**_shape_files(data['files'],limit),'dir':data['dir']}


_SHAPE_CACHE = {}


def _shape_files(rows: list[dict], limit: int) -> dict:
    """Ham satırları sıralayıp limit'ler ve kategori sayaçlarını üretir."""
    # Cache only the order. The O(N) signature notices an in-place adapter edit;
    # the expensive O(N log N) sort is reused across limits and UI refreshes.
    signature=tuple(x["mtime"] for x in rows)
    with _FILE_CACHE_LOCK:
        if _SHAPE_CACHE.get("signature") != signature:
            _SHAPE_CACHE.update(signature=signature, order=sorted(range(len(rows)), key=lambda i:rows[i]["mtime"], reverse=True))
        items = [dict(rows[i]) for i in _SHAPE_CACHE["order"][:limit]]
    counts = {k: sum(1 for x in items if x["cat"] == k) for k in CATS}
    counts["all"] = len(items)
    return {"files": items, "counts": counts, "dir": str(FILES_DIR)}


# Arayüz düğmesi -> File Desk uzman etiketi; metne gömülü komut üretmez.
ACTIONS = {
    "analiz": "dosyasını analiz et",
    "ozet": "dosyasını özetle",
    "excel": "dosyasını Excel'e dönüştür",
    "word": "dosyasını Word'e dönüştür",
    "pdf": "dosyasını PDF'e dönüştür",
    "cevir": "dosyasını İngilizceye çevir",
    "cevir_tr": "dosyasını Türkçeye çevir",
    "gorsel": "analiz et",
    "metin": "metni çıkar",
    "ocr": "yerel OCR ile oku",
    "telefon": "telefona gönder",
    "gorsellestir": "dosyasını görselleştir",
}


def _visible_windows() -> set:
    """Şu an ekranda görünen üst düzey pencereler (Windows)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    out: set = set()
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        if user32.IsWindowVisible(h) and user32.GetWindowTextLengthW(h) > 0:
            out.add(h)
        return True
    user32.EnumWindows(proc(cb), 0)
    return out


def _bring_new_window_front(before: set, wait: float = 10.0) -> None:
    """Açılan dosya/klasör penceresi Jarvis'in arkasında kalmasın: yeni pencere görününce öne getirir.

    Windows, arka plandaki bir programın başka pencereyi öne almasını engeller; kısa bir Alt tuşu
    vuruşu bu kilidi açar (Windows'un kendi önerdiği yöntem)."""
    import ctypes
    user32 = ctypes.windll.user32
    end = time.time() + wait
    while time.time() < end:
        time.sleep(0.25)
        try:
            new = [h for h in _visible_windows() if h not in before]
        except Exception:       # noqa: BLE001
            _record_failure('modules/nxapi.py:_bring_new_window_front')
            return
        if new:
            h = new[0]
            try:
                if user32.IsIconic(h):
                    user32.ShowWindow(h, 9)                # SW_RESTORE
                # Ön plandaki pencerenin girdi kuyruğuna geçici bağlanıp öne al. Alt tuşu KULLANMA:
                # Gezgin'de şerit kısayol harflerini (D, H, S, V, 1, 2…) gösteriyordu.
                kernel32 = ctypes.windll.kernel32
                fg = user32.GetForegroundWindow()
                t_fg = user32.GetWindowThreadProcessId(fg, None) if fg else 0
                t_me = kernel32.GetCurrentThreadId()
                attached = bool(t_fg and t_fg != t_me and user32.AttachThreadInput(t_me, t_fg, True))
                try:
                    user32.BringWindowToTop(h)
                    ok = user32.SetForegroundWindow(h)
                finally:
                    if attached:
                        user32.AttachThreadInput(t_me, t_fg, False)
                if not ok:      # son çare: hiçbir programın kullanmadığı F24 tuşu (görünür etkisi yok)
                    user32.keybd_event(0x87, 0, 0, 0)
                    user32.keybd_event(0x87, 0, 2, 0)
                    ok = bool(user32.SetForegroundWindow(h))
                if not ok:
                    # Dosya açıldı ama pencere öne gelmedi. Sessiz kalırsa kullanıcı işlemin
                    # gerçekleştiğini sanabilir; en azından günlüğe görünür bir iz bırak.
                    # (Arayüzde bildirim gösterme işi ayrı bir adım olarak duruyor.)
                    logging.getLogger('jarvis').warning(
                        'Açılan pencere öne getirilemedi; dosya açıldı ama arka planda kalmış olabilir.')
            except Exception:   # noqa: BLE001
                _record_failure('modules/nxapi.py:_bring_new_window_front')
                pass
            return


def _open_front(launch) -> None:
    try:
        before = _visible_windows()
    except Exception:           # noqa: BLE001
        _record_failure('modules/nxapi.py:_open_front')
        before = None
    launch()
    if before is not None:
        import threading
        threading.Thread(target=_bring_new_window_front, args=(before,), daemon=True).start()


def open_path(path: str, reveal: bool = False) -> bool:
    p = allowed(path)
    if p is None or not p.exists():
        raise ValueError("Bu dosyaya erişemiyorum.")
    if sys.platform.startswith("win"):
        if reveal:
            _open_front(lambda: subprocess.Popen(["explorer", "/select,", str(p)]))
        elif p.is_dir():
            _open_front(lambda: subprocess.Popen(["explorer", str(p)]))
        else:
            _open_front(lambda: os.startfile(str(p)))   # type: ignore[attr-defined]  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(p.parent if reveal else p)])
    return True


def pick_folder() -> str:
    """Windows'un kendi klasör seçme penceresi (Edge'in "bu siteye yüklensin mi" sorusu çıkmaz)."""
    if not sys.platform.startswith("win"):
        return ""
    ps = ("Add-Type -AssemblyName System.Windows.Forms;"
          "$f=New-Object System.Windows.Forms.Form -Property @{TopMost=$true};"
          "$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
          "$d.Description='Jarvis''e yüklenecek klasörü seç';$d.ShowNewFolderButton=$false;"
          "if($d.ShowDialog($f) -eq 'OK'){[Console]::OutputEncoding=[Text.Encoding]::UTF8;$d.SelectedPath}")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True,
                             timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return out.stdout.decode("utf-8", "ignore").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def folder_files(path: str, limit: int = 300) -> list[Path]:
    root = Path(path)
    if not root.is_dir():
        return []
    out: list[Path] = []
    boundary = root.resolve()
    def inside(p):
        try:
            return not p.is_symlink() and boundary in p.resolve().parents
        except (OSError, RuntimeError):
            return False
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith((".", "$", "__pycache__", "node_modules")) and inside(Path(dirpath)/d)]
        for fn in filenames:
            p = Path(dirpath) / fn
            try:
                if fn.startswith(("~$", ".")) or not inside(p) or not p.is_file() or not (0 < p.stat().st_size <= 200_000_000):
                    continue
            except OSError:
                continue
            out.append(p)
            if len(out) >= limit:
                return out
    return out


def import_folder(path: str, *, owner=None) -> dict:
    """Seçilen klasörü (alt klasörleriyle) Jarvis Dosyaları altına kopyalar; aslına dokunmaz."""
    import shutil
    root = Path(path)
    if not profile_upload_allowed(root,owner):
        raise ValueError('Başka profilin yükleme klasörü seçilemez.')
    candidates = folder_files(path,limit=301)
    limited = len(candidates)>300
    files = [p for p in candidates[:300] if profile_upload_allowed(p,owner)]
    if not files:
        raise ValueError("Klasörde yüklenecek dosya bulunamadı.")
    destination=upload_dir(owner)
    destination.mkdir(parents=True, exist_ok=True)
    # Claim a unique directory before copying: concurrent imports must not share it.
    label = root.name or 'klasor'
    for n in range(10000):
        base = destination / (label if n == 0 else f'{label}_{n}')
        try:
            base.mkdir()
            break
        except FileExistsError:
            continue
    else:
        raise FileExistsError('Klasör aktarımı için benzersiz ad bulunamadı.')
    ok = 0
    for p in files:
        dest = base / p.relative_to(root)
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
            ok += 1
        except OSError:
            continue
    if ok:
        invalidate_file_inventory()
    return {"ok": ok, "total": len(files), "dir": str(base), "limited": limited}


def save_upload(name: str, data: bytes) -> Path:
    from io import BytesIO
    return save_upload_stream(name, BytesIO(data))


def save_upload_stream(name: str, source, *, owner=None) -> Path:
    """Complete a streamed user upload before exposing its final filename.

    The old open('xb') path reserved a public name before transfer completed,
    allowing other readers to observe partially uploaded content. The file
    claim and OS create-only link now cover publication, not just naming.
    """
    import shutil
    import tempfile
    from modules import file_resource_guard, resource_leases

    destination=upload_dir(owner)
    if destination.is_symlink():
        raise ValueError('Yükleme klasörü sembolik bağ olamaz.')
    destination.mkdir(parents=True, exist_ok=True)
    name = Path(name).name or "dosya"
    staged = None
    try:
        with tempfile.NamedTemporaryFile(
                mode='wb', prefix='.jarvis-upload-',
                suffix='.tmp', dir=destination, delete=False) as stream:
            staged = Path(stream.name)
            shutil.copyfileobj(source, stream, length=1 << 20)
            stream.flush()
            os.fsync(stream.fileno())
        n = 0
        while n < 10000:
            dest = destination / (name if n == 0 else
                                f"{Path(name).stem}_{n}{Path(name).suffix}")
            try:
                with file_resource_guard.claim_paths(dest):
                    os.link(staged, dest)
                    invalidate_file_inventory()
                    return dest
            except (FileExistsError, resource_leases.LeaseConflict):
                # Concurrent uploads must choose another filename instead of
                # failing because a different thread owns this candidate.
                # A busy filename is not a license to overwrite or retry that
                # filename without its physical OS claim.
                n += 1
        raise FileExistsError('Yükleme için benzersiz dosya adı bulunamadı.')
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)

# ------------------------------------------------------------------ Windows açılışında başlat
def _startup_file() -> Path | None:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Jarvis.vbs"


def autostart_get() -> bool:
    f = _startup_file()
    return bool(f and f.exists())


def autostart_set(on: bool) -> bool:
    f = _startup_file()
    if f is None:
        raise ValueError("Bu özellik yalnızca Windows'ta çalışır.")
    if on:
        bat = Path(__file__).resolve().parents[1] / "baslat.bat"
        f.parent.mkdir(parents=True, exist_ok=True)
        # Gizli pencereyle başlat (komut penceresi görünmesin)
        f.write_text(f'CreateObject("WScript.Shell").Run """{bat}""", 0, False\r\n', encoding="utf-16")
    elif f.exists():
        f.unlink()
    return autostart_get()


# ------------------------------------------------------------------ arayüz ayarları
DEFAULTS = {"nx_theme": "dark", "nx_notify": True, "ai_mode": "auto", "voice_turn_reopen": False, "voice_engine": "edge"}


def ui_settings() -> dict:
    s = load_settings()
    out = {k: s.get(k, v) for k, v in DEFAULTS.items()}
    out["tray"] = bool(s.get("tray", True))
    out["autostart"] = autostart_get()
    out["provider"] = s.get("provider") or "gemini"
    out["wake_sensitivity"] = int(s.get("wake_sensitivity") or 3)
    out["wake_beep"] = s.get("wake_beep", True) is not False
    from modules import learning, personalization
    out["learn_from_chat"] = learning.enabled(personalization.Profile(personalization.get_active()))
    out["widget_on"] = s.get("widget_on", True) is not False
    out["mascot_window"] = s.get("mascot_window", sys.platform.startswith("win")) is True
    out["proactive_suggestions"] = s.get("proactive_suggestions", True) is not False
    out["voice_turn_reopen"] = s.get("voice_turn_reopen", False) is True
    engine = str(s.get("voice_engine") or "edge")
    out["voice_engine"] = engine if engine in ("windows", "piper") else "edge"
    return out


def ui_set(key: str, value) -> dict:
    """Arayüzden değiştirilebilen güvenli ayarlar (anahtar, gizlilik, izin yok)."""
    if key == "autostart":
        autostart_set(bool(value))
    elif key == "nx_theme" and value in ("dark", "light", "system"):
        save_settings(nx_theme=value)
    elif key == "learn_from_chat":
        from modules import personalization
        personalization.Profile(personalization.get_active()).set_pref(key, bool(value))
    elif key == "voice_engine" and value in ("edge", "windows", "piper"):
        save_settings(voice_engine=value)
    elif key in ("nx_notify", "tray", "wake_beep", "proactive_suggestions", "voice_turn_reopen",
                 "mascot_window"):
        save_settings(**{key: bool(value)})
    elif key == "wake_sensitivity":
        save_settings(wake_sensitivity=max(1, min(5, int(value))))
    elif key == "ai_mode" and value in ("auto", "gemini", "groq", "ollama"):
        from modules import llm
        llm.set_provider(value)   # anahtar yoksa ValueError
        save_settings(ai_mode=value)
    else:
        raise ValueError("Bu ayar arayüzden değiştirilemez.")
    return ui_settings()

