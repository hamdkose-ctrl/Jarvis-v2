"""Native office presentation bridge: existing team directory and Core only."""
from __future__ import annotations
import json
import re
import threading
import hashlib
from collections import deque
from modules.diagnostics import record_failure as _record_failure

_MAX = 1_500_000
_activity = deque(maxlen=240)
_activity_lock = threading.Lock()
_hooks_registered = False


def _observe(event):
    # Read only lifecycle metadata from the real worker, never tool inputs or prompts.
    if not isinstance(event.get('owner'), str):
        return
    payload = event.get('payload', {})
    if event.get('name') != 'sub_agent' or payload.get('phase') not in ('start', 'end'):
        return
    row = {k: str(payload.get(k, ''))[:100] for k in ('job_id','step_id','specialist','tool','phase','state')}
    row['at'] = event.get('occurred_at', 0)
    with _activity_lock:
        _activity.append((event['owner'], row))


def _register_activity():
    global _hooks_registered
    from modules import hooks
    with _activity_lock:
        if not _hooks_registered:
            hooks.register('sub_agent', _observe)
            _hooks_registered = True


def _recent_activity(owner):
    with _activity_lock:
        return [dict(row) for who, row in _activity if who == owner][-80:]


_ID = re.compile(r'^[a-f0-9]{32}$')


def _project(snapshot):
    # Keep all active jobs first. Bound only history; no invented state or receipts.
    jobs = snapshot['jobs']
    terminal = {'done', 'cancelled', 'failed', 'interrupted'}
    current = [j for j in jobs if j.get('state') not in terminal]
    past = [j for j in jobs if j.get('state') in terminal]
    keep = current + past[:max(0, 25 - len(current))]
    fields = ('id','kind','state','record_state','control','approval','approval_id','request','created','question','verification_status','preferred_specialist')
    projected = []
    for job in keep:
        j = {k: job[k] for k in fields if k in job}
        j['steps'] = [{k: s[k] for k in ('id','tool','specialist','state','text','artifacts','has_receipt','downloads','depends') if k in s}
                      for s in job.get('steps', [])]
        projected.append(j)
    return {**{k: snapshot[k] for k in ('owner','members','revision','capabilities')}, 'jobs': projected,
            'warnings': snapshot.get('warnings', []), 'specialist_contracts': snapshot.get('specialist_contracts', {}),
            'activity': _recent_activity(snapshot['owner'])}


def _published_file_outputs(owner, rid, *, verify_path=None):
    from modules import nxapi
    from modules import requests_state
    out=[]
    for proof in requests_state.panel_outputs(owner,rid):
        try:
            raw=proof.get('path')
            path=nxapi.allowed(raw) if isinstance(raw,str) else None
            if path is None or str(path)!=raw or not path.is_file():
                continue  # A receipt cannot silently follow a path redirected to a different file.
            digest=proof.get('sha256')
            if not isinstance(digest,str) or not re.fullmatch(r'[a-f0-9]{64}',digest):
                continue  # Old metadata-only receipts cannot prove the original content.
            st=path.stat()
            if st.st_size!=proof.get('size') or st.st_mtime_ns!=proof.get('mtime_ns'):
                continue
            if verify_path is not None:
                if str(path)!=verify_path or requests_state.panel_output_proof(path)!=proof:
                    continue
            out.append({'name':path.name,'path':str(path)})
        except (OSError,ValueError,RuntimeError):
            continue
    return out


def _chat(runtime, args, request_id):
    """Use the existing WebChat/history owner; no additional conversation store."""
    from modules import conversation_reset, llm
    from modules.mascot_settings import _pinned
    from pathlib import Path
    profile = runtime._p()
    owner = profile.slug
    action = args.get('action')
    if action == 'read' and set(args) == {'action', 'past'} and type(args['past']) is bool:
        with llm.owner_context(owner), _pinned(runtime, profile):
            rows = runtime.bridge.history('', 60)
            if not args['past']:
                rows = conversation_reset.recent(owner, rows)
            # The transport has a bounded message size. Retain complete recent
            # messages where possible; explicitly indicate oversized text.
            out = []
            budget = 850_000
            output_rids = set()
            for row in reversed(rows):
                if not isinstance(row, dict) or row.get('role') not in ('user', 'assistant', 'system'):
                    continue
                item = {k: str(row.get(k, '')) for k in ('id', 'ts', 'role', 'source', 'text')}
                if len(item['text']) > 24000:
                    item['text'] = item['text'][:24000] + '\n[Yanıt kısaltıldı; tam geçmiş eski kontrol merkezinde.]'
                rid = row.get('rid')
                if (item['source']=='dosyalar' and item['role']=='assistant'
                        and isinstance(rid,str) and _ID.fullmatch(rid) and rid not in output_rids):
                    output_rids.add(rid)
                    item['rid'] = rid
                    item['outputs'] = _published_file_outputs(owner,rid)
                size = len(json.dumps(item, ensure_ascii=True))
                if size > budget:break
                budget -= size
                out.append(item)
            result = {'owner': owner, 'name': profile.name, 'rows': list(reversed(out)), 'limited': len(out) < len(rows)}
    else:
        if args.get('owner') != owner:
            raise ValueError('Etkin kullanıcı değişti. Sohbeti yenile.')
        with llm.owner_context(owner), _pinned(runtime, profile):
            if action == 'send' and set(args) == {'action', 'owner', 'text'}:
                text = args['text']
                if not isinstance(text, str) or not text.strip() or len(text) > 12000:
                    raise ValueError('Geçerli mesaj gerekli (en fazla 12000 karakter).')
                queued = runtime.bridge.send(text.strip(), request_id)
                result = {'owner': owner, 'queued': queued is True}
            elif action == 'reset' and set(args) == {'action', 'owner'}:
                if runtime.bridge.chat_reset() is not True:
                    raise ValueError('Yeni sohbet başlatılamadı.')
                result = {'owner': owner, 'reset': True}
            elif action == 'upload' and set(args) == {'action', 'owner', 'paths'}:
                # Only the native Electron picker can supply paths to this action.
                from modules import nxapi
                paths = args['paths']
                if not isinstance(paths, list) or not 1 <= len(paths) <= 10:
                    raise ValueError('En fazla 10 dosya seçilebilir.')
                files = []
                for raw in paths:
                    if not isinstance(raw, str) or not raw or len(raw) > 4096:
                        raise ValueError('Geçersiz dosya yolu.')
                    path = Path(raw)
                    if not path.is_absolute() or not path.is_file() or not 0 < path.stat().st_size <= 200_000_000:
                        raise ValueError('Dosya boş, erişilemez veya 200 MB sınırını aşıyor.')
                    if not nxapi.profile_upload_allowed(path,owner):
                        raise ValueError('Başka profilin yükleme dosyası seçilemez.')
                    files.append(path)
                uploaded = []
                for path in files:
                    with path.open('rb') as stream:
                        saved = nxapi.save_upload_stream(path.name, stream, owner=owner)
                    uploaded.append({'name': saved.name, 'path': str(saved)})
                result = {'owner': owner, 'files': uploaded}
            else:
                raise ValueError('Geçersiz sohbet işlemi.')
    if runtime._p().slug != owner:
        raise ValueError('Etkin kullanıcı değişti. Sohbeti yenile.')
    return result


