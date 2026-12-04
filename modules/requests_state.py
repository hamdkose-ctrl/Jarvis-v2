"""User-bound command IDs, cancellation and cooperative request deadlines."""
from contextvars import ContextVar
from contextlib import contextmanager, closing
import threading
import time
import json
import os
import logging
import sqlite3
from config import DATA_DIR
_journal = DATA_DIR / "requests.json"

_lock = threading.RLock()
_TERMINAL_LIMIT = 512
try:
    _saved = json.loads(_journal.read_text(encoding="utf-8"))
    _records = {(r['user'], r['rid']): {'state': r['state'] if r['state'] in ('done','cancelled') else 'cancelled', 'deadline': 0, **({'panel':r['panel']} if isinstance(r.get('panel'),dict) else {}), **({'outputs':r['outputs']} if isinstance(r.get('outputs'),list) else {})} for r in _saved}
except (OSError, ValueError, KeyError, TypeError):
    _records = {}

def _archive_path():
    return _journal.with_suffix('.archive.sqlite3')

def _archived(key):
    path = _archive_path()
    if not path.exists():
        return False
    try:
        with closing(sqlite3.connect(str(path), timeout=5)) as db:
            return db.execute('SELECT 1 FROM tombstones WHERE user=? AND rid=?', key).fetchone() is not None
    except sqlite3.Error as exc:
        # An unreadable deduplication index must not permit repeating old work.
        raise OSError('İstek kimliği arşivi okunamadı; işlem başlatılmadı.') from exc

