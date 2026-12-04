"""Document, folder and photo actions, isolated from the engine loop."""
from __future__ import annotations
from modules.diagnostics import record_failure as _record_failure

import re

# A quoted file path is evidence of a selected UI target, not permission to
# interpret arbitrary language as an effect. These are closed, whole-command
# action labels of the existing file panel. Questions and paraphrases belong to
# model-proposed files.read, not a second lexical effect chooser.
_EXPLICIT_UI_FILE_ACTION = re.compile(
    r"(?:"
    r"(?:yerel\s+)?ocr(?:\s+ile)?\s+(?:oku|metni\s+çıkar)"
    r"|(?:dosyasını\s+)?(?:özetle|özet|incele|analiz(?:\s+et)?)"
    r"|(?:dosyasını\s+)?metni\s+çıkar"
    r"|(?:dosyasını\s+)?(?:görselleştir|zaman\s+çizelgesi\s+olarak\s+görselleştir)"
    r"|(?:(?:iki|bu)\s+)?(?:şartnameyi|dosyayı|belgeyi|dosyaları|belgeleri)\s+karşılaştır"
    r"|(?:tablo\s+(?:yap|oluştur|hazırla)|önemli\s+yerleri\s+tablo\s+yap)"
    r"|(?:dosyasını\s+)?(?:türkçeye|ingilizceye|almancaya|fransızcaya|ispanyolcaya|arapçaya|rusçaya)\s+çevir"
    r"|(?:dosyasını\s+)?(?:excel(?:'e)?|word(?:'e)?|pdf(?:'e)?)\s+dönüştür"
    r"|(?:telefonuma|telefona)\s+(?:gönder|yolla)"
    r")[.!]*",
    re.I,
)


def explicit_ui_file_command(command: str, file_pattern) -> bool:
    """Closed selected-path UI protocol; never infer intent from a substring."""
    if not isinstance(command, str) or len(command) > 4400:
        return False
    match = file_pattern.fullmatch(command.strip()) if hasattr(file_pattern, "fullmatch") else None
    if match is None:
        return False
    action = match.group(2).strip()
    return bool(action and len(action) <= 100 and _EXPLICIT_UI_FILE_ACTION.fullmatch(action))

_WORKBENCH_LABELS = {'table':'Önemli yerleri tablo yap','merge':'Tabloları birleştir','dedupe':'Tekrar eden satırları temizle','group_sum':'Sütunlara göre grupla ve topla','join_columns':'Sütunları birleştir','ask':'Belgeye soru sor'}


