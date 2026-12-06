"""User-owned specialist directory and views over the existing execution journals.

Directory entries describe routing, never grant permissions or execute imported code.
All work still goes through goal_tools/task_agents and their existing boundaries.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
from pathlib import Path
import re
import threading
import time

from config import DATA_DIR
import release_guard
from modules import privacy, service_store

ROOT = DATA_DIR / 'teams'
_LOCK = threading.RLock()
DEFAULTS = [
    {'id':'research','name':'Araştırma ve gündem','tags':['haber','gündem','araştır','kaynak'], 'tools':['research','browser','writer','data','monitor','capability','verify']},
    {'id':'finance','name':'Finans ve raporlama','tags':['finans','fatura','bütçe','maliyet','gelir'], 'tools':['research','document','writer','data','capability','verify']},
    {'id':'social','name':'Sosyal medya','tags':['sosyal medya','instagram','youtube','telegram','yorum'], 'tools':['account','research','writer','media','publish','data','monitor','capability','verify']},
    {'id':'store','name':'Mağaza ve müşteri işleri','tags':['mağaza','stok','sipariş','müşteri','satış'], 'tools':['research','document','account','writer','data','capability','verify']},

    {'id':'production','name':'Belge ve medya üretimi','tags':['belge','rapor','video','görsel','ses'], 'tools':['document','writer','media','verify']},
    {'id':'operations','name':'Bilgisayar ve operasyon','tags':['bilgisayar','uygulama','ekran','kamera','sistem'], 'tools':['action','application','desktop','observe','sharing','system','diagnose','schedule','verify']},
]


SCHEDULER_ONLY_TOOLS = {
    'desktop': 'Fiziksel masaüstü görevi: hedef uygulama ile iş, tek kök olarak açılır',
}
SCHEDULER_ONLY_SCOPE = ('Yalnız canonical Scheduler hedefi ve kullanıcının Core onay kartıyla yürür; '
                        'uzman dizini bu aracı çalıştırma yetkisi vermez')


def _path(owner):
    service_store.identity(owner)
    path = ROOT / (owner + '.json')
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Ekip kaydı sembolik bağ olamaz.')
    return path


def capabilities():
    from modules import goal_tools
    catalog = goal_tools.catalog()
    # Karar 2 Aşama C: the desktop tool is a routable expertise area but is not
    # a legacy worker; only the canonical Scheduler with the Core card runs it.
    scheduler_only = {kind: SCHEDULER_ONLY_TOOLS[kind] for kind in catalog['inputs']
                      if kind in SCHEDULER_ONLY_TOOLS}
    tools = {**catalog['workers'], **scheduler_only, **catalog['local_tools']}
    return [{'id':key, 'description':value,
             'scope': SCHEDULER_ONLY_SCOPE if key in scheduler_only
             else 'Mevcut adaptör; bağlantı ve izin çalıştırma sırasında denetlenir'}
            for key,value in tools.items()]


def _validate(members):
    allowed = {item['id'] for item in capabilities()}
    if not isinstance(members,list) or not 1 <= len(members) <= 40:
        raise ValueError('1–40 uzman tanımlanabilir.')
    seen = set()
    result = []
    for item in members:
        if not isinstance(item,dict) or not {'id','name','tags','tools'}.issubset(item) or set(item)-{'id','name','tags','tools','enabled','description','model_preference'}:
            raise ValueError('Uzman alanları id, name, tags ve tools olmalı.')
        ident = item['id']
        if not isinstance(ident,str) or not re.fullmatch('[a-z][a-z0-9_-]{0,39}',ident) or ident in seen:
            raise ValueError('Uzman kimliği geçersiz veya yineleniyor.')
        if not isinstance(item['name'],str) or not item['name'].strip() or len(item['name']) > 80:
            raise ValueError('Uzman adı 1–80 karakter olmalı.')
        tags, tools = item['tags'], item['tools']
        if not isinstance(tags,list) or len(tags)>20 or any(not isinstance(t,str) or not t.strip() or len(t)>60 for t in tags):
            raise ValueError('Uzman anahtar sözcükleri geçersiz.')
        if not isinstance(tools,list) or not tools or any(not isinstance(t,str) or t not in allowed for t in tools) or len(set(tools))!=len(tools):
            raise ValueError('Uzman yalnız kayıtlı araçları kullanabilir.')
        seen.add(ident)
        entry={'id':ident,'name':item['name'].strip(),'tags':[t.strip() for t in tags],'tools':list(tools)}
        # OFFICE_V40_DESCRIPTION: a user preference, not a permission.
        if 'description' in item:
            desc=item['description']
            if not isinstance(desc,str) or len(desc)>1000:
                raise ValueError('İş tanımı en fazla 1000 karakter olmalı.')
            entry['description']=desc.strip()
        # OFFICE_V44_MODEL: stored worker preference only.
        if 'model_preference' in item:
            from modules import agent_model
            entry['model_preference']=agent_model.validate(item['model_preference'])
        if 'enabled' in item:
            if type(item['enabled']) is not bool:raise ValueError('Uzman etkinliği boolean olmalı.')
            entry['enabled']=item['enabled']
        result.append(entry)
    return result


def members(owner):
    path = _path(owner)
    if not path.exists():
        return copy.deepcopy(DEFAULTS)
    if path.stat().st_size > 100_000:
        raise ValueError('Ekip kaydı fazla büyük.')
    return _validate(json.loads(path.read_text(encoding='utf-8')))


def revision(entries):
    return hashlib.sha256(json.dumps(entries,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def save_members(owner, entries, expected_revision=None):
    with _LOCK:
        path = _path(owner)
        if expected_revision is not None and revision(members(owner))!=expected_revision:
            raise ValueError('Uzman dizini başka işlemde değişmiş; yenileyip tekrar kaydet.')
        # Preserve descriptions when an older UI edits only its known fields.
        previous={m['id']:m for m in members(owner)}
        entries = _validate(entries)
        for entry in entries:
            old=previous.get(entry['id'],{})
            if 'description' not in entry and 'description' in old:
                entry['description']=old['description']
            if 'model_preference' not in entry and 'model_preference' in old:
                entry['model_preference']=old['model_preference']
        if len(json.dumps(entries,ensure_ascii=False).encode('utf-8'))>100_000:
            raise ValueError('Ekip kaydı fazla büyük.')
        path.parent.mkdir(parents=True,exist_ok=True)
        release_guard.atomic(path,json.dumps(entries,ensure_ascii=False).encode('utf-8'))
    return entries


# OFFICE_V42_PIN
def preferred_member(owner, identity):
    if not isinstance(identity, str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}', identity):
        raise ValueError('Geçerli uzman seçilmeli.')
    match = next((m for m in members(owner) if m['id']==identity and m.get('enabled',True)), None)
    if match is None:
        raise ValueError('Seçilen uzman etkin değil.')
    return match


def pin_specialist_plan(owner, plan, identity):
    """Pin a complete accepted DAG to one explicit user-selected specialist."""
    from modules import goal_state
    member = preferred_member(owner, identity)
    pinned = copy.deepcopy(plan)
    for node in pinned['nodes']:
        tool = node['capability_id'].removeprefix('task.')
        if tool not in member['tools']:
            raise ValueError('Seçilen uzman bu aracı kullanamaz: '+tool)
        node['specialist'] = {'id':member['id'],'name':member['name']}
    return goal_state.validate_goal_plan(pinned)


def assign(owner, tool, instruction='', preferred=None):
    """Choose a compatible specialist; the result is a label, not authorization."""
    entries = members(owner)
    candidates = [m for m in entries if m.get('enabled',True) and tool in m['tools']]
    if preferred is not None:
        match = next((m for m in candidates if m['id']==preferred),None)
        if match is None:
            raise ValueError('Seçilen uzman bu aracı kullanamaz.')
        return {'id':match['id'],'name':match['name']}
    if not candidates:
        return {'id':'jarvis','name':'Jarvis'}
    text = str(instruction).casefold()
    generic = {'araştır','kaynak','rapor','belge','kod','test','video','görsel','ses','ekran','uygulama','sistem','bilgisayar'}
    scores = [(sum(1 if tag.casefold() in generic else 3 for tag in m['tags'] if tag.casefold() in text),-i,m) for i,m in enumerate(candidates)]
    match = max(scores,key=lambda row:row[:2])[2]
    return {'id':match['id'],'name':match['name']}


def _public(text, limit=1000):
    return privacy.redact(str(text or ''),force=True)[:limit]


_ARTIFACT_LIMIT = 16 * 1024 * 1024


def _artifact_records(output):
    """Return unambiguous file names bound to the digests in a result."""
    records = {}
    ambiguous = set()
    files = output.get('files')
    items = [output, *(files if isinstance(files, (list, tuple)) else [])]
    for item in items:
        if not isinstance(item, dict):
            continue
        path, digest = item.get('file'), item.get('sha256')
        if not isinstance(path, str) or not path or not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest):
            continue
        name = Path(path).name
        pair = (path, digest)
        if name in records and records[name] != pair:
            ambiguous.add(name)
        records[name] = pair
    return {name: pair for name, pair in records.items() if name not in ambiguous}


def artifact(owner, kind, job_id, step_id, name):
    """Read one delivery from the owning job's currently verified result."""
    from modules import execution_record, goal_executor, nxapi, result_presentation, task_agents
    _path(owner)
    if kind == 'goal':
        root = goal_executor.STORE / owner
        job_path = execution_record.path_for(root, job_id)
        legacy_path = root / (job_id + '.json')
        if any(path.is_symlink() for path in (job_path, legacy_path, *root.parents, root)):
            raise ValueError('Geçersiz iş kaydı.')
        job = execution_record.load(root, owner, job_id)
    elif kind == 'task':
        root = task_agents.STORE / owner
        job_path = task_agents._job_path(root, job_id)
        if any(path.is_symlink() for path in (job_path, *root.parents, root)):
            raise ValueError('Geçersiz iş kaydı.')
        job = task_agents._load(owner, job_id)
    else:
        raise ValueError('İş türü geçersiz.')
    if job.get('owner') != owner or not isinstance(step_id, str) or not isinstance(name, str):
        raise ValueError('Bu teslim bu işe ait değil.')
    checked = result_presentation.inspect_job(job, kind)
    result = checked['job']['outputs'].get(step_id, {})
    if step_id not in checked['verified']:
        raise ValueError('Teslim kanıtı artık doğrulanamıyor.')
    record = _artifact_records(result).get(name)
    if record is None:
        raise ValueError('Bu dosya seçili adımın doğrulanmış teslimi değil.')
    raw, digest = record
    path = Path(raw)
    allowed = nxapi.allowed(path)
    if allowed is None or path.is_symlink() or not allowed.is_file():
        raise ValueError('Teslim dosyasına erişilemiyor.')
    with allowed.open('rb') as source:
        data = source.read(_ARTIFACT_LIMIT + 1)
    if len(data) > _ARTIFACT_LIMIT:
        raise ValueError('Dosya 16 MB indirme sınırını aşıyor. Teslimi bilgisayarındaki kayıt konumundan açabilirsin.')
    if not data or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Dosya, doğrulanan teslimden farklı.')
    return {'owner':owner,'name':name,'content':base64.b64encode(data).decode('ascii')}