def _files(runtime, args, request_id):
    """Native file workspace delegates to the existing WebFiles authority."""
    from pathlib import Path
    from modules import nxapi, llm
    from modules.mascot_settings import _pinned
    profile = runtime._p()
    owner = profile.slug
    action = args.get('action')
    def checked(raw, directory=False):
        if not isinstance(raw, str) or not raw or len(raw) > 4096:
            raise ValueError('Geçersiz dosya yolu.')
        path = nxapi.allowed(raw)
        if path is None or not (path.is_dir() if directory else path.is_file()):
            raise ValueError('Dosya veya klasör erişilebilir değil.')
        return str(path)
    def rows(items):
        out = []
        roots = [nxapi.FILES_DIR] + [nxapi.home_folder(n) for n in ('Desktop','Documents','Downloads','Pictures')]
        for item in items[:400]:
            raw = item.get('path')
            if not isinstance(raw, str):continue
            path = Path(raw)
            folder = next((i for i, root in enumerate(roots) if root and (root == path.parent or root in path.parents)), None)
            if folder is None:
                where = str(item.get('where','')).split(' › ')[0]
                folder = {'Jarvis Dosyaları':0,'Masaüstü':1,'Belgeler':2,'İndirilenler':3,'Resimler':4}.get(where, 6)
            row = {k:item.get(k) for k in ('path','name','ext','size','mtime','where','snippet','hit_where') if k in item}
            if 'snippet' in row:row['snippet'] = str(row['snippet'])[:500]
            row['folder'] = folder
            out.append(row)
        return out
    if action == 'list' and set(args)=={'action','force','scope','query','offset'}:
        scope, query, offset = args['scope'], args['query'], args['offset']
        if type(args['force']) is not bool or type(scope) is not int or scope not in (0,1,2,3,4,6) or not isinstance(query,str) or len(query)>200 or type(offset) is not int or not 0<=offset<=4000 or offset%100:
            raise ValueError('Geçersiz dosya listesi kapsamı.')
        with llm.owner_context(owner), _pinned(runtime,profile):
            data=runtime.bridge.files_scope(scope,query,offset,force=args['force'])
            result={**data,'files':rows(data['files'])}
            if scope!=6:
                for item in result['files']:item['folder']=scope
    elif action == 'list' and set(args) == {'action','force'} and type(args['force']) is bool:
        with llm.owner_context(owner), _pinned(runtime,profile):
            data = runtime.bridge.files_list(args['force'])
            result = {'files':rows(data['files']),'dir':data['dir'],'limit':400}
    else:
        if args.get('owner') != owner:
            raise ValueError('Etkin kullanıcı değişti. Dosyaları yenile.')
        with llm.owner_context(owner), _pinned(runtime,profile):
            if action == 'search' and set(args)=={'action','owner','scope','query'} and type(args['scope']) is int and args['scope'] in (0,1,2,3,4,6) and isinstance(args['query'],str) and 0<len(args['query'].strip())<=200:
                data=runtime.bridge.files_scope_search(args['scope'],args['query'])
                result={**data,'files':rows(data['files'])}
            elif action == 'search' and set(args) == {'action','owner','query'} and isinstance(args['query'],str) and 0 < len(args['query'].strip()) <= 200:
                data=runtime.bridge.files_scope_search(6,args['query'].strip())
                result={**data,'files':rows(data['files'])}
            elif action == 'preview' and set(args) == {'action','owner','path'}:
                result = runtime.bridge.file_preview(checked(args['path']),owner)
            elif action == 'open' and set(args) == {'action','owner','path','reveal'} and type(args['reveal']) is bool:
                if runtime.bridge.file_open(checked(args['path']),args['reveal']) is not True:raise ValueError('Dosya açılamadı.')
                result = {'opened':True}
            elif action == 'open_result' and set(args)=={'action','owner','rid','path','reveal'} and isinstance(args['rid'],str) and _ID.fullmatch(args['rid']) and type(args['reveal']) is bool:
                if not any(x['path']==args['path'] for x in _published_file_outputs(owner,args['rid'],verify_path=args['path'])):
                    raise ValueError('Bu isteğin çıktı dosyası bulunamadı veya değişti.')
                if runtime.bridge.file_open(checked(args['path']),args['reveal']) is not True:
                    raise ValueError('Çıktı açılamadı.')
                result={'opened':True}
            elif action == 'dir' and set(args) == {'action','owner'}:
                if runtime.bridge.files_dir_open() is not True:raise ValueError('Klasör açılamadı.')
                result = {'opened':True}
            elif action == 'do' and set(args) == {'action','owner','path','operation'} and isinstance(args['operation'],str) and args['operation'] in nxapi.ACTIONS:
                result = {'command':runtime.bridge.file_do(checked(args['path']),args['operation'],request_id),'rid':request_id}
            elif action == 'mutate' and set(args)=={'action','owner','operation','paths','folder','name','content'}:
                result={'command':runtime.bridge.file_mutation(args['operation'],args['paths'],args['folder'],args['name'],args['content'],request_id),'rid':request_id}
            elif action == 'watcher' and set(args)=={'action','owner','proposal'}:
                result={'command':runtime.bridge.file_watch(args['proposal'],request_id),'rid':request_id}
            elif action == 'workbench' and set(args) in ({'action','owner','paths','operation'},{'action','owner','paths','operation','options'}) and args['operation'] in ('table','merge','dedupe','group_sum','join_columns','ask','compare','ozet') and isinstance(args['paths'],list) and 1<=len(args['paths'])<=10:
                paths=[checked(raw) for raw in args['paths']]
                extra={'options':args['options']} if 'options' in args else {}
                result={'command':runtime.bridge.file_workbench(args['operation'],paths,request_id,**extra),'rid':request_id}
            elif action in ('attach','compare') and set(args) == {'action','owner','paths'} and isinstance(args['paths'],list) and 1 <= len(args['paths']) <= 10:
                paths = list(dict.fromkeys(checked(raw) for raw in args['paths']))
                if action == 'compare':
                    if len(paths)<2:raise ValueError('En az iki farklı dosya seç.')
                    result = {'command':runtime.bridge.file_compare(paths,request_id),'rid':request_id}
                else:result = {'files':[{'path':p,'name':Path(p).name} for p in paths]}
            elif action == 'results' and set(args)=={'action','owner'}:
                from modules import requests_state
                result={'requests':requests_state.panel_requests(owner)}
            elif action == 'result' and set(args)=={'action','owner','rid'} and isinstance(args['rid'],str) and _ID.fullmatch(args['rid']):
                from modules import requests_state, history
                rid=args['rid']
                state=requests_state.request_state(owner,rid)
                replies=[]
                if state is not None:
                    durable=history.read(owner,limit=3,source='dosyalar',rid=rid,role='assistant')
                    replies=[str(e.get('text','')) for e in durable]
                    if not replies:
                        with runtime.engine._event_lock:
                            replies=[str(e.get('text','')) for e in runtime.engine.event_log
                                     if e.get('rid')==rid and e.get('user')==profile.name and
                                     e.get('source')=='dosyalar' and e.get('kind')=='assistant'][-3:]
                result={'rid':rid,'state':state,'outputs':_published_file_outputs(owner,rid) if state in ('done','cancelled') else [],'replies':[x[:24000]+('\n[Yanıt kısaltıldı; tam metin sohbet geçmişinde.]' if len(x)>24000 else '') for x in replies]}
            elif action in ('inventory','excel') and set(args) == {'action','owner','path'}:
                path = checked(args['path'],True)
                if action == 'excel':result = runtime.bridge.file_inventory_excel(path)
                else:
                    report = runtime.bridge.file_inventory_run(path)
                    result = {k:report[k] for k in ('folder','total_files','truncated','by_extension')}
                    result['groups'] = {k:{'count':len(report[k]),'items':report[k][:12]} for k in ('duplicate_groups','similar_groups','empty','old','temp')}
                    # Large duplicate groups cannot exceed the RPC response budget.
                    for k in ('duplicate_groups','similar_groups'):
                        result['groups'][k]['items'] = [g[:8] for g in result['groups'][k]['items']]
            elif action == 'import_folder' and set(args) == {'action','owner','path'} and isinstance(args['path'],str) and Path(args['path']).is_absolute():
                result = runtime.bridge.folder_import(args['path'])
            else:raise ValueError('Geçersiz dosya işlemi.')
    if runtime._p().slug != owner:raise ValueError('Etkin kullanıcı değişti. Dosyaları yenile.')
    return {**result,'owner':owner,'name':profile.name}


