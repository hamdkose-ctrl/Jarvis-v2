"""Apply a narrow, checked patch to the existing JARVIS checkout, not a new engine."""
from pathlib import Path
import hashlib, os, sys, tempfile

BASE='1b49fe919bbda83fcd8e7753dcf4313df398e3e7'
MARK='from modules.mascot_office import OfficeRequests'
V39_HELPER='19d3e1180999af524b51d7ce2f9b94b3785d612b3e1ae4f9430222c2db61fd9f'
TEAM_BASE='5870691e47a8d719a7fa4f39c0efad47774b5e6b'
BRAIN_BASE='e7f9781778ddd4bc0918be9d3eddbeb69e968d3f'
DISPATCH_BASE='2e7660f7164107d676339d2d9927109ca9febd66'
HERE=Path(__file__).resolve().parent
V42_HELPER='7327e7e7b08756f11bed87dba32d38dbc9339d8f926313cc5490267e8d98c0dc'
ROUTER_BASE='8205ff191055ed9e15400842773e431f6640a8b9'
ORCHESTRATOR_BASE='9ebc364d2e7ac362619e63064006076636b82af4'
WORKER_BASE='86b6ceb7179ec5b887ba463bf027992fd482c085'
V41_HELPER='d206e9c5977eede71938c48787e1f3a71af8338850cdb60adebffece7afd5bd4'
QUEUE_BASE='6f0bc116c883d04b5f551e3eda322f4f62443f42'
STATE_BASE='bf00c022ea440832bb77c3bf6a6459972928faac'
REVISION_BASE='bf9fbec435e885d99352eab6acc64bd76afdd6ff'
COMPAT_BASE='e64bb50d70ccfb81868a97884965d3a110ebaf97'

def blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def patch(source, reverse=False):
    changes=[
        ('from modules import mascot_audio_meter\n','from modules import mascot_audio_meter\n'+MARK+'\n'),
        ('        self._talk = None\n\n    def is_visible', '        self._talk = None\n        self._write_lock = threading.Lock()\n        self.office = OfficeRequests(runtime, self._write, self.stopped)\n\n    def _write(self, payload):\n        with self._write_lock:\n            if self.stopped.is_set():\n                return\n            self.process.stdin.write(payload)\n            self.process.stdin.flush()\n\n    def is_visible'),
        ('raw = self.process.stdout.readline(4096)', 'raw = self.process.stdout.readline(131073)'),
        ('                if not raw.endswith(b"\\n"):\n                    continue', '                if not raw.endswith(b"\\n") or len(raw) > 131072:\n                    # Discard a whole oversized frame; never interpret its tail as a command.\n                    while raw and not raw.endswith(b"\\n"):\n                        raw = self.process.stdout.readline(131073)\n                    continue'),
        ('                        self.dispatch(data.get("kind"))', '                        if data.get("kind") == "office_request":\n                            if self.active and not self.stopped.is_set():\n                                self.office.request(data)\n                        else:\n                            self.dispatch(data.get("kind"))'),
        ('                    self.process.stdin.write(payload)\n                    self.process.stdin.flush()', '                    self._write(payload)'),
    ]
    source=replace_exact(source,changes,reverse)
    compile(source,'mascot_live3d.py','exec')
    return source

def atomic(path,data):
    fd,tmp=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(data)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def replace_exact(source, pairs, reverse=False):
    if reverse:pairs=[(new,old) for old,new in reversed(pairs)]
    for old,new in pairs:
        if source.count(old)!=1:
            raise ValueError('Kaynak beklenen sözleşmeyle eşleşmiyor.')
        source=source.replace(old,new,1)
    return source


def patch_team(source, reverse=False):
    return replace_exact(source,[
        ("set(item)-{'id','name','tags','tools','enabled'}", "set(item)-{'id','name','tags','tools','enabled','description'}"),
        ("        if 'enabled' in item:\n", "        # OFFICE_V40_DESCRIPTION: a user preference, not a permission.\n        if 'description' in item:\n            desc=item['description']\n            if not isinstance(desc,str) or len(desc)>1000:\n                raise ValueError('İş tanımı en fazla 1000 karakter olmalı.')\n            entry['description']=desc.strip()\n        if 'enabled' in item:\n"),
        ("        entries = _validate(entries)\n        path.parent.mkdir", "        # Preserve descriptions when an older UI edits only its known fields.\n        previous={m['id']:m for m in members(owner)}\n        entries = _validate(entries)\n        for entry in entries:\n            old=previous.get(entry['id'],{})\n            if 'description' not in entry and 'description' in old:\n                entry['description']=old['description']\n        if len(json.dumps(entries,ensure_ascii=False).encode('utf-8'))>100_000:\n            raise ValueError('Ekip kaydı fazla büyük.')\n        path.parent.mkdir"),
    ],reverse)


