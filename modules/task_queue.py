"""Persistent opt-in read/production queue, serviced only while Jarvis runs."""
import json
import math
import re
import threading
import time
import uuid
from datetime import datetime
from modules import llm, service_store, task_plan_contracts
from modules.cron_schedule import CronExpression
from modules.diagnostics import record_failure as _record_failure

_START_LOCK=threading.Lock()
_THREAD=None
# Admission must fail once engine shutdown begins, even while the old
# scheduler OS thread is still alive and draining its current iteration.
_SCHEDULER_STOP_EVENT=None
# One bounded pool of scheduled owner executions, owned by the existing
# scheduler loop. No second task poller or GoalState writer.
_OWNER_TICKS={}
_LAST_ADMITTED={}
# Read-only canonical workers belong to this same scheduler loop, not another
# background poller. One owner may run at least three independent jobs while
# a fourth global slot is reserved for another owner under sustained load.
_CANONICAL_WORKERS={}
# A recovered completion is attempted once per Scheduler process/snapshot.
# No repeated model billing every five seconds on semantic rejection/failure.
_CANONICAL_RESUME_ATTEMPTED=set()
_LAST_CANONICAL_ADMITTED={}
_MAX_CANONICAL_WORKERS=4
_MAX_CANONICAL_PER_OWNER=3
# Soft timeout for each read-only worker. Expiry fences Core CAS but cannot
# forcibly abort a provider call; keep its OS resource claim until return.
_CANONICAL_WORKER_DEADLINE_SECONDS=300
_MAX_OWNER_WORKERS=3
_DAILY_NOTIFY=None
_DAILY_NEXT=0.0
_DAILY_NOTIFY_THREAD=None
# A single admission wake belongs to the existing Scheduler; there is no
# second poller/worker. Wake is best-effort after a durable commit and NEVER
# bypasses per-owner Core leases, request cancellation or planner fences.
_SCHEDULER_WAKE=threading.Event()
_SCHEDULER_TICK_SECONDS=5.0
# Removing an exited worker wakes the next pass, which may admit a replacement.
# The floor prevents rapid handoffs from turning into a busy loop. On the live PC the scheduler
# thread burned ~50% CPU while idle, every scan globbing the store and polling
# outbox/sources, which starved the model call and the speech synthesis
# (issue 679 follow-up: 'en basit işlem 10 sn'). One floor bounds the loop rate
# to <= 5 passes/second and changes no admission decision.
_LOOP_FLOOR_SECONDS=0.2
_LAST_TICK_MONOTONIC=0.0
# An owner tick that finds nothing finishes in milliseconds. Re-admitting that
# owner immediately spawns the next OS thread, which dies just as fast, so the
# 5 s scan decays into a 4-passes-per-second scan: measured ~50% CPU while idle
# and 50+ threads alive. Queue rows carry second-granularity due times, so one
# re-check per second loses nothing; an explicit wake (a new job) still pulls
# the next pass forward through _SCHEDULER_WAKE.
_OWNER_MIN_SECONDS=1.0
# Boşta ölçüm (21 Kasım): scheduler tek başına CPU'nun %12'sini yiyordu; beş saniyelik
# her tarama SQLite keşiflerini yeniden yapıyor. Son bir dakikada hiçbir sahip kabul
# edilmediyse tarama seyrekleşir; yeni iş `wake_scheduler()` ile yine hemen uyanır.
_IDLE_AFTER_SECONDS=60.0
_IDLE_TICK_SECONDS=30.0
_FORCED_WAKE_AT=0.0


def wake_scheduler():
    """Request a prompt rescan of the one Scheduler after journal commit."""
    global _FORCED_WAKE_AT
    _FORCED_WAKE_AT=time.monotonic()
    _SCHEDULER_WAKE.set()


def _wait_for_scheduler_tick(stop_event):
    """Wake on durable admission or a finished worker without polling disk.

    A worker must actually EXIT before its pool slot is reusable. The former
    five-second scan made a completed first worker and a queued second step
    wait for another tick; probing only up to seven OS thread states is cheap
    and never releases the in-flight claim of a still-running provider.
    """
    global _LAST_TICK_MONOTONIC
    now=time.monotonic()
    gap=now-_LAST_TICK_MONOTONIC
    if 0<=gap<_LOOP_FLOOR_SECONDS:
        # The previous pass just finished; a dead worker in the registry is not
        # permission to run the whole scan again immediately.
        if stop_event.wait(_LOOP_FLOOR_SECONDS-gap):
            return False
    _LAST_TICK_MONOTONIC=time.monotonic()
    last_activity = max(max(_LAST_ADMITTED.values(), default=0.0),
                        max(_LAST_CANONICAL_ADMITTED.values(), default=0.0))
    quiet = _LAST_TICK_MONOTONIC - last_activity
    interval = _IDLE_TICK_SECONDS if quiet > _IDLE_AFTER_SECONDS else _SCHEDULER_TICK_SECONDS
    deadline = _LAST_TICK_MONOTONIC + interval
    while not stop_event.is_set():
        left=deadline-time.monotonic()
        if left<=0:
            return not stop_event.is_set()
        if _SCHEDULER_WAKE.wait(timeout=min(0.25,left)):
            _SCHEDULER_WAKE.clear()
            return not stop_event.is_set()
        if _reap_finished_workers():
            return not stop_event.is_set()
    return False


