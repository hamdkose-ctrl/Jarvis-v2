"""BRAIN-07: bounded, owner-pinned canonical workers in the existing Scheduler.

The Scheduler decides when to call this adapter. There is no second poller or
GoalState store. The existing specialist, DecisionAuthority, ResourceLease and
Core WorkerResult CAS remain the only execution/acceptance path.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from bisect import bisect_right
import re
import threading
import time
from types import SimpleNamespace

import release_guard
from modules.diagnostics import record_failure as _record_failure
from modules import (
    canonical_output_projection, canonical_restart_audit,
    canonical_scheduler_lane, execution_record,
    goal_executor, goal_job_control, goal_plan_gate, goal_state_store,
    runtime_worker_result, specialist_orchestrator, resource_leases,
    scheduler_resource_gate, requests_state,
)

_JOB_RECORD = re.compile(r"([a-f0-9]{16})\.execution\.json\Z")
# Cursor affects fairness only; readiness/authority are always re-read from disk.
_SCAN_CURSOR = {}
_RECOVERY_CURSOR = {}
_SCAN_LOCK = threading.Lock()


@dataclass(frozen=True)
class CompletionRecoveryOffer:
    owner: str
    job_id: str
    goal_version: int
    plan_version: int
    record_digest: str


def recoverable_completions(owner: str, *, max_jobs: int = 8,
                            max_results: int = 1) -> tuple[CompletionRecoveryOffer, ...]:
    """Offer only already-projected, Core-accepted goals for semantic wakeup.

    No planner, provider, worker, delivery or journal mutation happens here.
    The existing completion callback re-certifies all evidence and CAS-fences
    the final decision. Partial/unknown attempts never qualify.
    """
    if (type(max_jobs) is not int or not 1 <= max_jobs <= 32
            or type(max_results) is not int or not 1 <= max_results <= 8):
        raise ValueError("Completion recovery scan limits invalid.")
    root = goal_executor._owner_root(owner)
    if not root.is_dir() or root.is_symlink():
        return ()
    paths = sorted(root.glob("*.execution.json"))
    if not paths:
        return ()
    with _SCAN_LOCK:
        cursor_key = (str(root), owner)
        index = bisect_right(
            [path.name for path in paths], _RECOVERY_CURSOR.get(cursor_key, ""),
        )
        batch = (paths[index:] + paths[:index])[:max_jobs]
        _RECOVERY_CURSOR[cursor_key] = batch[-1].name
    offered = []
    for path in batch:
        match = _JOB_RECORD.fullmatch(path.name)
        if not match or path.is_symlink() or not path.is_file():
            continue
        job_id = match.group(1)
        try:
            with goal_job_control.locked(root, job_id):
                snapshot = canonical_restart_audit.inspect(owner, job_id)
                if not snapshot.nodes or any(
                    node.status != "accepted_projected" for node in snapshot.nodes
                ):
                    continue
                record = execution_record.load(root, owner, job_id)
                dialog = record.get('_canonical_dialog')
                if (record.get("_canonical_delivery")
                        or (dialog is not None and
                            (not isinstance(dialog, dict)
                             or dialog.get('state') != 'answered'))
                        or goal_job_control.fingerprint(record) != snapshot.record_digest):
                    continue
                offered.append(CompletionRecoveryOffer(
                    owner, job_id, snapshot.goal_version,
                    snapshot.plan_version, snapshot.record_digest,
                ))
                if len(offered) >= max_results:
                    break
        except (ValueError, PermissionError, OSError, TypeError, KeyError, IndexError):
            # Corrupt/foreign/changed evidence never causes a recovery callback.
            continue
    return tuple(offered)


def prefer(owner: str, job_id: str):
    """Selection hint only; readiness and durable Core priority are revalidated."""
    root = goal_executor._owner_root(owner)
    execution_record.path_for(root, job_id)
    with _SCAN_LOCK:
        _SCAN_CURSOR[(str(root), owner)] = (job_id + '.execution.json')[:-1]


def discover(owner: str, *, max_jobs: int = 8, max_offers: int = 2):
    """Bounded read of previously published, running canonical goal journals."""
    if (type(max_jobs) is not int or not 1 <= max_jobs <= 32
            or type(max_offers) is not int or not 1 <= max_offers <= 8):
        raise ValueError("Canonical scheduler scan limits invalid.")
    root = goal_executor._owner_root(owner)
    if not root.is_dir():
        return ()
    offers = []
    paths = sorted(root.glob("*.execution.json"))
    if not paths:
        return ()
    # Always advance by a bounded group, even when all of its journals are
    # corrupt, completed or already running. Otherwise a ninth goal can be
    # permanently invisible behind eight older journals for the same owner.
    with _SCAN_LOCK:
        cursor_key = (str(root), owner)
        next_index = bisect_right(
            [path.name for path in paths], _SCAN_CURSOR.get(cursor_key, ""),
        )
        batch = (paths[next_index:] + paths[:next_index])[:max_jobs]
        _SCAN_CURSOR[cursor_key] = batch[-1].name
    for path in batch:
        match = _JOB_RECORD.fullmatch(path.name)
        if not match or path.is_symlink() or not path.is_file():
            continue
        try:
            candidates = canonical_scheduler_lane.ready_offers(owner, match.group(1), limit=max_offers)
            with goal_job_control.locked(root, match.group(1)):
                state = goal_state_store.load(root / (match.group(1) + '.goalstate.json'))
                priority = state.get('goal_intent', {}).get('priority', 0)
            offers.extend((priority, len(offers) + index, offer) for index, offer in enumerate(candidates))
        except (ValueError, PermissionError, OSError, TypeError):
            # A corrupt or foreign job cannot stop unrelated owner work.
            continue
    offers.sort(key=lambda row: (-row[0], row[1]))
    return tuple(offer for _priority, _index, offer in offers[:max_offers])


def _record_failed_if_unaccepted(owner: str, job_id: str, node_id: str,
                                 *, plan_version: int, node_digest: str,
                                 deadline_expired: bool = False,
                                  outcome_reason: str | None = None,
                                  provider_still_running: bool = False) -> None:
    """Never clobber a projected result, terminal job, or an accepted success.

    If a provider stops or fails, its started first attempt is durably fenced
    against automatic retry. An accepted but unprojected success is left for
    reconciliation rather than being misrepresented as a failed tool result.
    """
    root = goal_executor._owner_root(owner)
    with goal_job_control.locked(root, job_id):
        state = goal_state_store.load(root / (job_id + ".goalstate.json"))
        if ((state["owner"], state["job_id"]) != (owner, job_id)
                or state["state"] not in ("pending", "running")):
            return
        # A late worker failure must NEVER annotate a revised plan or a
        # cancelled/closed goal. An old attempt's journal belongs to its
        # original canonical command, not an arbitrary reused node ID.
        current_plan = state.get("goal_plan")
        if (not isinstance(current_plan, dict)
                or current_plan.get("plan_version") != plan_version
                or goal_plan_gate.fingerprints(current_plan).get(node_id) != node_digest):
            return
        if any(
            isinstance(row, dict) and row.get("kind") == "worker_result"
            and row.get("owner") == owner and row.get("job_id") == job_id
            and row.get("step_id") == node_id and row.get("status") == "succeeded"
            and state.get("goal_plan") is not None
            and row.get("plan_version") == state["goal_plan"]["plan_version"]
            for row in state["evidence"]
        ):
            return
        path = execution_record.path_for(root, job_id)
        job = execution_record.load(root, owner, job_id)
        matches = [s for s in job.get("steps", [])
                   if isinstance(s, dict) and s.get("id") == node_id]
        if (len(matches) != 1 or job.get("state") != "running"
                or matches[0].get("state") != "running"
                or matches[0].get("attempts") != 1
                or node_id in job.get("outputs", {})):
            return
        matches[0]["state"] = "failed"
        job["outputs"][node_id] = {
            "state": "failed",
            "text": (
                "Canonical worker deadline elapsed; external effect/read outcome "
                "is not proven. Manual review required; never retry automatically."
                if deadline_expired else
                "Canonical worker stopped; manual review required. No effect retried."
            ),
        }
        # Preserve the pre-existing generic failure record contract; only
        # a proven deadline fence gains this additional reason classification.
        if deadline_expired:
            reason_code = 'CANONICAL_WORKER_DEADLINE_UNACCEPTED'
        elif outcome_reason is not None:
            reason_code = outcome_reason
        else:
            # Unknown provider response is NOT permission to retry or evidence
            # that its remote read definitely did not happen.
            reason_code = 'CANONICAL_PROVIDER_RESULT_UNKNOWN_UNACCEPTED'
        job["outputs"][node_id]["reason_code"] = reason_code
        if provider_still_running:
            job["outputs"][node_id]["quarantined"] = True
            job['blocker'] = ('Sağlayıcı süre sınırını aştı; sonuç belirsiz. Çalışan çağrı ve kaynak '
                              'sahipliği dönene kadar korunuyor; bu adım tekrar başlatılmayacak.')
        job["updated"] = time.time()
        release_guard.atomic(path, execution_record.encode(job))


def execute_offer(profile, offer, *, stop_event=None):
    """Run ONE already published node using a strictly pinned owner identity.

    This facade deliberately exposes no mutable foreground runtime, UI, voice,
    or native-effect methods. The registered task adapters receive only
    an owner-bound identity; effects require an exact approval (when asked),
    a live Scheduler lease, intent journal and Core WorkerResult CAS.
    """
    if not isinstance(offer, canonical_scheduler_lane.ReadyOffer):
        raise canonical_scheduler_lane.DispatchFenceError("Invalid worker offer.")
    selected = offer.selection
    if getattr(profile, "slug", None) != selected.owner:
        raise PermissionError("Canonical worker profile does not match owner.")
    if stop_event is not None and stop_event.is_set():
        return False

    from modules import llm
    current = llm._key_context.get()
    if current is not None and current != selected.owner:
        raise PermissionError("Canonical worker owner context mismatch.")
    with llm.owner_context(selected.owner):
        return _execute_owned_offer(profile, offer, stop_event=stop_event)


def _execute_owned_offer(profile, offer, *, stop_event=None):
    selected = offer.selection
    root = goal_executor._owner_root(selected.owner)
    record_path = execution_record.path_for(root, selected.job_id)
    with goal_job_control.locked(root, selected.job_id):
        canonical_scheduler_lane.revalidate_offer(offer)
        state, job = canonical_scheduler_lane._load(
            selected.owner, selected.job_id,
        )
        node = goal_plan_gate.revalidate(state, selected)
        matches = [step for step in job["steps"]
                   if isinstance(step, dict) and step.get("id") == selected.node_id]
        if len(matches) != 1 or matches[0].get("state") != "queued":
            raise canonical_scheduler_lane.DispatchFenceError(
                "Canonical step was claimed by another worker."
            )
        step = matches[0]
        if (step["tool"] != selected.capability_id.removeprefix("task.")
                or step["input"] != node["input"] or step["depends"] != node["depends_on"]):
            raise canonical_scheduler_lane.DispatchFenceError("Published step changed.")
        effect_kind = step['tool'] in ('writer', 'coder', 'publish', 'media', 'browser', 'desktop')
        if step['tool'] in ('coder', 'publish', 'browser', 'writer', 'desktop'):
            from modules import goal_approval, runtime_prepare_approval
            if 'approval' not in step:
                # This is a NO-EFFECT prepare checkpoint. No outbox send,
                # developer workspace mutation or WorkerResult is allowed.
                proposal = runtime_prepare_approval.prepare(
                    {'owner':selected.owner, 'job_id':selected.job_id,
                     'task_id':selected.node_id},
                    step['tool'], step['input'],
                )
                if step['tool']=='publish':
                    from modules import outbox, publish_services, task_workers
                    # Resolve already accepted writer bytes BEFORE showing
                    # the user a consent prompt. Approval binds this exact
                    # payload digest; a changed draft must never be sent.
                    payload = task_workers.resolve_publish_payload(
                        selected.owner,step['input'],
                        {k:job['outputs'][k] for k in step['depends']},
                    )
                    payload = publish_services.validate(payload)
                    digest = outbox._digest(payload)
                    # The same approved bytes must not be sent from a swapped
                    # OAuth/provider connection. Connection generation is a
                    # credential/config digest, not a user-approved provider ID.
                    connection = publish_services.connection_digest(
                        selected.owner, payload,
                    )
                    step['_canonical_payload_digest'] = digest
                    step['_canonical_connection_digest'] = connection
                    proposal['text'] = (
                        'Dış gönderim onayı; kesin servis/hedef: '
                        +payload['service']+' / '+payload['destination']
                        +'\nBaşlık: '+str(payload.get('subject',''))[:200]
                        +'\nİçerik önizleme: '+str(payload.get('text',''))[:500]
                        +'\nİçerik SHA-256: '+digest
                        +'\nHesap bağlantı sürümü SHA-256: '+connection
                    )
                elif step['tool'] == 'coder':
                    proposal['text'] += '\nİstek: '+str(step['input']['request'])[:400]
                elif step['tool'] == 'writer':
                    proposal['text'] += ('\nRapor dosyası: '+str(step['input'].get('filename','rapor.md'))[:120]
                                         +'\nİstek: '+str(step['input']['instruction'])[:400])
                elif step['tool'] == 'desktop':
                    proposal['text'] += ('\nFiziksel masaüstü görevi; uygulama/pencere: '
                                         +str(step['input'].get('target',''))[:200]
                                         +'\nHedef: '+str(step['input'].get('goal',''))[:500]
                                         +'\nGörev durduğunda her yeni tur ayrıca onay ister.')
                elif step['tool'] == 'browser' and step['input'].get('mode') == 'interactive':
                    proposal['text'] += ('\nEtkileşimli tarayıcı işi; adres: '
                                         +str(step['input']['url'])[:400]
                                         +'\nTalimat: '+str(step['input']['instruction'])[:400]
                                         +'\nHer hassas işlem ayrıca durur; somut plan kartı ikinci turda gelir.')
                else:
                    proposal['text'] += '\nSalt-okunur sayfa: '+str(step['input']['url'])[:400]
                step['_canonical_approval_proposal'] = proposal
                step['approval'] = goal_approval.prepare(job, step, proposal)
                step['state'] = 'approval'
                job['waiting'] = step['id']
                job['approval_at'] = time.time()
                job['blocker'] = (
                    'Onay gerekli: ' + step['tool'] + ' / '
                    + str(step['input'].get('destination',step['input'].get('request','')))[:250]
                )
                job['updated'] = time.time()
                release_guard.atomic(record_path, execution_record.encode(job))
                return False
            # The exact Core/GoalPlan-bound user approval was durably
            # consumed by the explicit foreground command; the Scheduler,
            # not that command, is the only executor of this effect.
            goal_approval.verify_canonical(job, step)
        # OFFICE_V41_SPECIALIST: assign the real step at its existing claim.
        # This is attribution; tool and Core authority are unchanged.
        # OFFICE_V42_PIN: take exact attribution from Core-accepted node.
        if "specialist" in node:
            if job.get("preferred_specialist") not in (None, node["specialist"]["id"]):
                raise canonical_scheduler_lane.DispatchFenceError("Selected specialist does not match accepted plan.")
            step["specialist"] = copy.deepcopy(node["specialist"])
        elif job.get("preferred_specialist") is not None:
            raise canonical_scheduler_lane.DispatchFenceError("Selected specialist missing from accepted plan.")
        elif not isinstance(step.get("specialist"), dict):
            from modules import team_center
            try:
                step["specialist"] = team_center.assign(selected.owner, step["tool"], job["request"])
            except (OSError, ValueError, TypeError, KeyError):
                _record_failure("canonical_scheduler_dispatch:specialist_attribution")
                step["specialist"] = {"id": "jarvis", "name": "Jarvis · uzman kaydı okunamadı"}
        step["state"] = "running"
        step["started"] = True
        step["attempts"] = 1
        job["updated"] = time.time()
        release_guard.atomic(record_path, execution_record.encode(job))

    try:
        # Preflight after persisting a first-attempt claim is part of that
        # attempt. A malformed identity must not escape the failure fence
        # and strand an unaccepted 'running' journal forever.
        # The identity is built by the current goal executor, not a model.
        # Only the registered, owner-pinned profile may supply saved
        # contact identities for the existing publish destination permission
        # gate. Never substitute the model's plan or a foreground runtime.
        contacts = getattr(profile, 'data', {})
        if not isinstance(contacts, dict):
            contacts = {}
        runtime = SimpleNamespace(profile=SimpleNamespace(
            slug=selected.owner, data=contacts,
        ), emit=lambda *args, **kwargs: None,
            pc_profile=lambda: SimpleNamespace(slug=selected.owner),
            _cur_source='scheduler')
        identity = goal_executor._identity(job, step)
        identity["_canonical_scheduler_offer"] = {
            "owner": selected.owner, "job_id": selected.job_id,
            "node_id": selected.node_id, "plan_version": selected.plan_version,
            "node_digest": selected.node_digest,
        }
        if (step['tool'] == 'desktop'
                and isinstance(step.get('_canonical_desktop_id'), str)
                and step['_canonical_desktop_id']):
            # A consumed Core approval resumes exactly this bound native job;
            # the adapter re-verifies owner/target/goal/id before any action.
            identity['_canonical_desktop_resume'] = step['_canonical_desktop_id']
        if (step['tool'] == 'browser'
                and isinstance(step.get('_canonical_browser_token'), str)
                and step['_canonical_browser_token']):
            # The engine re-verifies the exact pending plan (id, TTL, page
            # digest, target signature) and consumes it before any effect.
            identity['_canonical_browser_resume'] = step['_canonical_browser_token']
        # No persistent runtime_approved flag: it exists only in this
        # Scheduler invocation after checking the consumed approval above.
        worker_step = copy.deepcopy(step)
        if effect_kind and step['tool'] in ('coder','publish','browser','writer','desktop'):
            worker_step['runtime_approved'] = True
        # A stop during provider execution fences the Core CAS, even when
        # the external operation already occurred. It must NEVER be retried.
        with runtime_worker_result.scheduler_stop_scope(stop_event, selection=selected):
            from contextlib import nullcontext
            effect_scope = (scheduler_resource_gate.effect_worker(
                goal_executor._RESOURCE_LEASES, identity, selected,
            ) if effect_kind else nullcontext())
            with effect_scope:
                result = specialist_orchestrator.execute_step(
                    runtime, job, worker_step, identity,
                )
        pause_binding = {'desktop': ('desktop_id', '_canonical_desktop_id'),
                         'browser': ('id', '_canonical_browser_token')}.get(step['tool'])
        if (pause_binding is not None
                and (step['tool'] != 'browser'
                     or step['input'].get('mode') == 'interactive')
                and isinstance(result, dict)
                and result.get('state') == 'approval'
                and isinstance(result.get(pause_binding[0]), str)
                and result[pause_binding[0]]):
            # The native engine paused for its own action approval, app
            # permission consent or a waiting effect. This is NOT a
            # WorkerResult and NOT a failure: bind the exact native job or
            # pending plan and wait for a fresh Core approval card. The
            # paused round never auto-repeats an ambiguous effect.
            from modules import goal_approval, goal_state, runtime_prepare_approval
            with goal_job_control.locked(root, selected.job_id):
                pause_state = goal_state_store.load(root / (selected.job_id + '.goalstate.json'))
                pause_job = execution_record.load(root, selected.owner, selected.job_id)
                pause_matches = [s for s in pause_job.get('steps', [])
                                 if isinstance(s, dict) and s.get('id') == selected.node_id]
                if (goal_state.authority(pause_state) != 'canonical'
                        or pause_state['state'] not in ('pending', 'running')
                        or len(pause_matches) != 1
                        or pause_job.get('state') != 'running'
                        or pause_matches[0].get('state') != 'running'
                        or pause_matches[0].get('attempts') != 1):
                    raise canonical_scheduler_lane.DispatchFenceError(
                        'Duraklama journal kaydı değişti; tur sürdürülmedi.')
                pause_step = pause_matches[0]
                pause_step[pause_binding[1]] = result[pause_binding[0]]
                proposal = runtime_prepare_approval.prepare(
                    {'owner': selected.owner, 'job_id': selected.job_id,
                     'task_id': selected.node_id},
                    step['tool'], pause_step['input'],
                )
                if step['tool'] == 'desktop':
                    proposal['text'] += ('\nMasaüstü görevi durdu ve onay bekliyor: '
                                         + str(result.get('text', ''))[:600])
                    blocker_detail = str(pause_step['input'].get('target', ''))[:250]
                else:
                    # The engine describes its paused plan; the foreground
                    # approval sentence was retired in Karar 2 Aşama C, so the
                    # card shows the plan text as-is and only Core approves.
                    proposal['text'] += ('\nTarayıcı somut işlem planı için bekliyor: '
                                         + str(result.get('message', ''))[:600])
                    blocker_detail = str(result.get('url', ''))[:250]
                pause_step['_canonical_approval_proposal'] = proposal
                pause_step['approval'] = goal_approval.prepare(pause_job, pause_step, proposal)
                pause_step['state'] = 'approval'
                pause_job['waiting'] = pause_step['id']
                pause_job['approval_at'] = time.time()
                pause_job['blocker'] = ('Onay gerekli: ' + step['tool'] + ' / ' + blocker_detail)
                pause_job['updated'] = time.time()
                release_guard.atomic(record_path, execution_record.encode(pause_job))
            return False
        if not isinstance(result, dict) or result.get("state") != "done":
            raise ValueError("Canonical worker did not produce accepted success.")
        canonical_output_projection.project_accepted(
            selected.owner, selected.job_id, selected.node_id, result,
        )
        return True
    except Exception as exc:
        _record_failure('modules/canonical_scheduler_dispatch.py:execute_offer')
        _record_failed_if_unaccepted(
            selected.owner, selected.job_id, selected.node_id,
            plan_version=selected.plan_version, node_digest=selected.node_digest,
            deadline_expired=isinstance(
                exc, runtime_worker_result.CanonicalWorkerDeadlineExceeded,
            ),
            outcome_reason=(
                'CANONICAL_RESOURCE_BUSY_UNACCEPTED'
                if isinstance(exc, resource_leases.LeaseConflict) else
                'CANONICAL_RESOURCE_LEASE_LOST_UNACCEPTED'
                if isinstance(exc, resource_leases.LeaseFenceError) else
                'CANONICAL_GOAL_REVOKED_UNACCEPTED'
                if isinstance(exc, runtime_worker_result.CanonicalWorkerRevoked)
                else 'CANONICAL_SCHEDULER_STOPPED_UNACCEPTED'
                if isinstance(exc, runtime_worker_result.CanonicalSchedulerStopped)
                else 'CANONICAL_WORKER_CANCELLED_UNACCEPTED'
                if isinstance(exc, requests_state.Cancelled)
                else 'CANONICAL_ADMISSION_REJECTED_UNACCEPTED'
                if isinstance(exc, scheduler_resource_gate.ReadOnlyAdmissionError)
                else None
            ),
        )
        raise