def _study(runtime, args, request_id):
    """Presentation adapter; existing WebStudy and WebChat own all study state."""
    from modules import llm, nxapi
    from modules.mascot_settings import _pinned
    profile = runtime._p()
    owner = profile.slug
    action = args.get('action')
    bridge = runtime.bridge
    def text(key, limit=12000, empty=False):
        v = args.get(key, '')
        if not isinstance(v, str) or len(v) > limit or '\x00' in v or (not empty and not v.strip()):
            raise ValueError('Geçersiz çalışma metni.')
        return v.strip()
    def integer(key, lo=0, hi=1000000):
        v = args.get(key)
        if type(v) is not int or not lo <= v <= hi:
            raise ValueError('Geçersiz çalışma sayısı.')
        return v
    def path():
        p = nxapi.allowed(text('path',4096))
        if p is None or not p.is_file():
            raise ValueError('Kaynak dosyası erişilebilir değil.')
        return str(p)
    def selection():
        v = args.get('selection')
        if v is None:return None
        if isinstance(v,dict) and 'text_id' in v:
            if action!='ask' or type(args.get('doc')) is not int or args['doc']<1 or set(v)!={'text_id','text'} or not isinstance(v['text_id'],str) or len(v['text_id'])!=69 or not v['text_id'].startswith('text:') or not isinstance(v['text'],str) or not v['text'].strip() or len(v['text'])>5000:
                raise ValueError('Geçersiz seçili metin.')
            return v
        if not isinstance(v,dict) or not isinstance(v.get('image_id'),str) or len(v['image_id'])>200 or set(v)-{'image_id','page','full_page','box'}:
            raise ValueError('Geçersiz kaynak seçimi.')
        if 'page' in v and (type(v['page']) is not int or v['page']<1):raise ValueError('Geçersiz sayfa.')
        if v.get('full_page') is True:return v
        box=v.get('box')
        if not isinstance(box,list) or len(box)!=4 or any(type(n) not in (float,int) or not 0<=n<=1 for n in box) or box[0]>=box[2] or box[1]>=box[3]:raise ValueError('Geçersiz seçili alan.')
        return v
    if action != 'read' and args.get('owner') != owner:
        raise ValueError('Etkin kullanıcı değişti. Çalışmayı yenile.')
    with llm.owner_context(owner), _pinned(runtime,profile):
        if 'expected_mode' in args:
            expected=args['expected_mode']
            if action not in ('add','math','math_attach') or expected not in ('teacher','applied','source','exam','math') or (action in ('math','math_attach'))!=(expected=='math'):
                raise ValueError('Geçersiz çalışma aktarım modu.')
            if bridge.study_status().get('mode')!=expected:
                raise ValueError('Çalışma modu değişti; dosyayı yeniden seç.')
        if action == 'read':
            result={'status':bridge.study_status(),'overview':bridge.study_overview()}
        elif action == 'mode':result=bridge.study_mode(text('mode',40))
        elif action == 'add':result=bridge.study_add_path(path())
        elif action == 'exam_reprocess':result=bridge.study_exam_reprocess(integer('doc',1))
        elif action == 'exam_inspect':result=bridge.study_exam_inspect(path())
        elif action == 'exam_add':result=bridge.study_add_exam_path(path(),integer('year',2000,2100),text('period',60,True),text('session',60,True))
        elif action == 'remove':result=bridge.study_remove_document(integer('doc',1))
        elif action == 'restore':result=bridge.study_source_restore_original(integer('doc',1),path())
        elif action == 'clear_sources':result=bridge.study_clear_documents()
        elif action == 'media':result=bridge.study_media(text('topic',80),text('course',100,True))
        elif action == 'preview':result=bridge.study_source_preview(integer('doc'),integer('page',1))
        elif action == 'math_preview':result=bridge.study_math_preview(integer('page',1))
        elif action == 'ask':
            question, mode, doc, selected = text('question',12000,True), text('mode',40), integer('doc'), selection()
            context = args.get('context')
            if context is None:
                result=bridge.study_answer_with_context(question,mode,doc,selected)
            else:
                if doc or selected or mode not in ('teacher','exam','applied','source'):
                    raise ValueError('Geçersiz genel çalışma bağlamı.')
                if not isinstance(context,dict) or context.get('kind') not in ('new','followup','lesson'):
                    raise ValueError('Geçersiz çalışma bağlamı.')
                fields={'kind'} if context['kind']=='new' else {'kind','topic'} if context['kind']=='lesson' else {'kind','topic','question','answer'}
                if context['kind']=='lesson' and mode not in ('teacher','applied'):
                    raise ValueError('Bu modda bağımsız ders anlatımı başlatılamaz.')
                if set(context)!=fields or any(not isinstance(context[k],str) or len(context[k])>limit or '\x00' in context[k] for k,limit in (('topic',200),('question',4000),('answer',12000)) if k in fields) or (context['kind']=='lesson' and not context['topic'].strip()):
                    raise ValueError('Geçersiz önceki çalışma yanıtı.')
                result=bridge.study_answer_with_context(question,mode,doc,selected,context=context)
        elif action == 'math':
            fresh=args.get('fresh',False)
            if type(fresh) is not bool or (fresh and (args.get('path') or args.get('selection') is not None)):
                raise ValueError('Geçersiz yeni matematik sorusu.')
            result=bridge.study_math(text('question',12000,True),path() if args.get('path') else '',selection(),**({'fresh':True} if fresh else {}))
        elif action == 'math_attach':result=bridge.study_math_attach(path())
        elif action == 'math_clear':result=bridge.study_math_clear()
        elif action == 'lesson':result=bridge.study_lesson(text('topic'),text('course',200,True),text('mk',200,True),args.get('simpler') is True,**({'course_id':integer('course_id',1)} if 'course_id' in args else {}))
        elif action == 'hoca_course_add':result=bridge.study_hoca_course_add(text('name',80),text('level',40))
        elif action == 'hoca_assignment':
            import math
            operation=text('operation',20)
            cid=integer('course_id',1)
            def number(key):
                value=args.get(key)
                if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=1000000:
                    raise ValueError('Geçersiz not veya kredi.')
                return value
            fields={}
            if operation=='add':fields={'title':text('title',160),'due':text('due',10,True)}
            elif operation=='decompose':fields={'assignment_id':integer('assignment_id',1),'context':text('context',1000,True)}
            elif operation=='done' and type(args.get('done')) is bool:fields={'assignment_id':integer('assignment_id',1),'done':args['done']}
            elif operation=='grade':fields={'assignment_id':integer('assignment_id',1),'score':number('score'),'max_score':number('max_score'),'weight':number('weight')}
            elif operation=='credit':fields={'credit':number('credit')}
            elif operation=='task':fields={'assignment_id':integer('assignment_id',1)}
            elif operation=='reminder':fields={'assignment_id':integer('assignment_id',1),'time':text('time',5)}
            else:raise ValueError('Geçersiz ödev işlemi.')
            result=bridge.study_hoca_assignment(cid,operation,**fields)
        elif action == 'hoca_syllabus_preview':result=bridge.study_hoca_syllabus_preview(integer('course_id',1),path())
        elif action == 'hoca_syllabus_apply':
            ids=args.get('ids')
            if not isinstance(ids,list) or not 1<=len(ids)<=30 or any(type(i) is not int or not 1<=i<=30 for i in ids):
                raise ValueError('Geçersiz ders programı seçimi.')
            result=bridge.study_hoca_syllabus_apply(integer('course_id',1),text('token',32),ids)
        elif action == 'hoca_source_add':result=bridge.study_hoca_source_add(integer('course_id',1),text('source_type',40),path())
        elif action == 'hoca_source_link':result=bridge.study_hoca_source_link(integer('course_id',1),integer('doc',1))
        elif action == 'hoca_source_unlink':result=bridge.study_hoca_source_unlink(integer('course_id',1),integer('index'),text('token',64))
        elif action == 'hoca_source_rebind':result=bridge.study_hoca_source_rebind(integer('course_id',1),integer('index'),text('token',64),path())
        elif action == 'hoca_start':result=bridge.study_hoca_start(text('topic',120),integer('course_id',1) if args.get('course_id') is not None else None)
        elif action == 'hoca_control':
            operation=text('operation',20)
            if operation not in ('answer','next','give_up','exit'):
                raise ValueError('Geçersiz Hoca işlemi.')
            result=bridge.study_hoca_control(operation,integer('step',0,7),text('question',300,True),integer('started',1,4102444800),integer('course_id',1) if args.get('course_id') is not None else None,text('answer',4000,True))
        elif action == 'hoca_exam_sections':result=bridge.study_hoca_exam_sections(integer('course_id',1),integer('index'))
        elif action == 'hoca_exam_select':result=bridge.study_hoca_exam_select(integer('course_id',1),integer('index'),text('key',200),text('digest',64),integer('year',2000,2100),text('period',40,True),text('session',40,True))
        elif action == 'hoca_quiz_next':result=bridge.study_hoca_quiz_next(integer('course_id',1))
        elif action == 'hoca_quiz_answer':result=bridge.study_hoca_quiz_answer(integer('course_id',1),text('qid',200),text('choice',20),text('attempt',32))
        elif action == 'hoca_review_start':result=bridge.study_hoca_review_start(text('wid',200),integer('course_id',1) if args.get('course_id') is not None else None)
        elif action == 'hoca_review_answer':result=bridge.study_hoca_review_answer(text('wid',200),integer('course_id',1) if args.get('course_id') is not None else None,text('token',32),text('answer',4000))
        elif action == 'speak':
            if args.get('hoca_scope') is not None:
                scope=args['hoca_scope']
                if not isinstance(scope,dict) or set(scope) not in ({'course_id','source_version'},{'course_id','started','step','question'}):
                    raise ValueError('Geçersiz Hoca seslendirme kapsamı.')
                cid=scope['course_id']
                if cid is not None and (type(cid) is not int or not 1<=cid<=1000000):
                    raise ValueError('Geçersiz ders kimliği.')
                if 'source_version' in scope:
                    version=scope['source_version']
                    if cid is None or not isinstance(version,str) or len(version)!=64 or any(c not in '0123456789abcdef' for c in version):
                        raise ValueError('Geçersiz kaynak sürümü.')
                elif (type(scope['started']) is not int or not 1<=scope['started']<=4102444800
                      or type(scope['step']) is not int or not 0<=scope['step']<=7
                      or not isinstance(scope['question'],str) or not 1<=len(scope['question'])<=300):
                    raise ValueError('Geçersiz ders adımı.')
                result=bridge.study_hoca_speak(text('text',6000),**scope)
            else:
                result=bridge.study_speak(text('text',6000))
        elif action == 'stop':result=bridge.stop_speaking()
        elif action == 'courses':
            keys=args.get('keys')
            if not isinstance(keys,list) or len(keys)>100 or any(not isinstance(k,str) or len(k)>200 for k in keys):raise ValueError('Geçersiz dersler.')
            result=bridge.study_set_courses(keys)
        elif action == 'analysis':result=bridge.study_exam_analysis(True)
        elif action == 'quiz':result=bridge.study_quiz_next(text('mk',200,True),text('topic',200,True))
        elif action == 'wrong':result=bridge.study_wrong_next()
        elif action == 'answer':result=bridge.study_quiz_answer(text('qid',200),text('choice',20),text('attempt',200))
        elif action == 'explain':result=bridge.study_explain(text('qid',200),text('choice',20,True))
        elif action == 'mock_start':result=bridge.study_mock_start(integer('count',0,100))
        elif action == 'mock_answer':result=bridge.study_mock_answer(text('qid',200),text('choice',20),text('session',200))
        elif action == 'mock_abandon':result=bridge.study_mock_abandon(text('session',200))
        elif action == 'plan':
            cfg=args.get('cfg')
            if not isinstance(cfg,dict) or set(cfg)!={'exam_date','minutes','time','days'}:raise ValueError('Geçersiz çalışma programı.')
            if type(cfg['minutes']) is not int or not 15<=cfg['minutes']<=480 or not isinstance(cfg['days'],list) or any(type(d) is not int or not 0<=d<=6 for d in cfg['days']):raise ValueError('Geçersiz çalışma süresi veya günleri.')
            result=bridge.study_plan_set(cfg)
        elif action == 'reminders':result=bridge.study_plan_reminders()
        elif action == 'hoca':result=bridge.send(text('text'),request_id)
        elif action == 'hoca_toggle' and type(args.get('enabled')) is bool:result=bridge.settings_save({'hoca_enabled':args['enabled']})
        else:raise ValueError('Geçersiz çalışma işlemi.')
    if runtime._p().slug != owner:raise ValueError('Etkin kullanıcı değişti. Çalışmayı yenile.')
    return {'owner':owner,'result':result}