def _save():
    now = time.monotonic()
    for record in _records.values():
        if record['state'] in ('queued', 'running') and record['deadline'] <= now:
            record['state'] = 'cancelled'
    terminal = [key for key, record in _records.items() if record['state'] in ('done', 'cancelled')]
    archived = terminal[:-_TERMINAL_LIMIT] if len(terminal) > _TERMINAL_LIMIT else []
    if archived:
        try:
            with closing(sqlite3.connect(str(_archive_path()), timeout=5)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS tombstones (user TEXT NOT NULL, rid TEXT NOT NULL, PRIMARY KEY(user,rid)) WITHOUT ROWID')
                db.executemany('INSERT OR IGNORE INTO tombstones(user,rid) VALUES (?,?)', archived)
        except sqlite3.Error as exc:
            raise OSError('İstek kimlikleri güvenli arşivlenemedi.') from exc
    omitted = set(archived)
    rows = [{'user':k[0], 'rid':k[1], 'state':v['state'], **({'parent': v['parent']} if v.get('parent') else {}), **({'panel':v['panel']} if 'panel' in v else {}), **({'outputs':v['outputs']} if 'outputs' in v else {})} for k,v in _records.items() if k not in omitted]
    tmp = _journal.with_suffix('.tmp')
    tmp.write_text(json.dumps(rows), encoding='utf-8')
    os.replace(tmp, _journal)
    # Commit the archive and replacement journal before discarding RAM entries.
    for key in archived:
        _records.pop(key, None)

def _save_terminal_state():
    # Already executed/cancelled work must stay blocked even if its journal is full.
    try:
        _save()
    except OSError:
        logging.getLogger(__name__).exception('İstek günlüğü yazılamadı; tamamlanan/iptal edilen kimlik bellekte korundu.')
_current = ContextVar('jarvis_request', default=None)
_budget_deadline = ContextVar('jarvis_budget_deadline', default=None)
_budget_cancel = ContextVar('jarvis_budget_cancel', default=None)
# The request layer cannot import Brain/Core; the canonical Scheduler may
# attach one additional cooperative stop/deadline callback for its worker
# thread. Every existing requests_state.check() then fences the next
# network/model/read step without replacing request cancellation authority.
_worker_probe = ContextVar('jarvis_worker_cooperative_probe', default=None)


@contextmanager
def worker_probe(callback):
    """Add an optional current-thread cooperative fence, never an authority."""
    if not callable(callback):
        raise ValueError('Worker probe must be callable.')
    token = _worker_probe.set(callback)
    try:
        yield
    finally:
        _worker_probe.reset(token)


@contextmanager
def budget(seconds, *, cancel=None):
    previous=_budget_deadline.get()
    deadline=time.monotonic()+seconds
    token=_budget_deadline.set(min(previous,deadline) if previous is not None else deadline)
    cancelled=_budget_cancel.set(cancel or _budget_cancel.get())
    try:yield
    finally:
        _budget_cancel.reset(cancelled)
        _budget_deadline.reset(token)


class Cancelled(RuntimeError):
    pass


class LocalDeadline(TimeoutError):
    """Yerel süre bütçesi doldu; sağlayıcı hatası değildir.

    TimeoutError alt sınıfıdır, böylece eski `except TimeoutError` yolları çalışmaya devam eder.
    Yanıt gelmiş olsa bile sonuç uygulanmaz; sağlayıcı bu yüzden cezalandırılmaz (cooldown yok).

    `local_deadline` işareti sınıflandırmanın sınıf adı eşleşmesine değil açık bir niteliğe
    dayanır: failure_policy bunu unknown saymaz, sağlayıcı zaman aşımı da saymaz."""
    local_deadline = True
    reason_code = 'LOCAL_DEADLINE_EXCEEDED'


def budget_remaining():
    """Etkin yerel bütçenin kalan saniyesi; bütçe yoksa None. Taşıma süresi bu sınırdan büyük olamaz."""
    deadline = _budget_deadline.get()
    return None if deadline is None else deadline - time.monotonic()


def request_identity(owner):
    key=_current.get()
    if key is None:return None
    if key[0]!=owner:raise PermissionError('Model isteği başka kullanıcının runtime bağlamında.')
    return key[1]

def register(user, rid, seconds=90, *, execution_seconds=None, parent=None, panel=None):
    """Register one request; optional queued wait is separate from its turn budget.

    A spoken/text request may sit behind a long foreground task. The wait
    allowance is finite, and its *execution* clock starts only after this
    request is actually activated. Background workers and existing callers
    without execution_seconds retain their original deadline contract.
    """
    if execution_seconds is not None and (
            type(execution_seconds) not in (int, float)
            or not 0 < execution_seconds <= 1800):
        raise ValueError('İstek yürütme süresi geçersiz.')
    key = (user, rid)
    with _lock:
        if key in _records or _archived(key):
            return False
        # Completed/cancelled identifiers remain tombstones: retries never apply again.
        record = {'state': 'queued', 'deadline': time.monotonic()+seconds}
        if isinstance(parent, str) and parent:
            record['parent'] = parent[:120]
        if execution_seconds is not None:
            record['execution_seconds'] = execution_seconds
        if panel is not None:
            if not isinstance(panel,dict) or set(panel)!={'operation','name'} or not all(isinstance(panel[k],str) and 0<len(panel[k])<=600 for k in panel):
                raise ValueError('Dosya işlem kaydı geçersiz.')
            record['panel']=dict(panel)
        _records[key] = record
        try:
            _save()
        except BaseException:
            # Nothing was queued yet; allow the exact same ID after storage recovers.
            del _records[key]
            raise
    return True


def panel_output_proof(path):
    """Content identity of a stable, real file, without holding the request lock."""
    import hashlib
    import stat
    from pathlib import Path
    p=Path(path).resolve(strict=True)
    def identity(st):
        # Keep path/contents identity portable: Windows can report a newer
        # ctime for the same handle after publication, so ctime is not stable.
        return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns
    before=p.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('Çıktı normal bir dosya değil.')
    digest=hashlib.sha256()
    with p.open('rb') as stream:
        if identity(os.fstat(stream.fileno()))!=identity(before):
            raise ValueError('Çıktı değişti.')
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            digest.update(chunk)
        if identity(os.fstat(stream.fileno()))!=identity(before):
            raise ValueError('Çıktı değişti.')
    if identity(p.stat())!=identity(before):
        raise ValueError('Çıktı değişti.')
    return {'path':str(p),'size':before.st_size,'mtime_ns':before.st_mtime_ns,
            'sha256':digest.hexdigest()}


def record_panel_output(path):
    """Record only a real published artifact in the active file panel request."""
    key = _current.get()
    if key is None:
        return
    with _lock:
        record = _records.get(key)
        if not record or 'panel' not in record or record['state'] not in ('running','cancelled'):
            return
        if len(record.get('outputs',[]))>=20:
            return
    try:
        proof=panel_output_proof(path)
    except (OSError,ValueError,RuntimeError):
        return
    with _lock:
        if _records.get(key) is not record or record['state'] not in ('running','cancelled'):
            return
        outputs=record.setdefault('outputs',[])
        if proof not in outputs and len(outputs)<20:
            outputs.append(proof)
            _save_terminal_state()


def panel_outputs(user,rid):
    """Read the same owner/RID journal, not model text or a new artifact store."""
    with _lock:
        record=_records.get((user,rid))
        if not record or 'panel' not in record or record['state'] not in ('done','cancelled'):
            return []
        return [dict(x) for x in record.get('outputs',[]) if isinstance(x,dict)]


def panel_requests(user):
    """Existing request journal owns admission/status; include ALL active file requests."""
    with _lock:
        rows=[]
        now=time.monotonic()
        for (owner,rid),record in reversed(list(_records.items())):
            if owner!=user or 'panel' not in record:
                continue
            state=record['state']
            if state in ('queued','running') and record['deadline']<=now:
                state='cancelled'
            rows.append({'rid':rid,'state':state,**record['panel']})
        active=[r for r in rows if r['state'] in ('queued','running')]
        past=[r for r in rows if r['state'] not in ('queued','running')]
        return active+past[:20]


def known(user, rid) -> bool:
    """Bu istek kimliği daha önce alındı mı (kuyrukta, çalışıyor ya da bitmiş)?

    Arayüz ağ hatasında aynı kimlikle yeniden dener; isteğin gerçekten alınıp
    alınmadığını ayırt etmek için yalnızca sorar, yeni iş kaydı açmaz.
    """
    if not isinstance(rid, str) or not rid:
        return False
    with _lock:
        return (user, rid) in _records or _archived((user, rid))


def register_background(user, rid, seconds=90, *, parent=None):
    """Queue cancellable work atomically with the parent's cancellation check."""
    with _lock:
        parent_now = _current.get()
        if parent_now is not None and parent_now[0] != user:
            raise ValueError('Arka plan görevi istek kullanıcısına ait olmalı.')
        if parent is None and parent_now is not None:
            parent = parent_now[1]
        check()
        return register(user, rid, seconds, parent=parent)


def parent_of(user, rid):
    """Cocuk istegin bagli oldugu ebeveyn istek kimligi; yoksa None."""
    if not isinstance(user, str) or not isinstance(rid, str) or not rid:
        return None
    with _lock:
        record = _records.get((user, rid))
    parent = record.get('parent') if isinstance(record, dict) else None
    return parent if isinstance(parent, str) and parent else None


def cancel(user, rid):
    """Cancel only the explicitly identified owner-bound request.

    Omitting the request ID must never turn into a user-wide sweep.
    Canonical goals use their separate owner-bound job-ID control.
    """
    if not isinstance(rid, str) or not rid:
        raise ValueError('İptal için açık istek kimliği gerekli.')
    with _lock:
        record = _records.get((user, rid))
        if record is not None and record['state'] in ('queued', 'running'):
            record['state'] = 'cancelled'
            _save_terminal_state()


def cancel_foreground(user):
    """Cancel one actively executing foreground turn, never queued/background work.

    Only interactive engine activations set the transient foreground marker.
    Background Scheduler workers never set it. Ambiguity fails closed.
    Returns ("cancelled", rid), ("ambiguous", None), or ("none", None).
    """
    with _lock:
        now = time.monotonic()
        active = [key for key, record in _records.items()
                  if key[0] == user and record['state'] == 'running'
                  and record.get('foreground') is True
                  and record['deadline'] > now]
        if len(active) != 1:
            return ('ambiguous' if active else 'none'), None
        key = active[0]
        # A late model/engine reply must not restart the speech just interrupted.
        # Mark only this turn; never mute a background goal's later notice.
        _records[key]['speech'] = True
        _records[key]['state'] = 'cancelled'
        _save_terminal_state()
        return 'cancelled', key[1]


@contextmanager
def activate(user, rid, *, complete=True, foreground=False):
    token = _current.set((user,rid))
    try:
        check()
        with _lock:
            record = _records.get((user, rid))
            if record is not None:
                # check() above and this lock may be separated by another
                # thread's explicit cancellation. Never turn a cancelled or
                # timed-out record back into running by a late activation.
                now = time.monotonic()
                if record['state'] == 'cancelled' or now >= record['deadline']:
                    record['state'] = 'cancelled'
                    _save_terminal_state()
                    raise Cancelled('İstek iptal edildi veya bekleme süresi doldu.')
                if record['state'] == 'queued':
                    turn = record.pop('execution_seconds', None)
                    if turn is not None:
                        record['deadline'] = now + turn
                    record['state'] = 'running'
                if foreground and record['state'] == 'running':
                    record['foreground'] = True
        yield
    finally:
        try:
            with _lock:
                record = _records.get((user,rid))
                if record and record['state'] == 'running':
                    # Transcription hands this same request back to the queue.
                    record['state'] = 'done' if complete else 'queued'
                    _save_terminal_state()
                if foreground and record is not None:
                    record.pop('foreground', None)
        finally:
            _current.reset(token)

def check():
    probe = _worker_probe.get()
    if probe is not None:
        probe()
    cancelled=_budget_cancel.get()
    if cancelled is not None and cancelled.is_set():raise Cancelled('Model beklemesi bitti; yeni deneme başlatılmadı.')
    deadline=_budget_deadline.get()
    if deadline is not None and time.monotonic()>=deadline:
        raise LocalDeadline('Model bekleme süresi doldu; geç yanıt uygulanmadı.')
    key = _current.get()
    with _lock:
        record = _records.get(key)
        if record is None and key is not None and _archived(key):
            raise Cancelled('İstek tamamlandı veya iptal edildi; yeniden uygulanmadı.')
        if record and (record['state'] == 'cancelled' or time.monotonic() >= record['deadline']):
            record['state'] = 'cancelled'
            _save_terminal_state()
            raise Cancelled('İşlem iptal edildi veya süresi doldu; yeniden uygulanmadı.')


def allow_long_operation(seconds):
    """Extend only this active request, without reviving cancelled/expired work."""
    check()
    key = _current.get()
    with _lock:
        record = _records.get(key)
        if record and record['state'] == 'running':
            record['deadline'] = max(record['deadline'], time.monotonic() + min(1800, max(90, seconds)))

def request_state(user, rid):
    """Owner/RID-scoped read for a client waiting on a queued turn.

    A missing/tombstoned/expired record is never presented as still pending.
    This observation authorizes no execution or cancellation.
    """
    with _lock:
        key = (user, rid)
        record = _records.get(key)
        if record is not None:
            if (record['state'] in ('queued', 'running')
                    and time.monotonic() >= record['deadline']):
                return 'cancelled'
            return record['state']
        return 'cancelled' if _archived(key) else None


def is_cancelled(user,rid):
    with _lock:
        record=_records.get((user,rid))
        return bool(record and (record['state']=='cancelled' or time.monotonic()>=record['deadline'])) or (record is None and _archived((user,rid)))


def mute_speech(user, rid):
    """Silence one identified turn, never every owner request.

    Speech muting preserves Core work. It also works for a named completed
    or cancelled turn so late TTS stays stopped; sibling goals are unchanged.
    """
    if not isinstance(rid, str) or not rid:
        raise ValueError('Ses kesme için açık istek kimliği gerekli.')
    with _lock:
        record = _records.get((user, rid))
        if record is None:
            return ()
        record['speech'] = True
        return (rid,)


def speech_muted(user, rid):
    """True once the user stopped speech for this exact request id."""
    if not rid:
        return False
    with _lock:
        return bool(_records.get((user, rid), {}).get('speech'))


_model_work_class = ContextVar('jarvis_model_work_class',default=None)


def model_work_class():
    return _model_work_class.get()


@contextmanager
def model_work_scope(value):
    if value not in ('interactive','background','explicit_custom'):raise ValueError('Model iş sınıfı geçersiz.')
    token=_model_work_class.set(value)
    try:yield
    finally:_model_work_class.reset(token)
