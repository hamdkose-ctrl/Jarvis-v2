"""Document, folder and photo actions, isolated from the engine loop."""
from __future__ import annotations
from modules.diagnostics import record_failure as _record_failure
from modules.brain_core_map import validate_file_selection

_WORKBENCH_LABELS = {'table':'Önemli yerleri tablo yap','merge':'Tabloları birleştir','dedupe':'Tekrar eden satırları temizle','group_sum':'Sütunlara göre grupla ve topla','join_columns':'Sütunları birleştir','ask':'Belgeye soru sor'}



_MUTATION_LABELS = {'create':'Metin dosyası oluştur','move':'Taşı','rename':'Yeniden adlandır','undo':'Son dosya işlemini geri al'}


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
    """Revalidate exact targets at execution and dispatch by typed operation only."""
    from modules import requests_state
    checked=validate_file_selection(selection)
    operation=checked['operation']
    options=checked.get('options') or {}
    paths=checked['paths']
    if operation in _MUTATION_LABELS:
        from modules import file_ops
        requests_state.check()
        return file_ops.execute_typed(operation,owner=runtime.profile.slug,path=paths[0] if paths else '',folder=checked['folder'],name=checked['name'],content=checked['content'])
    if operation=='watcher':
        from modules import watcher
        requests_state.check()
        return watcher.apply(runtime.profile.slug,options)
    if operation=='ask':
        path=paths[0]
        requests_state.check()
        result=runtime.docs.insights(path,options['question'])
        requests_state.check()
        runtime._session().last_doc=(result,path,'analiz')
        runtime.kb.remember(runtime.profile,path)
        return result
    if operation in ('ozet','analiz') and len(paths)==1:
        return _one_document(runtime,paths[0],operation,options)
    if operation=='ozet' and len(paths)>1:
        return _multi_summary(runtime,paths)
    if operation in _WORKBENCH_LABELS or operation=='compare':
        return _workbench_selection(runtime,operation,paths,options)
    if operation=='ocr':
        return _local_ocr(runtime,paths[0])
    if operation in ('cevir','cevir_tr'):
        target='İngilizce' if operation=='cevir' else 'Türkçe'
        requests_state.check()
        return runtime._translate_file(paths[0],target)
    if operation in ('excel','word','pdf'):
        return _convert_file(runtime,paths[0],{'excel':'xlsx','word':'docx','pdf':'pdf'}[operation])
    if operation=='gorsellestir':
        return _visualize_file(runtime,paths[0])
    if operation=='metin':
        return _image_text(runtime,paths[0])
    if operation=='telefon':
        from modules import filesend
        requests_state.check()
        from pathlib import Path
        return filesend.send(Path(paths[0]))
    if operation=='gorsel':
        return _image_analysis(runtime,paths[0])
    raise ValueError('Bilinmeyen dosya işlemi.')


def _one_document(runtime, path, operation, options):
    from modules import requests_state
    requests_state.check()
    if operation=='ozet':
        result=runtime.docs.summarize(path)
        label,noun='ozet','Özeti'
    elif path.lower().endswith(runtime._IMG_EXT):
        result=runtime.ask_image(path,'\nTürkçe yanıtla.',runtime.profile.system_prompt(channel='ekran'),max_tokens=3000).strip()
        label,noun='analiz','Analizi'
    else:
        result=runtime.docs.insights(path,'')
        label,noun='analiz','Analizi'
    requests_state.check()
    runtime._session().last_doc=(result,path,label)
    runtime.kb.remember(runtime.profile,path)
    fmt=options.get('format')
    if fmt:
        saved=runtime.output.save_text_result(result,path,label,preferred=str(fmt))
        return f'{noun} hazırladım ve kaydettim: {saved}' if saved else result
    return result + '\n\nDosya olarak almak istersen çıktı al de.'


def _multi_summary(runtime, paths):
    from pathlib import Path
    from modules import requests_state
    sections=[]
    successful=[]
    runtime._session().last_doc=None
    for path in paths:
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
    return (f'{len(successful)}/{len(paths)} belge özetlendi.\n\n'
            +'\n\n'.join(sections)
            +'\n\nBir belgeyle devam etmek için ilgili dosyayı seç.')


