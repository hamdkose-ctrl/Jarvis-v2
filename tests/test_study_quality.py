"""Real study files/questions/state; no live model or hardware."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from modules import study,studyexam as exam,llm
from test_study_exam_bank import SAMPLE,_Profile


class StudyQualityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.p=_Profile([{'id':1,'title':'2025.txt','kind':'exam','year':2025,'chars':len(SAMPLE)}])
        for module,name,value in [(study,'ROOT',self.root/'study'),(study,'_jobs',{})]:
            p=patch.object(module,name,value);p.start();self.addCleanup(p.stop)
        (study._dir(self.p)/'1.txt').write_text(SAMPLE)
        self.mk=next(iter(exam.bank(self.p)));self.p.data['study']['courses']=[self.mk]
        self.questions=exam.bank(self.p)[self.mk]['items']
        self.p.data['study']['topics']={self.mk:{q['id']:'Hücre' for q in self.questions}}

    def wait_jobs(self):
        until=time.monotonic()+4
        while any(j['state']=='running' for j in study._jobs.get(self.p.slug,[])) and time.monotonic()<until:threading.Event().wait(.01)
        self.assertFalse(any(j['state']=='running' for j in study._jobs.get(self.p.slug,[])))

    def test_explicit_empty_course_selection_never_suggests_or_analyzes_other_courses(self):
        self.p.data['study']['docs'].append({'id':2,'title':'Biyoloji_1.pdf','kind':'book'})
        self.assertTrue(exam.suggest_courses(self.p))
        exam.set_courses(self.p,[])
        self.assertEqual(exam.selected(self.p),[])
        self.assertIsNone(exam.quiz_next(self.p))
        with patch.object(llm,'ask',side_effect=AssertionError('unselected courses must not be analyzed')):
            result=study.analyze_recent_exams(self.p,True)
        self.assertEqual(result['status'],'select_courses')

    def test_unselected_parsed_booklet_is_not_sent_as_generic_analysis(self):
        self.p.data['study']['courses']=[]
        with patch.object(llm,'ask',side_effect=AssertionError('select the course first')):
            result=study.analyze_recent_exams(self.p,True)
        self.assertEqual(result['status'],'select_courses')

    def test_plan_uses_book_evidence_only_when_available_and_preserves_time_budget(self):
        s=self.p.data['study']
        s['topics'][self.mk]={q['id']:('Hücre' if i<2 else 'Kalıtım') for i,q in enumerate(self.questions)}
        p=exam.plan(self.p,1)
        self.assertEqual(p['weighting']['exam'],100)
        s['docs'].append({'id':2,'title':'Biyoloji_1.txt','kind':'book'})
        (study._dir(self.p)/'2.txt').write_text('Kalıtım ve genetik.',encoding='utf8')
        with patch.object(llm,'ask',side_effect=AssertionError('plan must not call model')),patch.object(llm,'embed',side_effect=AssertionError('plan must not embed')):
            p=exam.set_plan_cfg(self.p,{'minutes':15,'days':list(range(7))})
            today=exam.today(self.p)
        self.assertEqual(p['weighting']['exam'],70)
        self.assertEqual(p['weighting']['book'],30)
        self.assertEqual(today['target']['topic'],p['target']['topic'])
        self.assertEqual(today['lesson_minutes']+today['question_minutes'],15)
        self.assertEqual(today['questions'],2)
        with patch.object(exam,'plan',side_effect=AssertionError('reuse existing plan')):
            self.assertEqual(exam.today(self.p,p)['target'],today['target'])
        self.assertTrue(all(sum(b['minutes'] for b in d['blocks'])==15 for d in p['days']))

    def test_wrong_review_requires_spaced_correct_answers(self):
        from datetime import datetime,timedelta
        q=self.questions[0]
        now=datetime.now()
        rows=exam._results(self.p)
        def grade(ok,days):
            rows.append({'q':q['id'],'mk':self.mk,'ok':ok,'ts':(now-timedelta(days=days)).strftime('%Y-%m-%d %H:%M')})
        grade(False,6);grade(True,6);grade(True,6)
        self.assertEqual(exam.wrong_summary(self.p)['active'][0]['correct_after'],0)
        grade(True,4)
        self.assertEqual(exam.wrong_summary(self.p)['active'][0]['correct_after'],1)
        grade(True,3)
        self.assertEqual(exam.wrong_summary(self.p)['learned'],0)
        grade(True,0)
        self.assertEqual(exam.wrong_summary(self.p)['learned'],1)
        grade(False,0)
        self.assertIsNone(exam.wrong_next(self.p))
        self.assertEqual(exam.wrong_summary(self.p)['active'][0]['correct_after'],0)

    def test_small_question_bank_continues_after_every_question_answered(self):
        for _ in range(8):
            q=exam.quiz_next(self.p,self.mk);self.assertIsNotNone(q)
            ans=exam._find(self.p,q['id'])[1]['answer']
            exam.quiz_answer(self.p,q['id'],ans,q['attempt_id'])
        self.assertEqual(len(exam._results(self.p)),8)

    def test_duplicate_answer_records_once_and_new_attempt_can_repeat(self):
        q=exam.quiz_next(self.p,self.mk);ans=exam._find(self.p,q['id'])[1]['answer']
        first=exam.quiz_answer(self.p,q['id'],ans,q['attempt_id'])
        self.assertEqual(exam.quiz_answer(self.p,q['id'],ans,q['attempt_id']),first)
        self.assertEqual(len(exam._results(self.p)),1)
        nextq=exam.quiz_next(self.p,self.mk)
        with self.assertRaises(ValueError):exam.quiz_answer(self.p,q['id'],ans,q['attempt_id'])
        self.assertEqual(len(exam._results(self.p)),1)

    def test_invalid_choice_never_counts_as_wrong(self):
        q=exam.quiz_next(self.p,self.mk)
        for c in ('Z','AA',''):
            with self.assertRaises(ValueError):exam.quiz_answer(self.p,q['id'],c,q['attempt_id'])
        self.assertEqual(exam._results(self.p),[])

    def test_mock_snapshot_survives_year_rollover_and_does_not_expose_answer(self):
        session=exam.mock_start(self.p,3);qid=session['current']['id']
        self.p.data['study']['docs']=[{'id':n,'kind':'exam','title':f'{y}.txt','year':y} for n,y in [(2,2026),(3,2027),(4,2028)]]
        current=exam.mock_status(self.p)['current'];self.assertNotIn('answer',current);self.assertEqual(current['id'],qid)
        private=self.p.data['study']['mock_session']['questions'][qid]
        result=exam.mock_answer(self.p,qid,private['answer'],session['id'])
        self.assertTrue(result['result']['recorded']);self.assertEqual(result['status']['answered'],1)
        self.assertNotIn('correct',result['status'])
        self.assertNotIn('answer',result['result'])
        exam.mock_answer(self.p,qid,private['answer'],session['id']);self.assertEqual(len(exam._results(self.p)),0)
        while not exam.mock_status(self.p)['finished']:
            cur=exam.mock_status(self.p)['current']
            key=self.p.data['study']['mock_session']['questions'][cur['id']]['answer']
            exam.mock_answer(self.p,cur['id'],key,session['id'])
        self.assertEqual(len(exam._results(self.p)),3)
        self.assertEqual(exam.mock_status(self.p)['correct'],3)
        exam.mock_answer(self.p,qid,private['answer'],session['id'])
        self.assertEqual(len(exam._results(self.p)),3)

    def test_mock_rejects_out_of_order_answers_and_reports_actual_pool_size(self):
        m=exam.mock_start(self.p,20)
        self.assertEqual((m['requested'],m['available'],m['total']),(20,3,3))
        stored=self.p.data['study']['mock_session']
        other=stored['qids'][1]
        with self.assertRaisesRegex(ValueError,'ekrandaki'):
            exam.mock_answer(self.p,other,stored['questions'][other]['answer'],m['id'])
        self.assertEqual(exam.mock_status(self.p)['answered'],0)
        self.assertNotIn('breakdown',exam.mock_status(self.p))
        self.assertEqual(exam._results(self.p),[])

    def test_reminders_reconcile_only_owned_events_and_skip_elapsed_time(self):
        from datetime import datetime,timedelta
        tomorrow=(datetime.now()+timedelta(days=1)).strftime('%Y-%m-%d')
        past=(datetime.now()-timedelta(days=1)).strftime('%Y-%m-%d')
        self.p.add_event('Çalışma: kişisel not',tomorrow+'T12:00')
        manual=self.p.data['events'][0]['id']
        target={'days':[{'date':past,'time':'12:00','blocks':[{'topic':'Hücre','minutes':60}]},{'date':tomorrow,'time':'12:00','blocks':[{'topic':'Hücre','minutes':60}]}]}
        with patch.object(exam,'plan',return_value=target):
            self.assertEqual(exam.set_reminders(self.p),1)
            ids=[e['id'] for e in self.p.data['events']]
            self.assertEqual(exam.set_reminders(self.p),1)
            self.assertEqual([e['id'] for e in self.p.data['events']],ids)
        with patch.object(exam,'plan',return_value={'days':[]}):
            self.assertEqual(exam.set_reminders(self.p),0)
        self.assertEqual([e['id'] for e in self.p.data['events']],[manual])

    def test_quiz_grade_and_attempt_are_saved_once_and_rollback_together(self):
        q=exam.quiz_next(self.p,self.mk)
        ans=exam._find(self.p,q['id'])[1]['answer']
        with patch.object(self.p,'save',side_effect=OSError('disk')) as save:
            with self.assertRaises(OSError):exam.quiz_answer(self.p,q['id'],ans,q['attempt_id'])
            save.assert_called_once()
        self.assertEqual(exam._results(self.p),[])
        self.assertNotIn('result',self.p.data['study']['quiz_attempt'])
        with patch.object(self.p,'save') as save:
            exam.quiz_answer(self.p,q['id'],ans,q['attempt_id'])
            exam.quiz_answer(self.p,q['id'],ans,q['attempt_id'])
            save.assert_called_once()
        self.assertEqual(len(exam._results(self.p)),1)

    def test_active_mock_questions_are_not_available_through_quiz_or_explain(self):
        m=exam.mock_start(self.p,0)
        q=m['current']
        ans=self.p.data['study']['mock_session']['questions'][q['id']]['answer']
        self.assertIsNone(exam.quiz_next(self.p,self.mk))
        with self.assertRaisesRegex(ValueError,'devam eden denemeye'):
            exam.quiz_answer(self.p,q['id'],ans)
        with patch.object(llm,'ask',side_effect=AssertionError('no explanation during mock')):
            with self.assertRaisesRegex(ValueError,'devam eden denemeye'):
                exam.explain(self.p,q['id'])
        self.assertEqual(exam._results(self.p),[])

    def test_active_mock_questions_are_not_in_related_lesson_evidence(self):
        m=exam.mock_start(self.p,0)
        question=m['current']
        self.assertEqual(exam.related_questions(self.p,question['text'],mk=self.mk),[])
        exam.mock_abandon(self.p,m['id'])
        self.assertTrue(exam.related_questions(self.p,question['text'],mk=self.mk))

    def test_explicit_stale_course_key_cannot_supply_lesson_evidence(self):
        from types import SimpleNamespace
        from web_study_sources import WebStudySources
        bridge = WebStudySources()
        bridge._study_dependencies = SimpleNamespace(study=study, current_profile=lambda:self.p)
        self.assertTrue(exam.related_questions(self.p, 'Hücre', mk=self.mk, topic='Hücre'))
        other = next(k for k in exam.bank(self.p) if k != self.mk)
        exam.set_courses(self.p, [other])
        self.assertEqual(exam.related_questions(self.p, 'Hücre', mk=self.mk, topic='Hücre'), [])
        with patch.object(study, '_search_items', return_value=[]), \
             patch.object(llm, 'ask', return_value='Ders anlatımı') as model:
            result = bridge.study_lesson('Hücre', mk=self.mk)
        self.assertNotIn('[ÇIKMIŞ SORU ·', model.call_args.args[0])
        self.assertEqual(result['sources'], [])
        exam.set_courses(self.p, [self.mk])
        self.assertTrue(exam.related_questions(self.p, 'Hücre', mk=self.mk, topic='Hücre'))

    def test_general_lesson_never_falls_back_to_raw_parsed_booklet(self):
        m=exam.mock_start(self.p,0)
        with patch.object(study,'_analysis_stale',return_value=False), \
             patch.object(study,'_search_items',return_value=[]) as search, \
             patch.object(study,'_system',return_value='teacher'), \
             patch.object(llm,'ask',return_value='Açıklama.\nKONU: Hücre') as ask:
            study.ask(self.p,'Hücre nedir?','teacher')
            self.assertEqual([c.kwargs.get('kind') for c in search.call_args_list],['book'])
            self.assertNotIn('[ÇIKMIŞ SORU ·',ask.call_args.args[0])
            exam.mock_abandon(self.p,m['id'])
            exam.set_courses(self.p,[])
            search.reset_mock()
            study.ask(self.p,'Hücre nedir?','teacher')
            self.assertEqual([c.kwargs.get('kind') for c in search.call_args_list],['book'])
            self.assertNotIn('[ÇIKMIŞ SORU ·',ask.call_args.args[0])

    def test_late_exam_tagging_cannot_restore_cleared_sources(self):
        def late(*args,**kwargs):
            study.clear(self.p)
            return json.dumps({'t':{self.questions[0]['id']:'Hücre'}})
        with patch.object(llm,'ask',side_effect=late):
            with self.assertRaisesRegex(ValueError,'eski analiz'):
                study.analyze_recent_exams(self.p,True)
        self.assertNotIn('topics',self.p.data['study'])
        self.assertNotIn('exam_analysis',self.p.data['study'])

    def test_late_analysis_aggregation_cannot_restore_removed_source(self):
        original = exam.course_analysis
        def late(*args, **kwargs):
            result = original(*args, **kwargs)
            study.remove(self.p,1)
            return result
        with patch.object(exam,'course_analysis',side_effect=late):
            with self.assertRaisesRegex(ValueError,'eski analiz'):
                study.analyze_recent_exams(self.p)
        self.assertNotIn('exam_analysis',self.p.data['study'])

    def test_analysis_and_topic_save_failures_keep_previous_records(self):
        from copy import deepcopy
        state = self.p.data['study']
        before = deepcopy(state)
        with patch.object(self.p,'save',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                study.analyze_recent_exams(self.p)
            self.assertEqual(state,before)
            with patch.object(llm,'ask',return_value=json.dumps({'t':{self.questions[0]['id']:'Yeni konu'}})):
                with self.assertRaises(OSError):
                    exam.tag_topics(self.p,self.mk,force=True)
            self.assertEqual(state,before)

    def test_late_embedding_does_not_recreate_removed_source_cache(self):
        item = self.p.data['study']['docs'][0]
        def late(*args, **kwargs):
            study.remove(self.p,1)
            return [[1.0]]
        with patch.object(study,'_EMB_FAIL',{}), patch.object(llm,'embed',side_effect=late):
            self.assertIsNone(study._vectors(self.p,item,['Hücre']))
        self.assertFalse((study._dir(self.p)/'1.emb.json').exists())

    def test_late_exam_parse_does_not_recreate_removed_source_cache(self):
        item = self.p.data['study']['docs'][0]
        path = study._dir(self.p)/'1.exam.json'
        path.unlink(missing_ok=True)
        original = exam.parse
        def late(text):
            result = original(text)
            study.remove(self.p,1)
            return result
        with patch.object(exam,'parse',side_effect=late):
            self.assertEqual(exam._exam_bank(self.p,item),{})
        self.assertFalse(path.exists())

    def test_abandon_unfinished_mock_releases_questions_without_grading(self):
        m=exam.mock_start(self.p,0)
        q=m['current']
        ans=self.p.data['study']['mock_session']['questions'][q['id']]['answer']
        exam.mock_answer(self.p,q['id'],ans,m['id'])
        with self.assertRaises(ValueError):exam.mock_abandon(self.p,'stale')
        with patch.object(self.p,'save',side_effect=OSError('disk')):
            with self.assertRaises(OSError):exam.mock_abandon(self.p,m['id'])
        self.assertTrue(exam.mock_status(self.p)['active'])
        self.assertEqual(exam.mock_abandon(self.p,m['id']),{'abandoned':True})
        self.assertEqual(exam._results(self.p),[])
        self.assertFalse(exam.mock_status(self.p)['active'])
        self.assertIsNotNone(exam.quiz_next(self.p,self.mk))

    def test_identityless_answers_and_old_practice_after_mock_are_rejected(self):
        q=exam.quiz_next(self.p,self.mk)
        answer=exam._find(self.p,q['id'])[1]['answer']
        with self.assertRaises(ValueError):
            exam.quiz_answer(self.p,q['id'],answer)
        m=exam.mock_start(self.p,0)
        with self.assertRaises(ValueError):
            exam.mock_answer(self.p,m['current']['id'],'A')
        exam.mock_abandon(self.p,m['id'])
        with self.assertRaises(ValueError):
            exam.quiz_answer(self.p,q['id'],answer,q['attempt_id'])
        self.assertEqual(exam._results(self.p),[])

    def test_course_selection_rollback_and_source_removal_invalidate_attempt(self):
        q=exam.quiz_next(self.p,self.mk)
        s=self.p.data['study']
        previous=s['quiz_attempt']
        with patch.object(self.p,'save',side_effect=OSError('disk')):
            with self.assertRaises(OSError):exam.set_courses(self.p,[])
        self.assertIs(s['quiz_attempt'],previous)
        exam.set_courses(self.p,[])
        exam.set_courses(self.p,[self.mk])
        with self.assertRaises(ValueError):
            exam.quiz_answer(self.p,q['id'],'A',q['attempt_id'])
        q=exam.quiz_next(self.p,self.mk)
        study.remove(self.p,1)
        self.assertNotIn('quiz_attempt',s)
        with self.assertRaises(ValueError):
            exam.quiz_answer(self.p,q['id'],'A',q['attempt_id'])
        self.assertEqual(exam._results(self.p),[])

    def test_bank_snapshot_and_grading_share_catalog_commit_lock(self):
        from concurrent.futures import ThreadPoolExecutor
        from modules.personalization import _LOCK
        q=exam.quiz_next(self.p,self.mk)
        answer=exam._find(self.p,q['id'])[1]['answer']
        entered,release,removed=threading.Event(),threading.Event(),threading.Event()
        real=exam.bank
        def slow_bank(profile):
            if not entered.is_set():
                entered.set()
                if not release.wait(5):raise RuntimeError('test timeout')
            return real(profile)
        def remove():
            study.remove(self.p,1)
            removed.set()
        with patch.object(exam,'bank',side_effect=slow_bank), ThreadPoolExecutor(max_workers=2) as pool:
            grading=pool.submit(exam.quiz_answer,self.p,q['id'],answer,q['attempt_id'])
            try:
                self.assertTrue(entered.wait(5))
                deleting=pool.submit(remove)
                self.assertFalse(removed.wait(.1))
            finally:
                release.set()
            self.assertTrue(grading.result(timeout=5)['ok'])
            deleting.result(timeout=5)
        self.assertEqual(len(exam._results(self.p)),1)
        self.assertNotIn('quiz_attempt',self.p.data['study'])

    def test_old_mock_session_answer_cannot_grade_replacement_session(self):
        old=exam.mock_start(self.p,3);new=exam.mock_start(self.p,3)
        self.assertNotEqual(old['id'],new['id'])
        with self.assertRaises(ValueError):exam.mock_answer(self.p,old['current']['id'],'A',old['id'])
        self.assertEqual(exam._results(self.p),[])

    def test_same_filename_different_sessions_and_modified_content_are_distinct(self):
        source=self.root/'sinav.txt';source.write_text(SAMPLE)
        study.add_async(self.p,source,'exam',2026,'1. Dönem','1. Oturum')
        study.add_async(self.p,source,'exam',2026,'1. Dönem','2. Oturum');self.wait_jobs()
        added=[d for d in self.p.data['study']['docs'] if d.get('year')==2026]
        self.assertEqual(len(added),2);self.assertEqual(len({d['id'] for d in added}),2)
        self.assertTrue(study.add_async(self.p,source,'exam',2026,'1. Dönem','1. Oturum')['exists'])
        source.write_text(SAMPLE+'\nYeni içerik')
        study.add_async(self.p,source,'exam',2026,'1. Dönem','1. Oturum');self.wait_jobs()
        self.assertEqual(len(self.p.data['study']['docs']),4)

    def test_clear_during_load_does_not_restore_deleted_sources(self):
        source=self.root/'book.txt';source.write_text('Eski kitap metni')
        started=threading.Event();release=threading.Event()
        def read(path):started.set();release.wait(3);return Path(path).read_text()
        with patch.object(study.docs,'read_document',side_effect=read):
            study.add_async(self.p,source);self.assertTrue(started.wait(2));study.clear(self.p);release.set();self.wait_jobs()
        self.assertEqual(study.status(self.p)['docs'],[])
        self.assertEqual(study.pending(self.p),[])
        self.assertFalse(list((study._dir(self.p)/'.pending').iterdir()))

    def test_clear_during_upload_copy_cancels_before_worker_registration(self):
        source=self.root/'book.txt';source.write_text('Eski kitap metni')
        copy_file=study.shutil.copyfile
        def late(src,dst,*args,**kwargs):
            result=copy_file(src,dst,*args,**kwargs)
            study.clear(self.p)
            return result
        with patch.object(study.shutil,'copyfile',side_effect=late):
            with self.assertRaisesRegex(ValueError,'iptal edildi'):
                study.add_async(self.p,source)
        self.assertEqual(study.pending(self.p),[])
        self.assertEqual(self.p.data['study']['docs'],[])
        self.assertFalse(list((study._dir(self.p)/'.pending').iterdir()))

    def test_sync_source_read_cannot_restore_cleared_catalog(self):
        source=self.root/'book.txt';source.write_text('Eski kitap metni')
        def late(path):
            text=Path(path).read_text()
            study.clear(self.p)
            return text
        with patch.object(study.docs,'read_document',side_effect=late):
            with self.assertRaisesRegex(ValueError,'iptal edildi'):
                study.add(self.p,source)
        self.assertEqual(self.p.data['study']['docs'],[])

    def test_failed_worker_start_cleans_spool_and_allows_retry(self):
        source=self.root/'book.txt';source.write_text('Kitap metni')
        with patch.object(study.threading.Thread,'start',side_effect=RuntimeError('cannot start')):
            with self.assertRaisesRegex(RuntimeError,'cannot start'):
                study.add_async(self.p,source)
        self.assertEqual(study.pending(self.p),[])
        self.assertFalse(list((study._dir(self.p)/'.pending').iterdir()))
        self.assertTrue(study.add_async(self.p,source)['pending'])
        self.wait_jobs()
        self.assertEqual(len(self.p.data['study']['docs']),2)
        self.assertFalse(list((study._dir(self.p)/'.pending').iterdir()))

    def test_upload_uses_snapshot_when_original_file_changes(self):
        source=self.root/'book.txt';source.write_text('İlk kitap metni')
        started=threading.Event();release=threading.Event()
        def read(path):started.set();release.wait(3);return Path(path).read_text()
        with patch.object(study.docs,'read_document',side_effect=read):
            study.add_async(self.p,source);self.assertTrue(started.wait(2));source.write_text('Sonradan gelen başka kitap');release.set();self.wait_jobs()
        item=self.p.data['study']['docs'][-1]
        self.assertEqual(item['title'],'book.txt');self.assertEqual((study._dir(self.p)/f"{item['id']}.txt").read_text(),'İlk kitap metni')

    def test_lesson_topic_survives_restart_and_followup_uses_lock(self):
        with patch.object(llm,'embed',side_effect=ValueError('no embed')),patch.object(llm,'ask',return_value='Hücre anlatımı'):
            study.lesson(self.p,'Hücre','Biyoloji',self.mk)
        self.assertEqual(study.last_topic(self.p),'Hücre')
        self.p.data['study']['last_topic']='Yeni konu'
        self.assertEqual(study.last_topic(self.p),'Yeni konu')
        self.p.data['study'].pop('last_topic')
        self.assertEqual(study.last_topic(self.p),'')
        with patch.object(llm,'embed',side_effect=ValueError()),patch.object(study,'analyze_recent_exams',return_value={}),patch.object(llm,'ask',return_value='Daha sade açıklama') as model:
            study.ask(self.p,'Bunu daha sade anlat')
        self.assertIn('AKTİF KONU: Hücre',model.call_args.kwargs['system'])

    def test_empty_model_answer_is_not_progress(self):
        with patch.object(llm,'embed',side_effect=ValueError()),patch.object(llm,'ask',return_value=''):
            with self.assertRaises(ValueError):study.lesson(self.p,'Hücre')
        self.assertEqual(self.p.data['study']['progress'],[])

    def test_partial_topic_analysis_not_high_confidence(self):
        self.p.data['study']['topics']={}
        with patch.object(llm,'ask',return_value=json.dumps({'t':{self.questions[0]['id']:'Hücre'}})):
            result=study.analyze_recent_exams(self.p,True)
        self.assertEqual(result['coverage']['tagged'],1);self.assertEqual(result['confidence'],'düşük')

    def test_selected_source_followup_stays_in_source_and_clears_old_lesson(self):
        self.p.data['study']['lesson_context']={'topic':'Eski konu'}
        self.p.data['study']['mode']='source'
        with patch.object(llm,'ask',return_value='Kaynak yanıtı') as model,patch.object(study,'_search_items',side_effect=AssertionError('other source')):
            study.ask_source(self.p,'hücre',1,'source')
            self.assertNotIn('lesson_context',self.p.data['study'])
            study.ask(self.p,'Bunu daha sade anlat')
            self.assertIn('SEÇİLİ KAYNAK: 2025.txt',model.call_args.args[0])

    def test_clear_while_source_model_runs_cannot_reactivate_deleted_source(self):
        def answer(*args,**kwargs):study.clear(self.p);return 'Geç cevap'
        with patch.object(llm,'ask',side_effect=answer):
            with self.assertRaises(ValueError):study.ask_source(self.p,'hücre',1)
        self.assertNotIn('active_doc',self.p.data['study'])

    def test_broken_days_configuration_cannot_hang_scheduler(self):
        self.p.data['study']['plan_cfg']={'days':[],'minutes':'broken','time':'99:99'}
        plan=exam.plan(self.p,7);self.assertEqual(len(plan['days']),7)
        self.assertEqual(plan['cfg']['minutes'],60);self.assertEqual(plan['cfg']['time'],'20:00')


if __name__=='__main__':unittest.main()
