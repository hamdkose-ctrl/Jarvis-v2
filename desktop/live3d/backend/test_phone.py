import sys,unittest
from types import ModuleType,SimpleNamespace
from contextlib import nullcontext
from unittest.mock import Mock
modules=ModuleType('modules');modules.__path__=[];sys.modules['modules']=modules
modules.llm=SimpleNamespace(owner_context=lambda owner:nullcontext())
modules.phone_camera=SimpleNamespace(clear=Mock())
from mascot_settings import perform
class PhoneTests(unittest.TestCase):
 def setUp(self):
  self.p=SimpleNamespace(slug='alice',name='Alice');self.b=Mock();self.rt=SimpleNamespace(_p=lambda:self.p,bridge=self.b)
  self.qr=[[False]*21 for _ in range(21)];self.qr[0][0]=True
  self.raw={'user':'Alice','running':True,'connected':False,'scope':'secure','auto':False,'qr_ttl':90,'urls':[{'label':'HTTPS','url':'PRIVATE_CODE','qr':self.qr}],'token':'PRIVATE_TOKEN','https':{'active':True,'url':'PRIVATE_URL'},'tailscale':{'state':'running','user':'PRIVATE_USER'}}
  for n in ('phone_info','phone_toggle','phone_set','phone_token_reset','tailscale_https','tailscale_action'):getattr(self.b,n).return_value=self.raw
 def op(self,op,params,owner='alice'):return perform(self.rt,{'action':'phone_run','owner':owner,'op':op,'params':params})
 def test_status_does_not_expose_pairing_or_secrets(self):
  r=perform(self.rt,{'action':'read','section':'phone'});self.b.phone_info.assert_called_once_with('Alice');self.assertTrue(r['running']);self.assertNotIn('PRIVATE',str(r));self.assertNotIn('pairings',r)
 def test_pair_only_returns_qr(self):
  r=self.op('pair',{});self.b.phone_info.assert_called_once_with('Alice',refresh=True);self.assertEqual(r['pairings'],[{'label':'HTTPS','qr':self.qr}]);self.assertNotIn('PRIVATE',str(r))
 def test_android_only_current_profile(self):
  self.b.phone_app_qr.return_value={'ok':True,'qr':self.qr,'secret':'PRIVATE'};r=self.op('android',{'confirmed':True});self.b.phone_app_qr.assert_called_once_with('Alice');self.assertEqual(r['android_qr'],self.qr);self.assertNotIn('PRIVATE',str(r))
 def test_toggle_scope_auto_https(self):
  self.op('toggle',{'on':True,'confirmed':True});self.b.phone_toggle.assert_called_once_with(True)
  self.op('scope',{'scope':'both','confirmed':True});self.b.phone_set.assert_called_with({'scope':'both'})
  self.op('auto',{'on':False,'confirmed':True});self.b.phone_set.assert_called_with({'auto':False})
  self.op('https',{'on':True,'confirmed':True});self.b.tailscale_https.assert_called_once_with(True)
 def test_wrong_owner_unconfirmed_and_arbitrary_operations(self):
  for op,params,owner in [('toggle',{'on':True,'confirmed':False},'alice'),('reset',{'confirmed':True},'bob'),('scope',{'scope':'internet','confirmed':True},'alice'),('camera_local_enable',{},'alice')]:
   with self.assertRaises(ValueError):self.op(op,params,owner)
  self.b.phone_toggle.assert_not_called();self.b.phone_token_reset.assert_not_called();self.b.phone_set.assert_not_called();self.b.camera_local_enable.assert_not_called()
 def test_reset_and_tailscale(self):
  self.op('reset',{'confirmed':True});self.b.phone_token_reset.assert_called_once_with();self.op('tailscale',{'which':'open'});self.b.tailscale_action.assert_called_once_with('open')
 def test_camera_readonly(self):
  self.b.camera_status.return_value={'device_id':'p1','local_enabled':True,'viewers':1,'has_frame':True};self.b.camera_observation.return_value={'width':640,'height':480,'transport':'jpeg','sha256':'PRIVATE'}
  r=self.op('camera_status',{'device':'p1'});self.b.camera_observation.assert_called_once_with('p1',3.0);self.assertEqual(r['fresh']['width'],640);self.assertNotIn('PRIVATE',str(r));self.b.camera_local_enable.assert_not_called()
 def test_profile_mismatch_fails_closed(self):
  self.raw['user']='Bob'
  with self.assertRaises(ValueError):self.op('pair',{})
 def test_bad_qr_and_error(self):
  self.raw['urls'][0]['qr']=[[1]*21 for _ in range(21)];self.raw['error']='PRIVATE_ERROR';r=self.op('pair',{});self.assertIsNone(r['pairings'][0]['qr']);self.assertTrue(r['has_error']);self.assertNotIn('PRIVATE',str(r))
 def test_real_prerequisites(self):
  r=perform(self.rt,{'action':'read','section':'phone'});self.assertTrue(r['camera_ready']);self.assertTrue(r['web_ready'])
  self.raw['scope']='tailscale';self.assertFalse(perform(self.rt,{'action':'read','section':'phone'})['camera_ready'])
  self.raw.update(scope='secure',running=False,https={'active':False},error='PRIVATE');r=perform(self.rt,{'action':'read','section':'phone'});self.assertEqual(r['problem'],'https_required');self.assertFalse(r['web_ready']);self.assertNotIn('PRIVATE',str(r))
 def test_android_actual_error_categories(self):
  for msg,problem in [('Bu kullanıcının Gemini anahtarı yok.','gemini_required'),('Tailscale HTTPS bağlantısını aç.','https_required'),('QR üretilemedi: segno','qr_dependency'),('PRIVATE','service_error')]:
   self.b.phone_app_qr.return_value={'ok':False,'msg':msg};r=self.op('android',{'confirmed':True});self.assertEqual(r['problem'],problem);self.assertNotIn('PRIVATE',str(r))
 def test_token_reset_clears_camera(self):
  modules.phone_camera.clear.reset_mock();self.op('reset',{'confirmed':True});modules.phone_camera.clear.assert_called_once_with()
 def test_pair_address_only_on_explicit_request(self):
  url='https://pc.example.ts.net/#p='+'a'*32
  self.raw['urls'][0].update(url=url,qr=None)
  self.assertNotIn(url,str(perform(self.rt,{'action':'read','section':'phone'})))
  self.assertEqual(self.op('pair',{})['pairings'][0]['url'],url)
  for bad in ['javascript:alert(1)','https://pc.example/?token=secret','https://pc.example/#p=short']:
   self.raw['urls'][0]['url']=bad;self.assertNotIn('url',self.op('pair',{})['pairings'][0])
 def test_ntfy_bridge_operations_and_scope(self):
  self.p.data={'prefs':{'ntfy_topic':'private-topic'}}
  r=perform(self.rt,{'action':'read','section':'phone'});self.assertTrue(r['ntfy_on']);self.assertNotIn('private-topic',str(r))
  self.b.ntfy.return_value={'on':True,'topic':'private-topic','msg':'Hazır'}
  for action in ('on','show','test','off'):
   r=self.op('ntfy',{'which':action,'confirmed':True});self.b.ntfy.assert_called_with(action)
   self.assertEqual('ntfy_topic' in r,action in ('on','show'))
  for action,owner,confirmed in [('invalid','alice',True),('on','bob',True),('off','alice',False)]:
   with self.assertRaises(ValueError):self.op('ntfy',{'which':action,'confirmed':confirmed},owner)
if __name__=='__main__':unittest.main()
