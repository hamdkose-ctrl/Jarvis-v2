import unittest, sys, tempfile, threading, json
from types import SimpleNamespace, ModuleType
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock
modules=ModuleType('modules');modules.__path__=[];sys.modules['modules']=modules
for name in ('diagnostics','hooks','llm','mascot_settings','nxapi'):
    m=ModuleType('modules.'+name);setattr(modules,name,m);sys.modules[m.__name__]=m
modules.diagnostics.record_failure=Mock();modules.hooks.register=Mock()
modules.llm.owner_context=lambda owner:nullcontext();modules.mascot_settings._pinned=lambda runtime,profile:nullcontext()
from mascot_office import perform,OfficeRequests
class StudyTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.path=Path(d.name)/'ders.pdf';self.path.write_bytes(b'pdf');modules.nxapi.allowed=lambda p:self.path if str(p)==str(self.path) else None
        self.profile=SimpleNamespace(slug='alice',name='Alice');self.rid='a'*32
        self.bridge=Mock();self.bridge.study_status.return_value={'mode':'teacher','docs':[]};self.bridge.study_overview.return_value={'stats':{},'hoca':{'lesson':None}}
        self.runtime=SimpleNamespace(_p=lambda:self.profile,bridge=self.bridge)
    def call(self,action,**args):return perform(self.runtime,'study',{'action':action,**({'owner':'alice'} if action!='read' else {}),**args},self.rid)
    def test_read_real_contract(self):
        r=self.call('read');self.assertEqual(r['owner'],'alice');self.assertEqual(r['result']['status']['mode'],'teacher');self.bridge.study_overview.assert_called_once_with()
    def test_mode_and_book(self):
        self.call('mode',mode='math');self.bridge.study_mode.assert_called_once_with('math');self.call('add',path=str(self.path));self.bridge.study_add_path.assert_called_once_with(str(self.path))
    def test_exam_metadata(self):
        self.call('exam_add',path=str(self.path),year=2025,period='1',session='2');self.bridge.study_add_exam_path.assert_called_once_with(str(self.path),2025,'1','2')
        with self.assertRaises(ValueError):self.call('exam_add',path=str(self.path),year=1999)
    def test_source_and_page_selection(self):
        self.call('preview',doc=1,page=2);self.bridge.study_source_preview.assert_called_once_with(1,2)
        selection={'image_id':'source:1:2','page':2,'box':[.1,.2,.6,.8]};self.call('ask',question='Anlat',mode='source',doc=1,selection=selection);self.bridge.study_answer_with_context.assert_called_once_with('Anlat','source',1,selection)
    def test_text_selection_is_forwarded_only_for_a_selected_source(self):
        selection={'text_id':'text:'+'a'*64,'text':'Seçili cümle'}
        self.call('ask',question='Anlat',mode='source',doc=1,selection=selection)
        self.bridge.study_answer_with_context.assert_called_once_with('Anlat','source',1,selection)
        with self.assertRaises(ValueError):self.call('ask',question='Anlat',mode='teacher',doc=0,selection=selection)
        with self.assertRaises(ValueError):self.call('math',question='Anlat',selection=selection)
        with self.assertRaises(ValueError):self.call('ask',question='Anlat',mode='source',doc=1,selection={**selection,'text':'x'*5001})

    def test_native_context_is_explicit_and_bounded(self):
        context={'kind':'followup','topic':'Motor','question':'Stator?','answer':'Sabit parça'}
        self.call('ask',question='Devam et',mode='teacher',doc=0,selection=None,context=context)
        self.bridge.study_answer_with_context.assert_called_once_with('Devam et','teacher',0,None,context=context)
        for bad in ({'kind':'followup'}, {'kind':'new','answer':'eski'}, {'kind':'followup','topic':'x','question':'q','answer':'x'*12001}):
            with self.assertRaises(ValueError):
                self.call('ask',question='Devam',mode='teacher',doc=0,selection=None,context=bad)
    def test_explicit_lesson_context_only_in_independent_teaching_modes(self):
        context={'kind':'lesson','topic':'Motor'}
        self.call('ask',question='Motor',mode='teacher',doc=0,selection=None,context=context)
        self.bridge.study_answer_with_context.assert_called_once_with('Motor','teacher',0,None,context=context)
        for mode,doc in [('exam',0),('math',0),('source',0),('teacher',1)]:
            with self.assertRaises(ValueError):self.call('ask',question='Motor',mode=mode,doc=doc,selection=None,context=context)

    def test_math_and_clear(self):
        self.call('math',question='Çöz',path=str(self.path),selection=None);self.bridge.study_math.assert_called_once_with('Çöz',str(self.path),None);self.call('math_clear');self.bridge.study_math_clear.assert_called_once_with()
    def test_fresh_math_is_explicit_and_cannot_reuse_old_attachment(self):
        self.call('math',question='2x=10',path='',selection=None,fresh=True)
        self.bridge.study_math.assert_called_once_with('2x=10','',None,fresh=True)
        with self.assertRaises(ValueError):self.call('math',question='2x=10',path=str(self.path),selection=None,fresh=True)
    def test_lesson_uses_existing_study_engine(self):
        self.bridge.study_lesson.return_value={'text':'Konu anlatımı','topic':'Hücre'}
        result=self.call('lesson',topic='Hücre',course='',mk='',simpler=False)
        self.bridge.study_lesson.assert_called_once_with('Hücre','','',False)
        self.assertEqual(result['result']['text'],'Konu anlatımı')
    def test_quiz_attempt_identity(self):
        self.call('quiz',mk='math',topic='geometri');self.bridge.study_quiz_next.assert_called_once_with('math','geometri');self.call('answer',qid='Q1',choice='B',attempt='attempt1');self.bridge.study_quiz_answer.assert_called_once_with('Q1','B','attempt1');self.call('wrong');self.bridge.study_wrong_next.assert_called_once_with()
    def test_mock_session_identity(self):
        self.call('mock_start',count=20);self.bridge.study_mock_start.assert_called_once_with(20);self.call('mock_answer',qid='Q2',choice='D',session='mock1');self.bridge.study_mock_answer.assert_called_once_with('Q2','D','mock1')
    def test_abandon_mock_forwards_exact_session(self):
        self.call('mock_abandon',session='mock1');self.bridge.study_mock_abandon.assert_called_once_with('mock1')
        with self.assertRaises(ValueError):self.call('mock_abandon',session='')

    def test_plan_and_reminder(self):
        cfg={'exam_date':'2027-06-01','minutes':60,'time':'18:00','days':[1,3]};self.call('plan',cfg=cfg);self.bridge.study_plan_set.assert_called_once_with(cfg);self.call('reminders');self.bridge.study_plan_reminders.assert_called_once_with()
    def test_native_hoca_course_source_and_typed_controls(self):
        self.call('hoca_course_add',name='Motorlar',level='üniversite')
        self.bridge.study_hoca_course_add.assert_called_once_with('Motorlar','üniversite')
        self.call('hoca_source_add',course_id=2,source_type='pdf',path=str(self.path))
        self.bridge.study_hoca_source_add.assert_called_once_with(2,'pdf',str(self.path))
        self.call('hoca_start',course_id=2,topic='Motor')
        self.bridge.study_hoca_start.assert_called_once_with('Motor',2)
        self.call('lesson',course_id=2,topic='Motor',simpler=False)
        self.bridge.study_lesson.assert_called_once_with('Motor','','',False,course_id=2)
        self.call('hoca_control',operation='answer',course_id=2,step=0,question='Motor?',started=123,answer='A')
        self.bridge.study_hoca_control.assert_called_once_with('answer',0,'Motor?',123,2,'A')
        self.bridge.send.assert_not_called()
        with self.assertRaises(ValueError):self.call('hoca_source_add',course_id=2,source_type='pdf',path='outside')

    def test_import_requires_observed_mode_when_supplied(self):
        self.bridge.study_status.return_value={'mode':'teacher'}
        self.call('add',path=str(self.path),expected_mode='teacher')
        self.bridge.study_add_path.assert_called_once_with(str(self.path))
        self.bridge.study_add_path.reset_mock()
        for mode in ('source','math','invalid'):
            with self.assertRaises(ValueError):
                self.call('add',path=str(self.path),expected_mode=mode)
        self.bridge.study_add_path.assert_not_called()
        with self.assertRaises(ValueError):
            self.call('math',question='Çöz',path=str(self.path),selection=None,expected_mode='math')
        self.bridge.study_math.assert_not_called()
        self.bridge.study_status.return_value={'mode':'math'}
        self.call('math',question='Çöz',path=str(self.path),selection=None,expected_mode='math')
        self.bridge.study_math.assert_called_once_with('Çöz',str(self.path),None)

    def test_hoca_speech_uses_existing_speech_action_with_scope(self):
        scope={'course_id':2,'source_version':'a'*64}
        self.call('speak',text='Anlatım',hoca_scope=scope)
        self.bridge.study_hoca_speak.assert_called_once_with('Anlatım',**scope)
        self.bridge.study_hoca_speak.reset_mock()
        short={'course_id':None,'started':123,'step':0,'question':'Soru?'}
        self.call('speak',text='Adım',hoca_scope=short)
        self.bridge.study_hoca_speak.assert_called_once_with('Adım',**short)
        with self.assertRaises(ValueError):
            self.call('speak',text='Eski',hoca_scope={'course_id':2,'source_version':'bad'})
        with self.assertRaises(ValueError):
            self.call('speak',text='Eski',hoca_scope={**short,'step':True})
        self.call('speak',text='Genel')
        self.bridge.study_speak.assert_called_once_with('Genel')

    def test_hoca_source_rebind_is_owner_scoped_and_typed(self):
        self.call('hoca_source_rebind',course_id=2,index=0,token='a'*64,path=str(self.path))
        self.bridge.study_hoca_source_rebind.assert_called_once_with(2,0,'a'*64,str(self.path))
        with self.assertRaises(ValueError):
            self.call('hoca_source_rebind',course_id=2,index=True,token='a'*64,path=str(self.path))
        with self.assertRaises(ValueError):
            self.call('hoca_source_rebind',course_id=2,index=0,token='',path=str(self.path))
        with self.assertRaises(ValueError):
            self.call('hoca_source_rebind',course_id=2,index=0,token='a'*64,path='outside')

    def test_hoca_syllabus_typed_requests(self):
        self.call('hoca_syllabus_preview',course_id=2,path=str(self.path))
        self.bridge.study_hoca_syllabus_preview.assert_called_once_with(2,str(self.path))
        self.call('hoca_syllabus_apply',course_id=2,token='a'*32,ids=[1,2])
        self.bridge.study_hoca_syllabus_apply.assert_called_once_with(2,'a'*32,[1,2])
        with self.assertRaises(ValueError):self.call('hoca_syllabus_apply',course_id=2,token='a'*32,ids=[True])

    def test_hoca_assignment_typed_requests(self):
        self.call('hoca_assignment',course_id=2,operation='add',title='Proje',due='2027-01-01')
        self.bridge.study_hoca_assignment.assert_called_once_with(2,'add',title='Proje',due='2027-01-01')
        self.call('hoca_assignment',course_id=2,operation='grade',assignment_id=1,score=80,max_score=100,weight=2)
        self.bridge.study_hoca_assignment.assert_called_with(2,'grade',assignment_id=1,score=80,max_score=100,weight=2)
        with self.assertRaises(ValueError):self.call('hoca_assignment',course_id=2,operation='credit',credit=float('nan'))
        with self.assertRaises(ValueError):self.call('hoca_assignment',course_id=2,operation='done',assignment_id=1,done='true')

    def test_hoca_assignment_export_typed_requests(self):
        self.call('hoca_assignment',course_id=2,operation='task',assignment_id=1)
        self.bridge.study_hoca_assignment.assert_called_once_with(2,'task',assignment_id=1)
        self.call('hoca_assignment',course_id=2,operation='reminder',assignment_id=1,time='14:30')
        self.bridge.study_hoca_assignment.assert_called_with(2,'reminder',assignment_id=1,time='14:30')
        with self.assertRaises(ValueError):self.call('hoca_assignment',course_id=2,operation='reminder',assignment_id=True,time='14:30')
        with self.assertRaises(ValueError):self.call('hoca_assignment',course_id=2,operation='reminder',assignment_id=1,time='')

    def test_hoca_exam_typed_requests(self):
        self.call('hoca_exam_sections',course_id=2,index=0)
        self.bridge.study_hoca_exam_sections.assert_called_once_with(2,0)
        self.call('hoca_exam_select',course_id=2,index=0,key='bio',digest='a'*64,year=2025)
        self.bridge.study_hoca_exam_select.assert_called_once_with(2,0,'bio','a'*64,2025,'','')
        self.call('hoca_quiz_next',course_id=2)
        self.bridge.study_hoca_quiz_next.assert_called_once_with(2)
        self.call('hoca_quiz_answer',course_id=2,qid='q',choice='A',attempt='a'*32)
        self.bridge.study_hoca_quiz_answer.assert_called_once_with(2,'q','A','a'*32)

    def test_hoca_review_exact_identity(self):
        self.call('hoca_review_start',wid='2::Konu::Adım',course_id=2)
        self.bridge.study_hoca_review_start.assert_called_once_with('2::Konu::Adım',2)
        self.call('hoca_review_answer',wid='2::Konu::Adım',course_id=2,token='a'*32,answer='Cevap')
        self.bridge.study_hoca_review_answer.assert_called_once_with('2::Konu::Adım',2,'a'*32,'Cevap')

    def test_hoca_and_voice_existing_methods(self):
        self.call('hoca',text='hoca modu: hücre');self.bridge.send.assert_called_once_with('hoca modu: hücre',self.rid);self.call('speak',text='Ders');self.bridge.study_speak.assert_called_once_with('Ders');self.call('stop');self.bridge.stop_speaking.assert_called_once_with()
    def test_reject_stale_owner_path_and_selection(self):
        for action,kwargs in [('add',{'owner':'bob','path':str(self.path)}),('add',{'path':'outside'}),('math',{'question':'x','selection':{'image_id':'id','box':[.9,.9,.1,.1]}})]:
            with self.assertRaises(ValueError):self.call(action,**kwargs)
        self.bridge.study_add_path.assert_not_called();self.bridge.study_math.assert_not_called()
    def test_owner_switch_during_read(self):
        def switch():self.profile=SimpleNamespace(slug='bob',name='Bob');return {}
        self.bridge.study_overview.side_effect=switch
        with self.assertRaises(ValueError):self.call('read')
    def test_speech_stop_bypasses_busy_without_releasing_other_request(self):
        done=threading.Event();messages=[]
        self.bridge.stop_speaking.return_value=True
        def write(data):messages.append(json.loads(data));done.set()
        rpc=OfficeRequests(self.runtime,write,threading.Event())
        self.assertTrue(rpc.busy.acquire(blocking=False))
        try:
            rpc.request({'op':'study','id':self.rid,'args':{'action':'stop','owner':'alice'}})
            self.assertTrue(done.wait(2));self.assertTrue(messages[-1]['ok'])
            self.bridge.stop_speaking.assert_called_once_with()
            self.assertTrue(rpc.busy.locked())
            done.clear()
            rpc.request({'op':'study','id':'b'*32,'args':{'action':'stop','owner':'bob'}})
            self.assertTrue(done.wait(2));self.assertFalse(messages[-1]['ok'])
            self.bridge.stop_speaking.assert_called_once_with()
            rpc.request({'op':'study','id':'c'*32,'args':{'action':'math_clear','owner':'alice'}})
            self.assertFalse(messages[-1]['ok'])
            self.bridge.study_math_clear.assert_not_called()
        finally:
            rpc.busy.release()

    def test_rpc_dispatch(self):
        done=threading.Event();messages=[]
        def write(data):messages.append(json.loads(data));done.set()
        rpc=OfficeRequests(self.runtime,write,threading.Event());rpc.request({'op':'study','id':self.rid,'args':{'action':'read'}});self.assertTrue(done.wait(2));self.assertTrue(messages[0]['ok']);self.assertEqual(messages[0]['data']['owner'],'alice')
if __name__=='__main__':unittest.main(verbosity=2)
