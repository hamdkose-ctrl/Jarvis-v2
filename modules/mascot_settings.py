"""Compact settings UI: explicit operations over existing JARVIS bridge, not a new settings store."""
from contextlib import contextmanager
from datetime import date
from urllib.parse import urlsplit

@contextmanager
def _pinned(runtime, profile):
    context=getattr(runtime,'_bridge_profile',None)
    token=context.set(profile) if context is not None else None
    try:yield
    finally:
        if context is not None:context.reset(token)

UI_KEYS={'nx_theme':('dark','light','system'),'autostart':bool,'tray':bool,'nx_notify':bool,'proactive_suggestions':bool,'mascot_window':bool,'voice_turn_reopen':bool,'learn_from_chat':bool,'ai_mode':('auto','ollama'),'voice_engine':('edge','windows','piper')}
VOICE_KEYS={'input_device':str,'voice_mic_during_model_wait':bool,'voice_announce_results':bool,'wake_beep':bool,'wake_sensitivity':(1,2,3,4,5),'local_stt_enabled':bool,'local_stt_model':('small','base'),'local_stt_beam':(1,2,3,4,5),'stt_words':str,'stt_fixes':str,'assistant_name':str}
CUSTOM_FIELDS={'id','name','protocol','base_url','model','role','billing','enabled','paid_enabled','free_pool','daily_cost_microusd','max_call_cost_microusd','data_scopes','daily_requests','max_output_tokens','workspace','quota_group'}

def _valid(value,rule):
    if rule is bool:return type(value) is bool
    if rule is str:return isinstance(value,str) and len(value)<=1000
    return type(value) in (str,int) and value in rule

def pick(raw,fields):
    return {k:raw[k] for k in fields if k in raw} if isinstance(raw,dict) else {}

def _text(v,limit=4096):
    if not isinstance(v,str) or len(v)>limit or '\x00' in v:raise ValueError('Metin alanı geçersiz.')
    return v

def _args(params,*names):
    if not isinstance(params,dict) or set(params)!=set(names):raise ValueError('İşlem alanları geçersiz.')
    return [params[n] for n in names]

def _confirmed(v):
    if v is not True:raise ValueError('Bu işlem için açık onay gerekli.')

# Existing profile and conversation owners remain the only storage authorities.
MEMORY_GROUPS={'facts','pending_facts','rules','goals'}

def _memory_rows(profile,key):
    rows=profile.data.get(key,[])
    return rows if isinstance(rows,list) else []

def _memory_view(profile):
    return {key:[{'index':i,'text':v} for i,v in enumerate(_memory_rows(profile,key))
                 if isinstance(v,str) and len(v)<=1000][:50] for key in sorted(MEMORY_GROUPS)}

