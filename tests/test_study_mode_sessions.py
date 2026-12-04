import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from modules import study


class Profile:
    slug = 'mode-session-fixture'
    def __init__(self):
        self.data = {'study': {'mode': 'source', 'docs': [
            {'id': 1, 'title': 'Hücre.txt', 'kind': 'book'},
            {'id': 2, 'title': 'Motor.txt', 'kind': 'book'}]}}
    def save(self):
        pass


class StudyModeSessionTests(unittest.TestCase):
    def setUp(self):
        self.p = Profile()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = patch.object(study, 'ROOT', Path(self.tmp.name))
        self.root.start(); self.addCleanup(self.root.stop)
        d = Path(self.tmp.name) / self.p.slug
        d.mkdir()
        (d / '1.txt').write_text('Hücre zarı seçici geçirgendir.\n\nÇekirdek kalıtsal bilgiyi taşır.', encoding='utf8')
        (d / '2.txt').write_text('Motor statoru manyetik alan oluşturur.', encoding='utf8')

    def test_source_short_answer_keeps_question_and_selected_source(self):
        with patch.object(study.llm, 'ask', side_effect=['Hücre zarının görevi nedir?', 'Doğru, seçici geçirgenlik.']) as model:
            study.ask_source(self.p, 'Bir soru sor', 1, 'source')
            reply = study.ask_source(self.p, 'Seçici geçirgenlik', 1, 'source')
            self.assertIn('Hücre zarının görevi nedir?', model.call_args.args[0])
            self.assertNotIn('Motor statoru', model.call_args.args[0])
            self.assertEqual(len(reply['turns']), 4)

    def test_selected_text_is_verified_and_keeps_only_same_selection_history(self):
        from modules import study_preview
        view=study_preview.source(self.p,1)
        selected={'text_id':view['text_id'],'text':'Hücre zarı seçici geçirgendir.'}
        with patch.object(study.llm,'ask',side_effect=['Zar açıklaması','Daha sade','Çekirdek açıklaması']) as model:
            reply=study.ask_source(self.p,'Anlat',1,'source',selected)
            self.assertIn('Seçili metin',reply['text'])
            self.assertNotIn('Çekirdek kalıtsal',model.call_args.args[0])
            study.ask_source(self.p,'Daha basit anlat',1,'source',selected)
            self.assertIn('Zar açıklaması',model.call_args.args[0])
            study.ask_source(self.p,'Anlat',1,'source',{**selected,'text':'Çekirdek kalıtsal bilgiyi taşır.'})
            self.assertNotIn('Zar açıklaması',model.call_args.args[0])
            for bad in ({**selected,'text':'Uydurulan metin'}, {**selected,'text_id':'text:bad'}):
                with self.assertRaises(ValueError):study.ask_source(self.p,'Anlat',1,'source',bad)
            with self.assertRaises(ValueError):study.ask_source(self.p,'Anlat',2,'source',selected)
            self.assertEqual(model.call_count,3)

    def test_source_switch_drops_other_document_conversation(self):
        with patch.object(study.llm, 'ask', return_value='Hücreye özel eski yanıt'):
            study.ask_source(self.p, '', 1, 'source')
        with patch.object(study.llm, 'ask', return_value='Motor açıklaması') as model:
            study.ask_source(self.p, '', 2, 'source')
            self.assertNotIn('Hücreye özel eski yanıt', model.call_args.args[0])

    def test_next_section_advances_and_end_is_visible_without_model(self):
        with patch.object(study, '_chunks', return_value=['Hücre zarı', 'Çekirdek']), patch.object(study.llm, 'ask', return_value='Açıklama') as model:
            study.ask_source(self.p, '', 1, 'source')
            reply = study.ask_source(self.p, 'sonraki bölüm', 1, 'source')
            self.assertEqual(reply['section'], 2)
            self.assertIn('[Bölüm 2] Çekirdek', model.call_args.args[0])
            last = study.ask_source(self.p, 'sonraki bölüm', 1, 'source')
            self.assertIn('son bölüm', last['turns'][-1]['text'])
            self.assertEqual(model.call_count, 2)

    def test_source_response_cannot_restore_old_context_after_mode_change(self):
        def model(*args, **kwargs):
            study.set_mode(self.p,'teacher')
            return 'Geç yanıt'
        with patch.object(study.llm,'ask',side_effect=model):
            with self.assertRaisesRegex(ValueError,'modu değişti'):
                study.ask_source(self.p,'Anlat',1,'source')
        self.assertNotIn('source_session',self.p.data['study'])
        self.assertEqual(study.status(self.p)['mode'],'teacher')

    def test_deleted_source_cannot_be_restored_by_late_response(self):
        def model(*args, **kwargs):
            study.remove(self.p, 1)
            return 'Geç yanıt'
        with patch.object(study.llm, 'ask', side_effect=model):
            with self.assertRaisesRegex(ValueError, 'kaldırıldı'):
                study.ask_source(self.p, '', 1, 'source')
        self.assertNotIn('source_session', self.p.data['study'])

    def test_source_save_failure_preserves_previous_document_and_conversation(self):
        from copy import deepcopy
        with patch.object(study.llm, 'ask', return_value='İlk kaynak'):
            study.ask_source(self.p, 'Anlat', 1, 'source')
        state = self.p.data['study']
        before = deepcopy(state)
        with patch.object(study.llm, 'ask', return_value='İkinci kaynak'), \
             patch.object(self.p, 'save', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                study.ask_source(self.p, 'Anlat', 2, 'source')
        self.assertEqual(state, before)

    def test_late_source_response_preserves_new_general_lesson(self):
        def late(*args, **kwargs):
            with patch.object(study.llm, 'ask', return_value='Yeni ders'), \
                 patch.object(study, '_search_items', return_value=[]):
                study.lesson(self.p, 'Motor')
            return 'Geç kaynak yanıtı'
        with patch.object(study.llm, 'ask', side_effect=late):
            with self.assertRaisesRegex(ValueError, 'başka bir yanıtla'):
                study.ask_source(self.p, 'Anlat', 1, 'source')
        state = self.p.data['study']
        self.assertEqual(state['lesson_context']['topic'], 'Motor')
        self.assertNotIn('source_session', state)
        self.assertEqual(len(state['progress']), 1)

    def test_mode_status_does_not_hold_profile_lock(self):
        from modules.personalization import _LOCK
        from concurrent.futures import ThreadPoolExecutor
        original = study.status
        def read_status(profile):
            def acquire():
                got = _LOCK.acquire(timeout=1)
                if got:
                    _LOCK.release()
                return got
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertTrue(pool.submit(acquire).result(timeout=2))
            return original(profile)
        with patch.object(study, 'status', side_effect=read_status):
            self.assertEqual(study.set_mode(self.p, 'teacher')['mode'], 'teacher')

    def test_math_followup_keeps_equation_without_biology_topic_lock(self):
        self.p.data['study'].update(mode='math', lesson_context={'topic': 'Hücre'})
        with patch.object(study, '_search_items', return_value=[]), patch('modules.studyexam.focus', return_value=[]), patch.object(study.llm, 'ask', side_effect=['x = 3\nKONU: Denklem', 'Yerine koy: 2 × 3 + 4 = 10\nKONU: Denklem']) as model:
            study.ask(self.p, '2x + 4 = 10', 'math')
            study.ask(self.p, 'Neden 3?', 'math')
            self.assertIn('2x + 4 = 10', model.call_args.args[0])
            self.assertNotIn('AKTİF KONU: Hücre', model.call_args.kwargs['system'])
            self.assertIn('ters işlemle kontrol', model.call_args.kwargs['system'])
            self.assertEqual(len(self.p.data['study']['math_turns']), 4)

    def test_math_bridge_does_not_forward_unrelated_selected_source(self):
        from web_study_sources import WebStudySources
        bridge = WebStudySources()
        bridge._study_dependencies = SimpleNamespace(study=study, current_profile=lambda:self.p, llm=SimpleNamespace(set_user_context=lambda slug:None))
        with patch.object(study, 'ask', return_value='x = 3') as answer, patch.object(study, 'ask_source') as source:
            result = bridge.study_answer_with_context('2x + 4 = 10', 'math', 1)
            answer.assert_called_once_with(self.p, '2x + 4 = 10', 'math')
            source.assert_not_called()
            self.assertEqual(result['text'], 'x = 3')

    def test_native_independent_teacher_ignores_old_lesson_and_books(self):
        self.p.data['study'].update(mode='teacher', lesson_context={'topic':'Hücre'})
        with patch.object(study, '_search_items') as search, patch('modules.studyexam.focus') as focus, patch.object(study.llm, 'ask', return_value='Motor açıklaması\nKONU: Motor') as model:
            study.ask(self.p, 'Elektrik motoru nasıl çalışır?', 'teacher', context={'kind':'new'})
            search.assert_not_called()
            focus.assert_not_called()
            self.assertNotIn('AKTİF KONU: Hücre', model.call_args.kwargs['system'])
            self.assertIn('Elektrik motoru', model.call_args.args[0])
            self.assertEqual(study.last_topic(self.p), 'Motor')

    def test_explicit_native_lesson_uses_existing_topic_lock_and_new_question_releases_it(self):
        self.p.data['study'].update(mode='teacher',lesson_context={'topic':'Eski ders'})
        with patch.object(study,'_search_items') as search,patch('modules.studyexam.focus') as focus,patch.object(study.llm,'ask',side_effect=['Motor anlatımı\nKONU: Motor','Aynı konu\nKONU: Başka konu','Bağımsız cevap\nKONU: Hücre']) as model:
            study.ask(self.p,'Motor','teacher',context={'kind':'lesson','topic':'Motor'})
            self.assertEqual(study.status(self.p)['native_lesson']['topic'],'Motor')
            study.ask(self.p,'Devam et','teacher',context={'kind':'followup','topic':'Motor','question':'sahte','answer':'sahte'})
            self.assertIn('KİLİTLİ DERS KONUSU',model.call_args.kwargs['system'])
            self.assertIn('Motor anlatımı',model.call_args.args[0])
            self.assertNotIn('sahte',model.call_args.args[0])
            self.assertEqual(study.last_topic(self.p),'Motor')
            study.ask(self.p,'Hücre','teacher',context={'kind':'new'})
            self.assertNotIn('KİLİTLİ DERS KONUSU',model.call_args.kwargs['system'])
            self.assertNotIn('lesson_context',self.p.data['study'])
            search.assert_not_called();focus.assert_not_called()

    def test_native_lesson_cannot_reappear_after_mode_switch(self):
        self.p.data['study']['mode']='teacher'
        def change_mode(*args,**kwargs):
            study.set_mode(self.p,'exam')
            return 'Geç yanıt'
        with patch.object(study.llm,'ask',side_effect=change_mode):
            with self.assertRaisesRegex(ValueError,'konusu değişti'):
                study.ask(self.p,'Motor','teacher',context={'kind':'lesson','topic':'Motor'})
        self.assertEqual(study.status(self.p)['native_lesson'],{})

    def test_general_lesson_drops_late_result_after_source_or_mode_change(self):
        for change in (lambda: study.remove(self.p, 1),
                       lambda: study.set_mode(self.p, 'exam'),
                       lambda: study.clear(self.p)):
            with self.subTest(change=change):
                self.p.data['study'].update(mode='teacher', docs=[
                    {'id':1,'title':'Hücre.txt','kind':'book'}], progress=[])
                def late(*args, **kwargs):
                    change()
                    return 'Geç anlatım'
                with patch.object(study, '_search_items', return_value=[]), \
                     patch.object(study.llm, 'ask', side_effect=late):
                    with self.assertRaisesRegex(ValueError, 'oturumu değişti'):
                        study.lesson(self.p, 'Hücre')
                self.assertEqual(self.p.data['study']['progress'], [])
                self.assertNotIn('lesson_context', self.p.data['study'])
                self.assertNotIn('last_topic', self.p.data['study'])

    def test_general_lesson_and_mode_save_failure_restore_previous_state(self):
        from copy import deepcopy
        state = self.p.data['study']
        state.update(mode='teacher', progress=[{'q':'Önceki soru'}],
                     last_topic='Eski', lesson_context={'topic':'Eski','native_mode':'teacher'})
        before = deepcopy(state)
        with patch.object(study, '_search_items', return_value=[]), \
             patch.object(study.llm, 'ask', return_value='Yeni anlatım'), \
             patch.object(self.p, 'save', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                study.lesson(self.p, 'Motor')
            self.assertEqual(state, before)
            with self.assertRaises(OSError):
                study.set_mode(self.p, 'exam')
            self.assertEqual(state, before)

    def test_general_chat_does_not_restore_context_after_clear(self):
        self.p.data['study'].update(mode='teacher', lesson_context={'topic':'Hücre'})
        def late(*args, **kwargs):
            study.clear(self.p)
            return 'Geç cevap'
        with patch.object(study, '_search_items', return_value=[]), \
             patch.object(study.llm, 'ask', side_effect=late):
            with self.assertRaisesRegex(ValueError, 'konusu değişti'):
                study.ask(self.p, 'Devam et')
        state = self.p.data['study']
        self.assertNotIn('last_topic', state)
        self.assertNotIn('lesson_context', state)
        self.assertEqual(state['progress'], [])

    def test_native_chat_save_failure_restores_previous_topic_and_progress(self):
        from copy import deepcopy
        state = self.p.data['study']
        state.update(mode='teacher', last_topic='Eski', progress=[{'q':'Önceki'}],
                     lesson_context={'topic':'Eski','native_mode':'teacher'})
        before = deepcopy(state)
        with patch.object(study.llm, 'ask', return_value='Yeni cevap'), \
             patch.object(self.p, 'save', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                study.ask(self.p, 'Motor', 'teacher', context={'kind':'lesson','topic':'Motor'})
        self.assertEqual(state, before)

    def test_legacy_math_reply_cannot_reappear_after_empty_session_clear(self):
        from modules import math_tutor
        self.p.data['study']['mode'] = 'math'
        def late(*args, **kwargs):
            math_tutor.clear(self.p)
            return 'Geç hesap'
        with patch.object(study, '_search_items', return_value=[]), \
             patch.object(study.llm, 'ask', side_effect=late):
            with self.assertRaisesRegex(ValueError, 'konusu değişti'):
                study.ask(self.p, '2+2', 'math')
        self.assertEqual(self.p.data['study']['math_turns'], [])
        self.assertNotIn('last_topic', self.p.data['study'])

    def test_native_followup_contains_explicit_previous_answer(self):
        self.p.data['study'].update(lesson_context={'topic':'Hücre'})
        context={'kind':'followup','topic':'Motor','question':'Stator nedir?','answer':'Stator sabit parçadır.'}
        with patch.object(study.llm, 'ask', return_value='Daha sade açıklama') as model:
            study.ask(self.p, 'Daha basit anlat.', 'teacher', context=context)
            self.assertIn('Stator sabit parçadır.', model.call_args.args[0])
            self.assertNotIn('AKTİF KONU: Hücre', model.call_args.kwargs['system'])
            self.assertEqual(study.last_topic(self.p), 'Motor')