def _job(owner, job, kind):
    from modules import result_presentation,goal_executor
    if job.get('owner')!=owner:raise ValueError('Görev sahibi eşleşmiyor.')
    original=job
    checked=result_presentation.inspect_job(job,kind)
    job=checked['job']
    steps = job.get('steps' if kind=='goal' else 'tasks',[])
    outputs = job.get('outputs',{})
    result = []
    for step in steps[-96:]:
        output = outputs.get(step['id'],{})
        specialist = step.get('specialist')
        tool = step.get('tool',step.get('agent',''))
        # Older journals remain visible without being rewritten.
        if not isinstance(specialist,dict):
            specialist = {'id':'jarvis','name':'Jarvis · eski kayıt'}
        artifacts = []
        for item in output.get('files',[]) or []:
            if isinstance(item,dict) and item.get('file'):
                artifacts.append(Path(item['file']).name)
        if output.get('file'):
            artifacts.append(Path(output['file']).name)
        result.append({'id':step['id'],'tool':tool,'specialist':specialist,
                       'state':step.get('state','unknown'),'depends':step.get('depends',[]),
                       'text':_public(('Denenen kaynak: '+step.get('input',{}).get('url','')) if tool=='research' and step.get('state')=='running' else output.get('text',output.get('message','')),1200),
                       'artifacts':list(dict.fromkeys(artifacts)),
                       'downloads':list(_artifact_records(output)) if step['id'] in checked['verified'] else [],
                       'has_receipt':step['id'] in checked['verified'],
                       'attempts':step.get('attempts',1)})
    from modules import goal_executor
    pending=outputs.get(job.get('waiting'),{}) if kind=='goal' else {}
    if kind=='task':
        pending=next((outputs.get(s['id'],{}) for s in steps if s.get('state')=='approval'),{})
    return {'id':job['id'],'kind':kind,'state':job.get('state','unknown'),
            'record_state':original.get('state','unknown'),
            'preferred_specialist':original.get('preferred_specialist',''),
            'verification_status':'unverified' if checked['unverified'] else 'checked',
            'control':goal_executor.control_key(original),
            'approval':_public(pending.get('text',pending.get('message','')),4000) if job.get('state')=='approval' else '',
            'approval_id':pending.get('id','') if kind=='goal' and job.get('state')=='approval' else '',
            'request':_public(job.get('request',job.get('instruction','')),1500),
            'created':job.get('created',0),'steps':result,
            'question':_public(('Sonuç kanıtı doğrulanamadı; kayıtlı iş tekrar çalıştırılmadı. ' if checked['unverified'] else '')+
                (('Model planı bekleniyor · '+str(max(0,int(time.time()-job.get('phase_started',time.time()))))+' saniye · çağrı sınırı '+str(goal_executor.PLANNER_SECONDS)+' saniye') if job.get('phase')=='planning' and job.get('state')=='running' else job.get('question',job.get('blocker','')))),
            'goals':[{'text':_public(g.get('text')),'state':g.get('state')} for g in job.get('goals',[])]}