def _personal_operation(runtime,bridge,profile,op,params):
    if op=='memory_add':
        key,text=_args(params,'key','text');text=_text(text,500).strip()
        if not text or key not in ('facts','rules','goals'):raise ValueError('Bilgi türü veya metin geçersiz.')
        if key=='facts':return bridge.fact_add(text)
        if key=='goals':return bridge.goal_add(text)
        return {'ok':True,'message':bridge.rule_add(text)}
    if op in ('memory_delete','memory_edit','memory_approve','memory_reject'):
        fields=('key','index','expected','text') if op=='memory_edit' else ('key','index','expected','confirmed')
        key,idx,expected,extra=_args(params,*fields)
        if not isinstance(key,str) or key not in MEMORY_GROUPS or type(idx) is not int or idx<0:raise ValueError('Geçersiz kayıt.')
        _text(expected,1000)
        rows=_memory_rows(profile,key)
        if idx>=len(rows) or rows[idx]!=expected:raise ValueError('Liste değişti; yenile ve tekrar seç.')
        if op=='memory_edit':
            if key!='facts':raise ValueError('Yalnız onaylı bilgi düzenlenebilir.')
            text=_text(extra,500).strip()
            if not text:raise ValueError('Bilgi boş olamaz.')
            return bridge.fact_update(idx,expected,text)
        _confirmed(extra)
        if op=='memory_approve' and key=='pending_facts':return bridge.pending_approve(idx)>0
        if op=='memory_reject' and key=='pending_facts':return bridge.pending_reject(idx)>0
        if op=='memory_delete':
            if key=='facts':return bridge.fact_delete(idx)
            if key=='goals':return bridge.goal_delete(idx)
            if key=='rules':return bridge.rule_delete(idx)
        raise ValueError('Kayıt işlemi geçersiz.')
    if op in ('persona_set','persona_reset'):
        from modules import persona_contract
        key,value=_args(params,'key','value')
        if not isinstance(key,str) or key not in persona_contract.PREFERENCES:raise ValueError('Tercih geçersiz.')
        if op=='persona_set':
            if not isinstance(value,str) or value not in ('',*persona_contract.PREFERENCES[key]):raise ValueError('Tercih değeri geçersiz.')
            return bridge.pref_set(key,value)
        if value not in ('explicit','learned'):raise ValueError('Tercih kapsamı geçersiz.')
        return bridge.presentation_reset(key,value)
    if op=='conversation_clear':
        confirmed,=_args(params,'confirmed');_confirmed(confirmed)
        return bridge.history_clear()
    if op=='conversation_delete':
        day,confirmed=_args(params,'day','confirmed');_confirmed(confirmed)
        if not isinstance(day,str) or date.fromisoformat(day).isoformat()!=day:raise ValueError('Tarih geçersiz.')
        return bridge.history_delete_conversation(day)
    if op in ('profile_switch','profile_new','profile_rename','profile_delete'):
        from modules.personalization import list_users,slugify
        fields=('name','new','confirmed') if op=='profile_rename' else ('name','confirmed')
        values=_args(params,*fields);_confirmed(values[-1]);name=_text(values[0],60).strip()
        def valid_name(v):
            if not v or not all(c.isalnum() or c in ' -_' for c in v) or not slugify(v):raise ValueError('Kullanıcı adı geçersiz.')
            return v
        valid_name(name);users=list_users();match=next((u for u in users if slugify(u)==slugify(name)),None)
        if op=='profile_new':
            if match:raise ValueError('Kullanıcı zaten var.')
            bridge.user_new(name)
        else:
            if not match:raise ValueError('Kullanıcı bulunamadı.')
            if op=='profile_switch':bridge.user_switch(match)
            elif op=='profile_delete':
                if slugify(match)==profile.slug:raise ValueError('Etkin kullanıcıyı önce değiştir.')
                bridge.user_delete(match)
            else:
                new=valid_name(_text(values[1],60).strip())
                if any(slugify(u)==slugify(new) for u in users):raise ValueError('Bu ad zaten kullanılıyor.')
                bridge.user_rename(match,new)
        return {'ok':True,'message':'İstek mevcut JARVIS kullanıcı akışına iletildi; sonucu motor bildiriminden kontrol et.'}
    if op=='screen_region':
        confirmed,=_args(params,'confirmed');_confirmed(confirmed)
        result=bridge.screen_capture()
        if result.get('cancelled'):return {'ok':False,'message':'Ekran seçimi iptal edildi.'}
        if not result.get('path'):return {'ok':False,'message':'Ekran görüntüsü kaydedilemedi.'}
        return {'ok':True,'message':'Ekran görüntüsü Dosyalar bölümüne kaydedildi: '+str(result.get('name',''))[:150]}
    raise ValueError('Bilinmeyen kişisel işlem.')

PERSONAL_OPS={'persona_set','persona_reset','memory_add','memory_delete','memory_edit','memory_approve','memory_reject','conversation_clear','conversation_delete','profile_switch','profile_new','profile_rename','profile_delete','screen_region'}