def patch_brain(source, reverse=False):
    return replace_exact(source,[
        ("public=[{'id':m['id'],'name':m['name'],'tags':m['tags'],'tools':m['tools']} for m in members if m.get('enabled',True)]", "public=[{'id':m['id'],'name':m['name'],'tags':m['tags'],'tools':m['tools'], **({'description':m['description']} if m.get('description') else {})} for m in members if m.get('enabled',True)]"),
        ("return [{'id':m['id'],'name':m['name'],'tools':m['tools'],'tags':m['tags']}", "# OFFICE_V40_DESCRIPTION: expose the same stored role to the existing planner.\n    return [{'id':m['id'],'name':m['name'],'tools':m['tools'],'tags':m['tags'], **({'description':m['description']} if m.get('description') else {})}"),
    ],reverse)



# V41: use the real canonical worker registry and existing directory, not a
# second execution system. Preserve historical specialist attribution.
CANONICAL_VIEW = r'''def _office_canonical_view(owner, job, goal_root):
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


'''


def patch_team_live(source, reverse=False):
    return replace_exact(source, [
        ('def jobs_snapshot(owner):', '# OFFICE_V41_CANONICAL_VIEW\n'+CANONICAL_VIEW+'def jobs_snapshot(owner):'),
        ("            if ident!='latest':entries.setdefault(ident,path)",
         "            if kind=='goal' and not re.fullmatch(r'[a-f0-9]{16}', ident):\n                continue  # GoalState and control sidecars are not execution journals.\n            if ident!='latest':entries.setdefault(ident,path)"),
        ("    for job in jobs:\n        engine = goal_executor if job['kind']=='goal' else task_agents",
         "    for job in jobs:\n        if job['kind']=='goal' and _office_canonical_view(owner, job, goal_root):\n            continue\n        engine = goal_executor if job['kind']=='goal' else task_agents"),
    ], reverse)


def patch_dispatch(source, reverse=False):
    return replace_exact(source, [
        ('        step["state"] = "running"\n',
         '        # OFFICE_V41_SPECIALIST: assign the real step at its existing claim.\n'
         '        # This is attribution; tool and Core authority are unchanged.\n'
         '        if not isinstance(step.get("specialist"), dict):\n'
         '            from modules import team_center\n'
         '            try:\n'
         '                step["specialist"] = team_center.assign(selected.owner, step["tool"], job["request"])\n'
         '            except (OSError, ValueError, TypeError, KeyError):\n'
         '                _record_failure("canonical_scheduler_dispatch:specialist_attribution")\n'
         '                step["specialist"] = {"id": "jarvis", "name": "Jarvis · uzman kaydı okunamadı"}\n'
         '        step["state"] = "running"\n'),
    ], reverse)


def patch_team_v41(source, reverse=False):
    return (patch_team(patch_team_live(source, True), True) if reverse
            else patch_team_live(patch_team(source)))


def prepared_team_v41(path):
    old=path.read_bytes();normal=old.replace(b'\r\n',b'\n').decode('utf-8')
    if 'OFFICE_V41_CANONICAL_VIEW' in normal:
        if blob(patch_team_v41(normal, True).encode('utf-8'))!=TEAM_BASE:
            raise ValueError('team_center.py: farklı bir kaynak değişikliği mevcut.')
        return old,old
    if 'OFFICE_V40_DESCRIPTION' in normal:
        if blob(patch_team(normal, True).encode('utf-8'))!=TEAM_BASE:
            raise ValueError('team_center.py: farklı bir V40 kaynak değişikliği mevcut.')
        new=patch_team_live(normal)
    else:
        if blob(normal.encode('utf-8'))!=TEAM_BASE:
            raise ValueError('team_center.py: doğrulanmış kaynakla eşleşmiyor.')
        new=patch_team_v41(normal)
    compile(new,str(path),'exec');encoded=new.encode('utf-8')
    if b'\r\n' in old:encoded=encoded.replace(b'\n',b'\r\n')
    return old,encoded


def prepared(path, expected, transform, marker):
    old=path.read_bytes();normal=old.replace(b'\r\n',b'\n')
    if marker.encode() in normal:
        reverted=transform(normal.decode('utf-8'),reverse=True).encode('utf-8')
        if blob(reverted)!=expected:
            raise ValueError(f'{path.name}: farklı bir kaynak değişikliği mevcut.')
        return old,old
    if blob(normal)!=expected:
        raise ValueError(f'{path.name}: doğrulanmış kaynak sürümüyle eşleşmiyor. Hiçbir kaynak değiştirilmedi.')
    new=transform(normal.decode('utf-8')).encode('utf-8');compile(new,str(path),'exec')
    if b'\r\n' in old:new=new.replace(b'\n',b'\r\n')
    return old,new



# V42: explicit specialist selection is bound to every accepted plan node.
# This is a routing preference only, never an execution permission.
PIN_HELPER = '''def preferred_member(owner, identity):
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


'''


def patch_team_direct(source, reverse=False):
    return replace_exact(source,[
        ('def assign(owner, tool, instruction=', '# OFFICE_V42_PIN\n'+PIN_HELPER+'def assign(owner, tool, instruction='),
        ("'record_state':original.get('state','unknown'),", "'record_state':original.get('state','unknown'),\n            'preferred_specialist':original.get('preferred_specialist',''),"),
        ("    # Keep verified terminal/approval/pause state from the existing projection.", "    if job['state']=='planning_queued':\n        job['state']='queued' if task_queue.scheduler_active() else 'pending'\n        job['question']='Planlama sırası bekleniyor.'\n    elif job['state']=='planning_running':\n        job['state']='planning' if '__planning__' in active else 'interrupted'\n        job['question']='Planlama modeli çalışıyor.' if job['state']=='planning' else 'Planlama kesildi; otomatik tekrar yok.'\n    # Keep verified terminal/approval/pause state from the existing projection."),
    ],reverse)


