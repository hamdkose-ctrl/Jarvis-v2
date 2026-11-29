"""Phase 4C: explicit, model-safe contracts for read-only browser observation."""
from __future__ import annotations

import concurrent.futures
import http.client
import json
import os
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any, Callable, Iterable
from urllib.parse import urljoin, urlsplit, urlunsplit


class ReadonlyBrowserError(ValueError):
    """A browser request exceeded the read-only observation boundary."""


_FORBIDDEN = frozenset({"click", "fill", "press", "select", "submit", "upload", "login"})
_SECRET_TYPES = frozenset({"password", "hidden", "token"})


def _url(value: str) -> str:
    parsed = urlsplit(str(value))
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ReadonlyBrowserError("Yalnız geçerli http/https adresi gözlemlenebilir.")
    if parsed.username or parsed.password:
        raise ReadonlyBrowserError("Adres kimlik bilgisi içeremez.")
    return value


def assert_readonly_action(action: dict[str, Any]) -> None:
    if not isinstance(action, dict) or not isinstance(action.get("op"), str):
        raise ReadonlyBrowserError("Tarayıcı eylemi geçersiz.")
    op = action["op"].casefold()
    if op in _FORBIDDEN:
        if op == "upload":
            raise ReadonlyBrowserError("Salt-okunur tarayıcıda yükleme yasaktır.")
        raise ReadonlyBrowserError("Salt-okunur tarayıcıda etkileşimli işlem yasaktır.")
    if op not in {"goto", "read", "accessibility", "tabs", "download_observe", "dialog_observe", "screenshot"}:
        raise ReadonlyBrowserError("Tanımlı olmayan tarayıcı eylemi yasaktır.")


def _field(element: Any, name: str, default: str = "") -> str:
    value = getattr(element, name, default)
    return value if isinstance(value, str) else default


def accessibility_tree(elements: Iterable[Any], *, limit: int = 100) -> list[dict[str, str]]:
    """Return only labels/roles; values of secret-bearing controls never leave the browser."""
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ReadonlyBrowserError("Erişilebilirlik öğe sınırı geçersiz.")
    tree: list[dict[str, str]] = []
    for element in elements:
        if len(tree) >= limit:
            break
        role = _field(element, "role", "generic")[:80]
        name = _field(element, "name")[:200]
        input_type = _field(element, "input_type").casefold()
        row = {"role": role, "name": name}
        if input_type and input_type not in _SECRET_TYPES:
            row["type"] = input_type[:50]
        tree.append(row)
    return tree


def observe_tabs(pages: Iterable[Any]) -> dict[str, Any]:
    tabs: list[dict[str, Any]] = []
    for page in pages:
        if len(tabs) >= 20:
            break
        url = _url(_field(page, "url"))
        title = _field(page, "title")[:300]
        tabs.append({
            "url": url,
            "title": title,
            "accessibility": accessibility_tree(getattr(page, "elements", ())),
        })
    return {"state": "observed", "tabs": tabs}


def download_receipt(url: str, filename: str, byte_count: int | None = None) -> dict[str, Any]:
    """A download is reported as an observed artifact; this contract never opens it."""
    _url(url)
    name = PurePath(filename).name
    if not name or name != filename or len(name) > 255:
        raise ReadonlyBrowserError("İndirme dosya adı geçersiz.")
    if byte_count is not None and (type(byte_count) is not int or byte_count < 0):
        raise ReadonlyBrowserError("İndirme boyutu geçersiz.")
    return {"state": "observed", "url": url, "filename": name, "bytes": byte_count}


def observe_dialog(dialog: dict[str, Any]) -> dict[str, str]:
    if not isinstance(dialog, dict):
        raise ReadonlyBrowserError("Tarayıcı diyaloğu geçersiz.")
    kind = dialog.get("type")
    message = dialog.get("message", "")
    if not isinstance(kind, str) or not kind.strip() or not isinstance(message, str):
        raise ReadonlyBrowserError("Tarayıcı diyaloğu geçersiz.")
    return {"state": "human_required", "kind": kind[:80], "message": message[:500]}