def _daily(runtime, args, request_id):
    """The daily workspace uses existing profile records and WebTasks/WebMemory."""
    from modules import llm, nxapi
    from modules.mascot_settings import _pinned
    profile = runtime._p()
    owner = profile.slug
    bridge = runtime.bridge
    action = args.get('action')
    def text(key, limit, empty=False):
        value = args.get(key, '')
        if not isinstance(value, str) or len(value)>limit or '\x00' in value or (not empty and not value.strip()):
            raise ValueError('Geçersiz günlük kayıt metni.')
        return value.strip()
    def identity(key):
        value = args.get('id')
        if type(value) is not int or not any(isinstance(x,dict) and x.get('id') == value for x in (profile.data.get(key) or [])):
            raise ValueError('Kayıt bulunamadı. Listeyi yenile.')
        return value
    if action != 'read' and args.get('owner') != owner:
        raise ValueError('Etkin kullanıcı değişti. Günlük ekranını yenile.')
    with llm.owner_context(owner), _pinned(runtime, profile):
        if action == 'read':
            # Same fields as the existing control centre; avoid unrelated snapshot/model calls.
            def project(key, fields, cap):
                rows = profile.data.get(key) or []
                return [{k:x[k] for k in fields if k in x} for x in rows[-cap:] if isinstance(x,dict)]
            result = {'tasks':project('tasks',('id','text','when','done'),200),
                      'events':project('events',('id','title','when','notified'),200),
                      'notes':project('items',('id','title','text','ts','photo'),100),
                      'contacts':dict(list((profile.data.get('contacts') or {}).items())[:200]),
                      'counts':{k:len(profile.data.get(k) or []) for k in ('tasks','events','items','contacts')}}
            # Avoid exposing the internal image path; retain only existence.
            for n in result['notes']:
                n['photo'] = bool(n.get('photo'))
                n['text'] = str(n.get('text',''))[:16000]
            for n in result['tasks']:
                n['text'] = str(n.get('text',''))[:4000]
            # Bound the serialized response rather than rejecting the whole page.
            while len(json.dumps(result,ensure_ascii=True))>1_200_000:
                key=max(('notes','tasks','events'),key=lambda k:len(json.dumps(result[k],ensure_ascii=True)))
                if not result[key]:raise ValueError('Günlük kayıtlar çok büyük.')
                result[key].pop(0)
        elif action == 'map_read':
            result=bridge.map()
            if not isinstance(result,dict) or not isinstance(result.get('tools'),list):
                raise ValueError('Yetenek haritası okunamadı.')
        elif action == 'map_policy':
            tool, selected, policy=text('tool',200),text('selected',200),text('policy',20)
            if policy not in ('ask','allow','deny'):raise ValueError('Geçersiz izin politikası.')
            result=bridge.map_set_policy(tool,selected,policy)
            if not isinstance(result,dict) or result.get('ok') is not True:
                raise ValueError('İzin değiştirilemedi; haritayı yenile.')
        elif action in ('vision_read','vision_share','vision_preview'):
            if action == 'vision_share':
                mode=text('mode',20)
                if mode not in ('screen','camera','off'):raise ValueError('Geçersiz paylaşım türü.')
                target=None if mode=='off' else mode
                message=runtime.engine.set_share(target)
                if runtime.vision.mode()!=target:raise ValueError(str(message)[:500] or 'Paylaşım değiştirilemedi.')
            current=runtime.vision.mode()
            result={'mode':current or 'off'}
            if action=='vision_preview' and current in ('screen','camera'):
                image=bridge.preview()
                if image is not None and not isinstance(image,str):raise ValueError('Önizleme biçimi geçersiz.')
                result['image']=image
        elif action == 'vision_capture':
            # Main process hides the native windows before sending this dedicated action.
            from modules import screen_capture
            if set(args) != {'action','owner'}:raise ValueError('Geçersiz ekran seçimi isteği.')
            captured=screen_capture.capture(runtime,native_hidden=True)
            if captured.get('cancelled'):result={'cancelled':True}
            else:
                result={k:captured[k] for k in ('path','name')}
                try:
                    preview=bridge.file_preview(result['path'],owner)
                    if preview.get('owner')==owner:result['image']=preview.get('image')
                except Exception:_record_failure('mascot_office:capture_preview')
        elif action == 'pc_command':
            operation=text('operation',30)
            if operation=='guide':command='PC yardımı: '+text('text',600)
            elif operation=='task':command='PC görevi: '+text('text',600)
            elif operation=='windows':command='açık pencereleri listele'
            elif operation=='permissions':command='PC izinleri'
            elif operation=='screen':command='ekranı analiz et'
            else:raise ValueError('Geçersiz PC işlemi.')
            if bridge.send(command,request_id) is not True:raise ValueError('İstek kuyruğa alınmadı.')
            result={'queued':True}
        elif action == 'news':
            topic=text('topic',200,True)
            command='Güncel haberleri ara: '+topic if topic else 'Bugünkü haberleri özetle'
            if bridge.send(command,request_id) is not True:raise ValueError('Haber isteği kuyruğa alınmadı.')
            result={'queued':True}
        elif action == 'stop_task':result=bridge.stop_task()
        elif action == 'reflection':result=bridge.reflection()
        elif action == 'event_add':result=bridge.event_add(text('title',500),text('when',20))
        elif action == 'event_text':result=bridge.event_add_text(text('text',1000),True)
        elif action == 'event_delete':result=bridge.event_delete(identity('events'))
        elif action == 'task_add':result=bridge.task_add(text('text',4000),text('when',20,True))
        elif action == 'task_toggle':result=bridge.task_toggle(identity('tasks'))
        elif action == 'task_delete':result=bridge.task_delete(identity('tasks'))
        elif action == 'task_clear':result=bridge.task_clear_done()
        elif action == 'note_add':
            note = text('text',16000,True)
            title = text('title',120,True)
            photo = text('path',4096,True)
            if photo:
                p = nxapi.allowed(photo)
                if p is None or not p.is_file() or p.suffix.lower() not in ('.png','.jpg','.jpeg','.webp','.gif','.bmp') or p.stat().st_size>20*1024*1024:
                    raise ValueError('Not görseli erişilebilir değil veya 20 MB sınırını aşıyor.')
                photo=str(p)
            if not note and not photo:raise ValueError('Not metni veya görsel gerekli.')
            result=bridge.note_add(note,photo,title)
        elif action == 'note_image':result=bridge.note_image(identity('items'))
        elif action == 'note_delete':result=bridge.note_delete(identity('items'))
        elif action == 'contact_add':result=bridge.contact_add(text('name',100),text('phone',60))
        elif action in ('contact_delete','whatsapp'):
            name=text('name',100)
            if name not in (profile.data.get('contacts') or {}):raise ValueError('Kayıtlı kişi bulunamadı.')
            result=bridge.contact_delete(name) if action=='contact_delete' else bridge.whatsapp_send(name,text('text',4000))
        else:raise ValueError('Geçersiz günlük işlem.')
    if runtime._p().slug != owner:raise ValueError('Etkin kullanıcı değişti. Günlük ekranını yenile.')
    if result is False:raise ValueError('İşlem kabul edilmedi.')
    return {'owner':owner,'name':profile.name,'result':result}


