"""Dosyalar arama kutusu: belge içinde arama (Bilgi tabanı ekranı yok), yüklenen belgeler aranabilir olur."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import docs, kb, nxapi


class Profile:
    def __init__(self):
        self.slug, self.data, self._id = 'hamdi', {}, 0

    def _new_id(self):
        self._id += 1
        return self._id

    def save(self):
        pass


class FilesContentSearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        p = patch.object(kb, 'ROOT', self.dir / 'kb'); p.start(); self.addCleanup(p.stop)
        self.profile = Profile()

    def file(self, name, text='x'):
        path = self.dir / name
        path.write_text(text, encoding='utf-8')
        return path

    def test_index_files_makes_uploads_searchable_and_skips_unsupported(self):
        doc = self.file('Sözleşme.pdf'); other = self.file('resim.png'); broken = self.file('bos.pdf')

        def read(path, **kwargs):
            return 'Taraflar\fKİRA BEDELİ aylık 15.000 TL ödenir.' if Path(path).name == 'Sözleşme.pdf' else ''
        with patch.object(docs, 'read_document', side_effect=read):
            done = kb.index_files(self.profile, [doc, other, broken])
        self.assertEqual(done, 1)   # png desteklenmez, boş pdf okunamaz ve atlanır
        hits = kb.file_hits(self.profile, 'kira bedeli ne kadar?')
        self.assertEqual([h['name'] for h in hits], ['Sözleşme.pdf'])
        self.assertEqual(hits[0]['path'], str(doc))
        self.assertIn('15.000 TL', hits[0]['snippet'])
        self.assertEqual(hits[0]['where'], 'sayfa 2')

    def test_each_file_appears_once_and_no_match_is_empty(self):
        doc = self.file('Rapor.docx')
        with patch.object(docs, 'read_document', return_value='vida vida vida\fvida somun\fvida cıvata'):
            kb.index_files(self.profile, [doc])
        self.assertEqual(len(kb.file_hits(self.profile, 'vida')), 1)
        self.assertEqual(kb.file_hits(self.profile, 'zzzyyyxxx'), [])

    def test_scoped_search_reads_selected_folder_not_other_documents(self):
        from types import SimpleNamespace
        from web_files import WebFiles
        desktop=self.dir/'Desktop';desktop.mkdir()
        documents=self.dir/'Documents';documents.mkdir()
        upload=documents/'Jarvis Dosyaları';upload.mkdir()
        (desktop/'target.txt').write_text('ortak aranan metin',encoding='utf8')
        (documents/'wrong.txt').write_text('ortak aranan metin',encoding='utf8')
        (upload/'upload.txt').write_text('ortak aranan metin',encoding='utf8')
        bridge=WebFiles();bridge._runtime=SimpleNamespace()
        with patch.object(nxapi,'FILES_DIR',upload), patch.object(nxapi,'_roots',return_value=[upload,desktop,documents]), patch.object(nxapi,'home_folder',side_effect=lambda n:desktop if n=='Desktop' else documents if n=='Documents' else None):
            listed=bridge.files_scope(2)
            self.assertEqual([x['name'] for x in listed['files']],['wrong.txt'])
            hits=bridge.files_scope_search(1,'aranan metin')
            self.assertEqual([x['name'] for x in hits['files']],['target.txt'])
            self.assertFalse(hits['limited'])

    def test_paging_and_name_search_reuse_root_snapshot_until_refresh(self):
        from web_files import WebFiles
        root=self.dir/'Desktop';root.mkdir()
        for i in range(101):
            (root/f'doc{i:03}.txt').write_text('hello',encoding='utf8')
        with patch.object(nxapi,'_roots',return_value=[root]),patch.object(nxapi,'home_folder',return_value=root),patch.object(nxapi,'_SCOPE_CACHE',{}),patch.object(nxapi,'_scan_files',wraps=nxapi._scan_files) as scan:
            bridge=WebFiles()
            first=bridge.files_scope(1)
            second=bridge.files_scope(1,offset=100)
            self.assertEqual((len(first['files']),len(second['files'])),(100,1))
            self.assertEqual(len({r['path'] for r in first['files']+second['files']}),101)
            self.assertEqual(bridge.files_scope(1,'doc100')['total'],1)
            self.assertEqual(scan.call_count,1)
            bridge.files_scope(1,force=True)
            self.assertEqual(scan.call_count,2)

    def test_supported_extensions_are_visible_in_scoped_listing(self):
        from web_files import WebFiles
        root=self.dir/'Desktop';root.mkdir()
        for ext in ('xlsm','html','htm'):
            (root/f'file.{ext}').write_text('content',encoding='utf8')
        with patch.object(nxapi,'_roots',return_value=[root]),patch.object(nxapi,'home_folder',return_value=root),patch.object(nxapi,'_SCOPE_CACHE',{}):
            self.assertEqual({r['ext'] for r in WebFiles().files_scope(1)['files']},{'xlsm','html','htm'})

    def test_profile_uploads_are_separate_and_not_discovered_through_parent(self):
        from io import BytesIO
        from modules import llm
        base=self.dir/'Jarvis Dosyaları'
        with patch.object(nxapi,'FILES_DIR',base),patch.object(nxapi,'_roots',return_value=[base]),patch.object(nxapi,'_SCOPE_CACHE',{}):
            a=nxapi.save_upload_stream('same.txt',BytesIO(b'alice only'),owner='alice')
            b=nxapi.save_upload_stream('same.txt',BytesIO(b'bob only'),owner='bob')
            self.assertNotEqual(a,b)
            self.assertEqual(a.name,b.name)
            with llm.owner_context('alice'):
                self.assertEqual(nxapi.allowed(a),a.resolve())
                self.assertIsNone(nxapi.allowed(b))
                self.assertEqual([r['path'] for r in nxapi.scoped_files(0,owner='alice')['files']],[str(a)])
                self.assertEqual([r['path'] for r in nxapi.scoped_files(6,owner='alice')['files']],[str(a)])
            with llm.owner_context('bob'):
                self.assertIsNone(nxapi.allowed(a))
                self.assertEqual(nxapi.allowed(b),b.resolve())
                self.assertEqual([r['path'] for r in nxapi.scoped_files(0,owner='bob')['files']],[str(b)])
            self.assertEqual(nxapi._scan_files([base]),[])

    def test_profile_upload_is_found_by_existing_file_commands_only_for_its_owner(self):
        from io import BytesIO
        from modules import llm, file_ops, files, file_worker
        base=self.dir/'Jarvis Dosyaları'
        with patch.object(nxapi,'FILES_DIR',base),patch.object(files,'folder_path',return_value=None):
            a=nxapi.save_upload_stream('same.txt',BytesIO(b'alice only'),owner='alice')
            b=nxapi.save_upload_stream('same.txt',BytesIO(b'bob only'),owner='bob')
            with llm.owner_context('alice'):
                self.assertEqual(file_ops._find('same.txt'),[a])
                self.assertTrue(file_worker._is_within_allowed(a))
                self.assertFalse(file_worker._is_within_allowed(b))
            with llm.owner_context('bob'):
                self.assertEqual(file_ops._find('same.txt'),[b])
                self.assertFalse(file_worker._is_within_allowed(a))
                self.assertTrue(file_worker._is_within_allowed(b))
                self.assertIn('izinli konumda değil',file_ops.execute_typed('rename',owner='bob',path=str(a),name='other.txt'))
            self.assertTrue(a.exists())
            self.assertTrue(b.exists())

    def test_phone_search_and_proof_respect_explicit_owner_and_budget(self):
        from io import BytesIO
        from types import SimpleNamespace
        from modules import llm, filesend, requests_state
        base=self.dir/'Jarvis Dosyaları'
        with patch.object(nxapi,'FILES_DIR',base),patch.object(Path,'home',return_value=self.dir):
            a=nxapi.save_upload_stream('same.txt',BytesIO(b'alice'),owner='alice')
            b=nxapi.save_upload_stream('same.txt',BytesIO(b'bob'),owner='bob')
            with llm.owner_context('alice'):
                self.assertEqual(filesend.find('same'),[a])
                self.assertIsNone(filesend._file_proof(b))
                with patch.object(filesend,'_exe') as exe:
                    self.assertIn('başka bir profile',filesend.send(b))
                    exe.assert_not_called()
                with patch.object(filesend,'_exe',return_value='tailscale'),patch.object(filesend,'phone_target',return_value=('100.64.0.1','test')),patch.object(requests_state,'allow_long_operation') as budget,patch.object(filesend.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as transfer:
                    self.assertIn('gönderildi',filesend.send(a))
                    budget.assert_called_once_with(630)
                    self.assertEqual(transfer.call_args.kwargs['timeout'],600)
            with llm.owner_context('bob'):
                self.assertEqual(filesend.find('same'),[b])
                self.assertIsNone(filesend._file_proof(a))
                with patch.object(filesend,'send',return_value='sent') as sent:
                    self.assertEqual(filesend.transfer_typed('alice','search','same'),'sent')
                    sent.assert_called_once_with(a)

    def test_brain_and_both_file_surfaces_share_the_same_owner_snapshot(self):
        from io import BytesIO
        from modules import brain_candidates
        base=self.dir/'Jarvis Dosyaları'
        with patch.object(nxapi,'FILES_DIR',base),patch.object(nxapi,'_roots',return_value=[base]),patch.object(nxapi,'_SCOPE_CACHE',{}),patch.object(nxapi,'_scan_files',wraps=nxapi._scan_files) as scan:
            a=nxapi.save_upload_stream('same.txt',BytesIO(b'alice'),owner='alice')
            b=nxapi.save_upload_stream('same.txt',BytesIO(b'bob'),owner='bob')
            self.assertEqual(nxapi.scoped_files(6,owner='alice')['files'][0]['path'],str(a))
            self.assertEqual(nxapi.list_files(owner='alice')['files'][0]['path'],str(a))
            self.assertEqual(brain_candidates._default_file_reader(limit=10,owner='alice')[0]['path'],str(a))
            self.assertEqual(scan.call_count,1)
            self.assertEqual(list(brain_candidates._cached_file_reader(limit=10,owner='bob')),[])
            self.assertEqual(scan.call_count,1)
            self.assertEqual(brain_candidates._default_file_reader(limit=10,owner='bob')[0]['path'],str(b))
            self.assertEqual(scan.call_count,2)

    def test_upload_and_folder_import_invalidate_shared_snapshot(self):
        from io import BytesIO
        from modules import brain_candidates
        base = self.dir / 'Jarvis Dosyaları'
        source = self.dir / 'project'
        source.mkdir()
        (source / 'readme.txt').write_text('first', encoding='utf8')
        with patch.object(nxapi, 'FILES_DIR', base), patch.object(nxapi, '_roots', return_value=[base]), patch.object(nxapi, '_SCOPE_CACHE', {}), patch.object(nxapi, '_SCAN_TOKENS', {}):
            self.assertEqual(nxapi.scoped_files(6, owner='alice')['files'], [])
            self.assertEqual(nxapi.cached_file_rows('alice'), [])
            upload = nxapi.save_upload_stream('new.txt', BytesIO(b'new'), owner='alice')
            self.assertIsNone(nxapi.cached_file_rows('alice'))
            self.assertEqual(brain_candidates._default_file_reader(limit=10, owner='alice')[0]['path'], str(upload))
            first = nxapi.import_folder(str(source), owner='alice')
            self.assertIsNone(nxapi.cached_file_rows('alice'))
            self.assertEqual(first['ok'], 1)
            self.assertEqual({r['name'] for r in nxapi.list_files(owner='alice')['files']}, {'new.txt', 'readme.txt'})
            (source / 'readme.txt').write_text('second', encoding='utf8')
            second = nxapi.import_folder(str(source), owner='alice')
            self.assertNotEqual(first['dir'], second['dir'])
            self.assertEqual((Path(first['dir']) / 'readme.txt').read_text(encoding='utf8'), 'first')
            self.assertEqual((Path(second['dir']) / 'readme.txt').read_text(encoding='utf8'), 'second')
            self.assertEqual(len(nxapi.scoped_files(6, owner='alice')['files']), 3)
            self.assertEqual(nxapi.scoped_files(6, owner='bob')['files'], [])

    def test_scan_started_before_upload_cannot_republish_stale_inventory(self):
        from io import BytesIO
        base = self.dir / 'Jarvis Dosyaları'
        scan = nxapi._scan_files
        def old_scan(*args, **kwargs):
            rows = scan(*args, **kwargs)
            nxapi.save_upload_stream('new.txt', BytesIO(b'new'), owner='alice')
            return rows
        with patch.object(nxapi, 'FILES_DIR', base), patch.object(nxapi, '_roots', return_value=[base]), patch.object(nxapi, '_SCOPE_CACHE', {}), patch.object(nxapi, '_SCAN_TOKENS', {}):
            with patch.object(nxapi, '_scan_files', side_effect=old_scan):
                self.assertEqual(nxapi.scoped_files(6, owner='alice')['files'], [])
            self.assertIsNone(nxapi.cached_file_rows('alice'))
            self.assertEqual([r['name'] for r in nxapi.scoped_files(6, owner='alice')['files']], ['new.txt'])

    def test_folder_import_reports_limit_without_overwriting_originals(self):
        base=self.dir/'Jarvis Dosyaları'
        source=self.dir/'project';source.mkdir()
        for i in range(301):
            (source/f'{i:03}.txt').write_text('x',encoding='utf8')
        with patch.object(nxapi,'FILES_DIR',base),patch.object(nxapi,'_SCOPE_CACHE',{}),patch.object(nxapi,'_SCAN_TOKENS',{}):
            result=nxapi.import_folder(str(source),owner='alice')
            self.assertTrue(result['limited'])
            self.assertEqual((result['ok'],result['total']),(300,300))
            self.assertEqual(len(list(Path(result['dir']).glob('*.txt'))),300)
            self.assertEqual(len(list(source.glob('*.txt'))),301)

    def test_folder_import_does_not_follow_links_outside_selected_folder(self):
        source=self.dir/'project';source.mkdir()
        safe=source/'safe.txt';safe.write_text('safe',encoding='utf8')
        outside=self.file('outside.txt','outside')
        try:
            (source/'alias.txt').symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest('Sembolik bağ oluşturulamıyor.')
        self.assertEqual(nxapi.folder_files(str(source)),[safe])

    def test_describe_file_matches_list_row_shape(self):
        path = self.file('not.txt', 'merhaba')
        row = nxapi.describe_file(path)
        for key in ('path', 'name', 'ext', 'cat', 'size', 'mtime', 'folder', 'mine', 'where'):
            self.assertIn(key, row)
        self.assertEqual((row['name'], row['ext']), ('not.txt', 'txt'))
        self.assertIsNone(nxapi.describe_file(self.dir / 'yok.pdf'))


if __name__ == '__main__':
    unittest.main()