def _operation(runtime,bridge,owner,op,params):
    # No arbitrary method lookup from renderer. Existing service validates schema, permissions and budgets.
    if op=='provider_save':
        provider,key=_args(params,'provider','key');_text(key)
        if provider not in ('gemini','groq'):raise ValueError('Sağlayıcı geçersiz.')
        return bridge.router_ready_key_save(provider,key,owner)
    if op=='provider_check':
        provider,confirmed=_args(params,'provider','confirmed');_confirmed(confirmed)
        if provider not in ('gemini','groq','cloudflare'):raise ValueError('Sağlayıcı geçersiz.')
        return bridge.router_ready_check(provider,owner)
    if op=='gemini_scopes':
        scopes,=_args(params,'scopes')
        if not isinstance(scopes,list) or any(v not in ('conversation','selected_content') for v in scopes):raise ValueError('Veri kapsamı geçersiz.')
        return bridge.smart_router_save(scopes,owner)
    if op=='cloudflare_save':
        account,key=_args(params,'account','key');return bridge.router_cloudflare_save(_text(account,32),_text(key),False,owner)
    if op=='local_save':
        backend,url,model=_args(params,'backend','url','model')
        if backend not in ('ollama','lmstudio','llamacpp'):raise ValueError('Yerel motor geçersiz.')
        return bridge.local_backend_set(backend,_text(url,500),_text(model,150))
    if op=='custom_save':
        record,key=_args(params,'record','key')
        if not isinstance(record,dict) or set(record)-CUSTOM_FIELDS:raise ValueError('Özel bağlantı alanı geçersiz.')
        return bridge.router_connection_save(record,_text(key),owner)
    if op in ('custom_test','custom_vision','custom_remove','custom_models'):
        ident,confirmed=_args(params,'id','confirmed');_text(ident,32);_confirmed(confirmed)
        if op=='custom_test':return bridge.router_connection_test(ident,True,owner)
        if op=='custom_vision':return bridge.router_connection_vision_test(ident,True,owner)
        if op=='custom_models':return bridge.router_connection_models(ident,owner)
        return bridge.router_connection_delete(ident,owner)
    if op=='google_upload':
        raw,=_args(params,'text');return bridge.google_upload(_text(raw,90000))
    if op=='google_step':
        step,=_args(params,'step');return bridge.google_setup_open(_text(step,60))
    if op=='handoff_place':
        place,=_args(params,'place')
        if place not in ('ev','is'):raise ValueError('Bilgisayar konumu geçersiz.')
        return bridge.handoff_place(place)
    if op=='youtube_save':
        key,confirmed=_args(params,'key','confirmed');_confirmed(confirmed);return bridge.study_set_youtube_key(_text(key))
    if op=='github_key':
        key,confirmed=_args(params,'key','confirmed');_confirmed(confirmed);return bridge.update_token_save(_text(key))
    if op=='local_caps':
        confirmed,=_args(params,'confirmed');_confirmed(confirmed);return bridge.router_local_capabilities(owner)
    if op=='google_production':
        confirmed,=_args(params,'confirmed');_confirmed(confirmed);return bridge.google_oauth_production(True)
    if op=='google_console':
        _args(params);return bridge.google_oauth_console()
    if op=='cloudflare_remove':
        confirmed,=_args(params,'confirmed');_confirmed(confirmed);return bridge.router_cloudflare_save('','',True,owner)
    if op=='local_stt_prepare':
        model,confirmed=_args(params,'model','confirmed');_confirmed(confirmed)
        if model not in ('small','base'):raise ValueError('Ses modeli geçersiz.')
        return bridge.local_stt_prepare(model)
    if op=='learning_report':
        _args(params);return bridge.learning_report(True)
    # Explicit actions only. No general RPC forwarding.
    actions={'google_connect':bridge.google_connect,'google_reset':bridge.google_reset,'handoff_connect':bridge.handoff_connect,'github_verify':bridge.github_verify,'github_publish':bridge.github_publish,'github_pull':bridge.github_pull,'github_backup_pull':bridge.github_backup_pull,'dependency_lock':bridge.dependency_lock_create,'update_now':bridge.update_now,'scan':bridge.scan,'restart':bridge.restart}
    if op not in actions:raise ValueError('Bilinmeyen ayar işlemi.')
    confirmed,=_args(params,'confirmed');_confirmed(confirmed);return actions[op]()


# Reuse the existing phone server; pairing credentials only leave on explicit request.
def _phone_view(raw, profile, pairing=False):
    if not isinstance(raw,dict) or raw.get('user')!=profile.name:
        raise ValueError('Telefon profili doğrulanamadı; yenile.')
    out=pick(raw,('running','connected','scope','auto','port','qr_ttl','token_len','token_legacy'))
    out['tailscale']=pick(raw.get('tailscale'),('installed','state','name','ip'))
    out['https']=pick(raw.get('https'),('active',))
    out['ntfy_on']=bool(getattr(profile,'data',{}).get('prefs',{}).get('ntfy_topic'))
    out['has_error']=bool(raw.get('error') or raw.get('last_error'))
    # Report actual prerequisites, not a claim of a working phone or Android install.
    out['web_ready']=bool(raw.get('running') and any(_qr(x.get('qr')) for x in raw.get('urls',[]) if isinstance(x,dict)))
    out['camera_ready']=bool(raw.get('running') and raw.get('scope')=='secure' and raw.get('https',{}).get('active'))
    if out['has_error']:
        out['problem']='https_required' if raw.get('scope')=='secure' and not out['https'].get('active') else ('tailscale_required' if raw.get('scope')=='tailscale' and out['tailscale'].get('state')!='running' else 'service_error')
    if pairing:
        out['pairings']=[]
        for x in raw.get('urls',[])[:3]:
            if not isinstance(x,dict):continue
            row={'label':str(x.get('label',''))[:120],'qr':_qr(x.get('qr'))}
            url=_pairing_url(x.get('url'))
            if url:row['url']=url
            out['pairings'].append(row)
    return out