def perform(runtime, op, args, request_id):
    if op == 'daily':
        return _daily(runtime,args,request_id)
    if op == 'study':
        return _study(runtime,args,request_id)
    if op == "files":
        return _files(runtime,args,request_id)
    if op == 'chat':
        return _chat(runtime,args,request_id)
    if op == 'settings':
        from modules import mascot_settings
        return mascot_settings.perform(runtime,args)
    from modules import team_center
    profile = runtime._p()
    owner = profile.slug
    if op == 'snapshot':
        if args:
            raise ValueError('Geçersiz ekip okuma isteği.')
        result = _project(team_center.snapshot(owner))
    else:
        if args.get('owner') != owner:
            raise ValueError('Etkin kullanıcı değişti. Ofisi yenile.')
        if op == 'save':
            revision = args.get('revision')
            if not isinstance(revision,str) or not re.fullmatch(r'[a-f0-9]{64}',revision):
                raise ValueError('Uzman dizini yeniden yüklenmeli.')
            team_center.save_members(owner,args.get('members'),revision)
            result = {'message':'Uzman dizini kaydedildi.'}
        elif op == 'submit':
            text, preferred = args.get('text'),args.get('preferred','')
            if not isinstance(text,str) or not text.strip() or len(text)>12000 or not isinstance(preferred,str):
                raise ValueError('Geçerli görev metni gerekli.')
            if runtime._p().slug != owner:
                raise ValueError('Etkin kullanıcı değişti.')
            if preferred:
                # The existing durable planner owns admission; no free-text
                # preference, extra process, or foreground fallback.
                from modules import canonical_planning_queue, task_queue
                team_center.preferred_member(owner, preferred)
                if not task_queue.scheduler_active():
                    raise ValueError('Scheduler etkin değil; görev başlatılmadı.')
                job_id, message = canonical_planning_queue.enqueue(owner,request_id,text.strip(),preferred_specialist=preferred)
                result = {'message':message,'job_id':job_id,'preferred_specialist':preferred}
            else:
                if runtime.engine.submit(text.strip(),'yazı',profile.name,rid=request_id) is False:
                    raise ValueError('Görev kuyruğa alınmadı.')
                result = {'message':'İstek JARVIS’e iletildi. Gerçek atama görev kaydında görünecek.'}
        elif op == 'workspace':
            from modules import agent_workspace
            if runtime._p().slug != owner:
                raise ValueError('Etkin kullanıcı değişti.')
            result = agent_workspace.open_workspace(owner,args.get('specialist'))
        elif op == 'control':
            from modules import team_control_service
            result = team_control_service.dispatch(owner,profile.name,runtime.engine.submit,
                args.get('kind'),args.get('id'),args.get('action'),args.get('control',''),args.get('answer',''),args.get('approval_id',''))
        elif op == 'artifact':
            # Existing authority verifies owner, receipt, path and content hash.
            offset = args.get('offset', 0)
            if type(offset) is not int or offset < 0 or offset % 1000000:
                raise ValueError('Geçersiz teslim bölümü.')
            item = team_center.artifact(owner,args.get('kind'),args.get('id'),args.get('step'),args.get('name'))
            encoded = item['content']
            if item['owner'] != owner or item['name'] != args.get('name') or not isinstance(encoded, str) or not 0 <= offset < len(encoded) <= 22369624:
                raise ValueError('Teslim kimliği veya boyutu geçersiz.')
            result = {'owner': owner,'name': item['name'],'offset': offset,'total': len(encoded),
                      'digest': hashlib.sha256(encoded.encode('ascii')).hexdigest(), 'part': encoded[offset:offset+1000000]}
        elif op == 'verify':
            from modules import team_verify_service
            r = team_verify_service.verify(owner,args.get('kind'),args.get('id'))
            result = {'message':('' if r.get('ok') else 'Kontrol tamamlanamadı. ')+str(r.get('message',''))}
        else:
            raise ValueError('Geçersiz ofis işlemi.')
    if runtime._p().slug != owner:
        raise ValueError('Etkin kullanıcı değişti. Ofisi yenile.')
    return result


