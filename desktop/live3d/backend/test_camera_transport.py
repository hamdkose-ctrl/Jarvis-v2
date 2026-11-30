import unittest,sys,types,base64,io,time
from pathlib import Path
from unittest.mock import Mock,patch
from contextlib import nullcontext
from PIL import Image
from patch_fixture import patch_phone,patch_phone_pages,prepared,blob

# Isolated stand-in for the existing bridge contract; tests do not claim real Windows capture.
modules=types.ModuleType('modules');modules.__path__=[];sys.modules['modules']=modules
class Bridge:
 def __init__(self):self.states={}
 def local_enable(self,o,d):self.states[o,d]=None
 def local_disable(self,o,d):self.states.pop((o,d),None)
 def submit_frame(self,o,d,raw,**kw):
  if (o,d) not in self.states:raise PermissionError
  self.states[o,d]=raw
 def frame_bytes(self,o,d,**kw):return self.states.get((o,d))
modules.camera_bridge=Bridge();modules.llm=types.SimpleNamespace(owner_context=lambda _:nullcontext())
import phone_camera as c
modules.phone_camera=c
from mascot_settings import perform
SID='a'*32;OTHER='b'*32

def jpeg(w=320,h=180):
 b=io.BytesIO();Image.new('RGB',(w,h),'red').save(b,'JPEG');return base64.b64encode(b.getvalue()).decode()
class CameraTests(unittest.TestCase):
 def tearDown(self):c.clear();self.assertFalse(modules.camera_bridge.states)
 def op(self,op,owner='alice',token='token',sid=SID,**more):return c.handle(owner,token,dict(op=op,session=sid,**more))
 def test_start_frame_preview_stop(self):
  self.op('start');self.assertEqual(c.preview('alice'),{'active':True,'image':None});self.op('frame',jpeg=jpeg());self.assertTrue(c.preview('alice')['image'].startswith('data:image/jpeg;base64,'));self.assertEqual(c.preview('bob'),{'active':False,'image':None});self.op('stop');self.assertFalse(c.preview('alice')['active'])
 def test_no_start_by_frame(self):
  with self.assertRaises(PermissionError):self.op('frame',jpeg=jpeg())
 def test_other_token_and_session(self):
  self.op('start');
  for token,sid in [('other',SID),('token',OTHER)]:
   with self.assertRaises(PermissionError):self.op('frame',token=token,sid=sid,jpeg=jpeg())
   self.op('stop',token=token,sid=sid);self.assertTrue(c.preview('alice')['active'])
  with self.assertRaises(PermissionError):self.op('start',sid=OTHER)
 def test_bad_jpeg(self):
  self.op('start')
  for val in ('bad',base64.b64encode(b'not jpeg').decode(),jpeg(1000,1000),'x'*140001):
   with self.assertRaises(ValueError):self.op('frame',jpeg=val)
  self.assertIsNone(c.preview('alice')['image'])
 def test_expired_lease_clears_frame(self):
  with patch.object(c,'TTL',0.05):self.op('start');self.op('frame',jpeg=jpeg())
  time.sleep(.15);self.assertEqual(c.preview('alice'),{'active':False,'image':None});self.assertFalse(modules.camera_bridge.states)
 def test_stale_timer_cannot_close_renewal(self):
  self.op('start');generation=c._LEASES['alice'][3];self.op('frame',jpeg=jpeg());c._expire('alice',generation);self.assertTrue(c.preview('alice')['active'])
 def test_strict_origin(self):
  endpoint='https://host.example.ts.net';self.assertTrue(c.secure_origin('127.0.0.1',endpoint,'host.example.ts.net',endpoint));self.assertTrue(c.secure_origin('::1',endpoint,'127.0.0.1:8765',endpoint))
  for peer,origin,host,url in [('192.168.1.5',endpoint,'host.example.ts.net',endpoint),('127.0.0.1','https://evil.test','host.example.ts.net',endpoint),('127.0.0.1',None,'host.example.ts.net',endpoint),('127.0.0.1',endpoint,'evil.test',endpoint),('127.0.0.1',endpoint,'host.example.ts.net','http://host.example.ts.net')]:self.assertFalse(c.secure_origin(peer,origin,host,url))
 def test_clear_all(self):
  self.op('start');self.op('start',owner='bob');c.clear();self.assertFalse(c.preview('alice')['active']);self.assertFalse(c.preview('bob')['active'])
 def test_desktop_owner_only(self):
  self.op('start');self.op('frame',jpeg=jpeg());p=types.SimpleNamespace(slug='alice',name='Alice');b=types.SimpleNamespace(_runtime=types.SimpleNamespace(phone=types.SimpleNamespace(running=True)));rt=types.SimpleNamespace(_p=lambda:p,bridge=b)
  req={'action':'phone_run','owner':'alice','op':'camera_preview','params':{}};self.assertTrue(perform(rt,req)['image']);b._runtime.phone.running=False;self.assertIsNone(perform(rt,req)['image']);req['owner']='bob';self.assertRaises(ValueError,perform,rt,req)
 def test_patch_reverse(self):
  phone='''class Server:\n    def start(self):\n        if True:\n            class Handler:\n                def do_POST(self):\n                    if self.path == "/api/photo":\n                        pass\n    def stop(self):\n        self.clear_pairings()\n'''
  page='PAGE = r"""<dialog id="tools"><button class="ur" id="tool-photo">Fotoğraf Çek</button></dialog><script></script><script src="/mobile-install.js"></script></body></html>"""\n'
  for fn,src in [(patch_phone,phone),(patch_phone_pages,page)]:
   out=fn(src);compile(out,'fixture','exec');self.assertEqual(fn(out,True),src);self.assertIn('PHONE_V49_CAMERA',out)
if __name__=='__main__':unittest.main()