# OFFICE_V41_CANONICAL_VIEW
def _office_canonical_view(owner, job, goal_root):
    """Read-only projection. Return False for legacy authority."""
    from modules import goal_job_control, task_queue
    ident = job['id']
    path = goal_root / (ident + '.goalstate.json')
    if not path.exists() and not path.is_symlink():
        return False
    try:
        if path.is_symlink():
            raise ValueError('Invalid Core state path')
        state = goal_job_control.canonical(goal_root, owner, ident)
        if state is None:
            raise ValueError('Missing Core state')
    except (OSError, ValueError, KeyError, TypeError):
        # Never report an unverified running state as live.
        if job['state'] == 'running':
            job['state'] = 'unavailable'
            job['question'] = 'Core durum kaydı doğrulanamadı.'
        for step in job['steps']:
            if step['state'] == 'running':
                step['state'] = 'unavailable'
        return True
    if state.get('authority', 'legacy') != 'canonical':
        return False
    # The registry belongs to task_queue. Snapshot it; never acquire or release
    # worker claims here. A completed thread is not a live worker.
    workers = task_queue._CANONICAL_WORKERS.copy()
    active = {key[2] for key, thread in workers.items()
              if len(key) >= 3 and key[:2] == (owner, ident) and thread.is_alive()
              and not (getattr(thread, '_canonical_lifecycle', None) or {}).get('quarantined')}
    if job['state']=='planning_queued':
        job['state']='queued' if task_queue.scheduler_active() else 'pending'
        job['question']='Planlama sırası bekleniyor.'
    elif job['state']=='planning_running':
        job['state']='planning' if '__planning__' in active else 'interrupted'
        job['question']='Planlama modeli çalışıyor.' if job['state']=='planning' else 'Planlama kesildi; otomatik tekrar yok.'
    # Keep verified terminal/approval/pause state from the existing projection.
    # Never promote a receipt or completed state using an animation or thread.
    for step in job['steps']:
        if step['state'] != 'running':
            continue
        if state['state'] == 'cancelled' or job['state'] == 'cancelled':
            step['state'] = 'cancelled'
        elif step['id'] not in active:
            step['state'] = 'interrupted'
    if job['state'] == 'running':
        if state['state'] == 'cancelled':
            job['state'] = 'cancelled'
        elif state['state'] == 'failed':
            job['state'] = 'failed'
        elif state['state'] == 'paused':
            job['state'] = 'paused'
        elif state['state'] == 'waiting':
            job['state'] = 'pending'
        elif state['state'] == 'done':
            # Core completion still requires the normal verified presentation.
            job['state'] = 'review'
            job['question'] = 'Core tamamlandı; sonuç kaydı henüz eşleşmedi.'
        elif any(step['state'] == 'running' for step in job['steps']) or active:
            pass
        elif any(step['state'] == 'interrupted' for step in job['steps']):
            job['state'] = 'interrupted'
            job['question'] = 'Çalışan canonical adımı bulunamadı; kayıt incelenmeli.'
        elif task_queue.scheduler_active():
            job['state'] = 'queued'
            job['question'] = 'Canonical Scheduler sırası / sonuç değerlendirmesi bekleniyor.'
        else:
            job['state'] = 'pending'
            job['question'] = 'Scheduler etkin değil; görev kaydı korunuyor.'
    return True


