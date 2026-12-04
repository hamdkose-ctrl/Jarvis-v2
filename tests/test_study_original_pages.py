import base64
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject
from modules import math_tutor as mt, nxapi, study, study_preview as sp


class OriginalPageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for obj, name, value in [(study, 'ROOT', self.root/'study'), (nxapi, 'FILES_DIR', self.root/'files')]:
            p = patch.object(obj, name, value); p.start(); self.addCleanup(p.stop)
        nxapi.FILES_DIR.mkdir()
        self.profile = SimpleNamespace(slug='alice', data={}, save=lambda: None, _new_id=lambda: 1)
        self.path = nxapi.FILES_DIR/'source.pdf'
        writer = PdfWriter()
        for width, height, color in [(300, 100, '1 0 0'), (100, 300, '0 0 1')]:
            page = writer.add_blank_page(width=width, height=height)
            content = DecodedStreamObject(); content.set_data(f'{color} rg 0 0 {width} {height} re f'.encode())
            page[NameObject('/Contents')] = writer._add_object(content)
        with self.path.open('wb') as f: writer.write(f)
        self.original = self.path.read_bytes()
        self.reply = json.dumps({'text': 'Yalnız bu kısmın açıklaması.', 'visual': None})

    def test_dense_page_after_five_survives_desktop_reply_budget(self):
        import random
        from modules import mascot_office
        from threading import Event
        noisy = Image.frombytes('RGB', (1400, 1800), random.Random(74).randbytes(1400*1800*3))
        blank = Image.new('RGB', noisy.size, 'white')
        blank.save(self.path, 'PDF', save_all=True, append_images=[blank]*4+[noisy, blank])
        original = self.path.read_bytes()
        with patch.object(study, '_read_isolated', return_value='Kaynağın kayıtlı ders metni.'):
            study.add(self.profile, str(self.path))
        written = []
        requests = mascot_office.OfficeRequests(SimpleNamespace(), written.append, Event())
        for page in (1, 5, 6, 7):
            view = sp.source(self.profile, 1, page)
            self.assertEqual((view['page'], view['pages']), (page, 7))
            requests._reply('a'*32, True, {'owner':'alice', 'result':view})
            self.assertLess(len(written[-1]), mascot_office._MAX)
            self.assertTrue(json.loads(written[-1])['ok'])
            with Image.open(io.BytesIO(base64.b64decode(view['image'].split(',')[1]))) as image:
                self.assertAlmostEqual(image.width/image.height, 1400/1800, places=2)
                self.assertGreaterEqual(image.height, 1100)
        self.assertEqual((study._dir(self.profile)/'1.source.pdf').read_bytes(), original)

    def test_math_preview_uses_whole_original_page_and_selected_page_for_model(self):
        with patch.object(mt.llm, 'ask_image', return_value=self.reply): mt.solve(self.profile, '', str(self.path))
        reference = self.profile.data['study']['math_attachment']
        saved = study._dir(self.profile)/'math'/reference['pdf']
        self.assertEqual(saved.read_bytes(), self.original)
        self.path.unlink()  # Preview must survive removal of the upload.
        view = mt.preview(self.profile, 2)
        self.assertEqual((view['page'], view['pages']), (2, 2))
        with Image.open(io.BytesIO(base64.b64decode(view['image'].split(',')[1]))) as im:
            self.assertAlmostEqual(im.width/im.height, 1/3)
            self.assertEqual(im.getpixel((im.width//2, im.height//2)), (0, 0, 255))
        def model(path, prompt, **kwargs):
            with Image.open(path) as im: self.assertAlmostEqual(im.width/im.height, 1/3)
            self.assertEqual(json.loads(prompt.split('\n')[0])['scope'], 'question')
            return self.reply
        with patch.object(mt.llm, 'ask_image', side_effect=model):
            mt.solve(self.profile, 'Çöz', selection={'image_id': view['image_id'], 'page': 2, 'full_page': True})
        self.assertEqual(saved.read_bytes(), self.original)
        with patch.object(mt.llm, 'ask_image', return_value=self.reply):
            mt.solve(self.profile, 'Bu alanı anlat', selection={'image_id': view['image_id'], 'page': 2, 'box': [0, 0, .5, 1]})
        self.assertEqual(saved.read_bytes(), self.original)
        self.assertEqual(mt.preview(self.profile, 2)['image_id'], view['image_id'])
        mt.clear(self.profile); self.assertFalse(saved.exists())

    def test_math_modified_pdf_rejects_old_selection_and_implicit_followup(self):
        with patch.object(mt.llm,'ask_image',return_value=self.reply):
            mt.solve(self.profile,'',str(self.path))
        view=mt.preview(self.profile,2)
        saved=study._dir(self.profile)/'math'/self.profile.data['study']['math_attachment']['pdf']
        writer=PdfWriter()
        writer.add_blank_page(width=300,height=100)
        writer.add_blank_page(width=100,height=300)
        with saved.open('wb') as stream:
            writer.write(stream)
        with self.assertRaisesRegex(ValueError,'PDF kaynağı değişti'):
            mt.preview(self.profile,2)
        for selection in (None,{'image_id':view['image_id'],'page':2,'full_page':True}):
            with patch.object(mt.llm,'ask_image') as model, self.assertRaisesRegex(ValueError,'PDF kaynağı değişti'):
                mt.solve(self.profile,'Anlat',selection=selection)
            model.assert_not_called()

    def test_fresh_math_question_does_not_send_or_retain_old_pdf(self):
        with patch.object(mt.llm,'ask_image',return_value=self.reply):
            mt.solve(self.profile,'Önceki PDF sorusu',str(self.path))
        saved=study._dir(self.profile)/'math'/self.profile.data['study']['math_attachment']['pdf']
        with patch.object(mt.llm,'ask',return_value=self.reply) as model, patch.object(mt.llm,'ask_image') as image:
            mt.solve(self.profile,'2x + 4 = 10',fresh=True)
            image.assert_not_called()
            prompt=json.loads(model.call_args.args[0].split('\n')[0])
            self.assertEqual(prompt['attachment'],{})
            self.assertEqual(prompt['previous'],[])
        self.assertEqual(self.profile.data['study']['math_attachment'],{})
        self.assertFalse(saved.exists())
        self.assertEqual(len(self.profile.data['study']['math_turns']),2)

    def test_math_history_keeps_only_the_active_pdf_area(self):
        with patch.object(mt.llm, 'ask_image', return_value=self.reply):
            mt.solve(self.profile, 'İlk sayfanın özel sorusu', str(self.path))
        view=mt.preview(self.profile,2)
        area={'image_id':view['image_id'],'page':2,'box':[0,0,.5,1]}
        with patch.object(mt.llm,'ask_image',return_value=self.reply) as model:
            mt.solve(self.profile,'İkinci sayfanın sol kısmı',selection=area)
            self.assertNotIn('İlk sayfanın özel sorusu',model.call_args.args[1])
            mt.solve(self.profile,'Daha basit anlat',selection=area)
            self.assertIn('İkinci sayfanın sol kısmı',model.call_args.args[1])
            mt.solve(self.profile,'Neden?',selection=None)
            self.assertIn('İkinci sayfanın sol kısmı',model.call_args.args[1])
            self.assertEqual(json.loads(model.call_args.args[1].split('\n')[0])['scope'],'selection')
            self.assertEqual(self.profile.data['study']['math_scope'],{'page':2,'box':[0,0,.5,1]})
            mt.solve(self.profile,'Sağ kısmı anlat',selection={**area,'box':[.5,0,1,1]})
            self.assertNotIn('İkinci sayfanın sol kısmı',model.call_args.args[1])
        self.assertEqual(len(self.profile.data['study']['math_turns']),2)

    def test_source_keeps_original_bytes_and_removal_cleans_copy(self):
        with patch.object(study, '_read_isolated', return_value='Denklem ve üs hesaplarını açıklayan ders içeriği.\fİkinci sayfanın ders içeriği.'):
            item = study.add(self.profile, str(self.path))
        saved = study._dir(self.profile)/'1.source.pdf'
        self.assertEqual(saved.read_bytes(), self.original)
        view = sp.source(self.profile, item['id'], 2)
        self.assertTrue(view['source_page']); self.assertNotIn('text', view)
        self.assertEqual(view['image_id'], sp.source(self.profile, item['id'], 2)['image_id'])
        self.assertNotEqual(view['image_id'], sp.source(self.profile, item['id'], 1)['image_id'])
        with patch.object(study.llm, 'ask_image', return_value='Seçili kısmın açıklaması.') as model:
            study.ask_source(self.profile, 'Yalnız bu kısmı anlat', 1, selection={'image_id': view['image_id'], 'page': 2, 'box': [0, 0, .5, 1]})
            self.assertIn('Sayfa: 2', model.call_args.args[1])
            self.assertIn('Yalnız seçili kırpılmış alanı', model.call_args.args[1])
        with patch.object(study.llm,'ask_image',return_value='Yeni alan') as model:
            study.ask_source(self.profile,'Sağ tarafı anlat',1,selection={'image_id':view['image_id'],'page':2,'box':[.5,0,1,1]})
            self.assertNotIn('Yalnız bu kısmı anlat',model.call_args.args[1])
        study.remove(self.profile, 1); self.assertFalse(saved.exists())

    def test_old_source_page_selection_rejects_replaced_pdf_before_model(self):
        with patch.object(study,'_read_isolated',return_value='Özgün ders metni.'):
            study.add(self.profile,str(self.path))
        view=sp.source(self.profile,1,2)
        target=study._dir(self.profile)/'1.source.pdf'
        writer=PdfWriter()
        writer.add_blank_page(width=300,height=100)
        writer.add_blank_page(width=100,height=300)
        with target.open('wb') as stream:
            writer.write(stream)
        self.assertNotEqual(view['image_id'],sp.source(self.profile,1,2)['image_id'])
        with patch.object(study.llm,'ask_image') as model, self.assertRaisesRegex(ValueError,'sayfa değişti'):
            study.ask_source(self.profile,'Anlat',1,selection={'image_id':view['image_id'],'page':2,'full_page':True})
        model.assert_not_called()

    def test_source_page_key_is_owner_and_generation_bound(self):
        with patch.object(study,'_read_isolated',return_value='Özgün ders metni.'):
            study.add(self.profile,str(self.path))
        view=sp.source(self.profile,1,2)
        other=SimpleNamespace(slug='bob',data={},save=lambda:None,_new_id=lambda:1)
        with patch.object(study,'_read_isolated',return_value='Özgün ders metni.'):
            study.add(other,str(self.path))
        self.assertNotEqual(view['image_id'],sp.source(other,1,2)['image_id'])
        self.profile.data['study']['source_generation']=1
        self.assertNotEqual(view['image_id'],sp.source(self.profile,1,2)['image_id'])

    def test_study_source_id_collision_never_overwrites_existing_artifacts(self):
        with patch.object(study, '_read_isolated',
                          return_value='Verified source text.\\fSecond page text.'):
            item = study.add(self.profile, str(self.path))
            original = {
                p.name: p.read_bytes()
                for p in study._dir(self.profile).glob('1.*')
            }
            with self.assertRaises(FileExistsError):
                study.add(self.profile, str(self.path))
        self.assertEqual(
            {p.name: p.read_bytes() for p in study._dir(self.profile).glob('1.*')},
            original,
        )
        self.assertEqual(len(self.profile.data['study']['docs']), 1)
        self.assertEqual(item['id'], 1)
        self.assertFalse(list(study._dir(self.profile).glob('.jarvis-study-*')))

    def test_study_profile_save_failure_rolls_back_new_files(self):
        self.profile.save = lambda: (_ for _ in ()).throw(OSError('disk full'))
        with patch.object(study, '_read_isolated',
                          return_value='Verified source text.\\fSecond page text.'):
            with self.assertRaises(OSError):
                study.add(self.profile, str(self.path))
        self.assertEqual(self.profile.data['study']['docs'], [])
        self.assertEqual(list(study._dir(self.profile).glob('1.*')), [])
        self.assertEqual(list(study._dir(self.profile).glob('.jarvis-study-*')), [])

    def test_study_remove_fails_before_catalog_change_if_source_claim_busy(self):
        from modules import file_resource_guard, resource_leases
        item = self.legacy_source()
        source = study._dir(self.profile)/'1.txt'
        source.write_text('Original study text', encoding='utf8')
        # An existing reader protects the immutable text snapshot.
        with file_resource_guard.claim_paths(source):
            with self.assertRaises(resource_leases.LeaseConflict):
                study.remove(self.profile, item['id'])
        self.assertIn(item, self.profile.data['study']['docs'])
        self.assertEqual(source.read_text(encoding='utf8'), 'Original study text')

    def test_study_clear_never_unlinks_file_with_active_source_claim(self):
        from modules import file_resource_guard
        self.legacy_source()
        source = study._dir(self.profile)/'1.txt'
        source.write_text('Active reader still owns this', encoding='utf8')
        with file_resource_guard.claim_paths(source):
            study.clear(self.profile)
            self.assertTrue(source.exists())
        self.assertEqual(self.profile.data['study']['docs'], [])
        self.assertEqual(self.profile.data['study']['source_generation'], 1)

    def test_study_remove_failed_catalog_save_does_not_destroy_source(self):
        item = self.legacy_source()
        source = study._dir(self.profile)/'1.txt'
        source.write_text('Keep this source on disk', encoding='utf8')
        self.profile.save = lambda: (_ for _ in ()).throw(OSError('catalog fsync failure'))
        with self.assertRaises(OSError):
            study.remove(self.profile, item['id'])
        self.assertEqual(source.read_text(encoding='utf8'), 'Keep this source on disk')
        self.assertIn(item, self.profile.data['study']['docs'])

    def test_study_clear_failed_catalog_save_preserves_sources_and_generation(self):
        item = self.legacy_source()
        source = study._dir(self.profile)/'1.txt'
        source.write_text('Do not erase before catalog commit', encoding='utf8')
        before = self.profile.data['study'].copy()
        self.profile.save = lambda: (_ for _ in ()).throw(OSError('catalog fsync failure'))
        with self.assertRaises(OSError):
            study.clear(self.profile)
        self.assertEqual(source.read_text(encoding='utf8'),
                         'Do not erase before catalog commit')
        self.assertIn(item, self.profile.data['study']['docs'])
        self.assertEqual(self.profile.data['study'].get('source_generation'),
                         before.get('source_generation'))

    def test_bad_page_stale_key_and_foreign_profile_do_not_reach_model(self):
        with patch.object(mt.llm, 'ask_image', return_value=self.reply): mt.solve(self.profile, '', str(self.path))
        view = mt.preview(self.profile, 1)
        for page in [0, 3, True]:
            with self.assertRaises(ValueError): mt.preview(self.profile, page)
        with patch.object(mt.llm, 'ask_image') as model, self.assertRaises(ValueError):
            mt.solve(self.profile, 'Anlat', selection={'image_id': view['image_id'], 'page': 2, 'full_page': True})
        model.assert_not_called()
        other = SimpleNamespace(slug='bob', data={}, save=lambda: None)
        with self.assertRaises(ValueError): sp.source(other, 1)

    def test_legacy_source_explains_missing_original(self):
        self.profile.data = {'study': {'docs': [{'id': 1, 'title': 'old.pdf'}]}}
        (study._dir(self.profile)/'1.txt').write_text('Denklem hesaplarının ders içeriği.', encoding='utf8')
        view = sp.source(self.profile, 1)
        self.assertNotIn('image', view)
        self.assertIn('yeniden yükle', view['note'])
        self.assertTrue(view['missing_original'])

    def legacy_source(self, **fields):
        item = {'id': 1, 'title': 'old.pdf', **fields}
        self.profile.data = {'study': {'docs': [item], 'progress': {'kept': True}}}
        (study._dir(self.profile)/'1.txt').write_text('Denklem hesaplarının ders içeriği.', encoding='utf8')
        return item

    def test_restore_legacy_original_keeps_id_progress_and_renders_real_page(self):
        item = self.legacy_source()
        with patch.object(study, '_read_isolated', return_value='Denklem hesaplarının  ders içeriği.\n'):
            self.assertEqual(sp.restore_original(self.profile, 1, str(self.path)), {'ok': True, 'id': 1})
        self.assertIs(self.profile.data['study']['docs'][0], item)
        self.assertEqual(self.profile.data['study']['progress'], {'kept': True})
        self.assertEqual((study._dir(self.profile)/'1.source.pdf').read_bytes(), self.original)
        self.path.unlink()
        view = sp.source(self.profile, 1, 2)
        self.assertEqual((view['page'], view['pages']), (2, 2))
        with Image.open(io.BytesIO(base64.b64decode(view['image'].split(',')[1]))) as im:
            self.assertEqual(im.getpixel((im.width//2, im.height//2)), (0, 0, 255))

    def test_existing_original_without_metadata_flag_still_renders(self):
        self.legacy_source()
        (study._dir(self.profile)/'1.source.pdf').write_bytes(self.original)
        view=sp.source(self.profile,1,2)
        self.assertTrue(view['source_page'])
        with patch.object(study.llm,'ask_image',return_value='Sayfa açıklaması') as model:
            # This legacy fixture stores a progress dict in other tests; use a valid list here.
            self.profile.data['study']['progress']=[]
            reply=study.ask_source(self.profile,'Anlat',1,'source',{'image_id':view['image_id'],'page':2,'full_page':True})
            self.assertIn('Kaynak: old.pdf · Sayfa 2',reply['text'])
            model.assert_called_once()

    def test_wrong_original_and_foreign_profile_leave_record_unchanged(self):
        item = self.legacy_source()
        with patch.object(study, '_read_isolated', return_value='Farklı bir kaynak.'), self.assertRaises(ValueError):
            sp.restore_original(self.profile, 1, str(self.path))
        self.assertNotIn('original_pdf', item)
        self.assertFalse((study._dir(self.profile)/'1.source.pdf').exists())
        other = SimpleNamespace(slug='bob', data={}, save=lambda: None)
        with self.assertRaises(ValueError): sp.restore_original(other, 1, str(self.path))

    def test_hash_verification_and_stale_record_reject_before_replacement(self):
        import hashlib
        self.legacy_source(source_hash='wrong')
        with patch.object(study, '_read_isolated') as extract, self.assertRaises(ValueError):
            sp.restore_original(self.profile, 1, str(self.path))
        extract.assert_not_called()
        self.legacy_source(source_hash=hashlib.sha256(self.original).hexdigest())
        original_render = sp.pdf_page
        def changed(*args):
            self.profile.data['study']['source_generation'] = 1
            return original_render(*args)
        with patch.object(sp, 'pdf_page', side_effect=changed), self.assertRaises(ValueError):
            sp.restore_original(self.profile, 1, str(self.path))
        self.assertFalse((study._dir(self.profile)/'1.source.pdf').exists())

    def test_restore_metadata_commit_holds_profile_lock(self):
        from modules.personalization import _LOCK
        from concurrent.futures import ThreadPoolExecutor
        self.legacy_source()
        def save():
            def attempt():
                acquired=_LOCK.acquire(timeout=.1)
                if acquired:
                    _LOCK.release()
                return acquired
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertFalse(pool.submit(attempt).result(timeout=2))
        self.profile.save=save
        with patch.object(study,'_read_isolated',return_value='Denklem hesaplarının ders içeriği.'):
            self.assertTrue(sp.restore_original(self.profile,1,str(self.path))['ok'])

    def test_restore_existing_original_never_overwrites_a_foreign_file(self):
        import hashlib
        self.legacy_source(source_hash=hashlib.sha256(self.original).hexdigest())
        target = study._dir(self.profile)/'1.source.pdf'
        target.write_bytes(b'foreign existing original')
        with self.assertRaises(FileExistsError):
            sp.restore_original(self.profile, 1, str(self.path))
        self.assertEqual(target.read_bytes(), b'foreign existing original')
        self.assertFalse(self.profile.data['study']['docs'][0].get('original_pdf'))
        self.assertFalse(list(target.parent.glob('.jarvis-original-*')))

    def test_restore_failed_metadata_save_rolls_back_only_new_original(self):
        import hashlib
        item = self.legacy_source(source_hash=hashlib.sha256(self.original).hexdigest())
        self.profile.save = lambda: (_ for _ in ()).throw(OSError('disk full'))
        target = study._dir(self.profile)/'1.source.pdf'
        with self.assertRaises(OSError):
            sp.restore_original(self.profile, 1, str(self.path))
        self.assertFalse(target.exists())
        self.assertNotIn('original_pdf', item)
        self.assertEqual(item['source_hash'], hashlib.sha256(self.original).hexdigest())
        self.assertFalse(list(target.parent.glob('.jarvis-original-*')))

    def test_unreadable_original_keeps_text_and_restore_action(self):
        self.legacy_source()
        saved = study._dir(self.profile)/'1.source.pdf'
        saved.write_bytes(b'Not a PDF')
        view = sp.source(self.profile, 1)
        self.assertNotIn('image', view)
        self.assertEqual(view['text'], 'Denklem hesaplarının ders içeriği.')
        self.assertTrue(view['missing_original'])
        self.assertIn('Kayıtlı metin', view['note'])
        self.assertNotIn('saklanmamış', view['note'])
        self.assertEqual(saved.read_bytes(), b'Not a PDF')

    def test_unicode_file_is_opened_as_stream_and_real_pages_remain_correct(self):
        import pypdfium2 as pdfium
        path = self.root/'Hamdi İşi, Çalışma'/ 'Özgün Şema.pdf'
        path.parent.mkdir();path.write_bytes(self.original)
        real_document = pdfium.PdfDocument
        def stream_document(stream):
            self.assertFalse(isinstance(stream, (str, Path)))
            self.assertTrue(hasattr(stream, 'readinto'))
            return real_document(stream)
        with patch.object(pdfium, 'PdfDocument', side_effect=stream_document):
            image, pages = sp.pdf_page(path, 2)
        self.assertEqual(pages, 2)
        self.assertEqual(image.getpixel((image.width//2, image.height//2)), (0, 0, 255))
        path.unlink()  # Both reader and file handles have been released.

    def test_parallel_page_reads_are_serialized_and_keep_correct_page_colors(self):
        import pypdfium2 as pdfium
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import contextmanager
        import threading
        import time
        document = pdfium.PdfDocument
        counter = threading.Lock()
        state = {'active': 0, 'peak': 0}
        @contextmanager
        def tracked(stream):
            with counter:
                state['active'] += 1
                state['peak'] = max(state['peak'], state['active'])
            try:
                time.sleep(.01)
                with document(stream) as opened:
                    yield opened
            finally:
                with counter:
                    state['active'] -= 1
        with patch.object(pdfium, 'PdfDocument', side_effect=tracked), ThreadPoolExecutor(max_workers=6) as pool:
            pages = [1, 2] * 6
            results = list(pool.map(lambda page: sp.pdf_page(self.path, page), pages))
        self.assertEqual(state['peak'], 1)
        for page, (image, count) in zip(pages, results):
            self.assertEqual(count, 2)
            self.assertEqual(image.getpixel((image.width//2, image.height//2)), (255, 0, 0) if page == 1 else (0, 0, 255))