def _workbench_selection(runtime, operation, paths, options):
    from modules import requests_state, workbench
    requests_state.check()
    label='dosyalarını karşılaştır' if operation=='compare' else _WORKBENCH_LABELS[operation]
    try:
        if not options:
            if operation=='compare':
                return workbench.handle(runtime.profile.slug,paths,label)
            return workbench.handle(runtime.profile.slug,paths,label,typed_operation=operation if operation!='table' else None)
        if operation=='table' and options.get('instruction'):
            label+=': '+options['instruction']
        params={k:v for k,v in options.items() if k not in ('format','instruction')}
        return workbench.handle(runtime.profile.slug,paths,label,options['format'],typed_operation=operation if operation not in ('table','compare') else None,typed_parameters=params or None)
    except ValueError as exc:
        return str(exc)


def _local_ocr(runtime, path):
    from pathlib import Path
    from modules import local_ocr, requests_state
    if Path(path).suffix.lower()!='.pdf':
        return 'Yerel OCR için tek bir PDF dosyası seç.'
    try:
        with Path(path).open('rb') as stream:
            result=local_ocr.read(stream.read(local_ocr.MAX_BYTES+1))
    except ValueError as exc:
        return str(exc)
    requests_state.check()
    runtime._session().last_doc=(result['body'],str(path),'yerel_ocr')
    return (result['body']+'\n\nYerel OCR çıktısıdır; harf ve sayıları asıl belgeyle kontrol et.'+
            (' İlk sayfa/metin sınırında kesildi.' if result['truncated'] else '')+
            '\nDosya olarak almak istersen çıktı al de.')


def _convert_file(runtime, path, fmt):
    saved=runtime.output.convert_document(path,fmt)
    if not saved:
        return 'Dönüştürme iptal edildi.'
    return (f'Dosyayı {fmt.upper()} biçiminde kaydettim: {saved["path"]}'+
            ('\n'+saved['note'] if saved['note'] else ''))


def _visualize_file(runtime, path):
    from modules import visual_commands
    from modules.image_gen import ImageGenError
    try:
        content=runtime.docs.summarize(path)
    except Exception as exc:
        _record_failure('modules/main_documents.py:_visualize_file')
        from modules import failure_policy
        return 'Dosya özetlenemedi: '+failure_policy.user_message(exc)
    try:
        result=visual_commands.create_visual('dosyasını görselleştir',content,slug=runtime.profile.slug,kind='visualize')
    except ImageGenError as exc:
        return f'Görsel üretilemedi ({exc.reason_code}). Cloudflare hesap/anahtar ayarını kontrol et.'
    except ValueError as exc:
        return str(exc)
    runtime._session().last_visual={'text':'dosyasını görselleştir','content':content,'kind':'visualize'}
    return (f'{result.label.capitalize()} hazır. Kaydedilen dosya: {result.path}\n'
            'Beğenmezsen "yeniden dene" diyebilirsin.')


def _image_text(runtime, path):
    return runtime.ask_image(path,'Bu görseldeki tüm yazıyı olduğu gibi, satır düzenini koruyarak çıkar. Açıklama ekleme.',runtime.profile.system_prompt(channel='ekran'),max_tokens=3500).strip() or 'Görselde okunabilir yazı bulamadım.'


def _image_analysis(runtime, path):
    if path.lower().endswith(runtime._IMG_EXT):
        result=runtime.ask_image(path,'Bu görseli Türkçe ve ayrıntılı analiz et: ne görünüyor, önemli ayrıntılar, varsa üzerindeki yazılar ve teknik bilgiler, son olarak kısa öneriler.',runtime.profile.system_prompt(channel='ekran'),max_tokens=3000).strip()
        runtime._session().last_doc=(result,path,'gorsel_analiz')
        return result
    result=runtime.docs.insights(path,'')
    runtime._session().last_doc=(result,path,'analiz')
    return result


def _translate_file(runtime, path: str, target: str) -> str:
    """Excel dışı belgeyi çevirir, kaydetmeden gösterir; 'çıktı al' ile kaydedilir."""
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
