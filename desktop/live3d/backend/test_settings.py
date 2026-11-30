import sys, unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock
from contextlib import nullcontext
modules=ModuleType('modules');modules.__path__=[];sys.modules['modules']=modules
modules.llm=SimpleNamespace(owner_context=lambda owner:nullcontext(),provider=lambda:'smart_router')
from mascot_settings import perform
class SettingsTests(unittest.TestCase):
 def setUp(self):
  self.p=SimpleNamespace(slug='alice',name='Alice')
  self.bridge=Mock();self.bridge.nx_settings.return_value={'nx_theme':'dark','tray':True,'secret':'NEVER'}
  self.bridge.settings.return_value={'input_device':'Mic','saved':{'token':'NEVER'},'assistant_name':'Jarvis'}
  self.bridge.input_devices.return_value=[{'name':'Mic'}];self.bridge.voice_options.return_value={'voices':[{'key':'tr','name':'Türkçe','secret':'NEVER'}],'voice':'tr'}
  self.bridge.router_ready_status.return_value={'ready_connections':{'gemini':{'model':'x','message':'ok','secret':'NEVER'}},'last_reply':{'provider':'gemini','model':'x'}}
  self.rt=SimpleNamespace(_p=lambda:self.p,bridge=self.bridge)
 def test_reads_project_only(self):
  for sec in ('general','voice','models'):
   r=perform(self.rt,{'action':'read','section':sec});self.assertNotIn('NEVER',str(r));self.assertEqual(r['owner'],'alice')
 def test_write_allowlist(self):
  r=perform(self.rt,{'action':'set','owner':'alice','group':'ui','key':'tray','value':False});self.assertEqual(r['owner'],'alice');self.bridge.nx_set.assert_called_once_with('tray',False)
  for key,val in [('tray','false'),('ai_mode','groq'),('token','bad')]:
   with self.assertRaises(ValueError):perform(self.rt,{'action':'set','owner':'alice','group':'ui','key':key,'value':val})
  self.assertEqual(self.bridge.nx_set.call_count,1)
 def test_owner_and_invalid_voice(self):
  for owner,val in [('bob','Mic'),('alice','Bogus')]:
   with self.assertRaises(ValueError):perform(self.rt,{'action':'set','owner':owner,'group':'voice','key':'input_device','value':val})
  self.bridge.settings_save.assert_not_called()
 def test_voice_and_folder(self):
  perform(self.rt,{'action':'set','owner':'alice','group':'voice','key':'wake_sensitivity','value':3});self.bridge.settings_save.assert_called_once_with({'wake_sensitivity':3})
  perform(self.rt,{'action':'folder','owner':'alice','which':'data'});self.bridge.open_folder.assert_called_once_with('data')
  with self.assertRaises(ValueError):perform(self.rt,{'action':'folder','owner':'alice','which':'../../'})
if __name__=='__main__':unittest.main()