@dataclass
class CredentialVault:
    """Local vault facade. Encryption/decryption stay in the trusted host, never model payloads."""

    encrypt: Callable[[str], str]
    decrypt: Callable[[str], str]
    _entries: dict[str, str] | None = None

    def __post_init__(self) -> None:
        if not callable(self.encrypt) or not callable(self.decrypt):
            raise ReadonlyBrowserError("Yerel kimlik kasası sağlayıcısı geçersiz.")
        if self._entries is None:
            self._entries = {}

    def store(self, label: str, value: str) -> None:
        if not isinstance(label, str) or not label.strip() or not isinstance(value, str) or not value:
            raise ReadonlyBrowserError("Kimlik kasası girdisi geçersiz.")
        self._entries[label] = self.encrypt(value)

    def resolve_for_browser(self, label: str) -> str:
        if label not in self._entries:
            raise ReadonlyBrowserError("Kimlik kasası kaydı bulunamadı.")
        return self.decrypt(self._entries[label])

    def model_safe_metadata(self, label: str) -> dict[str, str]:
        if label not in self._entries:
            raise ReadonlyBrowserError("Kimlik kasası kaydı bulunamadı.")
        return {"label": label, "state": "available_to_trusted_browser_only"}


def two_factor_handoff(account_label: str, prompt: str = "") -> dict[str, str]:
    if not isinstance(account_label, str) or not account_label.strip() or not isinstance(prompt, str):
        raise ReadonlyBrowserError("2FA devri geçersiz.")
    return {"state": "human_required", "account": account_label[:100], "message": prompt[:500]}


_CDP_VARSAYILAN = "http://127.0.0.1:9222"
_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


def cdp_endpoint(raw: str | None = None) -> str:
    """Chrome DevTools adresi — yalnız bu makine (loopback) kabul edilir.

    Uzaktaki bir adres, tarayıcı profiline ağ üzerinden erişim demek olurdu;
    salt-okuma sınırı bunu kapsamaz.
    """
    deger = raw if raw is not None else (os.environ.get("JARVIS_CDP_URL") or _CDP_VARSAYILAN)
    try:
        parsed = urlsplit(str(deger))
    except ValueError:
        raise ReadonlyBrowserError("CDP adresi çözülemedi.")
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in _LOOPBACK:
        raise ReadonlyBrowserError("CDP adresi yalnız bu makinede (http, loopback) olabilir.")
    if parsed.username or parsed.password:
        raise ReadonlyBrowserError("CDP adresi kimlik bilgisi içeremez.")
    if parsed.query or parsed.fragment:
        raise ReadonlyBrowserError("CDP adresinde sorgu/parça olamaz.")
    # Doğrulanan parçalardan yeniden kur: kullanılan adres denetlenen adres olsun.
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", "")).rstrip("/")


def _sade_url(value: str) -> str:
    """Sekme adresinin kimlik taşıyabilecek kısmını (sorgu/parça) atar."""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    try:
        port = parsed.port
    except ValueError:
        return ""
    konak = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    netloc = konak if port is None else f"{konak}:{port}"
    return urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))


