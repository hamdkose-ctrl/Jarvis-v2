"""Render the source page, without rebuilding its text or layout."""
import base64
import io
from modules.diagnostics import record_failure as _record_failure


def pdf_page(path, page=1):
    from modules.pdf_runtime import open_pdf
    if isinstance(page, bool) or not isinstance(page, int):
        raise ValueError('Geçersiz sayfa.')
    with open_pdf(path) as document:
        count = len(document)
        if not 1 <= page <= count:
            raise ValueError('Sayfa belgenin dışında.')
        source = document[page-1]
        try:
            width, height = source.get_size()
            bitmap = source.render(scale=min(2, 2000/max(width, height)))
            try:
                image = bitmap.to_pil().convert('RGB').copy()
            finally:
                bitmap.close()
        finally:
            source.close()
    return image, count


def image_url(image):
    # A detailed scanned page can exceed the bounded desktop RPC as a PNG.
    # Keep lossless text pages; encode dense pages before reducing resolution.
    image = image.copy()
    image.thumbnail((1400, 1800))
    def encode(fmt, **options):
        stream = io.BytesIO()
        image.save(stream, fmt, **options)
        return 'data:image/' + fmt.lower() + ';base64,' + base64.b64encode(stream.getvalue()).decode()
    result = encode('PNG')
    if len(result) <= 1_200_000:
        return result
    image = image.convert('RGB')
    while True:
        for quality in (95, 90, 85):
            result = encode('JPEG', quality=quality, optimize=True)
            if len(result) <= 1_200_000:
                return result
        image = image.resize((max(1, round(image.width * .85)), max(1, round(image.height * .85))))


def selected_page(path, selection, key, *, source_identity=None):
    from modules.math_tutor import _crop
    import tempfile
    from pathlib import Path
    if not isinstance(selection, dict):
        raise ValueError('Kaynak veya sayfa değişti; yeniden seç.')
    if source_identity is None and selection.get('image_id') != key:
        raise ValueError('Kaynak veya sayfa değişti; yeniden seç.')
    image, count = pdf_page(path if isinstance(path,bytes) else str(path), selection.get('page', 1))
    if source_identity is not None:
        key = source_page_id(*source_identity, selection.get('page', 1), image)
        if selection.get('image_id') != key:
            raise ValueError('Kaynak veya sayfa değişti; yeniden seç.')
    if selection.get('full_page') is True:
        return image, count
    with tempfile.TemporaryDirectory(prefix='jarvis-page-') as tmp:
        saved = Path(tmp)/'page.png'
        image.save(saved, 'PNG')
        return _crop(saved, selection, {'image': key}), count


def selected_text(path, selection):
    """Return bounded PDF text only if the region has no visual objects.

    Called after selected_page validates the exact rendered page identity. A
    chart/image/path in the crop keeps the vision route; OCR is never invented.
    """
    from modules.pdf_runtime import open_pdf
    from pypdfium2 import raw
    with open_pdf(path) as document:
        page = document[selection.get('page', 1)-1]
        try:
            width, height = page.get_size()
            box = selection.get('box') if selection.get('full_page') is not True else None
            x1, y1, x2, y2 = box or (0, 0, 1, 1)
            left, bottom, right, top = x1*width, (1-y2)*height, x2*width, (1-y1)*height
            for obj in page.get_objects():
                if obj.type == raw.FPDF_PAGEOBJ_TEXT:
                    continue
                l, b, r, t = obj.get_bounds()
                if r >= left and l <= right and t >= bottom and b <= top:
                    return None
            textpage = page.get_textpage()
            try:
                text = textpage.get_text_bounded(left, bottom, right, top).strip()
            finally:
                textpage.close()
            return text[:18000] if text and len(text) <= 18000 else None
        finally:
            page.close()


def source_page_id(owner, doc_id, generation, page, image):
    """Bind a selection to the actual rendered page, owner and catalog generation."""
    import hashlib
    import json
    header = json.dumps([owner, doc_id, generation, page, image.mode, image.size],
                        ensure_ascii=False, separators=(',', ':')).encode('utf8')
    digest = hashlib.sha256(header + b'\x00' + image.tobytes()).hexdigest()
    return 'source:' + digest


def text_preview_id(profile, doc_id, text):
    """Identity of the displayed text, bound to the source and its owner."""
    import hashlib
    from modules import study
    generation=study._state(profile).get('source_generation',0)
    value=f'{profile.slug}:{doc_id}:{generation}:'.encode('utf8')+text[:50000].encode('utf8')
    return 'text:'+hashlib.sha256(value).hexdigest()