def patch_goal_state(source, reverse=False):
    return replace_exact(source,[
        ("        if not isinstance(node, dict) or set(node) != {\n            'id', 'depends_on', 'capability_id', 'input', 'expected_output', 'acceptance',\n        }:",
         "        # OFFICE_V42_PIN: additive, JSON-only, included in node digest.\n        if not isinstance(node, dict) or set(node)-{'specialist'} != {\n            'id', 'depends_on', 'capability_id', 'input', 'expected_output', 'acceptance',\n        }:"),
        ("        _json_only(node['input'])\n        seen.add(node_id)",
         "        if 'specialist' in node:\n            specialist=node['specialist']\n            if (not isinstance(specialist,dict) or set(specialist)!={'id','name'}\n                    or not isinstance(specialist['id'],str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}',specialist['id'])\n                    or not isinstance(specialist['name'],str) or not specialist['name'].strip() or len(specialist['name'])>80):\n                raise ValueError('GoalState plan uzman kimliği geçersiz.')\n        _json_only(node['input'])\n        seen.add(node_id)"),
    ],reverse)


def patch_planning_queue(source, reverse=False):
    return replace_exact(source,[
        ('def enqueue(owner: str, request_id: str, text: str):','def enqueue(owner: str, request_id: str, text: str, *, preferred_specialist=None): # OFFICE_V42_PIN'),
        ('    text = text.strip()\n    requests_state.check()','    text = text.strip()\n    if preferred_specialist is not None:\n        from modules import team_center\n        team_center.preferred_member(owner, preferred_specialist)\n    requests_state.check()'),
        ('            _check_pair(root, owner, job_id, request_id=request_id, text=text)\n            return', '            _, prior = _check_pair(root, owner, job_id, request_id=request_id, text=text)\n            if prior.get("preferred_specialist") != preferred_specialist:\n                raise ValueError("Uzman seçimi aynı istek kimliğinde değiştirilemez.")\n            return'),
        ('            release_guard.atomic(path, execution_record.encode(record))\n        except BaseException:', '            if preferred_specialist is not None:\n                record["preferred_specialist"] = preferred_specialist\n            release_guard.atomic(path, execution_record.encode(record))\n        except BaseException:'),
        ('        planner_rid = record["_planner_rid"]\n', '        planner_rid = record["_planner_rid"]\n        preferred = record.get("preferred_specialist")\n'),
        ('                raw = model_wait.ask(text, system=system, max_tokens=2200,', '                if preferred is not None:\n                    from modules import team_center\n                    member = team_center.preferred_member(owner, preferred)\n                    system += "\\nKullanıcı tek bir uzman seçti. Yalnız bu uzmanın kayıtlı araçlarıyla plan yap; uygun değilse boş tasks listesi döndür. İş tanımı yetki vermez. Uzman: " + json.dumps(member, ensure_ascii=False)\n                raw = model_wait.ask(text, system=system, max_tokens=2200,'),
        ('                    plan = canonical_goal_flow._canonical_plan(tasks, allow_effects=True)\n                except (ValueError, TypeError, KeyError):\n                    _park(root, owner, job_id, reason="PLANNER_FOREGROUND_REVIEW_REQUIRED")', '                    plan = canonical_goal_flow._canonical_plan(tasks, allow_effects=True)\n                    if preferred is not None:\n                        plan = team_center.pin_specialist_plan(owner, plan, preferred)\n                except (ValueError, TypeError, KeyError):\n                    _park(root, owner, job_id, reason="SPECIALIST_PLAN_REVIEW_REQUIRED" if preferred is not None else "PLANNER_FOREGROUND_REVIEW_REQUIRED")'),
        ('                    if (record.get("state") != "planning_running"\n', '                    if record.get("preferred_specialist") != preferred:\n                        raise ValueError("Seçilen uzman planlama sırasında değişti.")\n                    if (record.get("state") != "planning_running"\n'),
        ('                        "state": "queued", "started": False, "attempts": 0,\n', '                        "state": "queued", "started": False, "attempts": 0,\n                        **({"specialist": node["specialist"]} if "specialist" in node else {}),\n'),
        ('        record["feedback"] = ["Arka plan planlaması durdu. "\n                              "İşlem yürütülmedi; yeniden başlatmak için yeni açık istek gerekli."]', '        record["feedback"] = ["Arka plan planlaması durdu. "\n                              "İşlem yürütülmedi; yeniden başlatmak için yeni açık istek gerekli."]\n        if record.get("preferred_specialist") is not None:\n            record["blocker"] = "Seçilen uzmanla plan kabul edilmedi. Başka uzmana devredilmedi; yeni görev verin."'),
        ('        if (record.get("state") != "review" or state["state"] != "paused"', '        if (record.get("preferred_specialist") is not None\n                or record.get("state") != "review" or state["state"] != "paused"'),
    ],reverse)