def file_selection(operation, raw_paths, options=None):
    """Validate a deliberately chosen UI operation and its exact file targets."""
    from modules import nxapi
    if operation=='watcher':
        from modules import watcher
        if raw_paths!=[] or not watcher.valid_proposal(options):
            raise ValueError('Klasör izleme isteği geçersiz.')
        return {'operation':'watcher','paths':[],'options':dict(options)}
    if not isinstance(operation,str) or operation not in {*nxapi.ACTIONS,'compare',*_WORKBENCH_LABELS}:
        raise ValueError('Bilinmeyen dosya işlemi.')
    if not isinstance(raw_paths,list) or not all(isinstance(p,str) and 0<len(p)<=4096 and '\x00' not in p for p in raw_paths):
        raise ValueError('Geçersiz dosya seçimi.')
    minimum=2 if operation in ('compare','merge') else 1
    maximum=10 if operation in ('compare','ozet',*_WORKBENCH_LABELS) and operation!='ask' else 1
    if not minimum<=len(raw_paths)<=maximum:
        raise ValueError('İşleme uygun sayıda dosya seç.')
    paths=[nxapi.allowed(p) for p in raw_paths]
    if any(p is None or not p.is_file() for p in paths) or len(set(paths))!=len(paths):
        raise ValueError('Seçili dosyalar erişilebilir değil veya yinelenmiş.')
    if operation in _WORKBENCH_LABELS:
        from modules import workbench, docs
        supported=docs.SUPPORTED if operation in ('table','ask','merge') else workbench.TABULAR
        if any(p.suffix.lower() not in supported for p in paths):
            raise ValueError('Bu işlem için uygun belge veya Excel/CSV dosyası seç.')
    if operation=='ozet' and len(paths)>1:
        from modules import docs
        if any(p.suffix.lower() not in docs.SUPPORTED for p in paths):
            raise ValueError('Çoklu özet için metin içeren desteklenen belgeleri seç; görselleri ayrı özetle.')
    if operation=='ocr' and paths[0].suffix.lower()!='.pdf':
        raise ValueError('Yerel OCR için tek bir PDF dosyası seç.')
    result={'operation':operation,'paths':[str(p) for p in paths]}
    if options is not None or operation in ('group_sum','join_columns','ask'):
        if not isinstance(options,dict) or operation not in ('compare',*_WORKBENCH_LABELS):
            raise ValueError('Belge işlem bilgileri geçersiz.')
        if operation=='ask':
            if set(options)!={'question'} or not isinstance(options['question'],str) or not options['question'].strip() or len(options['question'])>4000 or '\x00' in options['question']:
                raise ValueError('Belge sorusu geçersiz.')
            result['options']={'question':options['question'].strip()}
        else:
            extra={'by','sum'} if operation=='group_sum' else {'columns','name'} if operation=='join_columns' else set()
            if operation=='dedupe' and 'columns' in options:
                extra={'columns'}
            if operation=='table' and 'instruction' in options:
                instruction=options['instruction']
                if (not isinstance(instruction,str) or not instruction.strip()
                        or len(instruction)>4000 or '\x00' in instruction):
                    raise ValueError('Belge işlem bilgisi geçersiz.')
                extra={'instruction'}
            if set(options)!={'format',*extra} or options['format'] not in ('.xlsx','.docx','.pdf'):
                raise ValueError('Çıktı biçimi veya tablo alanları geçersiz.')
            if extra and operation!='table':
                from modules import workbench
                workbench.validate_typed_parameters(operation,{k:options[k] for k in extra})
            result['options']=dict(options)
            if operation=='table' and 'instruction' in options:
                result['options']['instruction']=options['instruction'].strip()
    return result


_MUTATION_LABELS = {'create':'Metin dosyası oluştur','move':'Taşı','rename':'Yeniden adlandır','undo':'Son dosya işlemini geri al'}
_MUTATION_FOLDERS = {'masaüstü','belgeler','indirilenler','resimler'}


def file_mutation(operation, raw_paths, *, folder='', name='', content=''):
    """Closed native selection protocol; file_ops retains physical effect ownership."""
    from pathlib import Path
    from modules import nxapi
    if not isinstance(operation,str) or operation not in _MUTATION_LABELS:
        raise ValueError('Bilinmeyen dosya işlemi.')
    if not isinstance(raw_paths,list) or len(raw_paths)!=(1 if operation in ('move','rename') else 0):
        raise ValueError('İşleme uygun sayıda dosya seç.')
    if not all(isinstance(x,str) and '\x00' not in x for x in (folder,name,content)):
        raise ValueError('Dosya işlem bilgisi geçersiz.')
    if operation in ('move','create'):
        if folder not in (_MUTATION_FOLDERS-{'resimler'} if operation=='create' else _MUTATION_FOLDERS):
            raise ValueError('Hedef klasör geçersiz.')
    elif folder:
        raise ValueError('Bu işlem hedef klasör almaz.')
    if operation in ('rename','create'):
        if not name.strip() or len(name)>120:
            raise ValueError('Dosya adı geçersiz.')
    elif name:
        raise ValueError('Bu işlem dosya adı almaz.')
    if len(content)>16000 or (content and operation!='create'):
        raise ValueError('Dosya içeriği geçersiz.')
    paths=[]
    for raw in raw_paths:
        if not isinstance(raw,str) or not 0<len(raw)<=4096 or '\x00' in raw or not Path(raw).is_absolute() or Path(raw).is_symlink():
            raise ValueError('Geçersiz dosya yolu.')
        path=nxapi.allowed(raw)
        if path is None or not path.is_file():
            raise ValueError('Seçili dosya erişilebilir değil.')
        paths.append(str(path))
    return {'operation':operation,'paths':paths,'folder':folder,'name':name,'content':content}