def _reap_finished_workers():
    """Remove exited workers from the Scheduler's registries exactly once."""
    reaped = False
    for registry in (_CANONICAL_WORKERS, _OWNER_TICKS):
        for key, worker in tuple(registry.items()):
            if not worker.is_alive():
                registry.pop(key)
                reaped = True
    return reaped


# States a user may pull forward with "kuyruk çalıştır"; never cancelled/done.
RUN_NOW_STATES=frozenset({'queued','paused'})
# Workers that never call a model (research/writer do).
SCRIPT_AGENTS=frozenset({'account','verify','media'})


def _quarantine_expired_workers():
    """Journal overdue attempts without dropping a live thread or its claims."""
    from modules import canonical_scheduler_dispatch
    for worker in tuple(_CANONICAL_WORKERS.values()):
        lifecycle = getattr(worker, '_canonical_lifecycle', None)
        if not worker.is_alive() or not isinstance(lifecycle, dict) or lifecycle.get('quarantined'):
            continue
        deadline = lifecycle.get('deadline')
        offer = lifecycle.get('offer')
        if deadline is None or deadline.stop_reason() != 'worker_deadline' or offer is None:
            continue
        selected = offer.selection
        try:
            canonical_scheduler_dispatch._record_failed_if_unaccepted(
                selected.owner, selected.job_id, selected.node_id,
                plan_version=selected.plan_version, node_digest=selected.node_digest,
                deadline_expired=True, provider_still_running=True)
            lifecycle['quarantined'] = True
        except Exception:
            _record_failure('modules/task_queue.py:quarantine_overdue')


def set_daily_notify(callback):
    """Register one lightweight engine-owned daily hook; the scheduler dispatches it
    on its own daemon thread so a slow mail/plan source never delays goal admission."""
    global _DAILY_NOTIFY, _DAILY_NEXT
    if callback is not None and not callable(callback):
        raise ValueError('Günlük bildirim callback geçersiz.')
    _DAILY_NOTIFY=callback
    _DAILY_NEXT=0.0


def _dispatch_daily_notify(now):
    """Fire the due daily hook off the scheduler thread: one in-flight at a time,
    the 60-second throttle and the recorded-failure channel are unchanged."""
    global _DAILY_NEXT, _DAILY_NOTIFY_THREAD
    callback=_DAILY_NOTIFY
    if callback is None or now<_DAILY_NEXT:return False
    if _DAILY_NOTIFY_THREAD is not None and _DAILY_NOTIFY_THREAD.is_alive():return False
    _DAILY_NEXT=now+60
    def run():
        try:callback()
        except Exception:_record_failure('modules/task_queue.py:daily_notify')
    _DAILY_NOTIFY_THREAD=threading.Thread(target=run,daemon=True,name='jarvis-daily-notify')
    _DAILY_NOTIFY_THREAD.start()
    return True


def _validate_queue_tasks(tasks):
    """One admission policy for submitted and persisted scheduled plans."""
    from modules import canonical_goal_flow
    task_plan_contracts.validate(tasks)
    # A schedule is a time expression for a Core plan, never a permission.
    if any(t['agent'] not in ('research', 'writer', 'account', 'verify', 'media', 'file', 'finance') for t in tasks):
        raise ValueError('Arka plan kuyruğu yalnız okuma/rapor/doğrulama kabul eder; dış gönderim burada çalışmaz.')
    return canonical_goal_flow._canonical_plan(
        [dict(t, input=t.get('input', {})) for t in tasks], allow_effects=True)


def validate_timing(delay=0, repeat_seconds=0, cron=''):
    """Validate schedule timing before planning and again before persistence."""
    if type(delay) not in (int,float) or not math.isfinite(delay) or not 0<=delay<=30*86400:
        raise ValueError('Kuyruk gecikmesi geçersiz.')
    if type(repeat_seconds) is not int or repeat_seconds!=0 and not 300<=repeat_seconds<=30*86400:
        raise ValueError('Tekrar aralığı en az 300 saniye olmalı.')
    cron = cron.strip() if isinstance(cron, str) else ''
    schedule = CronExpression(cron) if cron else None
    if schedule and (delay or repeat_seconds):
        raise ValueError('Cron görevi gecikme veya saniye tekrarıyla birlikte kullanılamaz.')
    return schedule