def patch_revision(source, reverse=False):
    return replace_exact(source,[
        ("        _unknown_replay(current, record, proposed)\n", "        # OFFICE_V42_PIN: revision cannot silently change the chosen specialist.\n        preferred=record.get('preferred_specialist')\n        if preferred is not None and any(n.get('specialist',{}).get('id')!=preferred for n in proposed['nodes']):\n            raise ValueError('Revizyon seçilen uzmanı değiştiremez.')\n        _unknown_replay(current, record, proposed)\n"),
        ("        expected = current['version']\n", "        expected = current['version']\n        preferred = record.get('preferred_specialist')\n"),
        ("                proposed['plan_version'] = current['goal_plan']['plan_version'] + 1\n", "                if preferred is not None:\n                    from modules import team_center\n                    proposed = team_center.pin_specialist_plan(owner, proposed, preferred)\n                proposed['plan_version'] = current['goal_plan']['plan_version'] + 1\n"),
    ],reverse)


def patch_compat(source, reverse=False):
    return replace_exact(source,[
        ("                        state='queued', started=False, attempts=0)\n            if ident in accepted:",
         "                        state='queued', started=False, attempts=0)\n            # OFFICE_V42_PIN: preserve the accepted attribution on projection.\n            if 'specialist' in node:\n                step['specialist'] = copy.deepcopy(node['specialist'])\n            if ident in accepted:"),
    ],reverse)


def patch_dispatch_direct(source, reverse=False):
    return replace_exact(source,[
        ('        if not isinstance(step.get("specialist"), dict):\n', '        # OFFICE_V42_PIN: take exact attribution from Core-accepted node.\n        if "specialist" in node:\n            if job.get("preferred_specialist") not in (None, node["specialist"]["id"]):\n                raise canonical_scheduler_lane.DispatchFenceError("Selected specialist does not match accepted plan.")\n            step["specialist"] = copy.deepcopy(node["specialist"])\n        elif job.get("preferred_specialist") is not None:\n            raise canonical_scheduler_lane.DispatchFenceError("Selected specialist missing from accepted plan.")\n        elif not isinstance(step.get("specialist"), dict):\n'),
    ],reverse)


def patch_dispatch_v42(source, reverse=False):
    return patch_dispatch(patch_dispatch_direct(source,True),True) if reverse else patch_dispatch_direct(patch_dispatch(source))


def patch_team_v42(source, reverse=False):
    return patch_team_v41(patch_team_direct(source,True),True) if reverse else patch_team_direct(patch_team_v41(source))


def upgrade(path, expected, transform, marker, previous):
    old=path.read_bytes();normal=old.replace(b'\r\n',b'\n').decode('utf-8')
    if marker in normal:
        return prepared(path,expected,transform,marker)
    base=normal
    for old_marker, old_transform in previous:
        if old_marker in normal:
            base=old_transform(normal,True);break
    if blob(base.encode('utf-8'))!=expected:
        raise ValueError(f'{path.name}: farklı kaynak değişikliği mevcut.')
    new=transform(base);compile(new,str(path),'exec');encoded=new.encode('utf-8')
    if b'\r\n' in old:encoded=encoded.replace(b'\n',b'\r\n')
    return old,encoded


def patch_worker(source, reverse=False):
    return replace_exact(source, [
        ("        base=Path(nxapi.FILES_DIR)/'Jarvis Görevler'\n        root=base/owner\n        # A redirected owner directory must not publish report bytes outside\n        # the developer-selected output root.\n        if base.is_symlink() or root.is_symlink():\n            raise PermissionError('Rapor dizini yönlendirmesi reddedildi.')\n        root.mkdir(parents=True,exist_ok=True)\n        if base.is_symlink() or root.is_symlink():\n            raise PermissionError('Rapor dizini değiştirildi.')",
         "        # OFFICE_V43_WORKSPACE: existing approved Writer publishes in the stored specialist's workspace.\n        from modules import agent_workspace\n        root=agent_workspace.writer_root(owner,task)"),
    ], reverse)


def patch_team_models(source, reverse=False):
    return replace_exact(source,[
        ("set(item)-{'id','name','tags','tools','enabled','description'}", "set(item)-{'id','name','tags','tools','enabled','description','model_preference'}"),
        ("        if 'enabled' in item:\n", "        # OFFICE_V44_MODEL: stored worker preference only.\n        if 'model_preference' in item:\n            from modules import agent_model\n            entry['model_preference']=agent_model.validate(item['model_preference'])\n        if 'enabled' in item:\n"),
        ("                entry['description']=old['description']\n", "                entry['description']=old['description']\n            if 'model_preference' not in entry and 'model_preference' in old:\n                entry['model_preference']=old['model_preference']\n"),
    ],reverse)


def patch_team_v44(source, reverse=False):
    return patch_team_v42(patch_team_models(source,True),True) if reverse else patch_team_models(patch_team_v42(source))