class _YerelRedirect(urllib.request.HTTPRedirectHandler):
    """Yönlendirme her adımda yeniden doğrulanır: loopback dışına çıkılamaz."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        hedef = urljoin(req.full_url, newurl)
        cdp_endpoint(hedef)
        if req.type == "https" and urlsplit(hedef).scheme != "https":
            raise ReadonlyBrowserError("CDP yönlendirmesi güvenli bağlantıyı düşüremez.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener() -> Any:
    """Proxy kapalı, yönlendirmesi denetlenen açıcı.

    `urlopen` ortam değişkenlerindeki `HTTP_PROXY`'yi kullanır; o zaman
    "loopback" denetimi fiilen bağlanılan hedefi garanti etmezdi.
    """
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _YerelRedirect())


_OPENER = _opener()


def _soket_zaman_asimi(yanit: Any, kalan: float) -> None:
    """Kalan bütçeyi soketin zaman aşımına yaz (desteklenmiyorsa sessiz geç)."""
    try:
        yanit.fp.raw._sock.settimeout(kalan)   # type: ignore[union-attr]
    except (AttributeError, OSError):
        return


def _govde_oku(opener: Any, adres: str, butce: float, bitis: float) -> bytes:
    """Yanıtı bütçe içinde parça parça okur (başlık dahil: çağıran bekler)."""
    with opener(adres, timeout=butce) as yanit:
        parcalar: list[bytes] = []
        okunan = 0
        while okunan < 200_000:
            kalan = bitis - time.monotonic()
            if kalan <= 0:
                raise TimeoutError("CDP yanıtı bütçeyi aştı")
            # Soket zaman aşımı her okuma için kalan bütçeye çekilir:
            # `read` istenen bayt gelene kadar bloklar, `read1` gelmez.
            _soket_zaman_asimi(yanit, kalan)
            parca = yanit.read1(min(65_536, 200_000 - okunan))
            if not parca:
                break
            parcalar.append(parca)
            okunan += len(parca)
    return b"".join(parcalar)


def open_tabs(endpoint: str | None = None, *, opener=None, timeout: float = 2.0) -> dict:
    """Açık Chrome sekmelerini **salt okuma** listeler (`/json/list`).

    Chromium tabanlı tarayıcı `--remote-debugging-port` ile açıksa tarayıcının
    kendi uç noktası yanıt verir; kapalıysa `{"state": "unavailable"}` döner.
    Adresin sorgu/parça kısmı atılır: sekme adresleri jeton taşıyabilir.
    """
    kok = cdp_endpoint(endpoint)
    if opener is None:
        opener = _OPENER.open
    # Bütçe **toplam** süredir: soket zaman aşımı her `recv` için ayrı sayılır,
    # damlatan bir yanıt (başlık ya da gövde) yoksa çağrıyı süresiz tutardı.
    # Bu yüzden okuma ayrı iş parçacığında koşar ve ana iş parçacığı bütçeyi bekler.
    butce = max(0.05, float(timeout))
    bitis = time.monotonic() + butce
    havuz = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        ham = havuz.submit(_govde_oku, opener, kok + "/json/list", butce, bitis).result(timeout=butce)
    except concurrent.futures.TimeoutError:
        return {"state": "unavailable", "reason": "cdp_yok"}
    except ReadonlyBrowserError:
        # Denetim devreye girdi (uzak yönlendirme, kimlik bilgisi vb.): sessizce
        # "tarayıcı yok" demek yerine ayrı durum bildir.
        return {"state": "blocked", "reason": "cdp_reddedildi"}
    except (OSError, ValueError, http.client.HTTPException):
        # Hata değil, olağan durum: tarayıcı hata ayıklama portuyla açık değil.
        return {"state": "unavailable", "reason": "cdp_yok"}
    finally:
        havuz.shutdown(wait=False)
    try:
        kayitlar = json.loads(ham or b"[]")
    except ValueError:
        # Kesik/bozuk gövde: tanı değil, "okunamadı".
        return {"state": "unavailable", "reason": "cdp_yok"}
    sekmeler: list[dict[str, str]] = []
    for kayit in kayitlar if isinstance(kayitlar, list) else []:
        if not isinstance(kayit, dict) or kayit.get("type") not in (None, "page"):
            continue
        adres = _sade_url(str(kayit.get("url") or ""))
        if not adres:
            continue
        sekmeler.append({"title": str(kayit.get("title") or "")[:120], "url": adres})
        if len(sekmeler) >= 20:
            break
    return {"state": "observed", "tabs": sekmeler}


_TARAMA_TTL = 20.0
_TARAMA = {"at": 0.0, "sayi": 0}
_TARAMA_KILIDI = threading.Lock()


def tabs_brief(now: float | None = None, *, timeout: float = 0.5) -> int:
    """Açık sekme sayısı; 20 sn önbellekli, en fazla `timeout` kadar bekler.

    Gözlem raporu her sorulduğunda ağa çıkmasın diye: tarayıcı kapalıysa da
    yanıt anında döner, iki saniyelik bağlantı beklemesi rapora yansımaz.
    """
    simdi = time.monotonic() if now is None else now
    with _TARAMA_KILIDI:
        if simdi - _TARAMA["at"] < _TARAMA_TTL:
            return int(_TARAMA["sayi"])
    try:
        sayi = len(open_tabs(None, timeout=timeout).get("tabs") or [])
    except ReadonlyBrowserError:
        sayi = 0
    # `at` ve `sayi` birlikte yazılır: arada giren thread eski sayıyı 20 sn
    # dondurmasın.
    with _TARAMA_KILIDI:
        _TARAMA.update({"at": simdi, "sayi": sayi})
    return sayi


class ChromeCDPReadonlyBridge:
    """Adapter boundary for a trusted host's Chrome DevTools connection.

    The caller supplies the CDP connector. This module neither discovers profiles nor
    transmits cookies, passwords, local-storage values, or vault plaintext to a model.
    """

    def __init__(self, connect_over_cdp: Callable[[str], Any]):
        if not callable(connect_over_cdp):
            raise ReadonlyBrowserError("CDP bağlayıcısı geçersiz.")
        self._connect = connect_over_cdp

    def observe(self, endpoint: str) -> dict[str, Any]:
        _url(endpoint)
        browser = self._connect(endpoint)
        contexts = getattr(browser, "contexts", ())
        pages = [page for context in contexts for page in getattr(context, "pages", ())]
        return observe_tabs(pages)