def validate_file_selection(selection):
    if not isinstance(selection,dict):
        raise ValueError('Dosya işlemi doğrulanamadı.')
    if set(selection)=={'operation','paths'}:
        return file_selection(selection['operation'],selection['paths'])
    if set(selection)=={'operation','paths','options'}:
        return file_selection(selection['operation'],selection['paths'],selection['options'])
    if set(selection)=={'operation','paths','folder','name','content'}:
        return file_mutation(selection['operation'],selection['paths'],folder=selection['folder'],name=selection['name'],content=selection['content'])
    raise ValueError('Dosya işlemi doğrulanamadı.')


def file_selection_label(selection):
    from modules import nxapi
    operation=selection['operation']
    if operation=='watcher':
        proposal=selection['options']
        labels={'add':'İzlemeyi başlat','stop':'İzlemeyi durdur','list':'İzlenen klasörler','run_pending':'Bekleyen dosyaları işle'}
        return labels[proposal['operation']]+(' · '+proposal['folder'] if proposal.get('folder') else '')
    if operation in _MUTATION_LABELS:
        target=selection['paths'][0] if selection['paths'] else selection['name']
        return _MUTATION_LABELS[operation]+(' · '+target if target else '')+(' → '+(selection['folder'] or selection['name']) if selection['paths'] and (selection['folder'] or selection['name']) else '')
    action='dosyalarını karşılaştır' if operation=='compare' else _WORKBENCH_LABELS[operation] if operation in _WORKBENCH_LABELS else nxapi.ACTIONS[operation]
    options=selection.get('options',{})
    if operation=='ask':action+=': '+options['question']
    if operation=='table' and options.get('instruction'):action+=': '+options['instruction']
    if operation=='dedupe' and options.get('columns'):action+=': '+', '.join(options['columns'])
    if operation=='group_sum':action+=': '+', '.join(options['by'])+'; toplam: '+', '.join(options['sum'])
    return ' '.join('"'+p+'"' for p in selection['paths'])+' '+action


def execute_file_selection(runtime, selection):
    """Revalidate exact targets at execution; never parse a display label."""
    from modules import nxapi, requests_state
    checked=validate_file_selection(selection)
    if checked['operation'] in _MUTATION_LABELS:
        from modules import file_ops
        requests_state.check()
        return file_ops.execute_typed(checked['operation'],owner=runtime.profile.slug,path=checked['paths'][0] if checked['paths'] else '',folder=checked['folder'],name=checked['name'],content=checked['content'])
    operation=checked['operation']
    options=checked.get('options',{})
    if operation=='watcher':
        from modules import watcher
        requests_state.check()
        return watcher.apply(runtime.profile.slug,options)
    if operation=='ask':
        path=checked['paths'][0]
        requests_state.check()
        result=runtime.docs.insights(path,options['question'])
        requests_state.check()
        runtime._session().last_doc=(result,path,'analiz')
        runtime.kb.remember(runtime.profile,path)
        return result
    if operation=='ozet' and len(checked['paths'])>1:
        from pathlib import Path
        sections=[]
        successful=[]
        runtime._session().last_doc=None
        for path in checked['paths']:
            requests_state.check()
            try:
                result=runtime.docs.summarize(path)
            except (ValueError,OSError) as exc:
                requests_state.check()
                sections.append(f'**{Path(path).name}**\nÖzetlenemedi: {exc}')
                continue
            requests_state.check()
            if not isinstance(result,str) or not result.strip():
                sections.append(f'**{Path(path).name}**\nÖzetlenemedi: boş yanıt.')
                continue
            sections.append(f'**{Path(path).name}**\n{result}')
            successful.append(path)
        for path in successful:
            requests_state.check()
            runtime.kb.remember(runtime.profile,path)
        requests_state.check()
        # The single-document continuation slot cannot represent several sources.
        return (f'{len(successful)}/{len(checked["paths"])} belge özetlendi.\n\n'
                +'\n\n'.join(sections)
                +'\n\nBir belgeyle devam etmek için ilgili dosyayı seç.')
    if operation in _WORKBENCH_LABELS or (operation=='compare' and options):
        from modules import workbench
        requests_state.check()
        label='dosyalarını karşılaştır' if operation=='compare' else _WORKBENCH_LABELS[operation]
        try:
            if not options:
                return workbench.handle(runtime.profile.slug,checked['paths'],label,typed_operation=operation if operation!='table' else None)
            if operation=='table' and options.get('instruction'):
                label+=': '+options['instruction']
            params={k:v for k,v in options.items() if k not in ('format','instruction')}
            return workbench.handle(runtime.profile.slug,checked['paths'],label,options['format'],typed_operation=operation if operation not in ('table','compare') else None,typed_parameters=params or None)
        except ValueError as exc:
            return str(exc)
    action='dosyalarını karşılaştır' if checked['operation']=='compare' else nxapi.ACTIONS[checked['operation']]
    requests_state.check()
    return _execute_file_paths(runtime,checked['paths'],action)


