"""Otonomi kuyruğu: Jarvis'in kendi kendine alacağı işler (sınırlı).

Kullanıcı politikası: "kendi kendine iş uydurmasın, ama verdiğim işleri kendisi
zamanında yapsın". Bu modül yalnız **önceden verilmiş** işleri zamanı gelince
çalıştırır; yeni iş uydurmaz.

Kurallar:
- Her iş için **günlük bütçe** (varsayılan 20 adım) ve **çalışma bütçesi** (6 adım).
- **Ana anahtar kapalıysa hiç çalışmaz** (`autonomy_enabled` ayarı yoksa kapalı sayılır).
- Riskli adım → durur, `paused` olarak işaretlenir, bir dahaki turda tekrar denenmez;
  kullanıcı onaylayınca devam eder.
- Her çalışma rapor üretir (`pc_autonomy`).
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

from config import DATA_DIR
from modules import pc_autonomy
from modules.diagnostics import record_failure as _record_failure

QUEUE_FILE = DATA_DIR / "autonomy" / "queue.json"
DAILY_STEP_BUDGET = 20
DISABLED = "Otonomi kapalı; kuyruktaki işleri çalıştırmadım."
MODE_OFF = "off"
MODE_OTONOM = "otonom"
MODE_SERBEST = "serbest"
MODES = (MODE_OFF, MODE_OTONOM)
QUEUED = "“{goal}” kuyruğa eklendi."
NOTHING = "Sırası gelen iş yok."
# Bir işin çalışma izi bu süre yenilenmezse süreç/oturum kesilmiş sayılır. İş
# otomatik yeniden denenmez: yarıda kalan adımın etkisi bilinmediği için durum
# paused olur ve ancak kullanıcı açıkça devam ettirirse baştan denenir.
RUNNING_LEASE_SECONDS = 900.0
LEASE_REFRESH_SECONDS = 60.0
STALE = ("“{goal}” işi yarıda kaldı; çalışma izi yenilenmedi. Sonuç bilinmediği "
         "için otomatik yeniden denemedim. Devam ettirirsen baştan dener.")
STALE_RESUME = ("Yarıda kalan iş yeniden sıraya alındı; baştan denenecek, "
                "önceki adımlar tekrar edebilir.")

# In-process fence for queue reads/writes. Work itself runs outside this lock.
# Cancellation makes the terminal decision durable; the worker's CancelToken
# polls `still_allowed` so a pause/cancel also reaches an in-flight wait loop.
_LOCK = threading.RLock()


def _load() -> dict:
    try:
        return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        # Kuyruk dosyası henüz yok: bu bir HATA değil, ilk çalıştırma. Sessizce boş
        # kuyruk döner (tanı kaydı yazmak log'u kirletiyordu).
        return {"enabled": False, "spent_today": 0, "day": time.strftime("%Y-%m-%d"), "goals": []}
    except Exception:
        # Bozuk/okunamayan dosya: kapalı ve boş kuyruk — otonomi kendiliğinden açılmaz.
        _record_failure("modules/pc_autonomy_queue.py:_load")
        return {"enabled": False, "spent_today": 0, "day": time.strftime("%Y-%m-%d"), "goals": []}


def _save(state: dict) -> None:
    try:
        QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
        QUEUE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:_save")


def mode() -> str:
    """Etkin otonomi modu; eski `enabled` alanı varsa ona düşer."""
    state = _load()
    value = state.get("mode")
    if value in MODES:
        return value
    return MODE_OTONOM if state.get("enabled") else MODE_OFF


def enabled() -> bool:
    return mode() == MODE_OTONOM


def set_mode(value: str) -> dict:
    if value == MODE_SERBEST:
        return {"status": "blocked", "text": "Serbest mod SER-1 hazır olmadan açılmaz."}
    if value not in MODES:
        raise ValueError("Otonomi modu geçersiz.")
    with _LOCK:
        state = _load()
        state["mode"] = value
        state["enabled"] = value == MODE_OTONOM
        _save(state)
        return {"status": "ok", "text": "Otonomi açıldı." if enabled() else "Otonomi kapatıldı.",
                "mode": value}


def set_enabled(flag: bool) -> dict:
    return set_mode(MODE_OTONOM if flag else MODE_OFF)

def _goal_id(text: str, due: float) -> str:
    seed = text + chr(0) + f"{due:.6f}" + chr(0) + str(time.time_ns())
    return "g" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:10]


def enqueue(goal: str, *, when: float | None = None) -> dict:
    """İşi kuyruğa ekler; `when` verilmezse hemen sıraya girer."""
    text = str(goal or "").strip()
    if not text:
        return {"status": "empty", "text": "Hangi işi kuyruğa ekleyeceğimi söylemedin."}
    with _LOCK:
        state = _load()
        due = when or time.time()
        goal_id = _goal_id(text, due)
        state.setdefault("goals", []).append({"id": goal_id, "goal": text, "due": due, "status": "waiting"})
        _save(state)
        return {"status": "queued", "text": QUEUED.format(goal=text[:60]), "goal_id": goal_id}

def pending() -> list[dict]:
    return [g for g in _load().get("goals", []) if g.get("status") in ("waiting", "paused")]


def _find(state: dict, ref: str):
    text = str(ref or "").strip()
    if not text:
        return None, "Hangi işi kastediyorsun?"
    for goal in state.get("goals", []):
        if goal.get("id") == text:
            return goal, ""
    matches = [g for g in state.get("goals", [])
               if text.casefold() in str(g.get("goal") or "").casefold()]
    if len(matches) == 1:
        return matches[0], ""
    if not matches:
        return None, "Eşleşen otonomi işi yok."
    return None, "Birden çok iş eşleşti; iş kimliğini ver."


def _status_change(ref, *, allowed, target, success, blocked):
    with _LOCK:
        state = _load()
        goal, error = _find(state, ref)
        if goal is None:
            return {"status": "not_found", "text": error}
        current = goal.get("status")
        if current == target:
            return {"status": "already", "text": "Bu iş zaten " + target + ".", "goal_id": goal.get("id")}
        if current not in allowed:
            return {"status": "blocked", "text": blocked, "goal_id": goal.get("id")}
        notice = success(goal) if callable(success) else success
        goal["status"] = target
        goal.pop("started", None)
        goal.pop("lease_until", None)
        if target == "waiting":
            goal.pop("stale", None)
        _save(state)
        return {"status": "ok", "text": notice, "goal_id": goal.get("id")}


def pause_goal(ref) -> dict:
    return _status_change(ref, allowed=("waiting",), target="paused",
                          success="Otonomi işi duraklatıldı.",
                          blocked="Yalnız bekleyen iş duraklatılabilir.")


def resume_goal(ref) -> dict:
    return _status_change(ref, allowed=("paused",), target="waiting",
                          success=lambda goal: STALE_RESUME if goal.get("stale") else "Otonomi işi devam edecek.",
                          blocked="İptal edilmiş iş geri alınmaz; yalnız duraklatılmış iş devam eder.")


def cancel_goal(ref) -> dict:
    return _status_change(ref, allowed=("waiting", "paused"), target="cancelled",
                          success="Otonomi işi iptal edildi.",
                          blocked="Bitmiş veya başarısız iş iptal edilmez.")

def _roll_day(state: dict) -> dict:
    today = time.strftime("%Y-%m-%d")
    if state.get("day") != today:
        state["day"] = today
        state["spent_today"] = 0
    return state


def _queued_status(goal_id) -> str | None:
    with _LOCK:
        for goal in _load().get("goals", []):
            if isinstance(goal, dict) and goal.get("id") == goal_id:
                return goal.get("status")
    return None


def _seconds(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _lease_deadline(goal: dict) -> float | None:
    started = _seconds(goal.get("started"))
    leased = _seconds(goal.get("lease_until"))
    if started is None and leased is None:
        return None
    return leased if leased is not None else started + RUNNING_LEASE_SECONDS


def _leased(goal: dict, now: float) -> bool:
    deadline = _lease_deadline(goal)
    return deadline is not None and now < deadline


def _recover_stale(state: dict, now: float) -> list[str]:
    """Çalışma izi dolmuş işleri fail-closed paused yapar; yeniden denemez.

    İş çalışırken "waiting" kalır (pause/cancel yolu açık kalsın diye), yalnız
    "started" ve "lease_until" izi taşır. Süreç çökerse bu iz kalır; aynı işi
    körlemesine tekrar çalıştırmak yerine sonuç bilinmiyor diye duraklatırız.
    """
    stale: list[str] = []
    for goal in state.get("goals", []):
        if not isinstance(goal, dict) or goal.get("status") != "waiting":
            continue
        deadline = _lease_deadline(goal)
        if deadline is None or now < deadline:
            continue
        text = STALE.format(goal=str(goal.get("goal") or "")[:60])
        goal["status"] = "paused"
        goal["stale"] = True
        goal["last"] = {"status": "stale", "text": text,
                        "report": str((goal.get("last") or {}).get("report") or "")}
        goal.pop("started", None)
        goal.pop("lease_until", None)
        stale.append(str(goal.get("id") or ""))
    return [ident for ident in stale if ident]


def _refresh_running(goal_id, now: float | None = None) -> bool:
    """Çalışan işin kiralama izini yeniler; paused/cancelled işi geri açmaz.

    `stop` geri çağrısı her adım sınırında buraya uğrar. Süreç yaşıyorsa iz
    tazelenir; kullanıcı duraklattıysa/iptal ettiyse hiçbir alan yazılmaz ve
    `False` döner. Böylece uzun çok adımlı iş yanlışlıkla "yarıda kaldı"
    sayılmaz, ama gerçekten ölmüş süreç yine fail-closed kalır.
    """
    with _LOCK:
        state = _load()
        goal = next((g for g in state.get("goals", [])
                     if isinstance(g, dict) and g.get("id") == goal_id), None)
        if goal is None or goal.get("status") not in ("waiting", "running"):
            return False
        moment = time.time() if now is None else float(now)
        goal["lease_until"] = moment + RUNNING_LEASE_SECONDS
        _save(state)
        return True


def run_due(*, abort=None, now: float | None = None) -> dict:
    """Sırası gelen ilk işi çalıştırır (günlük bütçe içinde)."""
    if not enabled():
        return {"status": "disabled", "text": DISABLED}
    with _LOCK:
        state = _roll_day(_load())
        moment = now or time.time()
        stale = _recover_stale(state, moment)
        if stale:
            _save(state)
            notes = []
            for ident in stale:
                row = next((g for g in state.get("goals", [])
                            if isinstance(g, dict) and g.get("id") == ident), None)
                if row:
                    notes.append(str((row.get("last") or {}).get("text") or ""))
            text = " ".join(note for note in notes if note) or STALE.format(goal="iş")
            return {"status": "paused", "text": text, "goal_ids": stale}
        if state.get("spent_today", 0) >= DAILY_STEP_BUDGET:
            return {"status": "budget", "text": f"Günlük otonomi bütçesi ({DAILY_STEP_BUDGET} adım) doldu."}
        goal = next((g for g in state.get("goals", [])
                     if (g.get("status") == "waiting" and not _leased(g, moment)
                         and float(g.get("due") or 0) <= moment)), None)
        if goal is None:
            return {"status": "idle", "text": NOTHING}
        goal_id = goal["id"]
        goal_text = goal["goal"]
        started = time.time()
        goal["started"] = started
        goal["lease_until"] = started + RUNNING_LEASE_SECONDS
        _save(state)

    def stop():
        # A pause/cancel is durable before the worker returns. Besides the mode
        # gate, the exact job must remain waiting/running; a control decision
        # must stop the next step and must never be overwritten by a late result.
        # An active job also renews its lease here, i.e. at each step boundary.
        if mode() != MODE_OTONOM:
            return True
        return not _refresh_running(goal_id)

    last_refresh = [time.monotonic()]

    def still_allowed():
        # Read-only fast path for mid-step polling; while a single step runs,
        # renew the lease at most once a minute so a legitimate long provider/UI
        # call is not mistaken for a dead process. A pause/cancel makes this
        # return True immediately and the worker's CancelToken latches it.
        if mode() != MODE_OTONOM:
            return True
        now = time.monotonic()
        if now - last_refresh[0] >= LEASE_REFRESH_SECONDS:
            last_refresh[0] = now
            if not _refresh_running(goal_id):
                return True
        return _queued_status(goal_id) not in ("waiting", "running")

    result = pc_autonomy.execute(goal_text, abort=abort, stop=stop, should_stop=still_allowed)
    with _LOCK:
        state = _roll_day(_load())
        goal = next((g for g in state.get("goals", [])
                     if isinstance(g, dict) and g.get("id") == goal_id), None)
        if goal is None:
            return {"status": "not_found", "text": "Otonomi işi kuyrukta bulunamadı."}
        spent = int(state.get("spent_today", 0)) + len(result.get("steps") or [])
        state["spent_today"] = spent
        goal["last"] = {"status": result.get("status", "failed"), "text": result.get("text", "")[:200],
                        "report": result.get("report", "")}
        goal.pop("started", None)
        goal.pop("lease_until", None)
        if goal.get("status") == "cancelled":
            # A cancel that became durable during execution is terminal; the
            # late result is recorded for audit but cannot reopen the job.
            _save(state)
            return {"status": "cancelled",
                    "text": "İptal edildi; geç gelen sonuç terminal durumu geri açmadı.",
                    "report": result.get("report", "")}
        if goal.get("status") == "paused":
            # A pause that became durable during execution is preserved for
            # resume; the late result is only audit data, not a completion.
            _save(state)
            return {"status": "paused",
                    "text": "Duraklatıldı; geç gelen sonuç işi tamamlamış sayılmadı.",
                    "report": result.get("report", "")}
        goal["status"] = {"done": "done", "paused": "paused", "stopped": "paused"}.get(
            result.get("status"), "failed")
        _save(state)
        return {"status": goal["status"], "text": result.get("text", ""),
                "report": result.get("report", "")}


_GOAL_STATES = ("waiting", "running", "paused", "done", "failed", "cancelled")


def stop_gate_status() -> dict:
    """Salt-okunur durdurma görünürlüğü: mod, kapı ve iş sayıları; iş metni taşımaz."""
    state = _load()
    counts = {status: 0 for status in _GOAL_STATES}
    counts["unknown"] = 0
    active = []
    for goal in state.get("goals", []):
        if not isinstance(goal, dict):
            counts["unknown"] += 1
            continue
        status = goal.get("status")
        if status not in counts:
            counts["unknown"] += 1
            continue
        counts[status] += 1
        if status in ("waiting", "running", "paused"):
            active.append({"id": goal.get("id"), "owner": goal.get("owner"),
                           "status": status, "due": goal.get("due")})
    return {"mode": mode(), "gate": "open" if enabled() else "closed",
            "counts": counts, "active": active,
            "spent_today": int(state.get("spent_today", 0) or 0),
            "daily_budget": DAILY_STEP_BUDGET}


def summary() -> str:
    state = _load()
    rows = state.get("goals", [])
    waiting = sum(1 for g in rows if g.get("status") == "waiting")
    paused = sum(1 for g in rows if g.get("status") == "paused")
    cancelled = sum(1 for g in rows if g.get("status") == "cancelled")
    mode_text = "açık" if enabled() else "kapalı"
    gate_text = "kapı açık" if enabled() else "kapı kapalı"
    spent = state.get("spent_today", 0)
    return (f"Otonomi {mode_text} ({mode()}), {gate_text}; {waiting} bekleyen, "
            f"{paused} onay bekleyen, {cancelled} iptal; bugün {spent}/{DAILY_STEP_BUDGET} adım.")

# --- Periyodik döngü (otonomi saati) --------------------------------------
TICK_SECONDS = 120.0


def foreground_window() -> str:
    """Öndeki pencerenin başlığı. Canlı kusur (25 Kasım): `find_window("")` boş sorguyla
    "pencere yok" döndüğü için uyanıklık hiç aday üretmiyordu."""
    try:
        import win32gui
        handle = win32gui.GetForegroundWindow()
        title = str(win32gui.GetWindowText(handle) or "")
        if title:
            return title
        # Başlıksız ön pencere (görev çubuğu/Shell_Flyout gibi): kök sahibine çık.
        GA_ROOT = 2
        root = win32gui.GetAncestor(handle, GA_ROOT)
        title = str(win32gui.GetWindowText(root) or "") if root else ""
        if title:
            return title
        owner = win32gui.GetWindow(handle, 4)      # GW_OWNER
        return str(win32gui.GetWindowText(owner) or "") if owner else ""
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:foreground_window")
        return ""


def observation_report(settings=None, *, hour=None) -> str:
    """"Şu an ne görüyorsun?" sorusunun tek satırlık cevabı.

    Gözlem katmanının gerçekten bildiği şeyleri yazar; bilmediğini uydurmaz.
    Bildirim üretmez, `_SEEN` durumuna dokunmaz: rapor sormak gelecekteki
    bildirimleri yutmaz.
    """
    if settings is None:
        try:
            from config import load_settings
            settings = load_settings() or {}
        except Exception:       # noqa: BLE001
            _record_failure('modules/pc_autonomy_queue.py:observation_report')
            settings = {}
    from modules import awareness_watch
    parts: list[str] = []
    if awareness_watch.enabled(settings):
        start, end = awareness_watch.quiet_bounds(settings)
        parts.append(f"uyanıklık açık (sessiz {start:02d}:00–{end:02d}:00)")
    else:
        parts.append("uyanıklık kapalı")
    state: dict = {}
    try:
        state.update(_inbox_and_calendar())
    except Exception:       # noqa: BLE001
        _record_failure('modules/pc_autonomy_queue.py:observation_report:mail')
    unread = state.get("unread_mail")
    if isinstance(unread, int) and unread > 0:
        parts.append(f"{unread} okunmamış mail")
    minutes = state.get("next_event_minutes")
    if isinstance(minutes, (int, float)):
        parts.append(f"sıradaki iş {int(minutes)} dakika sonra")
    try:
        from modules import browser_readonly
        sayi = browser_readonly.tabs_brief()
        if sayi:
            parts.append(f"tarayıcıda {sayi} sekme")
    except Exception:       # noqa: BLE001
        _record_failure('modules/pc_autonomy_queue.py:observation_report:browser')
    last = _LAST_SPOKEN
    saati = _bildirim_saati(last.get("at"))
    if saati:
        parts.append("son bildirim " + saati)
    else:
        parts.append("henüz bildirim yok")
    return " · ".join(parts)


def _bildirim_saati(deger) -> str:
    """Bildirim zamanı sağlam mı? Bozuk/taşan değer raporu düşürmez."""
    try:
        return time.strftime("%H:%M", time.localtime(float(deger)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def announce_state() -> dict:
    """Son gerçekten söylenen uyanıklık bildirimi (teşhis için); yoksa boş sözlük."""
    return dict(_LAST_SPOKEN)


# Söylenemeyen adaylar bellekte kısa süre bekletilir: kaynak bir sonraki tikte
# aynı olayı üretmese de (mail bir kez gelir, takvim olayı geçer) bildirim
# kaybolmasın. Süre dolunca düşer; tavan bellektedir.
_BEKLEME_SURESI = 900.0
_BEKLEYEN_TAVAN = 20
_BEKLEYEN: dict[str, tuple[dict, float]] = {}


def _bekleyenler(simdi: float, adaylar: list[dict]) -> list[dict]:
    """Süresi dolmamış, hâlâ görülmemiş bekleyenleri adaylara ekle."""
    for anahtar, (_, son) in list(_BEKLEYEN.items()):
        if son <= simdi or anahtar in _SEEN:
            _BEKLEYEN.pop(anahtar, None)
    mevcut = {item["key"] for item in adaylar}
    ek = [item for anahtar, (item, _) in _BEKLEYEN.items() if anahtar not in mevcut]
    return adaylar + ek


def _bekleyene_yaz(simdi: float, kalan: list[dict]) -> None:
    """Söylenemeyenleri beklemeye al; en eski süreli kayıt tavanı aşınca düşer."""
    for item in kalan:
        if item["key"] in _SEEN or item.get("kind") in _BEKLEYENE_ALINMAZ:
            # Takvim metni zamana bağlı ("5 dakika sonra"); bekletip eski saati
            # söylemek yanlış olur. Kaynak hâlâ üretiyorsa sonraki tik taze metin
            # verir; üretmiyorsa olay geçmiştir, susulur.
            continue
        # Süre ilk denemede sabitlenir: her başarısız deneme süreyi uzatırsa eski
        # bildirim tavanı doldurup yenileri kovar (inceleme turu 2).
        onceki = _BEKLEYEN.get(item["key"])
        son = onceki[1] if onceki else simdi + _BEKLEME_SURESI
        _BEKLEYEN[item["key"]] = (item, son)
    while len(_BEKLEYEN) > _BEKLEYEN_TAVAN:
        en_eski = min(_BEKLEYEN, key=lambda anahtar: _BEKLEYEN[anahtar][1])
        _BEKLEYEN.pop(en_eski, None)


def watch_tick(runtime=None, *, hour=None, now=None) -> list[dict]:
    """Uyanıklık (A8): kapalıysa hiç aday üretmez; adaylar yalnız günlüğe yazılır.

    `hour` yalnız testler içindir: duvar saatine bağlı testler CI'da farklı saatte
    düşüyordu (sessiz saat 22–08). Üretimde None → gerçek saat kullanılır.
    """
    from modules import awareness_watch
    # Ayarın tek sahibi `config.load_settings`; canlı kusur (25 Kasım): varsayılan
    # `profile.settings` diye bir alan yok, bu yüzden uyanıklık hiç açılamıyordu.
    try:
        from config import load_settings
        settings = load_settings() or {}
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:watch_tick_settings")
        settings = {}
    if not awareness_watch.enabled(settings):
        return []
    state = {"window": foreground_window()}
    # Mail/takvim geri geldi (kullanıcı isteği 26 Kasım 16:5x): "bir şey olduğunda söylesin".
    state.update(_inbox_and_calendar())
    speak_windows = _truthy(settings.get("watch_window_notice"))
    simdi = time.time() if now is None else float(now)
    sessiz = awareness_watch.in_quiet_hours(
        time.localtime(simdi).tm_hour if hour is None else hour,
        awareness_watch.quiet_bounds(settings))
    items = awareness_watch.candidates(
        state, seen=_SEEN, hour=hour,
        quiet=awareness_watch.quiet_bounds(settings),
        sessiz_turler=() if speak_windows else ("window",))
    if not sessiz:
        # Sessiz saatte bekleyenler konuşulmaz; süre biterse düşer.
        items = _bekleyenler(simdi, items)
    # Ses açık, ama **gereksiz bilgi yok** (kullanıcı isteği 26 Kasım): pencere değişimi
    # gibi zaten gözünün önünde olan şeyler konuşulmaz; yalnız günlüğe yazılır.
    global _LAST_SPOKEN
    # Görülen sayılanlar: yalnız **gerçekten söylenen** (ya da bilerek yalnız
    # günlüğe yazılan pencere) olaylar. Ses hatası/ kapalı ses bir bildirimi
    # kalıcı olarak yutmasın: söylenemeyen olay sonraki tikte yeniden denenir.
    isaretle: list[dict] = []
    kalan: list[dict] = []
    denenen: list[dict] = []
    konusulan = 0
    for item in items:
        if runtime is not None and hasattr(runtime, "log"):
            runtime.log.info("uyanıklık: %s", item["text"])
        if item.get("kind") == "window" and not speak_windows:
            isaretle.append(item)
            denenen.append(item)
            continue
        if konusulan >= awareness_watch.MAX_PER_TICK:
            # Tik başına tek konuşma: bekleyenler kotayı aşarsa sırada bekler
            # (inceleme turu 2: ses düzelince 20 bildirim birden konuşuluyordu).
            kalan.append(item)
            continue
        konusulan += 1
        denenen.append(item)
        # Yalnız **gerçekten söylenen** bildirim kaydedilir; ses kapalıyken ya da
        # konuşma başarısızken teşhis "son bildirim" göstermemeli (yanlış tanı).
        if _announce(item["text"]):
            _LAST_SPOKEN = {"text": str(item["text"])[:160], "at": simdi}
            isaretle.append(item)
            _BEKLEYEN.pop(item["key"], None)
        else:
            # Ses hatası/kapalı ses: kaybolmasın, kısa süre bekleyip yeniden dene.
            kalan.append(item)
    if isaretle:
        awareness_watch.mark_seen(isaretle, _SEEN)
    _bekleyene_yaz(simdi, kalan)
    if isaretle:
        for item in isaretle:
            if item.get("kind") in _KALICI_TURLER and item.get("kalici", True):
                _SEEN_TS[item["key"]] = simdi
        # Boş tikte disk yazımı yok.
        _hatirla()
    # Bu tikte **denenenler** döner (söylenen + söylenemeyen); kotayı aşıp sırada
    # bekleyenler dönmez.
    return denenen


_SEEN: set[str] = set()
_LAST_SPOKEN: dict = {}
# Açılışta diskten okunduysa bildirimler kalıcıdır: aynı mail her açılışta
# yeniden duyurulmaz. Bayrak kapalıyken (testler, gömülü kullanım) hiçbir
# dosyaya yazılmaz.
_AWARENESS_KALICI = False
_AWARENESS_YUKLENDI = False
# Kalıcı kipte saklanacak anahtarlar ve zaman damgaları: tavan dolduğunda
# **en eski** düşsün diye yaş bilgisi tutulur (karma sırası yanlıştı).
_SEEN_TS: dict[str, float] = {}
# Pencere değişimi kalıcı sayılmaz: sessiz bir tür, her açılışta 400 kaydı
# doldurup mail parmak izlerini kovalamasın.
_KALICI_TURLER = frozenset({"mail", "workmail", "calendar"})
# Zamana bağlı metin bekletilmez (eski saat söylenmesin).
_BEKLEYENE_ALINMAZ = frozenset({"calendar"})


def restore_awareness() -> bool:
    """Görülen olayları ve son bildirimi diskten yükle (açılışta bir kez)."""
    global _AWARENESS_KALICI, _AWARENESS_YUKLENDI
    from modules import awareness_state
    if _AWARENESS_YUKLENDI:
        # GUI ve giriş noktası aynı kancayı çağırabilir: ikinci okuma bellekteki
        # daha yeni `_LAST_SPOKEN`'ı diskteki eski değerle ezmesin.
        return False
    veri = awareness_state.load()
    _SEEN.update(veri['seen'])
    _SEEN_TS.update(veri['seen'])
    son = veri.get('last') or {}
    if son.get('at'):
        _LAST_SPOKEN.update(son)
    _AWARENESS_KALICI = True
    _AWARENESS_YUKLENDI = True
    return bool(veri['seen'] or son.get('at'))


def _hatirla() -> None:
    """Kalıcı kipte görülenleri/son bildirimi diske yaz (yalnız kalıcı türler)."""
    if not _AWARENESS_KALICI:
        return
    from modules import awareness_state
    awareness_state.save(dict(_SEEN_TS), _LAST_SPOKEN)


_startup_basladi = False
_startup_kilidi = threading.Lock()


def startup_prepare_once() -> None:
    """Açılışta **bir kez**, arka planda `startup_prepare()` (T66).

    T54 kancası yalnız `gui.py` içindeydi; `python main.py` ve `web.py` girişlerinde
    Outlook hiç açılmıyordu (salt-okuma incelemesi, 29 Kasım). Bayrak burada:
    giriş dosyası küçük kalır (`main.py` ≤ 80 satır kuralı) ve kanca her girişten
    aynı yerden geçer.
    """
    global _startup_basladi
    # Oku-karşılaştır-yaz kilitsiz olursa iki giriş noktası aynı anda Outlook açar.
    with _startup_kilidi:
        if _startup_basladi:
            return
        _startup_basladi = True
    try:
        threading.Thread(target=startup_prepare, name="is-maili-acilis", daemon=True).start()
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:startup_prepare_once")
        with _startup_kilidi:
            _startup_basladi = False


def startup_prepare() -> dict:
    """Açılışta bir kez: iş maili açıksa Outlook'u açar (T54).

    Ayar `outlook_autostart` (varsayılan açık) kapalıysa hiçbir şey yapmaz.
    Uyanıklık tikinden ayrı: burada bir kez açılır, sonra `unread_summary`
    yalnız zaten açıkken okur.
    """
    sonuc = {"outlook": "atlandi"}
    try:
        from config import load_settings
        if not _truthy(load_settings().get("outlook_autostart", True)):
            sonuc["outlook"] = "ayar_kapali"
            return sonuc
        from modules import outlook
        sonuc["outlook"] = "acik" if outlook.ensure_open() else "acilamadi"
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:startup_prepare")
        sonuc["outlook"] = "hata"
    return sonuc


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "evet", "acik", "açık", "on"}


def _inbox_and_calendar() -> dict:
    """Okunmamış mail / yaklaşan takvim: uyanıklığın gerçek besleyicisi.

    Canlı bulgu (26 Kasım): `awareness_watch.candidates` bu iki alanı okuyordu ama
    `watch_tick` hiç doldurmuyordu — yani mail/takvim hiç kontrol edilmiyordu.
    Google bağlı değilse sessizce boş döner (hata kullanıcıya gösterilmez).
    """
    state: dict = {}
    try:
        from modules import google_api
        if google_api.connected():
            unread = google_api.unread_count()
            if isinstance(unread, int) and unread > 0:
                state["unread_mail"] = unread
                # Sayı tek başına yetmez: bir mail gelip biri okunursa sayı sabit kalır.
                bilgi = google_api.unread_head_info()
                if bilgi:
                    state["mail_head"] = bilgi["id"]
                    # Bildirim "hangi mail" diyebilsin (T51): yalnız başlıklar, gövde yok.
                    if bilgi.get("subject"):
                        state["mail_head_subject"] = bilgi["subject"]
                    if bilgi.get("from"):
                        state["mail_head_from"] = bilgi["from"]
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:_inbox_and_calendar:mail")
    try:
        from modules import outlook
        # İş maili (T52): yalnız Outlook **zaten açıksa** okunur; uyanıklık onu açmaz.
        ozet = outlook.unread_summary()
        if ozet.get("subject"):
            state["work_mail_unread"] = int(ozet.get("count") or 0)
            state["work_mail_from"] = ozet.get("sender") or ""
            state["work_mail_subject"] = ozet["subject"]
            state["work_mail_id"] = ozet.get("id") or ""
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:_inbox_and_calendar:workmail")
    try:
        from modules import google_api
        if google_api.connected():
            events = google_api.day_events(0)
            now = __import__("datetime").datetime.now()
            soonest = None
            en_yakin = None
            for start, _summary in events:
                if start is None:
                    continue
                minutes = (start - now).total_seconds() / 60.0
                if minutes >= 0 and (soonest is None or minutes < soonest):
                    soonest = minutes
                    # Olay kimliği: aynı toplantıyı tekrar tekrar bildirmemek için.
                    en_yakin = f"{start.isoformat()}|{str(_summary or '')[:40]}"
            if soonest is not None:
                state["next_event_minutes"] = int(soonest)
                if en_yakin:
                    state["next_event_id"] = en_yakin
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:_inbox_and_calendar:calendar")
    return state


def _announce(text: str) -> bool:
    """Bildirimi seslendirir — ses varsayılan **açık**, kapatmak için `watch_voice=false`.

    Canlı düzeltme (26 Kasım): kullanıcı "sesi aç ama gereksiz bilgi vermesin" dedi.
    Ses yolu açık kalır; gereksizlik `watch_tick` içinde süzülür (pencere değişimi
    varsayılan olarak konuşulmaz).
    """
    try:
        from config import load_settings
        settings = load_settings() or {}
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:_announce_settings")
        return False
    if "watch_voice" in settings and not _truthy(settings.get("watch_voice")):
        return False
    try:
        from modules import voice_runtime
        # Ses kapalıyken `announce_active` "ele alındı" diye True döner; "konuşuldu"
        # sanıp `_LAST_SPOKEN`'a yazmamak için önce gerçekten konuşulabilir mi diye sor.
        if not voice_runtime.speaking_allowed():
            return False
        return bool(voice_runtime.announce_active(text, background=True))
    except Exception:
        _record_failure("modules/pc_autonomy_queue.py:_announce")
        return False


def tick_loop(stop_event, *, interval: float = TICK_SECONDS, runner=None, sleeper=None,
              max_ticks: int | None = None) -> None:
    """Arka planda periyodik olarak kuyruğa bakar. Ana anahtar kapalıysa hiç iş yapmaz.

    `runner`/`sleeper` test için enjekte edilebilir; üretimde gerçek `run_due` ve
    `time.sleep` kullanılır.
    """
    import time as _time
    run = runner or run_due
    wait = sleeper or _time.sleep
    runtime_holder = getattr(stop_event, "runtime", None)
    ticks = 0
    while stop_event is not None and not stop_event.is_set():
        if max_ticks is not None and ticks >= max_ticks:
            return
        ticks += 1
        try:
            if enabled():
                result = run(abort=stop_event)
                if result.get("status") not in ("idle", "disabled", None):
                    _record_failure("modules/pc_autonomy_queue.py:tick")   # yalnız tanı izi
        except Exception:
            _record_failure("modules/pc_autonomy_queue.py:tick_loop")
        if stop_event is None:
            return
        wait(interval)