def enqueue(owner, tasks, instruction='', delay=0, repeat_seconds=0, cron=''):
    schedule = validate_timing(delay, repeat_seconds, cron)
    if not isinstance(instruction,str) or len(instruction)>20000:raise ValueError('Kuyruk isteği geçersiz.')
    _validate_queue_tasks(tasks)
    cron = cron.strip() if isinstance(cron, str) else ''
    qid=uuid.uuid4().hex[:16];job_id=uuid.uuid4().hex[:16]
    due = schedule.next_after(datetime.now()).timestamp() if schedule else time.time()+delay
    with service_store.database(owner) as db:
        db.execute('INSERT INTO queue(id,tasks,instruction,due,state,job_id,created,error,repeat_seconds,cron) VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (qid,service_store.encode(tasks),instruction,due,'queued',job_id,time.time(),'',repeat_seconds,cron))
    wake_scheduler()
    return qid


def rows(owner):
    with service_store.database(owner) as db:
        return [dict(row) for row in db.execute('SELECT id,state,due,job_id,error,repeat_seconds,last_job_id,cron,instruction FROM queue ORDER BY created DESC LIMIT 50')]

def render_rows(items):
    from modules import privacy
    if not items:return 'Zamanlanmış görevin yok.'
    labels={'paused':'Duraklatıldı; yeniden açılana kadar çalışmaz','running':'Core hedefi açıldı; güncel durum için sonucu sorgula','done':'Tamamlandı','cancelled':'İptal edildi','blocked':'Durdu; sonucu incele. Belirsiz yürütme otomatik veya doğrudan tekrar başlatılmaz'}
    lines=[]
    for row in items:
        remaining=max(0,math.ceil(row['due']-time.time()))
        status=(f'{remaining} saniye sonra başlayacak' if remaining else 'Zamanı geldi; çalışma sırasını bekliyor') if row['state']=='queued' else labels.get(row['state'],'Durum bilinmiyor')
        text=privacy.redact(row.get('instruction','')).strip() or 'Zamanlanmış görev'
        result_id=row.get('last_job_id') if row['state'] in ('queued','paused') else row['job_id']
        result_command=('hedef sonucu ' if result_id and len(result_id)==16 else 'görev durumu ')
        cadence = ('\nCron: '+row['cron'] if row.get('cron') else
                   (f"\nHer {row['repeat_seconds']} saniyede tekrar eder." if row['repeat_seconds'] else ''))
        run_now = '\nŞimdi çalıştır: kuyruk çalıştır '+row['id'] if row['state'] in RUN_NOW_STATES else ''
        lines.append(text+'\nDurum: '+status+cadence+
                     ('\nSonuç: '+result_command+result_id if result_id else '\nSonuç, iş çalıştıktan sonra oluşacak.')+run_now+'\nİptal: kuyruk iptal '+row['id'])
    return '\n\n'.join(lines)



def run_now(owner, qid):
    """Put one waiting schedule at the front without changing its definition.

    Cancelled, blocked or finished entries are never revived: blocked may
    contain a started-but-unknown effect and needs explicit reconciliation.
    """
    with service_store.database(owner) as db:
        row = db.execute('SELECT * FROM queue WHERE id=?', (qid,)).fetchone()
        if not row:
            raise ValueError('Bu kullanıcıya ait kuyruk işi yok.')
        if row['state'] == 'running':
            raise ValueError('Görev zaten çalışıyor; ikinci bir çalışma başlatılmadı.')
        if row['state'] not in RUN_NOW_STATES:
            raise ValueError('İptal, blocked veya bitmiş iş güvenli yeni deneme sayılmaz; önce eski sonucu incele, sonra yeni görev oluştur.')
        # Pull forward this occurrence, not a new execution generation.
        # A busy retry may already have a durable journal under job_id.
        db.execute(
            "UPDATE queue SET state='queued',due=?,error='',lease=0,lease_token='' WHERE id=?",
            (time.time(), qid),
        )
    wake_scheduler()
    return qid


def enqueue_script(owner, tasks, instruction='', cron=''):
    """Queue an explicit task DAG that never calls a planner or a model.

    Only model-free workers are accepted, so every run is a clean,
    deterministic script run with no chat history.
    """
    if not isinstance(tasks, list) or any(not isinstance(t, dict) or t.get('agent') not in SCRIPT_AGENTS for t in tasks):
        raise ValueError('Modelsiz betik görevi yalnız ' + ', '.join(sorted(SCRIPT_AGENTS)) + ' adımlarını içerebilir.')
    return enqueue(owner, tasks, instruction or 'Modelsiz betik görevi', cron=cron)


def cancel(owner, qid):
    """Cancel the schedule and its exact active Core occurrence."""
    from modules import goal_executor, goal_job_control
    service_store.identity(owner)
    while True:
        with service_store.database(owner) as db:
            row = db.execute('SELECT * FROM queue WHERE id=?', (qid,)).fetchone()
            if not row:
                raise ValueError('Bu kullanıcıya ait kuyruk işi yok.')
            row = dict(row)
        if row['state'] in ('done', 'cancelled'):
            return
        ident = row['job_id']
        if not isinstance(ident, str) or not re.fullmatch(r'[a-f0-9]{16}', ident):
            # Retired, pre-canonical schedule: stop future occurrences without
            # running or reviving any historic journal.
            with service_store.database(owner) as db:
                changed = db.execute(
                    "UPDATE queue SET state='cancelled',lease=0,lease_token='' "
                    "WHERE id=? AND job_id IS ? AND state NOT IN ('done','cancelled')",
                    (qid, ident)).rowcount
            if changed:
                return
            continue
        root = goal_executor._root(owner)
        # Preserve the existing Core cancel lock order. Tick and recurrence
        # take the same per-occurrence lock before touching the SQL row.
        with goal_executor._LOCK, goal_job_control.locked(root, ident):
            with service_store.database(owner) as db:
                current = db.execute('SELECT * FROM queue WHERE id=?', (qid,)).fetchone()
                if current is None or current['job_id'] != ident:
                    continue
                if current['state'] in ('done', 'cancelled'):
                    return
            state = goal_job_control.canonical(root, owner, ident)
            if state is not None and state['state'] not in ('done', 'cancelled'):
                # An interrupted pair has no executable record; it is safe
                # to stop future scheduling without replaying its publication.
                from modules import execution_record
                path = execution_record.path_for(root, ident)
                record = goal_executor.read_job(owner, ident) if path.is_file() and not path.is_symlink() else None
                if record is not None:
                    if (record.get('schedule_id') != qid
                            or record.get('request_id') != 'schedule:' + qid + ':' + ident):
                        raise ValueError('Zamanlanan hedef kimliği doğrulanamadı.')
                    goal_executor.cancel_job(owner, ident)
            with service_store.database(owner) as db:
                db.execute(
                    "UPDATE queue SET state='cancelled',lease=0,lease_token='' "
                    "WHERE id=? AND job_id=?", (qid, ident))
            return


def configure(owner,qid,*,operation,repeat_seconds=None):
    """Edit only idle queue entries under the existing transaction/lease boundary."""
    if operation not in {'pause','resume','interval'}:raise ValueError('Takip işlemi geçersiz.')
    if operation=='interval' and (type(repeat_seconds) is not int or repeat_seconds!=0 and not 300<=repeat_seconds<=30*86400):
        raise ValueError('Tekrar aralığı en az 300 saniye olmalı; 0 tek seferdir.')
    with service_store.database(owner) as db:
        row=db.execute('SELECT * FROM queue WHERE id=?',(qid,)).fetchone()
        if not row:raise ValueError('Bu kullanıcıya ait takip yok.')
        if row['state'] not in {'queued','paused'}:raise ValueError('Yalnız bekleyen veya duraklatılmış takip düzenlenebilir; çalışan işi önce bitir veya iptal et.')
        if operation=='pause':
            db.execute("UPDATE queue SET state='paused',lease=0,lease_token='' WHERE id=?",(qid,))
        elif operation=='resume':
            if row['state']!='paused':raise ValueError('Takip zaten sırada.')
            db.execute("UPDATE queue SET state='queued',due=?,lease=0,lease_token='' WHERE id=?",(time.time(),qid))
        else:
            validate_timing(0, repeat_seconds, row['cron'])
            db.execute('UPDATE queue SET repeat_seconds=? WHERE id=?',(repeat_seconds,qid))
    if operation == 'resume':
        wake_scheduler()
    return True


def _finish_occurrence(db, row, state, error=''):
    """Project terminal Core evidence (or stop a bad schedule definition)."""
    changed = db.execute(
        "UPDATE queue SET state=?,error=?,lease=0,lease_token='' "
        "WHERE id IS ? AND job_id IS ? AND state IN ('queued','running')",
        (state, error, row['id'], row['job_id']),
    ).rowcount
    if not changed:
        return False
    db.execute('INSERT OR IGNORE INTO queue_runs VALUES(?,?,?,?)',
               (row['id'], row['job_id'], state, time.time()))
    if state == 'done' and (row['cron'] or row['repeat_seconds']):
        try:
            schedule = validate_timing(0, row['repeat_seconds'], row['cron'])
            due = (schedule.next_after(datetime.now()).timestamp()
                   if schedule else time.time() + row['repeat_seconds'])
        except (ValueError, TypeError, OverflowError):
            # Keep this occurrence's verified completion, but never create a
            # successor from a damaged or contradictory recurrence definition.
            db.execute("UPDATE queue SET state='blocked',error='INVALID_RECURRENCE' "
                       "WHERE id=? AND job_id=? AND state='done'",
                       (row['id'], row['job_id']))
            return True
        db.execute(
            "UPDATE queue SET state='queued',due=?,job_id=?,last_job_id=?,lease=0,lease_token='' "
            "WHERE id=? AND job_id=? AND state='done'",
            (due, uuid.uuid4().hex[:16], row['job_id'], row['id'], row['job_id']),
        )
    return True


def _scheduled_occurrence(owner, row):
    """Admit/reconcile one due occurrence; never call a Worker here."""
    from modules import canonical_goal_flow, execution_record, goal_executor, goal_job_control, goal_state, task_agents
    qid, ident = row['id'], row['job_id']
    if not isinstance(qid, str) or not re.fullmatch(r'[a-f0-9]{16}', qid):
        with service_store.database(owner) as db:
            return 'blocked' if _finish_occurrence(db, row, 'blocked', 'INVALID_SCHEDULE_ID') else False
    # Existing historical task journals are user data, not executable
    # fallback authority. An uncertain old attempt must be reviewed.
    old = (task_agents.STORE / owner / (ident + '.json')
           if isinstance(ident, str) and re.fullmatch(r'(?:[a-f0-9]{12}|[a-f0-9]{16})', ident)
           else None)
    if old is None or old.exists() or old.is_symlink() or old.parent.is_symlink() or len(ident) != 16:
        with service_store.database(owner) as db:
            current = db.execute('SELECT * FROM queue WHERE id=? AND job_id IS ?', (qid, ident)).fetchone()
            if not current or current['state'] not in ('queued', 'running'):
                return False
            if current['state'] == 'queued' and current['due'] > time.time():
                return False
            if (old is not None and len(ident) == 12 and not old.exists()
                    and not old.is_symlink() and not old.parent.is_symlink()
                    and current['state'] == 'queued'):
                # Move an unstarted legacy definition to a new canonical ID
                # BEFORE publishing anything, so a crash cannot orphan it.
                db.execute("UPDATE queue SET job_id=?,lease=0,lease_token='' WHERE id=? AND job_id=?",
                           (uuid.uuid4().hex[:16], qid, ident))
            else:
                if _finish_occurrence(db, current, 'blocked', 'LEGACY_OCCURRENCE_REVIEW'):
                    return 'blocked'
        return False
    root = goal_executor._root(owner)
    with goal_job_control.locked(root, ident):
        with service_store.database(owner) as db:
            current = db.execute('SELECT * FROM queue WHERE id=? AND job_id=?', (qid, ident)).fetchone()
            if current is None or current['state'] not in ('queued', 'running'):
                return False
            current = dict(current)
            if current['state'] == 'queued' and current['due'] > time.time():
                return False
            try:
                plan = _validate_queue_tasks(json.loads(current['tasks']))
                text = current['instruction'].strip() or 'Zamanlanmış görev'
                rid = 'schedule:' + qid + ':' + ident
                path = execution_record.path_for(root, ident)
                state_path = root / (ident + '.goalstate.json')
                if (path.exists() or path.is_symlink()
                        or state_path.exists() or state_path.is_symlink()):
                    if not path.is_file() or path.is_symlink() or not state_path.is_file() or state_path.is_symlink():
                        raise ValueError('Eksik canonical yayın; otomatik tekrar yok.')
                    state = goal_job_control.canonical(root, owner, ident)
                    record = execution_record.load(root, owner, ident)
                    if (goal_state.authority(state) != 'canonical'
                            or record.get('schedule_id') != qid
                            or record.get('request_id') != rid
                            or record.get('request') != text
                            or record.get('scheduled_plan_digest') != goal_job_control.fingerprint(plan)):
                        raise ValueError('Zamanlanan planın kimliği değişti.')
                    if state['state'] == 'done':
                        _finish_occurrence(db, current, 'done')
                        return False
                    if state['state'] == 'cancelled':
                        return 'cancelled' if _finish_occurrence(db, current, 'cancelled') else False
                    if state['state'] == 'failed' or any(s.get('state') == 'failed' for s in record['steps']):
                        return 'blocked' if _finish_occurrence(db, current, 'blocked', 'CORE_OCCURRENCE_FAILED') else False
                else:
                    if current['state'] != 'queued':
                        raise ValueError('Başlamış zamanlama için canonical kayıt eksik; tekrar yok.')
                    schedule = validate_timing(0, current['repeat_seconds'], current['cron'])
                    if schedule:
                        schedule.next_after(datetime.now())
                    canonical_goal_flow.publish_planned_goal(
                        root, owner, ident, rid, text, plan, schedule_id=qid)
                db.execute(
                    "UPDATE queue SET state='running',lease=0,lease_token='' "
                    "WHERE id=? AND job_id=? AND state='queued'", (qid, ident))
                return 'admitted' if current['state'] == 'queued' else False
            except (ValueError, TypeError, KeyError, OSError) as exc:
                _record_failure('modules/task_queue.py:canonical_occurrence')
                return 'blocked' if _finish_occurrence(db, current, 'blocked', type(exc).__name__) else False


def tick(owner, notify=None):
    """One timer pass: publish due Core goals and project their real state."""
    service_store.identity(owner)
    with service_store.database(owner) as db:
        rows = [dict(r) for r in db.execute(
            "SELECT * FROM queue WHERE state='running' ORDER BY due")]
        due = db.execute(
            "SELECT * FROM queue WHERE state='queued' AND due<=? ORDER BY due LIMIT 1",
            (time.time(),)).fetchone()
    if due is not None:
        rows.append(dict(due))
    for row in rows:
        try:
            outcome = _scheduled_occurrence(owner, row)
            if outcome == 'admitted':
                wake_scheduler()
            elif outcome in ('blocked', 'cancelled') and notify is not None:
                notify(owner, row['id'], outcome, row['job_id'])
        except (ValueError, TypeError, KeyError, OSError):
            _record_failure('modules/task_queue.py:invalid_schedule')
    # Canonical Scheduler owns dispatch and delivery. No legacy queue worker
    # or second success notification is launched by this timer pass.


def scheduler_active():
    """True only when the existing engine-owned poll loop is live."""
    with _START_LOCK:
        return bool(_THREAD is not None and _THREAD.is_alive()
                    and _SCHEDULER_STOP_EVENT is not None
                    and not _SCHEDULER_STOP_EVENT.is_set())


def start(stop_event, notify=None, allowed_owners=None, source_notify=None,
          canonical_profile_resolver=None, canonical_result_notify=None,
          canonical_plan_notify=None):
    """One engine-owned scheduler loop, dispatching bounded owner workers.

    Timer ticks publish and reconcile Core goals. Canonical workers use the
    same poll loop, pinned profiles and existing ResourceLease/WorkerResult
    fences. Voice is never serialized behind them.
    """
    global _THREAD, _SCHEDULER_STOP_EVENT
    with _START_LOCK:
        if _THREAD and _THREAD.is_alive():return
        _SCHEDULER_STOP_EVENT = stop_event

        def admit_owner(owner):
            # The only scheduler thread owns this registry. An owner may not
            # have two live tick() executions even across consecutive polls.
            for name, worker in tuple(_OWNER_TICKS.items()):
                if not worker.is_alive():
                    _OWNER_TICKS.pop(name, None)
            if owner in _OWNER_TICKS or len(_OWNER_TICKS) >= _MAX_OWNER_WORKERS:
                return False
            # A tick that found nothing must not be restarted faster than the
            # queue's own due-time granularity; otherwise the pool turns into a
            # thread-per-millisecond spinner (see _OWNER_MIN_SECONDS).
            if (time.monotonic()-_LAST_ADMITTED.get(owner, 0.0) < _OWNER_MIN_SECONDS
                    and time.monotonic()-_FORCED_WAKE_AT >= _OWNER_MIN_SECONDS):
                return False

            def work():
                token=llm._key_context.set(owner)
                try:
                    if not stop_event.is_set():
                        tick(owner, notify)
                except Exception:
                    _record_failure('modules/task_queue.py:owner_tick')
                finally:
                    llm._key_context.reset(token)

            worker=threading.Thread(
                target=work, daemon=True, name='jarvis-task-owner-'+owner[:30],
            )
            _OWNER_TICKS[owner]=worker
            _LAST_ADMITTED[owner]=time.monotonic()
            worker.start()
            return True

        def admit_planning(owner, profile):
            """FIRST planning attempt uses the SAME owner pool and poll loop."""
            from modules import canonical_planning_queue
            for key, worker in tuple(_CANONICAL_WORKERS.items()):
                if not worker.is_alive():
                    _CANONICAL_WORKERS.pop(key, None)
            if (len(_CANONICAL_WORKERS) >= _MAX_CANONICAL_WORKERS
                    or sum(key[0] == owner for key in _CANONICAL_WORKERS)
                       >= _MAX_CANONICAL_PER_OWNER
                    or getattr(profile, "slug", None) != owner):
                return
            room = min(
                _MAX_CANONICAL_WORKERS - len(_CANONICAL_WORKERS),
                _MAX_CANONICAL_PER_OWNER -
                sum(key[0] == owner for key in _CANONICAL_WORKERS),
            )
            for job_id in canonical_planning_queue.discover(owner, max_results=min(3, room)):
                key = (owner, job_id, "__planning__", 1)
                if key in _CANONICAL_WORKERS:
                    continue

                def work(pinned_owner=owner, pinned_profile=profile, planned_job=job_id):
                    from modules import runtime_worker_result
                    token = llm._key_context.set(pinned_owner)
                    try:
                        if not stop_event.is_set():
                            deadline = runtime_worker_result.CanonicalWorkerDeadline(
                                stop_event, _CANONICAL_WORKER_DEADLINE_SECONDS)
                            result = canonical_planning_queue.execute(
                                pinned_profile, planned_job, stop_event=deadline)
                            if result in ("planned", "review") and canonical_plan_notify is not None:
                                canonical_plan_notify(pinned_owner, planned_job, result)
                    except Exception:
                        _record_failure("modules/task_queue.py:planning_dispatch")
                    finally:
                        llm._key_context.reset(token)

                worker = threading.Thread(
                    target=work, daemon=True,
                    name="jarvis-canonical-planner-" + owner[:16])
                _CANONICAL_WORKERS[key] = worker
                _LAST_CANONICAL_ADMITTED[owner] = time.monotonic()
                worker.start()

        def admit_canonical(owner, profile):
            from modules import canonical_scheduler_dispatch
            # The scheduler thread is the sole mutator of this thread registry.
            for key, worker in tuple(_CANONICAL_WORKERS.items()):
                if not worker.is_alive():
                    _CANONICAL_WORKERS.pop(key, None)
            if len(_CANONICAL_WORKERS) >= _MAX_CANONICAL_WORKERS:
                return
            active_here = sum(key[0] == owner for key in _CANONICAL_WORKERS)
            if active_here >= _MAX_CANONICAL_PER_OWNER:
                return
            # Never adopt the current foreground profile. A caller must
            # resolve a registered user and prove its immutable owner slug.
            if getattr(profile, 'slug', None) != owner:
                return
            for offer in canonical_scheduler_dispatch.discover(
                owner, max_offers=_MAX_CANONICAL_PER_OWNER - active_here,
            ):
                selected = offer.selection
                key = (owner, selected.job_id, selected.node_id, offer.attempt)
                if key in _CANONICAL_WORKERS:
                    continue
                if len(_CANONICAL_WORKERS) >= _MAX_CANONICAL_WORKERS:
                    break

                # Bind the pinned owner/profile at thread creation time.
                # The Scheduler can iterate another registered owner before
                # this new OS thread begins executing; late-bound locals must
                # never transplant one worker into another user's context.
                lifecycle = {'offer': offer, 'deadline': None, 'quarantined': False}
                def work(candidate=offer, pinned_owner=owner, pinned_profile=profile, lifecycle=lifecycle):
                    from modules import runtime_worker_result
                    token = llm._key_context.set(pinned_owner)
                    try:
                        if not stop_event.is_set():
                            # Each thread gets its own clock-based deadline.
                            # A stuck provider remains in the bounded pool;
                            # we never release an in-flight OS claim to launch
                            # a duplicate command or treat timeout as success.
                            deadline = runtime_worker_result.CanonicalWorkerDeadline(
                                stop_event, _CANONICAL_WORKER_DEADLINE_SECONDS,
                            )
                            lifecycle['deadline'] = deadline
                            completed = canonical_scheduler_dispatch.execute_offer(
                                pinned_profile, candidate, stop_event=deadline,
                            )
                            if completed and canonical_result_notify is not None:
                                # Keep this attempt's stop/deadline active until
                                # the semantic decision and owner event are fenced.
                                with runtime_worker_result.scheduler_stop_scope(deadline):
                                    canonical_result_notify(
                                        pinned_owner, candidate.selection.job_id,
                                    )
                    except Exception:
                        _record_failure('modules/task_queue.py:canonical_dispatch')
                    finally:
                        llm._key_context.reset(token)

                thread = threading.Thread(
                    target=work, daemon=True,
                    name='jarvis-canonical-'+owner[:16]+'-'+selected.node_id[:16],
                )
                _CANONICAL_WORKERS[key] = thread
                thread._canonical_lifecycle = lifecycle
                thread.start()
                # A registered owner with no recent admission goes first on
                # the next tick, even if earlier owners remain permanently busy.
                _LAST_CANONICAL_ADMITTED[owner] = time.monotonic()

        def admit_recovered_completion(owner):
            if canonical_result_notify is None or stop_event.is_set():
                return
            from modules import canonical_scheduler_dispatch
            for key, worker in tuple(_CANONICAL_WORKERS.items()):
                if not worker.is_alive():
                    _CANONICAL_WORKERS.pop(key, None)
            if (len(_CANONICAL_WORKERS) >= _MAX_CANONICAL_WORKERS
                    or sum(key[0] == owner for key in _CANONICAL_WORKERS)
                       >= _MAX_CANONICAL_PER_OWNER):
                return
            for candidate in canonical_scheduler_dispatch.recoverable_completions(
                    owner, max_results=1):
                key = (owner, candidate.job_id, '__canonical_completion__',
                       candidate.goal_version, candidate.record_digest)
                if (key in _CANONICAL_RESUME_ATTEMPTED
                        or any(active_key[0] == owner
                               and active_key[1] == candidate.job_id
                               for active_key in _CANONICAL_WORKERS)):
                    continue

                def recover(offer=candidate, pinned_owner=owner):
                    token = llm._key_context.set(pinned_owner)
                    try:
                        if not stop_event.is_set():
                            from modules import runtime_worker_result
                            # A restarted completion owns one bounded model
                            # attempt; it cannot re-execute a provider worker.
                            deadline = runtime_worker_result.CanonicalWorkerDeadline(
                                stop_event, _CANONICAL_WORKER_DEADLINE_SECONDS,
                            )
                            with runtime_worker_result.scheduler_stop_scope(deadline):
                                canonical_result_notify(pinned_owner, offer.job_id)
                    except Exception:
                        _record_failure('modules/task_queue.py:completion_recovery')
                    finally:
                        llm._key_context.reset(token)

                _CANONICAL_RESUME_ATTEMPTED.add(key)
                worker = threading.Thread(
                    target=recover, daemon=True,
                    name='jarvis-canonical-recover-'+owner[:16],
                )
                _CANONICAL_WORKERS[key] = worker
                worker.start()
                _LAST_CANONICAL_ADMITTED[owner] = time.monotonic()
                break

        def loop():
            while _wait_for_scheduler_tick(stop_event):
                # Only the one scheduler mutates these registries. Do not
                # free a slot until its OS thread is actually gone: a
                # quarantined/hung provider still occupies capacity.
                _quarantine_expired_workers()
                _reap_finished_workers()
                now=time.time()
                _dispatch_daily_notify(now)
                # Canonical goals do not require a pre-existing SQLite queue.
                # The existing Scheduler inspects registered users directly,
                # without creating a second owner poller or opening a DB.
                # A missing/foreign profile fails closed per owner.
                if (canonical_profile_resolver is not None
                        and allowed_owners is not None):
                    try:
                        registered = sorted(
                            allowed_owners(),
                            key=lambda name: (_LAST_CANONICAL_ADMITTED.get(name, 0.0), name),
                        )
                    except Exception:
                        _record_failure('modules/task_queue.py:canonical_owners')
                        registered = ()
                    for registered_owner in registered:
                        if stop_event.is_set():return
                        try:
                            profile = canonical_profile_resolver(registered_owner)
                            if getattr(profile, 'slug', None) == registered_owner:
                                admit_planning(registered_owner, profile)
                                admit_canonical(registered_owner, profile)
                                admit_recovered_completion(registered_owner)
                        except Exception:
                            _record_failure('modules/task_queue.py:canonical_owner')
                if not service_store.ROOT.exists():continue
                # Least-recently-admitted owners first; a busy owner cannot
                # starve a later owner when the bounded pool is saturated.
                owners=sorted(
                    service_store.ROOT.glob('*.sqlite3'),
                    key=lambda path: (_LAST_ADMITTED.get(path.stem, 0.0), path.stem),
                )
                for path in owners:
                    if stop_event.is_set():return
                    if allowed_owners is not None and path.stem not in allowed_owners():continue
                    token=llm._key_context.set(path.stem)
                    try:
                        admit_owner(path.stem)
                        from modules import source_watch
                        source_watch.poll(path.stem,source_notify)
                    except Exception:
                        _record_failure('modules/task_queue.py:loop')
                        pass # corrupt/foreign journal never runs work
                    finally:llm._key_context.reset(token)
        _THREAD=threading.Thread(target=loop,name='jarvis-task-queue',daemon=True)
        _THREAD.start()
        # The first scan need not wait for the fallback five-second timer.
        # Especially important when the restart discovers already queued
        # canonical records that were committed while Jarvis was offline.
        wake_scheduler()

