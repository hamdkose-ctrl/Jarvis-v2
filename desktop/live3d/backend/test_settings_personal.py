import sys,unittest,threading
from types import ModuleType,SimpleNamespace
from contextlib import nullcontext
from unittest.mock import Mock
modules=ModuleType('modules');modules.__path__=[];sys.modules['modules']=modules
modules.llm=SimpleNamespace(owner_context=lambda owner:nullcontext())
modules.persona_contract=SimpleNamespace(PREFERENCES={'formality':('nötr','samimi','resmi')})
personal=ModuleType('modules.personalization');personal._LOCK=threading.RLock();personal.list_users=lambda:['Alice','Bob'];personal.slugify=lambda s:s.lower().replace(' ','-');sys.modules[personal.__name__]=personal
from mascot_settings import perform

class Personal(unittest.TestCase):
 def setUp(self):
  self.p=SimpleNamespace(slug='alice',name='Alice',data={'prefs':{},'facts':['known','other'],'pending_facts':['candidate'],'rules':['rule'],'goals':['goal'],'secret':'HIDDEN'})
  self.b=Mock();self.b.nx_settings.return_value={'learn_from_chat':True};self.b.settings.return_value={'assistant_name':'Jarvis'};self.b.presentation_preferences.return_value={};self.b.history.return_value=[{'ts':'2026-11-30 10:00:00','role':'user','text':'Hello','secret':'HIDDEN'}]
  self.runtime=SimpleNamespace(_p=lambda:self.p,bridge=self.b)
 def runop(self,op,params,owner='alice'):return perform(self.runtime,{'action':'run','owner':owner,'op':op,'params':params})
 def test_read_projects_only_current_profile(self):
  r=perform(self.runtime,{'action':'read','section':'personal'});self.assertEqual(r['memory']['facts'][0],{'index':0,'text':'known'});self.assertEqual(r['users'],['Alice','Bob']);self.assertNotIn('history',r);self.assertNotIn('HIDDEN',str(r));self.b.history.assert_not_called()
 def test_edit_and_delete(self):
  self.b.fact_update.return_value=True;self.b.fact_delete.return_value=True
  self.assertTrue(self.runop('memory_edit',{'key':'facts','index':0,'expected':'known','text':'corrected'})['success']);self.b.fact_update.assert_called_once_with(0,'known','corrected')
  self.runop('memory_delete',{'key':'facts','index':1,'expected':'other','confirmed':True});self.b.fact_delete.assert_called_once_with(1)
 def test_stale_and_unconfirmed_rejected(self):
  for args in [{'key':'facts','index':0,'expected':'old','confirmed':True},{'key':'facts','index':0,'expected':'known','confirmed':False},{'key':'facts','index':-1,'expected':'known','confirmed':True}]:
   with self.assertRaises(ValueError):self.runop('memory_delete',args)
  self.b.fact_delete.assert_not_called()
 def test_pending_single_record_only(self):
  self.b.pending_approve.return_value=1;self.b.pending_reject.return_value=0
  a={'key':'pending_facts','index':0,'expected':'candidate','confirmed':True};self.assertTrue(self.runop('memory_approve',a)['success']);self.b.pending_approve.assert_called_once_with(0);self.assertFalse(self.runop('memory_reject',a)['success']);self.b.pending_reject.assert_called_once_with(0)
 def test_add_routes(self):
  self.b.goal_add.return_value=True;self.b.fact_add.return_value=True;self.b.rule_add.return_value='Kural kaydedildi.'
  for key in ('facts','goals','rules'):self.runop('memory_add',{'key':key,'text':'new record'})
  self.b.goal_add.assert_called_once_with('new record');self.b.fact_add.assert_called_once_with('new record');self.b.rule_add.assert_called_once_with('new record')
 def test_owner_and_profile_commands(self):
  with self.assertRaises(ValueError):self.runop('profile_switch',{'name':'Bob','confirmed':True},'bob')
  with self.assertRaises(ValueError):self.runop('profile_delete',{'name':'Alice','confirmed':True})
  with self.assertRaises(ValueError):self.runop('profile_new',{'name':'Bob','confirmed':True})
  self.b.user_delete.assert_not_called();self.b.user_new.assert_not_called()
  r=self.runop('profile_switch',{'name':'Bob','confirmed':True});self.b.user_switch.assert_called_once_with('Bob');self.assertIn('iletildi',r['message'])
  self.runop('profile_rename',{'name':'Bob','new':'Robert','confirmed':True});self.b.user_rename.assert_called_once_with('Bob','Robert')
 def test_history(self):
  with self.assertRaises(ValueError):self.runop('conversation_clear',{'confirmed':False})
  with self.assertRaises(ValueError):self.runop('conversation_delete',{'day':'bad','confirmed':True})
  with self.assertRaises(ValueError):self.runop('conversation_delete',{'day':'2026-02-30','confirmed':True})
  self.b.history_clear.assert_not_called();self.b.history_delete_conversation.assert_not_called()
  self.b.history_delete_conversation.return_value={'ok':True,'removed':1};self.runop('conversation_delete',{'day':'2026-11-30','confirmed':True});self.b.history_delete_conversation.assert_called_once_with('2026-11-30')
 def test_persona_contract(self):
  self.b.pref_set.return_value=True;self.b.presentation_reset.return_value=True
  self.runop('persona_set',{'key':'formality','value':'samimi'});self.b.pref_set.assert_called_once_with('formality','samimi')
  self.runop('persona_reset',{'key':'formality','value':'learned'});self.b.presentation_reset.assert_called_once_with('formality','learned')
  with self.assertRaises(ValueError):self.runop('persona_set',{'key':'formality','value':'unknown'})
  with self.assertRaises(ValueError):self.runop('persona_reset',{'key':'formality','value':'session'})
 def test_screen_region(self):
  self.b.screen_capture.return_value={'cancelled':True};self.assertFalse(self.runop('screen_region',{'confirmed':True})['success'])
  self.b.screen_capture.return_value={'name':'a.png','path':'x','preview':'PRIVATE'};r=self.runop('screen_region',{'confirmed':True});self.assertTrue(r['success']);self.assertNotIn('PRIVATE',str(r))
if __name__=='__main__':unittest.main()
