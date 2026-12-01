"""Files page actions; dependencies are provided by the owning bridge."""
from __future__ import annotations

import threading

from modules.diagnostics import record_failure as _record_failure

_INDEXING = threading.Event()

class WebFiles:

    def screen_capture(self) -> dict:
        from modules import screen_capture
        return screen_capture.capture(self._runtime)

    def files_list(self, force: bool=False) -> dict:
        runtime = self._runtime
        from modules import nxapi
        return nxapi.list_files(force=bool(force))

    def files_search(self, query: str) -> list:
        """Belge içeriğinde arama (Dosyalar arama kutusu). Jarvis'e yüklenenler arka planda dizinlenir; isabet yoksa boş liste."""
        runtime = self._runtime
        from modules import nxapi
        owner = runtime._p()
        self._index_uploads(owner)
        rows = []
        for hit in runtime.kb.file_hits(owner, str(query)[:200]):
            row = nxapi.describe_file(hit["path"])
            if row:
                rows.append({**row, "snippet": hit["snippet"], "hit_where": hit["where"]})
        return rows

    def _index_uploads(self, owner) -> None:
        if _INDEXING.is_set():
            return
        _INDEXING.set()
        runtime = self._runtime

        def work():
            try:
                from modules import nxapi
                runtime.kb.index_files(owner, [x for x in nxapi.FILES_DIR.rglob("*") if x.is_file()])
            except OSError:
                _record_failure('web_files.py:_index_uploads')
            finally:
                _INDEXING.clear()
        threading.Thread(target=work, daemon=True, name="belge-dizin").start()

    def files_scope(self, scope: int, query: str='', offset: int=0) -> dict:
        from modules import nxapi
        data = nxapi.scoped_files(scope, query)
        rows = data['files']
        return {**data, 'files':rows[offset:offset+100], 'total':len(rows), 'offset':offset}

    def files_scope_search(self, scope: int, query: str) -> dict:
        """Explicit local literal content search; do not add PC documents to KB."""
        import time
        from pathlib import Path
        from modules import docs, kb, nxapi
        from modules.turkish_text import lower
        source = nxapi.scoped_files(scope)
        needle = lower(query.strip())
        if not needle:
            raise ValueError('Aranacak içeriği yaz.')
        candidates = [r for r in source['files'] if Path(r['path']).suffix.lower() in kb.INDEXABLE]
        deadline = time.monotonic() + 35
        hits = []
        scanned = skipped = 0
        for row in candidates[:100]:
            if time.monotonic() >= deadline or len(hits) >= 30:
                break
            scanned += 1
            path = nxapi.allowed(row['path'])
            if path is None or row['size'] > 20*1024*1024:
                skipped += 1
                continue
            try:
                body = docs.read_document(str(path), deadline=deadline)
            except (OSError, ValueError, RuntimeError):
                skipped += 1
                continue
            if not body.strip():
                skipped += 1
                continue
            at = lower(body).find(needle)
            if at >= 0:
                hits.append({**row,'snippet':' '.join(body[max(0,at-70):at+len(needle)+100].split())})
        return {'files':hits,'scanned':scanned,'skipped':skipped,
                'limited':source['scan_limited'] or scanned < len(candidates) or bool(skipped)}

    def file_inventory_run(self, folder: str) -> dict:
        """Salt-okunur klasör envanteri özeti (Dosyalar › Envanter raporu).

        İzinli kökler file_worker.allowed_roots ile aynıdır; rapor hiçbir dosyaya
        dokunmaz. Arayüzde köklü yeniden tasarım beklenirken API sözleşmesi
        sabittir: düğme taşınırsa bu yöntem adları korunur.
        """
        from modules import file_inventory
        report = file_inventory.build_report(str(folder))
        def row(item: dict) -> dict:
            return {'name': item.get('name', ''), 'path': item.get('path', ''),
                    'size': item.get('size', 0), 'ext': item.get('ext', '')}
        return {'folder': report.folder, 'total_files': report.total_files,
                'truncated': report.truncated, 'by_extension': dict(report.by_extension),
                'duplicate_groups': [[row(x) for x in g] for g in report.duplicate_groups],
                'similar_groups': [[row(x) for x in g] for g in report.similar_name_groups],
                'empty': [row(x) for x in report.empty_file_candidates],
                'old': [row(x) for x in report.old_file_candidates],
                'temp': [row(x) for x in report.temp_name_candidates]}

    def file_inventory_excel(self, folder: str) -> dict:
        """Envanter raporunu kaynak klasöre yeni bir .xlsx olarak yazar (üzerine yazmaz)."""
        from modules import file_inventory
        report = file_inventory.build_report(str(folder))
        path = file_inventory.export_xlsx(report)
        return {'path': path, 'total_files': report.total_files,
                'duplicates': len(report.duplicate_groups),
                'similar': len(report.similar_name_groups),
                'empty': len(report.empty_file_candidates),
                'old': len(report.old_file_candidates),
                'temp': len(report.temp_name_candidates)}

    def file_do(self, path: str, action: str, rid: str='') -> str:
        runtime = self._runtime
        from modules import nxapi
        cmd = nxapi.action_command(str(path), str(action))
        if rid:
            from modules import main_documents
            if not main_documents.explicit_ui_file_command(cmd,runtime.engine._FILE_CMD):
                raise ValueError('Dosya yolu veya işlem biçimi desteklenmiyor.')
        accepted = runtime.engine.submit(cmd, 'dosyalar' if rid else 'yazı', runtime._p().name, **({'rid':rid} if rid else {}))
        if accepted is False:
            raise ValueError('İstek kuyruğa alınmadı; işlemi yeniden gönder.')
        return cmd

    def file_compare(self, paths: list, rid: str) -> str:
        from modules import nxapi, main_documents
        runtime = self._runtime
        if not 2 <= len(paths) <= 10:
            raise ValueError('Karşılaştırma için 2–10 belge seç.')
        checked = [nxapi.allowed(p) for p in paths]
        if any(p is None or not p.is_file() for p in checked) or len(set(checked)) != len(checked):
            raise ValueError('Karşılaştırılacak dosyalar doğrulanamadı.')
        cmd = ' '.join('"'+str(p)+'"' for p in checked)+' dosyalarını karşılaştır'
        if not main_documents.explicit_ui_file_command(cmd,runtime.engine._FILE_CMD):
            raise ValueError('Dosya yolu veya işlem biçimi desteklenmiyor.')
        if runtime.engine.submit(cmd,'dosyalar',runtime._p().name,rid=rid) is not True:
            raise ValueError('İstek kuyruğa alınmadı.')
        return cmd

    def file_open(self, path: str, reveal: bool=False) -> bool:
        runtime = self._runtime
        from modules import nxapi
        return nxapi.open_path(str(path), bool(reveal))

    def file_preview(self, path: str, expected_owner: str) -> dict:
        """Build a local raster preview of the selected PDF or image."""
        import base64
        import io
        from PIL import Image, ImageOps
        from modules import nxapi, study_preview

        owner = self._runtime._p().slug
        if owner != expected_owner:
            raise ValueError('Etkin kullanıcı değişti.')
        file = nxapi.allowed(path) if isinstance(path, str) else None
        if file is None or not file.is_file():
            raise ValueError('Dosya önizleme için erişilebilir değil.')

        suffix = file.suffix.lower()
        formats = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG',
                   '.webp': 'WEBP', '.gif': 'GIF', '.bmp': 'BMP'}
        text_formats = {'.docx','.xlsx','.xlsm','.csv','.txt','.md','.pptx','.rtf','.odt','.json'}
        if suffix != '.pdf' and suffix not in formats and suffix not in text_formats:
            raise ValueError('Bu türün önizlemesi yok. Dosyayı Aç düğmesiyle inceleyebilirsin.')

        limit = 20 * 1024 * 1024
        if file.stat().st_size > limit:
            raise ValueError('Önizleme 20 MB’ye kadar desteklenir.')
        if suffix in text_formats:
            import time
            from modules import docs
            text = docs.read_document(str(file), deadline=time.monotonic()+25)
            if not text.strip():
                raise ValueError('Belgede okunabilir metin bulunamadı.')
            return {'owner':owner,'text':text[:24000],'truncated':len(text)>24000}
        with file.open('rb') as source:
            content = source.read(limit + 1)
        if len(content) > limit:
            raise ValueError('Önizleme 20 MB’ye kadar desteklenir.')

        if suffix == '.pdf':
            image, _ = study_preview.pdf_page(content)
        else:
            try:
                with Image.open(io.BytesIO(content), formats=[formats[suffix]]) as source:
                    if source.width * source.height > 24_000_000:
                        raise ValueError('Görsel önizleme için çok büyük.')
                    image = ImageOps.exif_transpose(source).convert('RGBA')
            except (OSError, Image.DecompressionBombError) as exc:
                raise ValueError('Görsel önizlemesi açılamadı.') from exc

        image.thumbnail((840, 1120), Image.Resampling.LANCZOS)
        with io.BytesIO() as stream:
            image.save(stream, 'WEBP', quality=86)
            encoded = base64.b64encode(stream.getvalue()).decode('ascii')
        return {'owner': owner, 'image': 'data:image/webp;base64,' + encoded}

    def folder_pick(self) -> dict:
        runtime = self._runtime
        from modules import nxapi
        from modules import ui_jobs
        owner = runtime._p().slug
        def choose():
            p = nxapi.pick_folder()
            return {'path': p, 'count': len(nxapi.folder_files(p)) if p else 0, 'name': runtime.Path(p).name if p else ''}
        return ui_jobs.start(owner, 'folder_pick', choose)

    def folder_import(self, path: str) -> dict:
        runtime = self._runtime
        from modules import nxapi
        return nxapi.import_folder(str(path))

    def files_dir_open(self) -> bool:
        runtime = self._runtime
        from modules import nxapi
        nxapi.FILES_DIR.mkdir(parents=True, exist_ok=True)
        return nxapi.open_path(str(nxapi.FILES_DIR))