def _pairing_url(value):
    # Only the existing server's one-use pairing address, not a long-lived token.
    import re
    if not isinstance(value,str) or len(value)>500:return None
    try:
        u=urlsplit(value)
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.query or u.path not in ('','/') or not re.fullmatch(r'p=[A-Za-z0-9_-]{32}',u.fragment):return None
        return value
    except ValueError:return None

def _qr(matrix):
    if not isinstance(matrix,list) or not 21<=len(matrix)<=177:return None
    n=len(matrix)
    if any(not isinstance(row,list) or len(row)!=n or any(type(v) is not bool for v in row) for row in matrix):return None
    return matrix

def _phone_operation(bridge,profile,op,params):
    if op=='ntfy':
        action,confirmed=_args(params,'which','confirmed');_confirmed(confirmed)
        if action not in ('on','show','test','off'):raise ValueError('Geçersiz bildirim işlemi.')
        r=bridge.ntfy(action)
        if not isinstance(r,dict):raise ValueError('Bildirim durumu okunamadı.')
        result={'ntfy_on':bool(r.get('on')),'ntfy_message':str(r.get('msg',''))[:250]}
        if action in ('on','show') and isinstance(r.get('topic'),str):result['ntfy_topic']=r['topic'][:200]
        return result
    if op=='pair':
        _args(params);return _phone_view(bridge.phone_info(profile.name,refresh=True),profile,True)
    if op=='android':
        confirmed,=_args(params,'confirmed');_confirmed(confirmed)
        r=bridge.phone_app_qr(profile.name)
        qr=_qr(r.get('qr')) if isinstance(r,dict) and r.get('ok') is True else None
        # Use a closed error vocabulary; never forward provisioning secrets or arbitrary exceptions.
        msg=str(r.get('msg','')) if isinstance(r,dict) else ''
        problem=None if qr else ('gemini_required' if 'Gemini anahtarı yok' in msg else 'https_required' if 'Tailscale HTTPS' in msg else 'qr_dependency' if 'segno' in msg else 'service_error')
        return {'android_qr':qr,'ttl':90,'has_error':not bool(qr),'problem':problem,
                'phone_state':_phone_view(bridge.phone_info(profile.name),profile)}
    if op=='camera_preview':
        _args(params)
        from modules import phone_camera
        if not bridge._runtime.phone.running:return {'active':False,'image':None}
        return phone_camera.preview(profile.slug)
    if op=='camera_status':
        device,=_args(params,'device');device=_text(device,200).strip()
        if not device:raise ValueError('Cihaz kimliği gerekli.')
        status=bridge.camera_status(device);obs=bridge.camera_observation(device,3.0)
        return {'camera':pick(status,('device_id','local_enabled','stopped_locally','viewers','has_frame')),
                'fresh':pick(obs,('transport','width','height','received_at')) if obs else None}
    if op in ('toggle','https','auto'):
        on,confirmed=_args(params,'on','confirmed');_confirmed(confirmed)
        if type(on) is not bool:raise ValueError('Geçersiz seçim.')
        if op=='toggle':r=bridge.phone_toggle(on)
        elif op=='https':r=bridge.tailscale_https(on)
        else:r=bridge.phone_set({'auto':on})
    elif op=='scope':
        scope,confirmed=_args(params,'scope','confirmed');_confirmed(confirmed)
        if scope not in ('secure','tailscale','both'):raise ValueError('Geçersiz erişim kapsamı.')
        r=bridge.phone_set({'scope':scope})
    elif op=='reset':
        confirmed,=_args(params,'confirmed');_confirmed(confirmed);r=bridge.phone_token_reset()
        from modules import phone_camera
        phone_camera.clear()
    elif op=='tailscale':
        action,=_args(params,'which')
        if action not in ('open','download'):raise ValueError('Geçersiz Tailscale işlemi.')
        r=bridge.tailscale_action(action)
    else:raise ValueError('Geçersiz telefon işlemi.')
    return _phone_view(r,profile)


