import sys,unittest
from types import ModuleType,SimpleNamespace
from contextlib import nullcontext
from unittest.mock import Mock
modules=ModuleType('modules');modules.__path__=[];sys.modules['modules']=modules
modules.llm=SimpleNamespace(owner_context=lambda owner:nullcontext(),provider=lambda:'auto',provider_configuration=lambda:{'backend':'ollama','url':'http://127.0.0.1:11434','model':'x','secret':'HIDDEN'})
from mascot_settings import perform
class Advanced(unittest.TestCase):
 def setUp(self):
  self.b=Mock();self.p=SimpleNamespace(slug='alice',name='Alice');self.rt=SimpleNamespace(_p=lambda:self.p,bridge=self.b)
  self.b.router_ready_status.return_value={'ready_connections':{'gemini':{'configured':True,'model':'test','secret':'HIDDEN'}},'custom_connections':[{'id':'abc','name':'Test','secret_ref':'HIDDEN'}],'last_reply':{'provider':'gemini','model':'test','secret':'HIDDEN'},'gemini_scopes':['conversation']}
  self.b.google_setup_status.return_value={'cred':'hazir','token':True,'secret':'HIDDEN','steps':[{'id':'x','title':'Test','text':'Step','secret':'HIDDEN'}]};self.b.handoff_status.return_value={'place':'ev','ready':True,'secret':'HIDDEN'}
  self.b.update_status.return_value={'sha':'abc','token':True,'secret':'HIDDEN'};self.b.privacy_get.return_value={'mode':'normal','redact':True,'secret':'HIDDEN'};self.b.dependency_lock_status.return_value={'exists':True,'count':3,'secret':'HIDDEN'}
 def runop(self,op,params,owner='alice'):return perform(self.rt,{'action':'run','owner':owner,'op':op,'params':params})
 def test_project_without_secret(self):
  for section in ('models','connections','system'):self.assertNotIn('HIDDEN',str(perform(self.rt,{'action':'read','section':section})))
 def test_provider_save(self):
  self.b.router_ready_key_save.return_value={'ok':True,'key':'secret'};r=self.runop('provider_save',{'provider':'gemini','key':'secret'});self.assertNotIn('secret',str(r));self.b.router_ready_key_save.assert_called_once_with('gemini','secret','alice')
 def test_explicit_provider_test_and_owner(self):
  with self.assertRaises(ValueError):self.runop('provider_check',{'provider':'gemini','confirmed':False})
  with self.assertRaises(ValueError):self.runop('provider_check',{'provider':'gemini','confirmed':True},'bob')
  self.b.router_ready_check.assert_not_called();self.b.router_ready_check.return_value={'ok':True};self.runop('provider_check',{'provider':'groq','confirmed':True});self.b.router_ready_check.assert_called_once_with('groq','alice')
 def test_custom_fields_and_confirm(self):
  with self.assertRaises(ValueError):self.runop('custom_save',{'record':{'secret_ref':'bad'},'key':'x'})
  self.b.router_connection_save.assert_not_called();self.b.router_connection_save.return_value={'ok':True};self.runop('custom_save',{'record':{'name':'Test','model':'x'},'key':'k'});self.b.router_connection_save.assert_called_once_with({'name':'Test','model':'x'},'k','alice')
  with self.assertRaises(ValueError):self.runop('custom_test',{'id':'abc','confirmed':False})
  self.b.router_connection_test.assert_not_called()
 def test_privacy(self):
  perform(self.rt,{'action':'set','owner':'alice','group':'privacy','key':'redact','value':False});self.b.privacy_set.assert_called_once_with({'redact':False})
  with self.assertRaises(ValueError):perform(self.rt,{'action':'set','owner':'alice','group':'privacy','key':'redact','value':'false'})
 def test_github_requires_confirm(self):
  with self.assertRaises(ValueError):self.runop('github_publish',{'confirmed':False})
  self.b.github_publish.assert_not_called();self.b.github_publish.return_value={'ok':True};self.runop('github_publish',{'confirmed':True});self.b.github_publish.assert_called_once()
 def test_no_arbitrary_rpc(self):
  with self.assertRaises(ValueError):self.runop('history_clear',{'confirmed':True})
  self.b.history_clear.assert_not_called()
 def test_learning_report_uses_existing_method_and_redaction(self):
  modules.privacy=SimpleNamespace(redact=Mock(return_value='Rapor: gizlendi'))
  self.b.learning_report.return_value={'text':'secret','ts':'2026-11-30'}
  r=self.runop('learning_report',{});self.b.learning_report.assert_called_once_with(True);modules.privacy.redact.assert_called_once_with('secret',force=True);self.assertEqual(r['report'],'Rapor: gizlendi');self.assertNotIn('secret',str(r))
 def test_google(self):
  self.b.google_upload.return_value='saved';self.runop('google_upload',{'text':'{"installed":{}}'});self.b.google_upload.assert_called_once_with('{"installed":{}}')
  with self.assertRaises(ValueError):self.runop('google_reset',{'confirmed':False})
  self.b.google_reset.assert_not_called()
if __name__=='__main__':unittest.main()