def _file_command(runtime, command: str) -> str | None:
    """Yeni arayüzün dosya düğmeleri: tırnak içindeki tam yol + işlem. Yol yoksa/izinsizse açık hata döner."""
    if not explicit_ui_file_command(command, runtime._FILE_CMD):
        # Non-UI language and questions must pass through model → Core.
        return None
    m = runtime._FILE_CMD.fullmatch(command.strip())
    raw_paths = runtime.re.findall(r'"([^"]{4,400})"', m.group(1))
    return _execute_file_paths(runtime,raw_paths,m.group(2).strip())


def _execute_file_paths(runtime, raw_paths, action):
    from modules import nxapi, workbench
    paths = [nxapi.allowed(r) for r in raw_paths]
    if len(paths) == 1 and paths[0] is not None and paths[0].is_dir() and not paths[0].is_file():   # '"…\\Proje" klasörünü incele'
        from modules import folder_analysis
        return folder_analysis.analyze(runtime.profile, paths[0])
    if any(p is None or not p.is_file() for p in paths):
        return 'Bu dosyaya erişemiyorum: yalnızca İndirilenler, Masaüstü, Belgeler, Resimler ve Jarvis Dosyaları klasörlerindeki dosyalarla çalışırım.'
    act = runtime._tr_lower(action)
    if runtime.re.fullmatch(r'(?:yerel\s+)?ocr(?:\s+ile)?\s+(?:oku|metni\s+çıkar)[.! ]*', act.strip()):
        if len(paths) != 1 or paths[0].suffix.lower() != '.pdf':
            return 'Yerel OCR için tek bir PDF dosyası seç.'
        from modules import local_ocr
        try:
            with paths[0].open('rb') as stream:
                result = local_ocr.read(stream.read(local_ocr.MAX_BYTES + 1))
        except ValueError as exc:
            return str(exc)
        from modules import requests_state
        requests_state.check()
        runtime._session().last_doc = (result['body'], str(paths[0]), 'yerel_ocr')
        return (result['body'] + '\n\nYerel OCR çıktısıdır; harf ve sayıları asıl belgeyle kontrol et.' +
                (' İlk sayfa/metin sınırında kesildi.' if result['truncated'] else '') +
                '\nDosya olarak almak istersen çıktı al de.')
    as_files = [str(p) for p in paths]
    images = [x for x in as_files if x.lower().endswith(runtime._IMG_EXT)]
    if 'karşılaştır' in act and (len(paths)<2 or images):
        return 'Karşılaştırma için en az iki metin içeren belge seç. Görsel karşılaştırma bu işlemde desteklenmiyor.'
    if not images and 'dönüştür' not in act and 'donustur' not in act and workbench.wants(act, as_files):
        try:   # belge masası: önemli yerler tablosu, karşılaştırma, birleştirme, gruplama
            return workbench.handle(runtime.profile.slug, as_files, action)
        except ValueError as e:
            return str(e)
    if len(paths) > 1:   # tablo işi değilse her dosya kendi başına işlenir
        return '\n\n'.join(f'**{p.name}**\n' + (_execute_file_paths(runtime,[str(p)],action) or '') for p in paths)
    p = paths[0]
    path = str(p)
    is_img = path.lower().endswith(runtime._IMG_EXT)
    if runtime.re.fullmatch(r"(?:telefonuma|telefona)\s+(?:gönder|yolla)[.!]*", act):
        from modules import filesend
        return filesend.send(p)
    if 'metni çıkar' in act or ('metin' in act and is_img):
        return runtime.ask_image(path, 'Bu görseldeki tüm yazıyı olduğu gibi, satır düzenini koruyarak çıkar. Açıklama ekleme.', runtime.profile.system_prompt(channel='ekran'), max_tokens=3500).strip() or 'Görselde okunabilir yazı bulamadım.'
    if is_img and runtime.re.search('analiz|özetle|incele|açıkla', act):
        result = runtime.ask_image(path, 'Bu görseli Türkçe ve ayrıntılı analiz et: ne görünüyor, önemli ayrıntılar, varsa üzerindeki yazılar ve teknik bilgiler, son olarak kısa öneriler.', runtime.profile.system_prompt(channel='ekran'), max_tokens=3000).strip()
        runtime._session().last_doc = (result, path, 'gorsel_analiz')
        return result
    language_target = runtime.tr.target_from_command(act)
    if ('çevir' in act or 'cevir' in act) and language_target:
        return runtime._translate_file(path, language_target)
    if 'dönüştür' in act or 'donustur' in act or (runtime.re.search('çevir|cevir', act) and runtime.re.search('excel|word|pdf', act)):
        fmt = 'xlsx' if 'excel' in act else 'docx' if 'word' in act else 'pdf' if 'pdf' in act else ''
        if not fmt:
            return 'Hangi biçime dönüştüreyim: Excel, Word ya da PDF?'
        saved = runtime.output.convert_document(path, fmt)
        return (f'Dosyayı {fmt.upper()} biçiminde kaydettim: {saved["path"]}' + ('\n' + saved['note'] if saved['note'] else '')) if saved else 'Dönüştürme iptal edildi.'
    if 'çevir' in act or 'cevir' in act:
        return 'Hangi dile çevireyim? Örneğin: Türkçeye çevir.'
    if 'görselleştir' in act or 'gorsellestir' in act:
        from modules import visual_commands
        from modules.image_gen import ImageGenError
        kind = visual_commands.detect_type(act) or 'visualize'
        try:
            content = runtime.docs.summarize(path)
        except Exception as exc:
            _record_failure('modules/main_documents.py:_file_command:gorsellestir')
            from modules import failure_policy
            return 'Dosya özetlenemedi: ' + failure_policy.user_message(exc)
        try:
            result = visual_commands.create_visual(act, content, slug=runtime.profile.slug, kind=kind)
        except ImageGenError as exc:
            return f'Görsel üretilemedi ({exc.reason_code}). Cloudflare hesap/anahtar ayarını kontrol et.'
        except ValueError as exc:
            return str(exc)
        runtime._session().last_visual = {'text': act, 'content': content, 'kind': kind}
        return (f'{result.label.capitalize()} hazır. Kaydedilen dosya: {result.path}\n'
                'Beğenmezsen "yeniden dene" diyebilirsin.')
    if 'özetle' in act or 'özet' in act:
        result = runtime.docs.summarize(path)
        runtime._session().last_doc = (result, path, 'ozet')
        runtime.kb.remember(runtime.profile, path)   # sonra "hangi dosyadaydı?" diye aranabilsin
        return result + '\n\nDosya olarak almak istersen çıktı al de.'
    if 'analiz' in act or 'incele' in act:
        result = runtime.docs.insights(path, '')
        runtime._session().last_doc = (result, path, 'analiz')
        runtime.kb.remember(runtime.profile, path)
        return result + '\n\nDosya olarak almak istersen çıktı al de.'
    question = action
    if is_img:
        result = runtime.ask_image(path, question + '\nTürkçe yanıtla.', runtime.profile.system_prompt(channel='ekran'), max_tokens=3000).strip()
    else:
        result = runtime.docs.insights(path, question)
        runtime.kb.remember(runtime.profile, path)
    runtime._session().last_doc = (result, path, 'analiz')
    return result

