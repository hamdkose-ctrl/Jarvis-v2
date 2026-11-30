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
class DailyTests(unittest.TestCase):
    def setUp(self):
        self.data={'tasks':[{'id':1,'text':'Görev','done':False}],'events':[{'id':2,'title':'Toplantı','when':'2026-11-30T15:00'}],'items':[{'id':3,'text':'Not','title':'Başlık','photo':'private/path.jpg'}],'contacts':{'Ahmet':'905551234567'}}
        self.profile=SimpleNamespace(slug='alice',name='Alice',data=self.data);self.bridge=Mock();self.runtime=SimpleNamespace(_p=lambda:self.profile,bridge=self.bridge)
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.path=Path(d.name)/'note.png';self.path.write_bytes(b'image');modules.nxapi.allowed=lambda p:self.path if str(p)==str(self.path) else None
        self.rid='a'*32
    def call(self,action,**args):return perform(self.runtime,'daily',{'action':action,**({'owner':'alice'} if action!='read' else {}),**args},self.rid)
    def test_read_real_profile_not_broad_snapshot(self):
        r=self.call('read');self.assertEqual(r['owner'],'alice');self.assertTrue(r['result']['notes'][0]['photo']);self.assertNotIn('private/path',json.dumps(r));self.bridge.snapshot.assert_not_called()
    def test_calendar(self):
        self.call('event_add',title='Toplantı',when='2026-12-01T15:00');self.bridge.event_add.assert_called_once_with('Toplantı','2026-12-01T15:00')
        self.call('event_text',text='yarın toplantı');self.bridge.event_add_text.assert_called_once_with('yarın toplantı',True)
        self.call('event_delete',id=2);self.bridge.event_delete.assert_called_once_with(2)
    def test_tasks(self):
        self.call('task_add',text='İş',when='');self.bridge.task_add.assert_called_once_with('İş','')
        self.call('task_toggle',id=1);self.bridge.task_toggle.assert_called_once_with(1)
        self.call('task_delete',id=1);self.bridge.task_delete.assert_called_once_with(1)
        self.call('task_clear');self.bridge.task_clear_done.assert_called_once_with()
    def test_note(self):
        self.call('note_add',text='Metin',title='Başlık',path=str(self.path));self.bridge.note_add.assert_called_once_with('Metin',str(self.path),'Başlık')
        self.call('note_image',id=3);self.bridge.note_image.assert_called_once_with(3)
        self.call('note_delete',id=3);self.bridge.note_delete.assert_called_once_with(3)
    def test_bad_photo_or_empty_note(self):
        for kw in [{'path':'outside','text':'a'},{'path':'','text':''}]:
            with self.assertRaises(ValueError):self.call('note_add',title='',**kw)
        self.bridge.note_add.assert_not_called()
    def test_contacts_and_message(self):
        self.call('contact_add',name='Ali',phone='05551234567');self.bridge.contact_add.assert_called_once_with('Ali','05551234567')
        self.call('whatsapp',name='Ahmet',text='Merhaba');self.bridge.whatsapp_send.assert_called_once_with('Ahmet','Merhaba')
        self.call('contact_delete',name='Ahmet');self.bridge.contact_delete.assert_called_once_with('Ahmet')
    def test_unknown_target_or_owner(self):
        for action,kw in [('task_delete',{'id':999}),('note_image',{'id':True}),('event_delete',{'id':1}),('whatsapp',{'name':'Bob','text':'x'}),('task_add',{'owner':'bob','text':'x','when':''})]:
            with self.assertRaises(ValueError):self.call(action,**kw)
        self.assertFalse(self.bridge.mock_calls)
    def test_queue_rejection(self):
        self.bridge.whatsapp_send.return_value=False
        with self.assertRaises(ValueError):self.call('whatsapp',name='Ahmet',text='Merhaba')
    def test_switch_during_action(self):
        def switch(*a):self.profile=SimpleNamespace(slug='bob',name='Bob',data={});return True
        self.bridge.task_toggle.side_effect=switch
        with self.assertRaises(ValueError):self.call('task_toggle',id=1)
    def test_budget(self):
        self.data['items']=[{'id':n,'text':'ş'*16000,'photo':False} for n in range(100)];r=self.call('read')['result'];self.assertLessEqual(len(json.dumps(r,ensure_ascii=True)),1200000);self.assertEqual(r['counts']['items'],100);self.assertLess(len(r['notes']),100)
    def test_hoca_toggle(self):
        perform(self.runtime,'study',{'action':'hoca_toggle','owner':'alice','enabled':False},self.rid);self.bridge.settings_save.assert_called_once_with({'hoca_enabled':False})
    def test_study_restore_and_clear(self):
        perform(self.runtime,'study',{'action':'restore','owner':'alice','doc':3,'path':str(self.path)},self.rid)
        self.bridge.study_source_restore_original.assert_called_once_with(3,str(self.path))
        perform(self.runtime,'study',{'action':'clear_sources','owner':'alice'},self.rid)
        self.bridge.study_clear_documents.assert_called_once_with()
    def test_media_existing_service(self):
        self.bridge.study_media.return_value={'topic':'Hücre','videos':[]}
        result=perform(self.runtime,'study',{'action':'media','owner':'alice','topic':'Hücre','course':'Biyoloji'},self.rid)
        self.assertEqual(result['result']['topic'],'Hücre');self.bridge.study_media.assert_called_once_with('Hücre','Biyoloji')
    def test_rpc(self):
        done=threading.Event();messages=[]
        def write(data):messages.append(json.loads(data));done.set()
        rpc=OfficeRequests(self.runtime,write,threading.Event());rpc.request({'op':'daily','id':self.rid,'args':{'action':'read'}});self.assertTrue(done.wait(2));self.assertTrue(messages[0]['ok']);self.assertEqual(messages[0]['data']['owner'],'alice')
if __name__=='__main__':unittest.main(verbosity=2)