def source(profile, doc_id=0, page=1):
    from modules import study
    from modules.pdf_runtime import PdfReadError
    from modules.personalization import _LOCK
    with _LOCK:
        state = study._state(profile)
        items = state.get('docs') or []
        item = next((d for d in items if int(d['id']) == int(doc_id)), None) if doc_id else (items[-1] if items else None)
        if not item:
            raise ValueError('Geçerli bir kaynak seç.')
        generation = state.get('source_generation',0)
        observed = dict(item)
    def ensure_current():
        current = study._state(profile)
        if (current is not state or current.get('source_generation',0)!=generation
                or not any(d is item for d in current.get('docs',[])) or item != observed):
            raise ValueError('Kaynak değişti; yeniden seç.')
    path = study._dir(profile) / f"{int(item['id'])}.source.pdf"
    preview_error = None
    if path.is_file():
        try:
            image, count = pdf_page(str(path), page)
            with _LOCK:
                ensure_current()
                key = source_page_id(profile.slug, item['id'], generation, page, image)
            return {'id': item['id'], 'title': item['title'], 'image': image_url(image),
                    'page': page, 'pages': count, 'source_page': True, 'image_id': key}
        except PdfReadError as exc:
            preview_error = str(exc)
    with _LOCK:
        ensure_current()
        info, text = study.source_info(profile, item['id'])
        text_id = text_preview_id(profile,info['id'],text)
    note = 'Bu kaydın özgün PDF dosyası saklanmamış. Sayfa düzeni için PDF’yi yeniden yükle.' if str(item['title']).lower().endswith('.pdf') else 'Metin görünümü; özgün sayfa düzeni için PDF veya görsel yükle.'
    if preview_error:
        note = preview_error + ' Kayıtlı metin gösteriliyor. Özgün dosyayı yeniden bağlamayı deneyebilirsin; sorun sürerse PDF’nin kendisi incelenmeli.'
    return {**info, 'text': text[:50000], 'text_id':text_id, 'note': note,
            'missing_original': bool(preview_error or item.get('original_pdf') or str(item['title']).lower().endswith('.pdf'))}


def restore_original(profile, doc_id, path):
    """Attach the verified original to an existing source; keep its ID and progress."""
    import hashlib
    import os
    import re
    import tempfile
    from pathlib import Path
    from modules import file_resource_guard, nxapi, study
    from modules.personalization import _LOCK
    allowed = nxapi.allowed(path)
    if allowed is None or not allowed.is_file() or allowed.suffix.lower() != '.pdf':
        raise ValueError('İzinli klasörden özgün PDF dosyasını seç.')
    with study._jobs_lock, _LOCK:
        state = study._state(profile)
        item = next((d for d in state.get('docs', []) if int(d['id']) == int(doc_id)), None)
        if item is None:
            raise ValueError('Kaynak bulunamadı; yeniden seç.')
        generation = state.get('source_generation', 0)
        observed = dict(item)
        expected_hash = item.get('source_hash')
        original_text = (study._dir(profile) / f"{int(item['id'])}.txt").read_text(encoding='utf8')
    with tempfile.TemporaryDirectory(prefix='jarvis-original-pdf-') as tmp:
        import shutil
        snapshot = Path(tmp) / 'source.pdf'
        # A source file being changed by a cooperating Jarvis writer may
        # not be treated as the verified PDF original.
        with file_resource_guard.claim_paths(allowed):
            shutil.copyfile(allowed, snapshot)
        digest = hashlib.sha256(snapshot.read_bytes()).hexdigest()
        if expected_hash:
            matches = digest == expected_hash
        else:
            extracted = study._read_isolated(str(snapshot))
            normalize = lambda text: re.sub(r'\s+', '', text)
            matches = bool(normalize(original_text)) and normalize(original_text) == normalize(extracted)
        if not matches:
            raise ValueError('Bu PDF mevcut kaynağın özgünüyle eşleşmiyor. Doğru dosyayı seç.')
        pdf_page(str(snapshot), 1)  # Reject unreadable PDFs before changing the record.
        with study._jobs_lock:
            state = study._state(profile)
            if state.get('source_generation', 0) != generation or not any(d is item for d in state.get('docs', [])):
                raise ValueError('Kaynak değişti; yeniden seç.')
            target = study._dir(profile) / f"{int(item['id'])}.source.pdf"
            # Only install missing originals. An existing PDF (including an
            # unreadable one) is not authority to overwrite a possibly foreign
            # or concurrently modified file.
            with file_resource_guard.claim_paths(target):
                staging = None
                try:
                    with tempfile.NamedTemporaryFile(
                            mode='wb', prefix='.jarvis-original-',
                            suffix='.tmp', dir=target.parent, delete=False) as stream:
                        staging = Path(stream.name)
                        with snapshot.open('rb') as verified:
                            shutil.copyfileobj(verified, stream)
                        stream.flush()
                        os.fsync(stream.fileno())
                    with _LOCK:
                        current = study._state(profile)
                        if (current.get('source_generation',0)!=generation
                                or not any(d is item for d in current.get('docs',[])) or item != observed):
                            raise ValueError('Kaynak değişti; yeniden seç.')
                        os.link(staging, target)
                        try:
                            item['original_pdf'] = True
                            item['source_hash'] = digest
                            profile.save()
                        except Exception:
                            _record_failure('modules/study_preview.py:restore_original:profile_save')
                            item.clear()
                            item.update(observed)
                            target.unlink(missing_ok=True)
                            raise
                finally:
                    if staging is not None:
                        staging.unlink(missing_ok=True)
    return {'ok': True, 'id': int(item['id'])}