class OfficeRequests:
    """Single bounded worker; voice control and heartbeat stay on existing threads."""
    def __init__(self,runtime,write,stopped):
        self.runtime,self.write,self.stopped=runtime,write,stopped
        self.busy=threading.Lock()
        self.interrupt=threading.Lock()
        _register_activity()

    def _reply(self,ident,ok,data=None,error=''):
        if self.stopped.is_set():
            return
        payload={'v':1,'kind':'office_reply','id':ident,'ok':ok}
        if ok: payload['data']=data
        else: payload['error']=error
        raw=(json.dumps(payload,ensure_ascii=True)+'\n').encode('ascii')
        if len(raw)>_MAX:
            raw=(json.dumps({'v':1,'kind':'office_reply','id':ident,'ok':False,'error':'Ekip kaydı çok büyük; işlem sonucu yenilenemedi.'})+'\n').encode('ascii')
        try:self.write(raw)
        except (OSError,ValueError):pass

    def request(self,msg):
        ident=msg.get('id');op=msg.get('op');args=msg.get('args')
        if not isinstance(ident,str) or not _ID.fullmatch(ident):return
        if not isinstance(op,str) or op not in {'snapshot','save','submit','control','verify','artifact','workspace','settings','chat','files','study','daily'} or not isinstance(args,dict):
            self._reply(ident,False,error='Geçersiz ofis isteği.');return
        if self.stopped.is_set():return
        # Only existing exact stop controls bypass a long office request.
        # Study stops speech; chat 'dur' uses the engine's owner-scoped foreground stop.
        # Both still pass their normal owner checks and share one bounded interrupt slot.
        speech_stop=isinstance(args.get('owner'),str) and bool(args['owner']) and (
            (op=='study' and set(args)=={'action','owner'} and args['action']=='stop') or
            (op=='chat' and set(args)=={'action','owner','text'} and args['action']=='send' and args['text']=='dur'))
        lock=self.interrupt if speech_stop else self.busy
        if not lock.acquire(blocking=False):
            self._reply(ident,False,error='Önceki ofis isteği sürüyor.');return
        def run():
            ok=False;data=None;error=''
            try:
                if self.stopped.is_set():return
                data=perform(self.runtime,op,args,ident)
                ok=True
            except (ValueError,PermissionError) as exc:
                error=str(exc)[:500]
            except Exception as exc:
                _record_failure('mascot_office:request')
                error='Ofis işlemi tamamlanamadı.'
                if op=='study':
                    from modules import diagnostics, failure_policy, hoca, hoca_workspace, requests_state
                    if isinstance(exc,(failure_policy.ProviderExhaustedError,hoca.HocaError,hoca_workspace.HocaWorkspaceError,requests_state.Cancelled,requests_state.LocalDeadline)):
                        detail=diagnostics.safe_reason(exc)
                        error=('Çalışma işlemi tamamlanamadı. '+(detail or 'Kaynak veya model durumu doğrulanamadı; tekrar dene.'))[:500]
            finally:
                lock.release()
            self._reply(ident,ok,data=data,error=error)
        try:threading.Thread(target=run,name='jarvis-office-request',daemon=True).start()
        except Exception:
            _record_failure('mascot_office:thread_start')
            lock.release()
            raise
