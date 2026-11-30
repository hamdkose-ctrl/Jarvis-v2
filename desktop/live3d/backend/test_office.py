"""Contract tests against the engine-facing services; no live job is created."""
import importlib.util, json, sys, threading, unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

modules = ModuleType('modules'); modules.__path__=[]
sys.modules['modules']=modules
for key in ('diagnostics','team_center','team_control_service','team_verify_service','hooks','canonical_planning_queue','task_queue'):
    value=ModuleType('modules.'+key); setattr(modules,key,value);sys.modules[value.__name__]=value
modules.diagnostics.record_failure=Mock()
modules.hooks.register=Mock()
from mascot_office import perform, OfficeRequests, _observe, _recent_activity

class OfficeContract(unittest.TestCase):
    def setUp(self):
        self.profile=SimpleNamespace(slug='alice',name='Alice')
        self.submit=Mock(return_value=True)
        self.rt=SimpleNamespace(_p=lambda:self.profile,engine=SimpleNamespace(submit=self.submit))
        self.member={'id':'research','name':'Araştırma','tools':['research'],'tags':[]}
        self.snapshot={'owner':'alice','members':[self.member],'revision':'a'*64,'capabilities':[],
                       'jobs':[{'id':'a'*12,'kind':'goal','state':'running','control':'abc','steps':[{'id':'1','tool':'research','state':'running','specialist':{'id':'research'},'text':'visible','secret':'hidden'}]}],
                       'source_events':['irrelevant'], 'specialist_contracts':{'specialists':[]}}
        modules.team_center.snapshot=Mock(return_value=self.snapshot)
        modules.team_center.members=Mock(return_value=[self.member])
        modules.team_center.save_members=Mock()
        def member(owner, identity):
            if owner != 'alice' or identity != self.member['id'] or self.member.get('enabled') is False:
                raise ValueError('Seçilen uzman etkin değil.')
            return self.member
        modules.team_center.preferred_member=Mock(side_effect=member)
        modules.task_queue.scheduler_active=Mock(return_value=True)
        modules.canonical_planning_queue.enqueue=Mock(return_value=('a'*16,'Planlama kuyruğuna alındı.'))
        modules.team_control_service.dispatch=Mock(return_value='İptal kaydedildi')
        modules.team_verify_service.verify=Mock(return_value={'ok':True,'message':'Kanıt doğrulandı'})
        self.rid='f'*32
    def test_read_projection(self):
        r=perform(self.rt,'snapshot',{},self.rid)
        modules.team_center.snapshot.assert_called_once_with('alice')
        self.assertEqual(r['jobs'][0]['steps'][0]['state'],'running')
        self.assertNotIn('secret',r['jobs'][0]['steps'][0]);self.assertNotIn('source_events',r)
    def test_owner_and_revision(self):
        with self.assertRaises(ValueError):perform(self.rt,'save',{'owner':'bob','members':[],'revision':'a'*64},self.rid)
        with self.assertRaises(ValueError):perform(self.rt,'save',{'owner':'alice','members':[]},self.rid)
        modules.team_center.save_members.assert_not_called()
        perform(self.rt,'save',{'owner':'alice','members':[self.member],'revision':'a'*64},self.rid)
        modules.team_center.save_members.assert_called_once_with('alice',[self.member],'a'*64)
    def test_submit_existing_engine(self):
        r=perform(self.rt,'submit',{'owner':'alice','text':'Araştır','preferred':''},self.rid)
        self.submit.assert_called_once_with('Araştır','yazı','Alice',rid=self.rid)
        self.assertIn('iletildi',r['message'])
        modules.canonical_planning_queue.enqueue.assert_not_called()
    def test_exact_specialist_uses_existing_scheduler(self):
        r=perform(self.rt,'submit',{'owner':'alice','text':' Araştır ','preferred':'research'},self.rid)
        self.assertEqual(r['job_id'],'a'*16)
        modules.canonical_planning_queue.enqueue.assert_called_once_with('alice',self.rid,'Araştır',preferred_specialist='research')
        self.submit.assert_not_called()
    def test_selected_unavailable_never_falls_back(self):
        for who in ('unknown','research'):
            self.member['enabled']=False
            with self.assertRaises(ValueError):perform(self.rt,'submit',{'owner':'alice','text':'x','preferred':who},self.rid)
        self.member['enabled']=True
        modules.task_queue.scheduler_active.return_value=False
        with self.assertRaises(ValueError):perform(self.rt,'submit',{'owner':'alice','text':'x','preferred':'research'},self.rid)
        modules.canonical_planning_queue.enqueue.assert_not_called()
        self.submit.assert_not_called()
    def test_workspace_open_is_owner_bound(self):
        modules.agent_workspace=SimpleNamespace(open_workspace=Mock(return_value={'message':'açıldı'}))
        with self.assertRaises(ValueError):perform(self.rt,'workspace',{'owner':'bob','specialist':'research'},self.rid)
        modules.agent_workspace.open_workspace.assert_not_called()
        result=perform(self.rt,'workspace',{'owner':'alice','specialist':'research'},self.rid)
        modules.agent_workspace.open_workspace.assert_called_once_with('alice','research')
        self.assertEqual(result['message'],'açıldı')
    def test_control_exact_identity(self):
        result=perform(self.rt,'control',{'owner':'alice','kind':'goal','id':'a'*12,'action':'cancel','control':'abc'},self.rid)
        self.assertEqual(result,'İptal kaydedildi')
        modules.team_control_service.dispatch.assert_called_once_with('alice','Alice',self.submit,'goal','a'*12,'cancel','abc','','')
        with self.assertRaises(ValueError):perform(self.rt,'control',{'owner':'bob','id':'a'*12},self.rid)
        self.assertEqual(modules.team_control_service.dispatch.call_count,1)
    def test_verify(self):
        r=perform(self.rt,'verify',{'owner':'alice','kind':'goal','id':'a'*12},self.rid)
        modules.team_verify_service.verify.assert_called_once_with('alice','goal','a'*12)
        self.assertEqual(r['message'],'Kanıt doğrulandı')
    def test_switch_during_read(self):
        def switch(owner):self.profile=SimpleNamespace(slug='bob',name='Bob');return self.snapshot
        modules.team_center.snapshot.side_effect=switch
        with self.assertRaises(ValueError):perform(self.rt,'snapshot',{},self.rid)
    def test_artifact_chunks(self):
        import base64
        content=base64.b64encode(b'x'*800000).decode('ascii')
        modules.team_center.artifact=Mock(return_value={'owner':'alice','name':'out.txt','content':content})
        args={'owner':'alice','kind':'goal','id':'a'*12,'step':'s1','name':'out.txt'}
        first=perform(self.rt,'artifact',args,self.rid)
        second=perform(self.rt,'artifact',{**args,'offset':1000000},self.rid)
        self.assertEqual(first['part']+second['part'],content)
        self.assertEqual(first['digest'],second['digest'])
        modules.team_center.artifact.assert_called_with('alice','goal','a'*12,'s1','out.txt')
        with self.assertRaises(ValueError):perform(self.rt,'artifact',{**args,'offset':1},self.rid)
    def test_activity_is_owner_scoped_and_no_prompt(self):
        _observe({'name':'sub_agent','owner':'alice','occurred_at':10,'payload':{'phase':'start','job_id':'j','step_id':'s','specialist':'research','tool':'research','secret':'no'}})
        _observe({'name':'sub_agent','owner':'bob','occurred_at':11,'payload':{'phase':'end','state':'done','job_id':'b'}})
        rows=_recent_activity('alice');self.assertTrue(any(x['job_id']=='j' for x in rows));self.assertFalse(any(x['job_id']=='b' for x in rows));self.assertNotIn('secret',rows[-1])
    def test_completion_releases_slot_before_reply(self):
        replies=[];event=threading.Event()
        def write(raw):
            replies.append(json.loads(raw))
            if len(replies)==1:
                req.request({'id':'b'*32,'op':'snapshot','args':{}})
            else:event.set()
        req=OfficeRequests(self.rt,write,threading.Event())
        req.request({'id':self.rid,'op':'snapshot','args':{}})
        self.assertTrue(event.wait(2))
        self.assertEqual([x['ok'] for x in replies],[True,True])

    def test_request_protocol(self):
        received=[];event=threading.Event()
        def write(raw):received.append(json.loads(raw));event.set()
        req=OfficeRequests(self.rt,write,threading.Event())
        req.request({'id':self.rid,'op':'snapshot','args':{}})
        self.assertTrue(event.wait(2));self.assertTrue(received[-1]['ok']);self.assertEqual(received[-1]['id'],self.rid)
        event.clear();req.request({'id':self.rid,'op':'shell','args':{}});self.assertTrue(event.wait(2));self.assertFalse(received[-1]['ok'])
        req.request({'id':'wrong','op':'snapshot','args':{}});self.assertEqual(len(received),2)

if __name__=='__main__':unittest.main(verbosity=2)