def _translate_file(runtime, path: str, target: str) -> str:
    """Excel dışı belgeyi çevirir, kaydetmeden gösterir; 'çıktı al' ile kaydedilir."""
    pass
    if path.lower().endswith('.xlsx'):
        return runtime.tr.translate_document(path, target)
    result = runtime.tr.translate_text_document(path, target)
    runtime._session().last_doc = (result, path, 'ceviri')
    runtime._session().speech_override = 'Çeviri hazır, metni ekrana yazdım. Dosya olarak almak istersen çıktı al de.'
    return result + '\n\nDosya olarak almak istersen çıktı al de.'

def _keep_photo(runtime, src: str) -> str:
    """Store a phone photo without clobbering a concurrent file or exposing a partial image."""
    import os
    import shutil
    import tempfile
    from pathlib import Path
    from modules import file_resource_guard, resource_leases

    d = runtime._PHOTO_DIR / runtime.profile.slug
    if d.is_symlink() or d.parent.is_symlink():
        raise ValueError('Fotoğraf klasörü sembolik bağ olamaz.')
    d.mkdir(parents=True, exist_ok=True)
    source = Path(src)
    dest = d / (runtime.time.strftime('%Y%m%d_%H%M%S') + '_' +
                runtime.secrets.token_hex(16) + source.suffix.lower())
    # Cross-volume moves must not leave partly copied images at the final
    # filename. Even on one volume, os.replace could overwrite a foreign file.
    with file_resource_guard.claim_paths(source, dest):
        if not source.is_file():
            raise FileNotFoundError('Fotoğraf kaynağı bulunamadı.')
        staged = None
        try:
            with tempfile.NamedTemporaryFile(
                    mode='wb', dir=d, prefix='.jarvis-photo-', suffix='.tmp',
                    delete=False) as stream:
                staged = Path(stream.name)
                with source.open('rb') as incoming:
                    shutil.copyfileobj(incoming, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(staged, dest)
        finally:
            # Windows cannot unlink an open staging file.
            if staged is not None:
                staged.unlink(missing_ok=True)
        try:
            source.unlink(missing_ok=True)
        except OSError:
            # The original phone temp file may remain open on Windows; the
            # published complete image is still safe and must not be deleted.
            pass
    try:
        used = {it.get('photo') for it in runtime.profile.data.get('items', [])}
        for f in d.iterdir():
            if f.is_symlink():
                continue
            try:
                with file_resource_guard.claim_paths(f):
                    if (f.is_file()
                            and runtime.time.time() - f.stat().st_mtime > 30 * 86400
                            and str(f) not in used):
                        f.unlink()
            except (OSError, resource_leases.LeaseConflict):
                # Another owner/process may be using the photo; cleanup is
                # best effort and may not become a write-race exception.
                pass
    except OSError:
        pass
    return str(dest)


def _photo_action(runtime, path: str, operation: str, *, question: str = "",
                  target: str = "", note_text: str = "") -> str:
    """Apply the Core-validated photo operation; this executor never selects the operation."""
    if (msg := runtime.privacy.blocked('camera')):
        return msg
    if operation == 'note':
        text = note_text or 'Fotoğraf'
        runtime._add_note(text, photo=path)
        runtime.privacy.audit('fotoğraflı not', text[:60])
        return f'Fotoğraflı not aldım: {text}'
    from modules import persona
    # Karar 3: ekranda okunacak fotoğraf yanıtının kimlik ve üslup metni tek sahibinden gelir.
    photo_sys = persona.prompt(runtime.profile, channel='ekran')
    if operation == 'translate':
        prompt = f'Fotoğraftaki bütün yazıları oku ve {target or "Türkçe"} diline çevir. Önce “Metin:” satırlarıyla özgün yazıyı, sonra “Çeviri:” satırlarıyla çeviriyi yaz. Fotoğrafta yazı yoksa bunu söyle.'
        runtime.privacy.audit('fotoğraf çevirisi', target or 'Türkçe')
    elif operation == 'analyze':
        prompt = "Bu bir telefon kamerasıyla çekilmiş fotoğraf. Önce fotoğrafta ne olduğuna bak. İçinde bir soru, problem ya da alıştırma (matematik, fizik, test vb.) varsa şu biçimde yanıtla: 1) Soruyu kendi cümlelerinle yaz. 2) Çözümü numaralı adımlarla ayrıntılı anlat; her adımda ne yaptığını ve nedenini açıkla, ara işlemleri göster. 3) 'Sonuç:' satırıyla cevabı net yaz. 4) Kısa bir doğrulama ya da ipucu ekle. Soru yoksa görüneni Türkçe ve anlaşılır biçimde anlat."
        if question:
            prompt += f'\nKullanıcının isteği (öncelikle buna cevap ver): {question}'
        runtime.privacy.audit('fotoğraf analizi', question[:60] or '-')
    else:
        return 'Fotoğraf işlemi doğrulanamadı; işlem başlatılmadı.'
    return runtime.ask_image(path, prompt, photo_sys, max_tokens=3500).strip() or 'Fotoğraftan bir şey çıkaramadım.'