def jobs_snapshot(owner, *, canonical_only=False):
    """Read the same bounded, verified job projection for all work surfaces.

    The live continuity view excludes historical executor records; the work
    history still displays those records without granting execution authority.
    """
    _path(owner)
    from modules import execution_record, goal_executor
    jobs, warnings = [], []
    goal_root = goal_executor.STORE/owner
    sources = [('goal',goal_root,lambda owner,ident:execution_record.load(goal_root,owner,ident))]
    if not canonical_only:
        from modules import task_agents
        sources.append(('task',task_agents.STORE/owner,task_agents._load))
    for kind,root,loader in sources:
        if not root.exists():
            continue
        if any(p.is_symlink() for p in (root,*root.parents)):
            raise ValueError('Görev klasörü sembolik bağ olamaz.')
        paths = sorted(root.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        # A goal has an ExecutionRecord beside its legacy journal; list each job once.
        entries = {}
        for path in paths:
            ident = path.name[:-len(execution_record.SUFFIX)] if kind=='goal' and path.name.endswith(execution_record.SUFFIX) else path.stem
            if kind=='goal' and not re.fullmatch(r'[a-f0-9]{16}', ident):
                # Known sidecars are not journals; malformed journal names remain visible.
                if ident != 'latest' and '.' not in ident:
                    warnings.append('Bir görev kaydı okunamadı; diğer işler gösteriliyor.')
                continue
            if ident!='latest':entries.setdefault(ident,path)
        loaded = 0
        for ident,path in entries.items():
            if loaded >= 25:
                break
            try:
                if path.is_symlink() or path.stat().st_size>16_000_000:
                    raise ValueError('Geçersiz görev kaydı.')
                if canonical_only:
                    core_path = goal_root / (ident + '.goalstate.json')
                    if core_path.is_symlink():
                        raise ValueError('Geçersiz Core durum kaydı.')
                    if not goal_executor.canonical_scheduler_owned(owner, ident, root=goal_root):
                        continue
                loaded += 1
                job = loader(owner,ident)
                if job.get('id')!=ident or (kind=='goal' and job.get('owner')!=owner):
                    raise ValueError('Görev sahibi veya kimliği eşleşmiyor.')
                jobs.append(_job(owner,job,kind))
            except (OSError,ValueError,KeyError,TypeError):
                warnings.append('Bir görev kaydı okunamadı; diğer işler gösteriliyor.')
    jobs.sort(key=lambda item:item['created'],reverse=True)
    for job in jobs:
        if job['kind']=='task':
            if job['state'] not in ('done','cancelled'):
                job['question'] = 'Eski yürütme kaydı; inceleme ve iptal dışında yeniden yürütülemez.'
                if job['state']=='running':
                    job['state']='interrupted'
                for step in job['steps']:
                    if step['state']=='running':
                        step['state']='interrupted'
            continue
        if _office_canonical_view(owner, job, goal_root):
            continue
        with goal_executor._LOCK:
            active = owner in goal_executor._ACTIVE and goal_executor._ACTIVE_JOBS.get(owner)==job['id']
        if not active:
            if job['state']=='running':job['state']='interrupted'
            for step in job['steps']:
                if step['state']=='running':
                    step['state']='cancelled' if job['state']=='cancelled' else 'interrupted'
            if job['state']=='interrupted':job['question']='Çalışan yürütücü yok; kayıtlı iş kesilmiş olabilir. Sonucu inceleyerek sürdür.'
    return jobs, warnings


def snapshot(owner):
    """Bounded local journal reads only; never polls a model, account or device."""
    from modules import task_queue
    jobs, warnings = jobs_snapshot(owner)
    scheduled = [{**row,'instruction':_public(row.get('instruction'))} for row in task_queue.rows(owner)]
    from modules import specialist_contracts,source_watch,capability_hub
    directory=members(owner)
    return {'owner':owner,'now':time.time(),'members':directory,'revision':revision(directory),'capabilities':capabilities(),
            'specialist_contracts':specialist_contracts.describe(owner),
            'source_watches':source_watch.rows(owner),'source_events':source_watch.events(owner),
            'capability_candidates':capability_hub.rows(owner),
            'jobs':jobs,'queue':scheduled,'warnings':list(dict.fromkeys(warnings)),
            'limits':['Finans günlük kur/CSV, mağaza CSV ve mevcut sosyal hesap okumaları desteklenir; canlı banka/mağaza yazma bağlantısı yoktur.',
                      'Uzman tanımı bağlantı veya işlem izni sağlamaz.',
                      'Tamamlandı kaydı içerik doğruluğunu garanti etmez.',
                      'Düzenli işler yalnız Jarvis açıkken çalışır.']}