def perform(runtime,args):
    from modules import llm
    p=runtime._p();owner=p.slug;bridge=runtime.bridge
    if not isinstance(args,dict):raise ValueError('Geçersiz ayar isteği.')
    action=args.get('action');section=args.get('section')
    with llm.owner_context(owner),_pinned(runtime,p):
        if action=='read' and set(args)=={'action','section'}:
            result={'owner':owner,'name':p.name}
            if section=='phone':
                try:result.update(_phone_view(bridge.phone_info(p.name),p))
                except (ValueError,PermissionError) as exc:raise ValueError('Telefon durumu okunamadı; JARVIS kayıtlarını kontrol et.') from exc
            elif section=='general':
                result['values']=pick(bridge.nx_settings(),UI_KEYS)
                if hasattr(p,'data'):
                    result['values'] = {**result['values'], 'city': p.data.get('prefs',{}).get('city','')}
            elif section=='voice':
                raw=bridge.settings();result['values']=pick(raw,VOICE_KEYS);result['devices']=[d['name'] for d in bridge.input_devices() if isinstance(d.get('name'),str)];v=bridge.voice_options();result['voices']=[pick(x,('key','name')) for x in v.get('voices',[])];result['voice']=v.get('voice');result['engine']=v.get('engine');result['engines']=[pick(x,('key','name','info')) for x in v.get('engines',[])];result['values']['voice_turn_reopen']=bridge.nx_settings().get('voice_turn_reopen')
            elif section=='models':
                r=bridge.router_ready_status();result['values']={'ai_mode':llm.provider()};result['providers']={k:pick(v,('configured','model','message','state')) for k,v in r.get('ready_connections',{}).items() if k in ('gemini','groq','cloudflare')};result['last_reply']=pick(r.get('last_reply'),('provider','model')) or None;result['scopes']=r.get('gemini_scopes',[]);result['custom']=[pick(x,CUSTOM_FIELDS|{'has_key'}) for x in r.get('custom_connections',[])];result['local']=pick(llm.provider_configuration(),('backend','url','model')) if hasattr(llm,'provider_configuration') else {}
            elif section=='personal':
                raw=bridge.nx_settings();result['values']={'learn_from_chat':raw.get('learn_from_chat')};result['assistant_name']=bridge.settings().get('assistant_name')
                if hasattr(p,'data'):
                    result['values']['verbosity']=p.data.get('prefs',{}).get('verbosity','orta')
                    result['preferences']=[pick(x,('key','label','options','selected','effective','source_label','has_learned')) for x in bridge.presentation_preferences().get('controls',[]) if isinstance(x,dict)]
                    result['memory']=_memory_view(p)
                    result['memory_counts']={key:len(_memory_rows(p,key)) for key in MEMORY_GROUPS}
                    from modules.personalization import list_users
                    result['users']=list_users()[:100]
                    result['history']=[{'day':str(x.get('ts',''))[:10],'role':str(x.get('role',''))[:20],'text':str(x.get('text',''))[:500]} for x in bridge.history('',30) if isinstance(x,dict)]
            elif section=='connections':
                r=bridge.google_setup_status();result['google']=pick(r,('cred','token','production','cred_msg','packages','next'));result['google']['steps']=[pick(x,('id','title','text')) for x in r.get('steps',[])];result['handoff']=pick(bridge.handoff_status(),('place','chosen','ready'))
            elif section=='system':
                result['privacy']=pick(bridge.privacy_get(),('mode','modes','redact','approve','public_read','key_protected'));result['github']=pick(bridge.update_status(),('sha','token','msg','sync_state','sync_msg','applied'));result['dependencies']=pick(bridge.dependency_lock_status(),('exists','count'))
            else:raise ValueError('Bilinmeyen bölüm.')
        elif action=='phone_run' and set(args)=={'action','owner','op','params'} and args['owner']==owner:
            try:result={'owner':owner,'name':p.name,**_phone_operation(bridge,p,args['op'],args['params'])}
            except (ValueError,PermissionError) as exc:raise ValueError('Telefon işlemi reddedildi veya tamamlanamadı; ayarları kontrol et.') from exc
        elif action=='set' and set(args)=={'action','owner','group','key','value'}:
            if args['owner']!=owner or runtime._p().slug!=owner:raise ValueError('Kullanıcı değişti; yenile.')
            group,key,value=args['group'],args['key'],args['value']
            if group=='ui' and key in UI_KEYS and _valid(value,UI_KEYS[key]):
                if key=='voice_engine' and value not in [x['key'] for x in bridge.voice_options().get('engines',[])]:raise ValueError('Ses motoru hazır değil.')
                bridge.nx_set(key,value)
            elif group=='voice' and key in VOICE_KEYS and _valid(value,VOICE_KEYS[key]):
                if key=='input_device' and value and value not in [d['name'] for d in bridge.input_devices()]:raise ValueError('Mikrofon bulunamadı.')
                if key=='assistant_name' and (not value.strip() or len(value)>20):raise ValueError('Ad 1–20 karakter olmalı.')
                bridge.settings_save({key:value})
            elif group=='voice_choice' and key=='voice' and isinstance(value,str) and value in [x['key'] for x in bridge.voice_options().get('voices',[])]:
                if not bridge.voice_set(value):raise ValueError('Ses seçilemedi.')
            elif group=='pref' and ((key=='city' and isinstance(value,str) and len(value)<=100) or (key=='verbosity' and value in ('kısa','orta','uzun'))):
                if not bridge.pref_set(key,value):raise ValueError('Tercih kaydedilemedi.')
            elif group=='privacy' and ((key=='mode' and value in ('normal','yerel','gizli')) or (key in ('redact','approve','public_read') and type(value) is bool)):
                bridge.privacy_set({key:value})
            else:raise ValueError('Bu ayar burada değiştirilemez.')
            result={'owner':owner,'message':'Ayar kaydedildi.'}
        elif action=='run' and set(args)=={'action','owner','op','params'} and args['owner']==owner:
            try:
                if args['op'] in PERSONAL_OPS:
                    if args['op'].startswith('memory_'):
                        from modules.personalization import _LOCK
                        with _LOCK:r=_personal_operation(runtime,bridge,p,args['op'],args['params'])
                    else:r=_personal_operation(runtime,bridge,p,args['op'],args['params'])
                else:r=_operation(runtime,bridge,owner,args['op'],args['params'])
            except (ValueError,PermissionError) as exc:
                # Do not echo credentials/URLs from provider errors to renderer.
                if args['op'] in PERSONAL_OPS and isinstance(exc,ValueError):raise ValueError(str(exc)[:300]) from exc
                raise ValueError('İşlem reddedildi veya bağlantı başarısız. Ayrıntıyı mevcut JARVIS kayıtlarından incele.') from exc
            result={'owner':owner,'success':bool(r.get('ok',True)) if isinstance(r,dict) else r is not False,'message':'İşlem tamamlanamadı.' if r is False else 'İşlem tamamlandı.'}
            if args['op'] in PERSONAL_OPS and isinstance(r,dict) and isinstance(r.get('message'),str):result['message']=r['message'][:500]
            elif args['op']=='scan' and isinstance(r,list):result['items']=[pick(x,('name','ok','warn','detail','fix')) for x in r[:100]]
            elif args['op']=='learning_report' and isinstance(r,dict):
                from modules import privacy
                result['report']=privacy.redact(str(r.get('text','')),force=True)[:60000]
                result['ts']=str(r.get('ts',''))[:80]
            elif args['op']=='custom_models' and isinstance(r,dict):result['models']=[x if isinstance(x,str) else pick(x,('id','name')) for x in r.get('models',[])[:200]]
            elif isinstance(r,dict) and r.get('ok') is False:result['message']='İşlem tamamlanamadı; bağlantı veya yapılandırmayı kontrol et.'
            elif args['op'] in ('update_now','github_verify','local_caps','google_production') and isinstance(r,dict) and isinstance(r.get('msg'),str):
                from modules import privacy
                result['message']=privacy.redact(r['msg'],force=True)[:1000]
        elif action=='folder' and set(args)=={'action','owner','which'} and args['owner']==owner and args['which'] in ('data','log'):
            if not bridge.open_folder(args['which']):raise ValueError('Klasör açılamadı.')
            result={'owner':owner,'message':'Klasör açma isteği uygulandı.'}
        else:raise ValueError('Geçersiz ayar isteği.')
    if runtime._p().slug!=owner:raise ValueError('Kullanıcı değişti; yenile.')
    return result
