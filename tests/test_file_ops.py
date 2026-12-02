"""Tek dosya işlemleri gerçek (geçici) klasörlerde denenir; kullanıcının dosyalarına dokunulmaz."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import file_ops, files, llm, permission_audit, permission_policy, requests_state


class FileOpsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        token = llm._key_context.set('alice'); self.addCleanup(llm._key_context.reset, token)
        token = requests_state._current.set(None); self.addCleanup(requests_state._current.reset, token)
        self.enterContext(patch.object(permission_policy, 'ROOT', self.home / 'policy'))
        self.enterContext(patch.object(permission_audit, 'DATA_DIR', self.home))
        for name in ('Downloads', 'Desktop', 'Documents', 'Pictures'):
            (self.home / name).mkdir()
        self.enterContext(patch.object(files.Path, 'home', return_value=self.home))
        self.enterContext(patch.object(file_ops.Path, 'home', return_value=self.home))
        self.enterContext(patch.object(file_ops, 'DATA_DIR', self.home))
        self.downloads, self.desktop, self.documents = self.home / 'Downloads', self.home / 'Desktop', self.home / 'Documents'

    def write(self, folder, name, text='x'):
        path = folder / name
        path.write_text(text, encoding='utf-8')
        return path

    def test_typed_mutations_and_undo_refresh_existing_inventory(self):
        from modules import nxapi
        base = self.documents / 'Jarvis Dosyaları'
        roots = [base, self.desktop, self.documents, self.downloads]
        with patch.object(nxapi, 'FILES_DIR', base), patch.object(nxapi, '_roots', return_value=roots), patch.object(nxapi, '_SCOPE_CACHE', {}), patch.object(nxapi, '_SCAN_TOKENS', {}):
            def names():
                return {r['name']: r['path'] for r in nxapi.scoped_files(6, owner='alice')['files']}
            self.assertEqual(names(), {})
            self.assertIn('oluşturdum', file_ops.execute_typed('create', owner='alice', folder='masaüstü', name='not', content='test'))
            original = self.desktop / 'not.txt'
            self.assertEqual(names(), {'not.txt': str(original)})
            self.assertIn('yaptım', file_ops.execute_typed('rename', owner='alice', path=str(original), name='yeni'))
            renamed = self.desktop / 'yeni.txt'
            self.assertEqual(names(), {'yeni.txt': str(renamed)})
            self.assertIn('taşıdım', file_ops.execute_typed('move', owner='alice', path=str(renamed), folder='belgeler'))
            self.assertEqual(names(), {'yeni.txt': str(self.documents / 'yeni.txt')})
            self.assertIn('geri aldım', file_ops.execute_typed('undo', owner='alice'))
            self.assertEqual(names(), {'yeni.txt': str(renamed)})

    def test_panel_mutations_record_actual_targets_and_owner(self):
        from modules import nxapi
        base=self.documents / "Jarvis Dosyaları"
        with patch.object(nxapi,"FILES_DIR",base), \
             patch.object(requests_state,"_journal",self.home/"requests.json"), \
             patch.object(requests_state,"_records",{}):
            def run(rid,operation,**kwargs):
                self.assertTrue(requests_state.register("alice",rid,panel={"operation":operation,"name":"test"}))
                with requests_state.activate("alice",rid):
                    result=file_ops.execute_typed(operation,owner="alice",**kwargs)
                return result
            def paths(rid):
                self.assertEqual(requests_state.panel_outputs("bob",rid),[])
                return [x["path"] for x in requests_state.panel_outputs("alice",rid)]
            existing=self.write(self.desktop,"not.txt","existing")
            self.assertIn("oluşturdum",run("create","create",folder="masaüstü",name="not",content="new"))
            created=self.desktop/"not (1).txt"
            self.assertEqual(paths("create"),[str(created.resolve())])
            self.assertEqual(existing.read_text(),"existing")
            self.assertIn("yaptım",run("rename","rename",path=str(created),name="yeni"))
            renamed=self.desktop/"yeni.txt"
            self.assertEqual(paths("rename"),[str(renamed.resolve())])
            self.assertIn("taşıdım",run("move","move",path=str(renamed),folder="belgeler"))
            moved=self.documents/"yeni.txt"
            self.assertEqual(paths("move"),[str(moved.resolve())])
            self.assertIn("geri aldım",run("undo","undo"))
            self.assertEqual(paths("undo"),[str(renamed.resolve())])
            self.assertFalse(moved.exists())
            run("invalid","rename",path=str(renamed),name="not.txt")
            self.assertEqual(paths("invalid"),[])
            self.assertTrue(renamed.exists())

    def test_move_by_name_without_extension_and_turkish_suffixes(self):
        for command in ('rapor dosyasını belgelere taşı', 'rapor.pdf dosyasını belgelere taşı', "rapor'u belgelere taşı",
                        'indirilenlerdeki rapor dosyasını belgeler klasörüne taşı', 'lütfen Rapor dosyasını Belgelere taşır mısın'):
            with self.subTest(command=command):
                source = self.write(self.downloads, 'rapor.pdf')
                reply = file_ops.handle(command)
                self.assertIn('taşıdım', reply)
                self.assertFalse(source.exists())
                self.assertTrue((self.documents / 'rapor.pdf').exists())
                (self.documents / 'rapor.pdf').unlink()

    def test_move_never_overwrites_and_undo_restores(self):
        self.write(self.documents, 'rapor.pdf', 'eski')
        self.write(self.downloads, 'rapor.pdf', 'yeni')
        self.assertIn('taşıdım', file_ops.handle('indirilenlerdeki rapor dosyasını belgelere taşı'))
        self.assertEqual((self.documents / 'rapor.pdf').read_text(encoding='utf-8'), 'eski')
        self.assertEqual((self.documents / 'rapor (1).pdf').read_text(encoding='utf-8'), 'yeni')
        self.assertIn('geri aldım', file_ops.handle('son dosya işlemini geri al'))
        self.assertTrue((self.downloads / 'rapor.pdf').exists())
        self.assertFalse((self.documents / 'rapor (1).pdf').exists())
        self.assertIn('yok', file_ops.handle('son dosya işlemini geri al'))

    def test_missing_ambiguous_and_same_folder_are_reported_not_guessed(self):
        self.assertIn('bulamadım', file_ops.handle('yok dosyasını belgelere taşı'))
        self.write(self.downloads, 'plan.txt'); self.write(self.desktop, 'plan.txt')
        self.assertIn('Birden fazla', file_ops.handle('plan dosyasını belgelere taşı'))
        self.assertTrue((self.downloads / 'plan.txt').exists() and (self.desktop / 'plan.txt').exists())
        self.assertIn('zaten', file_ops.handle('masaüstündeki plan dosyasını masaüstüne taşı'))

    def test_rename_keeps_extension_refuses_overwrite_and_bad_names(self):
        source = self.write(self.desktop, 'eski.docx')
        self.assertIn('yaptım', file_ops.handle('eski dosyasının adını Yeni Rapor yap'))
        self.assertTrue((self.desktop / 'Yeni Rapor.docx').exists() and not source.exists())
        self.write(self.desktop, 'baska.docx')
        self.assertIn('zaten var', file_ops.handle('baska dosyasının adını Yeni Rapor yap'))
        self.assertTrue((self.desktop / 'baska.docx').exists())
        for bad in ('a/b', 'a:b', 'con', 'x?'):
            with self.subTest(bad=bad):
                reply = file_ops.handle('baska dosyasının adını %s yap' % bad)
                self.assertTrue(reply.startswith(('Yeni ad geçersiz', 'Bu ad Windows')) or 'bulamadım' in reply, reply)
        self.assertTrue((self.desktop / 'baska.docx').exists())

    def test_rename_undo(self):
        self.write(self.desktop, 'eski.txt')
        file_ops.handle('eski dosyasının adını yeni yap')
        self.assertTrue((self.desktop / 'yeni.txt').exists())
        self.assertIn('geri aldım', file_ops.handle('son dosya işlemini geri al'))
        self.assertTrue((self.desktop / 'eski.txt').exists())

    def test_create_text_file_with_content_never_overwrites_and_can_be_undone(self):
        reply = file_ops.handle('masaüstüne alışveriş adında bir metin dosyası oluştur ve içine süt ekmek yaz')
        self.assertIn('oluşturdum', reply)
        self.assertEqual((self.desktop / 'alışveriş.txt').read_text(encoding='utf-8'), 'süt ekmek\n')
        file_ops.handle('masaüstüne alışveriş adında bir metin dosyası oluştur')
        self.assertEqual((self.desktop / 'alışveriş.txt').read_text(encoding='utf-8'), 'süt ekmek\n')
        self.assertTrue((self.desktop / 'alışveriş (1).txt').exists())
        self.assertIn('geri aldım', file_ops.handle('son dosya işlemini geri al'))
        self.assertFalse((self.desktop / 'alışveriş (1).txt').exists())
        self.assertTrue((self.desktop / 'alışveriş.txt').exists())

    def test_undo_never_deletes_a_text_file_the_user_edited_afterwards(self):
        file_ops.handle('masaüstüne not adında bir metin dosyası oluştur ve içine merhaba yaz')
        created = self.desktop / 'not.txt'
        created.write_text('kullanıcı düzenledi', encoding='utf-8')
        self.assertIn('dokunmadım', file_ops.handle('son dosya işlemini geri al'))
        self.assertEqual(created.read_text(encoding='utf-8'), 'kullanıcı düzenledi')

    def test_undo_record_is_per_user(self):
        self.write(self.downloads, 'rapor.pdf')
        file_ops.handle('rapor dosyasını belgelere taşı', 'alice')
        token = llm._key_context.set('bob')
        try:
            self.assertIn('yok', file_ops.handle('son dosya işlemini geri al', 'bob'))
        finally:
            llm._key_context.reset(token)
        self.assertTrue((self.documents / 'rapor.pdf').exists())
        self.assertIn('geri aldım', file_ops.handle('son dosya işlemini geri al', 'alice'))
        self.assertTrue((self.downloads / 'rapor.pdf').exists())

    def test_only_known_folders_and_unrelated_sentences_are_ignored(self):
        self.write(self.downloads, 'rapor.pdf')
        for command in ('rapor dosyasını sisteme taşı', 'bu işi yarına taşı', 'rapor dosyasını sil', 'toplantıyı belgelere taşı'):
            with self.subTest(command=command):
                reply = file_ops.handle(command)
                self.assertTrue(reply is None or 'bulamadım' in reply)
        self.assertTrue((self.downloads / 'rapor.pdf').exists())


    def test_undo_keeps_record_when_moved_file_was_replaced_or_edited(self):
        self.write(self.downloads, 'rapor.pdf', 'original')
        file_ops.handle('rapor dosyasını belgelere taşı')
        moved = self.documents / 'rapor.pdf'
        moved.write_text('user replacement', encoding='utf-8')
        self.assertIn('dokunmadım', file_ops.handle('son dosya işlemini geri al'))
        self.assertEqual(moved.read_text(encoding='utf-8'), 'user replacement')
        self.assertTrue(file_ops._undo_path('alice').exists())

    def test_undo_keeps_record_when_original_location_is_occupied(self):
        self.write(self.downloads, 'rapor.pdf', 'original')
        file_ops.handle('rapor dosyasını belgelere taşı')
        moved = self.documents / 'rapor.pdf'
        self.write(self.downloads, 'rapor.pdf', 'new occupant')
        self.assertIn('dokunmadım', file_ops.handle('son dosya işlemini geri al'))
        self.assertEqual(moved.read_text(encoding='utf-8'), 'original')
        self.assertEqual((self.downloads / 'rapor.pdf').read_text(encoding='utf-8'), 'new occupant')
        self.assertTrue(file_ops._undo_path('alice').exists())

    def test_undo_keeps_missing_destination_record_for_retry(self):
        self.write(self.downloads, 'rapor.pdf', 'original')
        file_ops.handle('rapor dosyasını belgelere taşı')
        (self.documents / 'rapor.pdf').unlink()
        self.assertIn('dokunmadım', file_ops.handle('son dosya işlemini geri al'))
        self.assertTrue(file_ops._undo_path('alice').exists())

    def test_undo_removes_only_completed_entries_from_partial_ledger(self):
        first = self.documents / 'first.txt'
        second = self.documents / 'second.txt'
        first.write_text('first', encoding='utf-8')
        second.write_text('second', encoding='utf-8')
        old_first = self.downloads / 'first.txt'
        old_second = self.downloads / 'second.txt'
        old_second.write_text('occupied', encoding='utf-8')
        file_ops._record([[str(first), str(old_first), file_ops._digest(first)],
                          [str(second), str(old_second), file_ops._digest(second)]], 'alice')
        self.assertIn('kısmen', file_ops.undo('alice'))
        self.assertTrue(old_first.exists())
        self.assertTrue(second.exists())
        remaining = __import__('json').loads(file_ops._undo_path('alice').read_text(encoding='utf-8'))
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0][0], str(second))


    def test_legacy_undo_record_without_digest_never_moves_unverified_file(self):
        moved = self.documents / 'legacy.txt'
        original = self.downloads / 'legacy.txt'
        moved.write_text('legacy content', encoding='utf-8')
        file_ops._record([[str(moved), str(original)]], 'alice')
        self.assertIn('dokunmadım', file_ops.undo('alice'))
        self.assertFalse(original.exists())
        self.assertEqual(moved.read_text(encoding='utf-8'), 'legacy content')
        self.assertTrue(file_ops._undo_path('alice').exists())


    def test_long_owner_receipts_are_unique_and_old_shared_alias_fails_closed(self):
        """Two distinct valid owner IDs cannot share a truncated undo journal."""
        from modules import file_resource_guard
        prefix = 'longowner' * 8
        a, b = prefix + '-alpha', prefix + '-beta'
        self.assertLessEqual(len(a), 100)
        self.assertLessEqual(len(b), 100)
        self.assertNotEqual(file_ops._undo_path(a), file_ops._undo_path(b))
        self.assertEqual(file_ops._legacy_undo_path(a),
                         file_ops._legacy_undo_path(b))
        self.assertNotEqual(files._undo_file(a), files._undo_file(b))
        self.assertEqual(files._legacy_undo_file(a),
                         files._legacy_undo_file(b))
        self.assertEqual(file_resource_guard.receipt_owner_suffixes('alice'),
                         ('alice', 'alice'))
        self.assertEqual(file_ops._undo_path('alice'),
                         self.home / 'file_op_undo_alice.json')
        old = file_ops._legacy_undo_path(a)
        old.write_text('[["not-known","not-owned"]]', encoding='utf-8')
        source = self.write(self.desktop, 'long-owner.txt')
        with patch.object(file_ops, '_permission_decision', return_value=None):
            reply = file_ops.execute_typed(
                'rename', owner=a, path=str(source), name='new-name',
            )
        self.assertIn('sahibi belirsiz', reply)
        self.assertTrue(source.exists())
        self.assertFalse((self.desktop / 'new-name.txt').exists())
        self.assertFalse(file_ops._undo_path(a).exists())
        self.assertFalse(file_ops._undo_path(b).exists())
        self.assertEqual(old.read_text(encoding='utf-8'),
                         '[["not-known","not-owned"]]')
        with patch.object(files, 'DATA_DIR', self.home):
            old_bulk = files._legacy_undo_file(a)
            old_bulk.write_text('[["unknown","foreign"]]', encoding='utf-8')
            destination = self.documents / 'long-owner.txt'
            with self.assertRaisesRegex(ValueError, 'sahibi belirsiz'):
                files.apply_organize([(source, destination)], a)
            self.assertTrue(source.exists())
            self.assertFalse(destination.exists())
            self.assertFalse(files._undo_file(a).exists())
            self.assertFalse(files._undo_file(b).exists())
            self.assertEqual(old_bulk.read_text(encoding='utf-8'),
                             '[["unknown","foreign"]]')

    def test_typed_file_mutation_executor_moves_renames_creates_and_undoes(self):
        source = self.write(self.downloads, 'typed.pdf', 'typed original')
        moved_reply = file_ops.execute_typed('move', owner='alice', path=str(source), folder='belgeler')
        self.assertIn('taşıdım', moved_reply)
        moved = self.documents / 'typed.pdf'
        self.assertEqual(moved.read_text(encoding='utf-8'), 'typed original')
        self.assertIn('geri aldım', file_ops.execute_typed('undo', owner='alice'))
        self.assertTrue(source.exists())

        file_ops.execute_typed('move', owner='alice', path=str(source), folder='belgeler')
        moved = self.documents / 'typed.pdf'
        rename_reply = file_ops.execute_typed('rename', owner='alice', path=str(moved), name='new typed')
        self.assertIn('adını', rename_reply)
        renamed = self.documents / 'new typed.pdf'
        self.assertTrue(renamed.exists())
        self.assertIn('geri aldım', file_ops.execute_typed('undo', owner='alice'))
        self.assertTrue(moved.exists())
        self.assertFalse(renamed.exists())

        create_reply = file_ops.execute_typed('create', owner='alice', folder='masaüstü',
                                              name='typed note', content='hello')
        self.assertIn('oluşturdum', create_reply)
        self.assertEqual((self.desktop / 'typed note.txt').read_text(encoding='utf-8'), 'hello' + chr(10))
        self.assertIn('geri aldım', file_ops.execute_typed('undo', owner='alice'))
        self.assertFalse((self.desktop / 'typed note.txt').exists())

    def test_typed_mutations_use_explicit_nested_source_not_same_named_root_file(self):
        nested=self.documents/"Proje"/"Plan"
        nested.mkdir(parents=True)
        root_file=self.write(self.documents,"rapor.txt","root")
        source=self.write(nested,"rapor.txt","nested")
        self.assertIn("yaptım",file_ops.execute_typed("rename",owner="alice",path=str(source),name="yeni"))
        renamed=nested/"yeni.txt"
        self.assertFalse(source.exists())
        self.assertEqual(renamed.read_text(),"nested")
        self.assertIn("taşıdım",file_ops.execute_typed("move",owner="alice",path=str(renamed),folder="masaüstü"))
        self.assertEqual((self.desktop/"yeni.txt").read_text(),"nested")
        self.assertEqual(root_file.read_text(),"root")
        self.assertFalse(renamed.exists())

    def test_typed_file_mutation_executor_rejects_outside_root_source(self):
        outside = self.home / 'outside.txt'
        outside.write_text('do not move', encoding='utf-8')
        reply = file_ops.execute_typed('move', owner='alice', path=str(outside), folder='belgeler')
        self.assertIn('izinli konumda değil', reply)
        self.assertTrue(outside.exists())
        self.assertFalse((self.documents / 'outside.txt').exists())


if __name__ == '__main__':
    unittest.main()