def patch_router(source, reverse=False):
    return replace_exact(source,[(
        "    with llm.owner_context(request.owner):return _plan_request(request)\n",
        "    # OFFICE_V44_MODEL: scope only worker routes; keep the original policy.\n    from modules import agent_model\n    with llm.owner_context(request.owner):return agent_model.plan(request,_plan_request)\n",
    )],reverse)


def patch_orchestrator(source, reverse=False):
    return replace_exact(source,[(
        "        output=_execute_step(runtime,job,step,identity,approval=approval)\n",
        "        # OFFICE_V44_MODEL: per-step, owner-bound context; no global model mutation.\n        from modules import agent_model\n        with agent_model.worker_scope(job.get('owner'),specialist):\n            output=_execute_step(runtime,job,step,identity,approval=approval)\n",
    )],reverse)


PHONE_BASE='6e79a6c62fc3cbd61e0f45e7e8ddd5ffeb35a943'
PHONE_PAGES_BASE='3cc7e5d948b8182df90e3761726ed153acd4c196'

PHONE_ROUTE = """                    # PHONE_V49_CAMERA: authenticated local HTTPS phone transport.
                    if self.path == "/api/live-camera":
                        if not self._ok(): return
                        from modules import phone_camera
                        if not phone_camera.secure_origin(self.client_address[0], self.headers.get('Origin'), self.headers.get('Host'), outer.https):
                            return self._json({'error':'Güvenli telefon bağlantısı gerekli.'},403)
                        try:
                            size=int(self.headers.get('Content-Length',0))
                            if not 0<size<=phone_camera.MAX_BODY:raise ValueError('boyut')
                            payload=json.loads(self._read_body(size))
                            result=phone_camera.handle(self.who,self.headers.get('X-Token',''),payload)
                        except PermissionError:
                            return self._json({'error':'Kamera paylaşımı kapalı veya başka oturuma ait.'},403)
                        except (ValueError, TypeError, OSError):
                            return self._json({'error':'Kamera isteği geçersiz.'},400)
                        return self._json(result)
"""

def patch_phone(source,reverse=False):
    return replace_exact(source,[
        ('                    if self.path == "/api/photo":\n',PHONE_ROUTE+'                    if self.path == "/api/photo":\n'),
        ('        self.clear_pairings()\n','        self.clear_pairings()\n        from modules import phone_camera\n        phone_camera.clear()\n'),
    ],reverse)


def patch_phone_pages(source,reverse=False):
    client=(HERE/'phone_camera_client.js').read_text(encoding='utf-8')
    button='<button class="ur" id="tool-photo">Fotoğraf Çek</button>'
    close='</script><script src="/mobile-install.js"></script></body></html>'
    panel='<section id="live-camera-panel" hidden><p id="live-camera-status" role="status">Kamera kapalı.</p><video id="live-camera-video" muted playsinline autoplay style="width:100%;max-height:180px;object-fit:contain"></video><button id="live-camera-stop" disabled>Kamera paylaşımını durdur</button></section>'
    return replace_exact(source,[(button,button+'<button class="ur" id="tool-live-camera">Canlı kamera paylaş</button>'),
        ('<dialog id="tools">',panel+'<dialog id="tools">'),(close,client+close)],reverse)


VOICE_BASE='b44be8bc379929ffcba1248c5fb1c35b83a2d7e3'


def patch_voice_caption(source, reverse=False):
    return replace_exact(source,[
        ('        self._audible = threading.Event()\n', '        self._audible = threading.Event()\n        self._mascot_caption = None  # MASCOT_V53_CAPTION\n'),
        ('                self._audible.set()\n', '                self._audible.set()\n                self._mascot_caption = (request.request_id, request.owner, request.text)\n'),
        ('            self._audible.clear()\n', '            self._audible.clear()\n            if self._mascot_caption is not None and self._mascot_caption[0] == receipt.request_id:\n                self._mascot_caption = None\n'),
        ('    def audible(self) -> bool:\n', '    def mascot_caption(self, owner):\n        with self._lock:\n            value = self._mascot_caption\n            if self._closed or not self._audible.is_set() or value is None or value[1] != owner:\n                return None\n            text = value[2].strip()\n            return {"id": value[0], "text": text[:360] + ("…" if len(text) > 360 else "")} if text else None\n\n    def audible(self) -> bool:\n'),
    ],reverse)


def patch_caption_surface(source, reverse=False):
    pairs=[('    if visible is not None:\n', '    # MASCOT_V53_CAPTION: use audible text from the single VoiceLane, never history.\n    if state == "speaking" and runtime.engine.flags.get("speak", True):\n        try:\n            from modules import voice_runtime\n            lane = voice_runtime.active()\n            caption = lane.mascot_caption(runtime.engine.pc_profile().slug) if lane is not None else None\n            if caption:\n                data["speech"] = caption\n        except Exception:\n            record_failure("mascot_live3d:caption")\n    if visible is not None:\n')]
    return replace_exact(source,pairs,reverse)


def patch_v53(source,reverse=False):
    return patch(patch_caption_surface(source,True),True) if reverse else patch_caption_surface(patch(source))


WINDOW_BASE='15e816b0255fc5d3fc94fcf1611c24f70d2faf93'


