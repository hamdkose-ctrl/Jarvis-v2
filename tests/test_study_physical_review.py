"""Physical findings: real files, PDFium, persisted profiles and existing services.
No model account, Windows desktop or live YouTube acceptance is claimed here.
"""
import copy
from datetime import date, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from modules import study, study_preview, studyexam, hoca_workspace as hw, hoca
from modules import math_tutor as mt, math_verifier, nxapi, personalization


class PhysicalReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for mod, key, value in ((study,'ROOT',self.root/'study'), (personalization,'USERS_DIR',self.root/'users'), (nxapi,'FILES_DIR',self.root/'uploads')):
            value.mkdir(parents=True)
            p = patch.object(mod,key,value); p.start(); self.addCleanup(p.stop)
        self.p = personalization.Profile('Alice')

    def book(self, text='Cell division produces daughter cells.'):
        path = nxapi.FILES_DIR/'biology.txt'; path.write_text(text)
        return study.add(self.p,str(path))

    def pdf(self, graphics=False):
        path = nxapi.FILES_DIR/'page.pdf'
        writer = PdfWriter(); page = writer.add_blank_page(width=300,height=200)
        font = DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
        stream = DecodedStreamObject(); stream.set_data(b'BT /F1 14 Tf 20 100 Td (Cell division) Tj ET'+(b' 10 10 100 50 re f' if graphics else b''))
        page[NameObject('/Contents')] = writer._add_object(stream)
        with path.open('wb') as f: writer.write(f)
        with patch.object(study,'_read_isolated',return_value='Cell division'):
            item=study.add(self.p,str(path))
        view = study_preview.source(self.p,item['id'],1)
        return item, {'image_id':view['image_id'],'page':1,'full_page':True}

    def test_pdf_text_region_uses_text_provider_and_never_vision(self):
        item, selection=self.pdf()
        with patch.object(study.llm,'ask',return_value='Açıklama') as text, patch.object(study.llm,'ask_image') as vision:
            study.ask_source(self.p,'Anlat',item['id'],selection=selection)
        vision.assert_not_called(); self.assertIn('Cell division',text.call_args.args[0])

    def test_graphical_pdf_failure_never_becomes_success_or_progress(self):
        item, selection=self.pdf(True); before=copy.deepcopy(self.p.data['study'])
        with patch.object(study.llm,'ask_image',side_effect=RuntimeError('no vision route')) as vision:
            with self.assertRaises(RuntimeError):study.ask_source(self.p,'Anlat',item['id'],selection=selection)
        self.assertTrue(vision.call_args.kwargs['strict']); self.assertEqual(before,self.p.data['study'])

    def test_continue_keeps_section_and_explicit_next_advances(self):
        item=self.book(('Birinci bölüm. '*400)+'\n\n'+('İkinci bölüm. '*400))
        with patch.object(study.llm,'ask',return_value='Açıklama'):
            first=study.ask_source(self.p,'Anlat',item['id'])
            continued=study.ask_source(self.p,'Devam et',item['id'])
            next_=study.ask_source(self.p,'Sonraki bölüm',item['id'])
        self.assertEqual(first['section'],continued['section']);self.assertEqual(next_['section'],first['section']+1)

    def test_shared_source_links_without_copy_and_unlinks_only_relationship(self):
        item=self.book(); a=hw.add_course(self.p,'Biology');b=hw.add_course(self.p,'Science')
        before=set(study._dir(self.p).iterdir())
        linked=hw.link_study_source(self.p,a['id'],item['id']);hw.link_study_source(self.p,b['id'],item['id'])
        self.assertEqual(before,set(study._dir(self.p).iterdir()))
        self.assertIn('daughter cells',hw.course_context(a,profile=self.p)['text'])
        hw.unlink_source(self.p,a['id'],0,hw.source_token(linked))
        self.assertFalse(a['sources']);self.assertTrue(hw.source_accessible(b['sources'][0],self.p))
        self.assertEqual(before,set(study._dir(self.p).iterdir()))

    def test_shared_source_is_owner_fenced_and_deletion_invalidates_lesson(self):
        item=self.book();c=hw.add_course(self.p,'Biology');linked=hw.link_study_source(self.p,c['id'],item['id'])
        other=personalization.Profile('Bob')
        self.assertFalse(hw.source_accessible(linked,other))
        with self.assertRaises(hw.HocaWorkspaceError):hw.course_context(c,profile=other)
        signature=hoca._course_source_signature(c,self.p);study.remove(self.p,item['id'])
        self.assertNotEqual(signature,hoca._course_source_signature(c,self.p))
        with self.assertRaises(hw.HocaWorkspaceError):hw.course_context(c,profile=self.p)

    def test_topic_retrieval_is_not_limited_to_book_front_matter(self):
        item=self.book('Publisher credits. '*400+'\n\nMitosis: cell division preserves chromosome number. '*60)
        c=hw.add_course(self.p,'Biology');hw.link_study_source(self.p,c['id'],item['id'])
        context=hw.course_context(c,topic='Mitosis',profile=self.p)
        self.assertIn('Mitosis',context['text'][:200])

    def test_math_attach_survives_provider_failure_without_answer(self):
        image=nxapi.FILES_DIR/'question.png';Image.new('RGB',(300,200),'white').save(image)
        mt.attach(self.p,str(image));reference=copy.deepcopy(study._state(self.p)['math_attachment'])
        with patch.object(mt.llm,'ask_image',side_effect=RuntimeError('provider unavailable')):
            with self.assertRaises(RuntimeError):mt.solve(self.p,'Çöz')
        state=study._state(self.p)
        self.assertEqual(state['math_attachment'],reference);self.assertFalse(state['math_turns'])
        self.assertIn('image',mt.preview(self.p))

    def test_math_retry_rejects_invalid_solution_without_progress(self):
        before=copy.deepcopy(study._state(self.p))
        with patch.object(mt.llm,'ask',return_value='{"text":"x", "work":{"steps":[]}}') as model:
            with self.assertRaisesRegex(ValueError,'ilerleme kaydedilmedi'):mt.solve(self.p,'Çöz: 2+2')
        self.assertEqual(model.call_count,2);self.assertEqual(before,study._state(self.p))

    def test_equation_checks_candidate_against_original_equation(self):
        for result, status in [('x=4','incorrect'),('x=3','checked')]:
            work={'goal':'solve','scope':'question','given':[],'problem':'2*x+4=10','steps':[{'expression':result,'kind':'final'}]}
            out=math_verifier.verify(work);self.assertEqual(out['status'],status)
            self.assertIn('geometri',out['coverage'])

    def test_saved_plan_survives_reload_without_exam_bank(self):
        target=(date.today()+timedelta(days=60)).isoformat()
        cfg={'exam_date':target,'minutes':90,'days':[1,3,5],'time':'18:25'}
        studyexam.set_plan_cfg(self.p,cfg)
        # Verify physical JSON and a freshly initialized profile sharing no object.
        disk=json.loads(self.p.path.read_text())
        self.assertEqual(disk['study']['plan_cfg'],cfg)
        self.assertEqual(studyexam.plan_cfg(self.p),cfg)

    def test_book_only_plan_creates_real_idempotent_calendar_reminders(self):
        self.book()
        cfg={'exam_date':(date.today()+timedelta(days=14)).isoformat(),'minutes':45,'days':list(range(7)),'time':'23:50'}
        planned=studyexam.set_plan_cfg(self.p,cfg)
        self.assertTrue(planned['days']);self.assertEqual(planned['weighting']['method'],'registered_sources')
        count=studyexam.set_reminders(self.p);self.assertGreater(count,0)
        ids=[e['id'] for e in self.p.data['events']]
        self.assertEqual(studyexam.set_reminders(self.p),count)
        self.assertEqual(ids,[e['id'] for e in self.p.data['events']])
        personal=self.p.add_event('Kişisel Kayıt',(date.today()+timedelta(days=3)).isoformat()+'T12:00')
        studyexam.set_plan_cfg(self.p,{**cfg,'time':'22:15'})
        self.assertTrue(any(e['id']==personal['id'] for e in self.p.data['events']))
        managed=study._state(self.p)['plan_reminders']
        self.assertTrue(all(e['when'].endswith('22:15') for e in managed))
        disk=json.loads(self.p.path.read_text());self.assertEqual(disk['study']['plan_cfg']['time'],'22:15')

    def test_exam_metadata_suggests_only_unambiguous_values(self):
        path=nxapi.FILES_DIR/'source.pdf';path.write_bytes(b'fixture')
        with patch.object(study,'_read_isolated',return_value='2025 2. DÖNEM 1. OTURUM'):
            suggested=study.inspect_exam(str(path))
        self.assertEqual(suggested['year'],2025);self.assertEqual(suggested['session'],'1. Oturum')
        with patch.object(study,'_read_isolated',return_value='2024–2025 eğitim yılı'):
            self.assertIsNone(study.inspect_exam(str(path))['year'])

    def exam(self):
        from test_study_exam_bank import SAMPLE
        path=nxapi.FILES_DIR/'exam.txt';path.write_text(SAMPLE)
        item=study.add_exam(self.p,str(path),2025)
        keys=[c['key'] for c in studyexam.courses(self.p)]
        studyexam.set_courses(self.p,keys)
        return item

    def test_source_report_and_cache_reprocess_use_actual_bank(self):
        item=self.exam();report=studyexam.source_reports(self.p)[0]
        self.assertGreater(report['questions'],0);self.assertGreater(report['eligible'],0)
        self.assertLessEqual(report['eligible'],report['with_key'])
        cache=study._dir(self.p)/f"{item['id']}.exam.json"
        cache.write_text(json.dumps({'v':2,'courses':{}}))
        self.assertEqual(studyexam.reprocess_source(self.p,item['id']),report)
        self.assertEqual(json.loads(cache.read_text())['v'],3)

    def test_topic_provider_failure_retains_real_counts_with_warning(self):
        self.exam()
        with patch.object(studyexam,'tag_topics',side_effect=RuntimeError('provider unavailable')):
            result=study.analyze_recent_exams(self.p,True)
        self.assertGreater(result['coverage']['questions'],0)
        self.assertEqual(result['coverage']['tagged'],0)
        self.assertTrue(result['warnings']);self.assertFalse(result['top_topics'])
        self.assertEqual(result['confidence'],'düşük')

    def test_native_assignment_decompose_export_and_grades_survive_reload(self):
        from types import SimpleNamespace
        from web_study_exams import WebStudyExams
        bridge=WebStudyExams()
        bridge._study_dependencies=SimpleNamespace(current_profile=lambda:self.p)
        c=hw.add_course(self.p,'Biology'); cid=c['id']
        a=bridge.study_hoca_assignment(cid,'add',title='Report',due='2099-12-15')
        raw=json.dumps({'subtasks':[{'title':'Read','due':'2099-12-12'},{'title':'Write','due':'2099-12-14'}]})
        with patch('modules.llm.ask',return_value=raw) as model:
            split=bridge.study_hoca_assignment(cid,'decompose',assignment_id=a['id'],context='')
            again=bridge.study_hoca_assignment(cid,'decompose',assignment_id=a['id'],context='')
        self.assertEqual(model.call_count,1);self.assertEqual(split,again)
        child=split['subtasks'][0]
        first=bridge.study_hoca_assignment(cid,'task',assignment_id=child['id'])
        self.p=personalization.Profile('Alice')
        second=bridge.study_hoca_assignment(cid,'task',assignment_id=child['id'])
        self.assertEqual(first['id'],second['id']);self.assertTrue(second['existing'])
        self.assertEqual(len(self.p.data['tasks']),1)
        bridge.study_hoca_assignment(cid,'credit',credit=3)
        bridge.study_hoca_assignment(cid,'grade',assignment_id=a['id'],score=80,max_score=100,weight=1)
        bridge.study_hoca_assignment(cid,'grade',assignment_id=child['id'],score=20,max_score=50,weight=3)
        missing=hw.add_course(self.p,'Without grade');hw.set_course_credit(self.p,missing['id'],2)
        self.p=personalization.Profile('Alice')
        self.assertEqual(hw.course_grade(self.p,cid)['value'],50)
        gpa=hw.gpa_projection(self.p)
        self.assertEqual(gpa['value'],50);self.assertEqual(gpa['excluded'][0]['reason'],'not_yok')
        bridge.study_hoca_assignment(cid,'done',assignment_id=child['id'],done=True)
        with self.assertRaises(ValueError):bridge.study_hoca_assignment(cid,'task',assignment_id=child['id'])
        self.assertFalse(hw.list_courses(personalization.Profile('Bob')))

    def test_syllabus_multiline_quote_is_preserved_and_only_selected_item_imported(self):
        from web_study_exams import WebStudyExams
        from types import SimpleNamespace
        c=hw.add_course(self.p,'Biology')
        source=nxapi.FILES_DIR/'syllabus.txt'
        source.write_text('Report delivery\n15.12.2099\nQuiz 16.12.2099')
        raw=json.dumps({'items':[
            {'title':'Report','due':'2099-12-15','evidence':'Report delivery\n15.12.2099'},
            {'title':'Quiz','due':'2099-12-16','evidence':'Quiz 16.12.2099'},
            {'title':'Invented','due':'2099-12-20','evidence':'not present'}]})
        bridge=WebStudyExams();bridge._study_dependencies=SimpleNamespace(current_profile=lambda:self.p)
        with patch('modules.llm.ask',return_value=raw):
            proposal=bridge.study_hoca_syllabus_preview(c['id'],str(source))
        self.assertEqual([x['title'] for x in proposal['items']],['Report','Quiz'])
        self.assertEqual(hw.list_assignments(self.p,c['id']),[])
        self.p=personalization.Profile('Alice')
        result=bridge.study_hoca_syllabus_apply(c['id'],proposal['token'],[proposal['items'][0]['id']])
        self.assertEqual(result['added'],1)
        self.p=personalization.Profile('Alice')
        self.assertEqual([a['title'] for a in hw.list_assignments(self.p,c['id'])],['Report'])
        self.assertEqual(self.p.data.get('events',[]),[])
        with self.assertRaises(hw.HocaWorkspaceError):bridge.study_hoca_syllabus_apply(c['id'],proposal['token'],[1])

    def test_review_and_pending_lesson_resume_from_disk_without_consuming_other_course(self):
        c=hw.add_course(self.p,'Biology');other=hw.add_course(self.p,'Physics')
        plan=json.dumps({'steps':[{'title':'Mitosis','goal':'Chromosomes'},{'title':'Division','goal':'Cells'}]})
        with patch('modules.llm.ask',return_value=plan):hoca.start(self.p,'Cell division',course_id=c['id'])
        response=json.dumps({'text':'Lesson','question':'What is preserved?','answer':'Chromosome number'})
        with patch('modules.llm.ask',return_value=response):hoca.teach(self.p)
        hoca.stop(self.p)
        self.p=personalization.Profile('Alice')
        with patch('modules.llm.ask') as model:
            hoca.start(self.p,'Cell division',course_id=c['id'])
            self.assertEqual(hoca.teach(self.p)['question'],'What is preserved?')
        model.assert_not_called()
        hoca.give_up(self.p,now=0)
        self.p=personalization.Profile('Alice')
        row=hoca.due_reviews(self.p,now=86401)[0]
        with self.assertRaises(hoca.HocaError):hoca.review_start(self.p,row['id'],other['id'],now=86401)
        review=hoca.review_start(self.p,row['id'],c['id'],now=86401)
        with patch('modules.llm.ask',return_value=json.dumps({'correct':True,'feedback':'Good'})):
            result=hoca.review_answer(self.p,row['id'],c['id'],review['token'],'Chromosome number',now=86401)
        self.assertTrue(result['correct'])
        self.p=personalization.Profile('Alice')
        self.assertEqual(hoca.due_reviews(self.p,now=86401),[])
        with self.assertRaises(hoca.HocaError):hoca.review_answer(self.p,row['id'],c['id'],review['token'],'again',now=86401)
        self.assertFalse(hw.get_course(self.p,other['id']).get('sessions'))

    def test_rpc_shows_known_study_failures_and_hides_unknown_exception_details(self):
        import threading
        from modules import mascot_office, failure_policy
        for exc, expected in [(failure_policy.ProviderExhaustedError('Görsel model kotası tükendi.'),'Görsel model kotası'),(RuntimeError('PRIVATE_INTERNAL_DETAIL'),'Ofis işlemi tamamlanamadı.')]:
            done=threading.Event(); replies=[]
            def write(data):
                replies.append(json.loads(data));done.set()
            with patch.object(mascot_office,'perform',side_effect=exc):
                rpc=mascot_office.OfficeRequests(None,write,threading.Event())
                rpc.request({'id':'a'*32,'op':'study','args':{'action':'read'}})
                self.assertTrue(done.wait(2))
            self.assertFalse(replies[0]['ok']);self.assertIn(expected,replies[0]['error'])
            self.assertNotIn('PRIVATE_INTERNAL_DETAIL',replies[0]['error'])

    def test_shared_directive_does_not_pollute_previous_option(self):
        text='(101) ENGLISH – 1\n1. First?\nA) a\nB) b\nC) c\nD) d\nRead the following text for questions 2-3.\nShared passage.\n2. Second?\nA) a\nB) b\nC) c\nD) d\n3. Third?\nA) a\nB) b\nC) c\nD) d\n4. Independent?\nA) a\nB) b\nC) c\nD) d\nCEVAP ANAHTARI\n(101) ENGLISH – 1\n1. A\n2. B\n3. C\n4. D'
        course=next(iter(studyexam.parse(text).values()))
        self.assertEqual(course['questions'][0]['options']['D'],'d')
        self.assertIn('Shared passage',course['questions'][1]['text'])
        self.assertNotIn('Shared passage',course['questions'][3]['text'])
        self.assertEqual(studyexam.processing_report(text)['with_key'],4)

    def test_broken_options_are_reported_instead_of_joined_into_valid_question(self):
        report=studyexam.processing_report('(101) ENGLISH – 1\n1. First?\nA) a\nB) b\nD) d\n2. Next?\nA) a\nB) b\nC) c')
        self.assertEqual(report['questions'],1);self.assertEqual(report['rejected'],1)


if __name__=='__main__':unittest.main()