def patch_native_surface(source, reverse=False):
    return replace_exact(source, [
        ('        self.office = OfficeRequests(runtime, self._write, self.stopped)\n', '        self.office = OfficeRequests(runtime, self._write, self.stopped)\n        self.native_console = False  # MASCOT_V55_NATIVE\n'),
        ('    def reveal_card(self):\n', '    def reveal_native(self):\n        # Old Electron builds do not understand this command. Keep recovery available.\n        if not self.native_console or not self.active or self.stopped.is_set() or self.process.poll() is not None:\n            return False\n        try:\n            self.set_visible(True)\n            self._write(b\'{"v":1,"kind":"reveal_chat"}\\n\')\n            return not self.stopped.is_set()\n        except (OSError, ValueError):\n            return False\n\n    def reveal_card(self):\n'),
        ('        if kind == "ready":\n', '        if kind == "ready_v55":\n            self.native_console = True\n            return\n        if kind == "ready":\n'),
    ], reverse)


def patch_v55(source, reverse=False):
    return patch_v53(patch_native_surface(source, True), True) if reverse else patch_native_surface(patch_v53(source))


SILENT_CAPTION = '''class SilentCaption:
    """MASCOT_V61_REPLY: consume fresh PC assistant events, not stored history."""
    def __init__(self):
        self.context = None
        self.value = None
        self.until = 0.0
        self.seq = 0

    def poll(self, runtime, events, visible, now=None, wall=None):
        import queue
        import time
        now = time.monotonic() if now is None else now
        wall = time.time() if wall is None else wall
        owner = runtime.engine.pc_profile().slug
        enabled = bool(visible and not runtime.engine.flags.get("speak", True)
                       and not runtime.engine.flags.get("sleep"))
        context = (owner, enabled)
        if context != self.context:
            self.value = None
            self.context = context
        # Hub desktop subscription has a bounded queue. Drain only current events.
        for _ in range(512):
            try:
                msg = events.get_nowait()
            except queue.Empty:
                break
            if not isinstance(msg, dict):
                continue
            if msg.get("k") == "reconcile":
                self.value = None
                continue
            if not enabled or msg.get("user") != owner:
                continue
            if msg.get("k") == "user":
                self.value = None
                continue
            stamp = msg.get("ts")
            text = msg.get("t")
            if (msg.get("k") != "assistant" or not isinstance(text, str)
                    or not text.strip() or type(stamp) not in (int, float)
                    or not -1 <= wall - stamp <= 3):
                continue
            text = text.strip()
            self.seq += 1
            self.value = {"id": "reply-" + str(self.seq),
                          "text": text[:360] + ("…" if len(text) > 360 else "")}
            self.until = now + min(20, max(6, len(text) / 18))
        if not enabled or now >= self.until:
            self.value = None
        return self.value


'''


def patch_silent_caption(source, reverse=False):
    return replace_exact(source, [
        ('def frame(runtime, visible=None):', 'def frame(runtime, visible=None, reply=None):'),
        ('    if visible is not None:\n', '    if reply and not runtime.engine.flags.get("speak", True):\n        data["reply"] = reply\n    if visible is not None:\n'),
        ('class Surface:\n', SILENT_CAPTION + 'class Surface:\n'),
        ('        ticks = 30\n        try:\n', '        ticks = 30\n        events = None\n        captions = SilentCaption()\n        try:\n            try:\n                events = self.runtime.hub.subscribe(desktop=True)\n            except Exception:\n                record_failure("mascot_live3d:reply_subscribe")\n'),
        ('                payload = frame(self.runtime, self.visible)\n', '                reply = None\n                if events is not None:\n                    try:\n                        reply = captions.poll(self.runtime, events, self.visible and self.active)\n                    except Exception:\n                        record_failure("mascot_live3d:reply")\n                        captions.value = None\n                payload = frame(self.runtime, self.visible, reply)\n'),
        ('        finally:\n            try:\n                self.process.stdin.close()\n', '        finally:\n            if events is not None:\n                self.runtime.hub.unsubscribe(events, desktop=True)\n            try:\n                self.process.stdin.close()\n'),
    ], reverse)


def patch_v61(source, reverse=False):
    return patch_v55(patch_silent_caption(source, True), True) if reverse else patch_silent_caption(patch_v55(source))


def patch_window(source, reverse=False):
    return replace_exact(source, [
        ('def open_window(runtime, url: str) -> None:\n', "def _reveal_native(runtime):\n    # MASCOT_V55_NATIVE: normal tray/show paths use the ready Electron surface.\n    surface = getattr(runtime, '_mascot', None)\n    reveal = getattr(surface, 'reveal_native', None)\n    return bool(callable(reveal) and reveal())\n\n\ndef open_window(runtime, url: str) -> None:\n    if _reveal_native(runtime):\n        return\n"),
        ("    if runtime._win_action('show'):\n        return\n    with runtime.hub.lock:", "    if _reveal_native(runtime):\n        return\n    if runtime._win_action('show'):\n        return\n    with runtime.hub.lock:"),
    ], reverse)


SCREEN_CAPTURE_BASE='b5edc348a768f79250176b2d8a576c172e1c16c4'


def patch_screen_capture(source,reverse=False):
    return replace_exact(source,[
        ('def capture(runtime):','def capture(runtime, *, native_hidden=False):  # MASCOT_V541_CAPTURE'),
        ("        if not hidden:\n            raise ValueError('Jarvis penceresi gizlenemedi; ekran görüntüsü alınmadı.')", "        if not hidden and native_hidden is not True:\n            raise ValueError('Jarvis penceresi gizlenemedi; ekran görüntüsü alınmadı.')"),
    ],reverse)


WORLD_MAP_BASE='30a7f863d28b3b7bc8fe2d272115425c91ee141c'
def prepare_world_map(root,target):
    source=Path(root)/'webui'/'home-console-map.js'
    if not source.is_file():raise ValueError('Mevcut dünya haritası kaynağı bulunamadı.')
    data=source.read_bytes()
    if blob(data.replace(b'\r\n',b'\n'))!=WORLD_MAP_BASE and blob(data)!=WORLD_MAP_BASE:
        raise ValueError('Dünya haritası kaynağı değişmiş; uyumluluk kontrolü gerekli.')
    return target.read_bytes() if target.exists() else None,data

def install(root, *, verify_only=False):
    root=Path(root).resolve();mods=root/'modules'
    target=mods/'mascot_live3d.py';helper=mods/'mascot_office.py';team=mods/'team_center.py';brain=mods/'brain_delegate.py';dispatch=mods/'canonical_scheduler_dispatch.py'
    if not all(p.is_file() for p in (root/'web.py',root/'web_tasks.py',target,team,brain,dispatch)):
        raise ValueError('Gerçek Jarvis-v2 kaynak klasörünü seç; maskot deneme klasörünü değil.')
    helper_data=(HERE/'mascot_office.py').read_bytes();compile(helper_data,str(helper),'exec')
    helper_old=helper.read_bytes() if helper.exists() else None
    if helper_old is not None and helper_old!=helper_data and hashlib.sha256(helper_old.replace(b'\r\n',b'\n')).hexdigest() not in ('8cbf727cb4dc5e23c911ee4696a35f36e7abc74b5bc7acb628c03469ae7ba33f',V39_HELPER,V41_HELPER,V42_HELPER,'67e3259c492d406cced3a7ee2b4c8f8c692781f26c0d8037adacafc32302407a', '07b12bfd842c641087ec4251d1d90f8b415d0151f983692542df0468a4a503fb', 'da76861bc998d4e16d31f82354b8e18000116fab824241681312edf990601249','4e04e83d561041eedd82bacdcb9cbeba617993a4f8bbc6d3e75090f74ab88076','098c65da9a4424d807cb1273944c65d1e81afc363d26da66595cbf20dbf14aea', 'c6a55ad4047ddb23a6f93d3e96d56980247bb18937db0fd4073c58498f8cb6b3','4087d314e385e1fd9e5d9b2a4e1aa79c665f430952f2fb6a581332c3a187df5b'):
        raise ValueError('Farklı bir ofis köprüsü mevcut; üzerine yazılmadı.')
    # Reuse the existing map renderer, not a new geographic data source.
    world_target=HERE.parent/'world-map.js'
    world_old,world_data=prepare_world_map(root,world_target)
    # All validation and compilation must succeed before any source mutation.
    changes=[]
    if world_old!=world_data:changes.append((world_target,world_old,world_data))
    for path,expected,transform,marker in ((brain,BRAIN_BASE,patch_brain,'OFFICE_V40_DESCRIPTION'),(mods/'voice_runtime.py',VOICE_BASE,patch_voice_caption,'MASCOT_V53_CAPTION'),(mods/'screen_capture.py',SCREEN_CAPTURE_BASE,patch_screen_capture,'MASCOT_V541_CAPTURE')):
        old,new=prepared(path,expected,transform,marker)
        if old!=new:changes.append((path,old,new))
    for path,expected,transform,marker,previous in (
        (target,BASE,patch_v61,'MASCOT_V61_REPLY',[('MASCOT_V55_NATIVE',patch_v55),('MASCOT_V53_CAPTION',patch_v53),(MARK,patch)]),
        (mods/'web_window.py',WINDOW_BASE,patch_window,'MASCOT_V55_NATIVE',[]),
        (team,TEAM_BASE,patch_team_v44,'OFFICE_V44_MODEL', [('OFFICE_V42_PIN',patch_team_v42),('OFFICE_V41_CANONICAL_VIEW',patch_team_v41),('OFFICE_V40_DESCRIPTION',patch_team)]),
        (dispatch,DISPATCH_BASE,patch_dispatch_v42,'OFFICE_V42_PIN',[('OFFICE_V41_SPECIALIST',patch_dispatch)]),
        (mods/'goal_state.py',STATE_BASE,patch_goal_state,'OFFICE_V42_PIN',[]),
        (mods/'canonical_planning_queue.py',QUEUE_BASE,patch_planning_queue,'OFFICE_V42_PIN',[]),
        (mods/'canonical_plan_revision.py',REVISION_BASE,patch_revision,'OFFICE_V42_PIN',[]),
        (mods/'goal_state_compat.py',COMPAT_BASE,patch_compat,'OFFICE_V42_PIN',[]),
    ):
        old,new=upgrade(path,expected,transform,marker,previous)
        if old!=new:changes.append((path,old,new))
    for name,expected,transform in (('smart_router.py',ROUTER_BASE,patch_router),('specialist_orchestrator.py',ORCHESTRATOR_BASE,patch_orchestrator)):
        path=mods/name
        old,new=prepared(path,expected,transform,'OFFICE_V44_MODEL')
        if old!=new:changes.append((path,old,new))
    model_path=mods/'agent_model.py'
    model_data=(HERE/'agent_model.py').read_bytes();compile(model_data,str(model_path),'exec')
    if model_path.exists():
        if model_path.read_bytes().replace(b'\r\n',b'\n')!=model_data.replace(b'\r\n',b'\n'):
            raise ValueError('Farklı uzman model modülü mevcut; üzerine yazılmadı.')
    else:changes.insert(0,(model_path,None,model_data))
    worker=mods/'task_workers.py'
    old,new=prepared(worker,WORKER_BASE,patch_worker,'OFFICE_V43_WORKSPACE')
    if old!=new:changes.append((worker,old,new))
    workspace=mods/'agent_workspace.py'
    workspace_data=(HERE/'agent_workspace.py').read_bytes();compile(workspace_data,str(workspace),'exec')
    workspace_old=workspace.read_bytes() if workspace.exists() else None
    if workspace_old is not None and workspace_old.replace(b'\r\n',b'\n')!=workspace_data.replace(b'\r\n',b'\n'):
        raise ValueError('Farklı bir çalışma alanı modülü mevcut; üzerine yazılmadı.')
    if workspace_old is None:changes.insert(0,(workspace,None,workspace_data))
    if helper_old!=helper_data:changes.insert(0,(helper,helper_old,helper_data))
    settings_path=mods/'mascot_settings.py'
    settings_data=(HERE/'mascot_settings.py').read_bytes();compile(settings_data,str(settings_path),'exec')
    settings_old=settings_path.read_bytes() if settings_path.exists() else None
    if settings_old is not None and settings_old.replace(b'\r\n',b'\n')!=settings_data.replace(b'\r\n',b'\n') and hashlib.sha256(settings_old.replace(b'\r\n',b'\n')).hexdigest() not in ('6ee392dc64b4cf5e532e3084e281efb295752568d09d7303e02c6b0c4b182532','70e1f5b96fef8add0a0497f5fac99b0e2ca3b80b586dda3022e90355c87d72d8','547f40e0d078f38d97267baf0d4ee5af77af40a3dbb773a2b8628950ee9a10a0','6079b3989ad265f89521e0871288f26edb44129ac1ad2840ff92bc5ed8ce6bf4', 'aac81d99f84cabc2d731e6f17029eba69df2daa8d923918a41cfd8b4820082d1', '0d43cb85ff981a80f74df6d9e2ed90b03cb3f1817a23ff0232153ffead75c026','a3065fe2a1be74b1a676a93cb1e9f3450682bd4c2da17c334bfeb5029b89f165'):
        raise ValueError('Farklı ayar köprüsü mevcut; üzerine yazılmadı.')
    if settings_old!=settings_data:changes.insert(0,(settings_path,settings_old,settings_data))
    for name,expected,transform in (('phone.py',PHONE_BASE,patch_phone),('phone_pages.py',PHONE_PAGES_BASE,patch_phone_pages)):
        path=mods/name
        old,new=prepared(path,expected,transform,'PHONE_V49_CAMERA')
        if old!=new:changes.append((path,old,new))
    camera_path=mods/'phone_camera.py'
    camera_data=(HERE/'phone_camera.py').read_bytes();compile(camera_data,str(camera_path),'exec')
    camera_old=camera_path.read_bytes() if camera_path.exists() else None
    if camera_old is not None and camera_old.replace(b'\r\n',b'\n')!=camera_data.replace(b'\r\n',b'\n'):
        raise ValueError('Farklı telefon kamera bağlantısı mevcut; üzerine yazılmadı.')
    if camera_old is None:changes.insert(0,(camera_path,None,camera_data))
    if verify_only:
        if changes:
            raise ValueError('Kurulum eksik veya eski: '+', '.join(path.name for path,_,_ in changes))
        print('Kaynak yamalari ve kopruler dogrulandi.')
        return
    committed=[]
    try:
        for path,old,new in changes:
            atomic(path,new);committed.append((path,old))
    except Exception:
        for path,old in reversed(committed):
            if old is None:path.unlink(missing_ok=True)
            else:atomic(path,old)
        raise
    print('V63 mevcut JARVIS kaynak köprüsü hazır:',root)

if __name__=='__main__':
    try:
        if len(sys.argv)>1:root=sys.argv[1]
        else:
            from tkinter import Tk,filedialog
            win=Tk();win.withdraw();root=filedialog.askdirectory(title='Gerçek Jarvis-v2 kaynak klasörünü seç');win.destroy()
            if not root:raise ValueError('Kurulum iptal edildi.')
        install(root)
    except Exception as exc:
        print('KURULUM YAPILMADI:',exc);sys.exit(1)
