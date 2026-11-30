import unittest,sys,json,tempfile
from types import SimpleNamespace,ModuleType
from contextlib import nullcontext
from unittest.mock import Mock
from pathlib import Path
modules=ModuleType('modules');modules.__path__=[];sys.modules['modules']=modules
for name in ('diagnostics','llm','mascot_settings','nxapi','screen_capture'):
    m=ModuleType('modules.'+name);setattr(modules,name,m);sys.modules[m.__name__]=m
modules.diagnostics.record_failure=Mock();modules.llm.owner_context=lambda owner:nullcontext();modules.mascot_settings._pinned=lambda runtime,profile:nullcontext()
from mascot_office import perform
from patch_fixture import patch_screen_capture
class LegacyTools(unittest.TestCase):
    def setUp(self):
        self.profile=SimpleNamespace(slug='alice',name='Alice',data={});self.bridge=Mock();self.mode=None;self.engine=Mock();self.engine.set_share.side_effect=self.share
        self.runtime=SimpleNamespace(_p=lambda:self.profile,bridge=self.bridge,engine=self.engine,vision=SimpleNamespace(mode=lambda:self.mode));self.bridge.map.return_value={'tools':[{'id':'t','actions':[]}],'placeholders':[]};self.bridge.map_set_policy.return_value={'ok':True};self.bridge.send.return_value=True
    def share(self,mode):self.mode=mode;return 'Tamam'
    def call(self,action,**args):return perform(self.runtime,'daily',{'action':action,'owner':'alice',**args},'a'*32)['result']
    def test_map(self):self.assertEqual(self.call('map_read')['tools'][0]['id'],'t');self.bridge.map.assert_called_once_with()
    def test_policy(self):self.assertTrue(self.call('map_policy',tool='t',selected='read',policy='deny')['ok']);self.bridge.map_set_policy.assert_called_once_with('t','read','deny')
    def test_rejection(self):
        self.bridge.map_set_policy.return_value=None
        with self.assertRaises(ValueError):self.call('map_policy',tool='t',selected='read',policy='allow')
        with self.assertRaises(ValueError):self.call('map_policy',tool='t',selected='read',policy='locked')
    def test_vision(self):
        self.assertEqual(self.call('vision_read')['mode'],'off');self.assertEqual(self.call('vision_share',mode='camera')['mode'],'camera');self.bridge.preview.return_value='data:image/png;base64,AA=='
        self.assertEqual(self.call('vision_preview')['image'],'data:image/png;base64,AA==');self.assertEqual(self.call('vision_share',mode='off')['mode'],'off');self.bridge.preview.reset_mock();self.assertNotIn('image',self.call('vision_preview'));self.bridge.preview.assert_not_called()
    def test_failed_share(self):
        self.engine.set_share.side_effect=lambda mode:'Gizlilik engeli'
        with self.assertRaisesRegex(ValueError,'Gizlilik'):self.call('vision_share',mode='screen')
    def test_capture(self):
        modules.screen_capture.capture=Mock(return_value={'name':'ekran.png','path':'C:/Documents/ekran.png','preview':'large'})
        self.bridge.file_preview.return_value={'owner':'alice','image':'data:image/webp;base64,AA=='};r=self.call('vision_capture');self.assertEqual(r['image'],'data:image/webp;base64,AA==');self.assertNotIn('preview',r);modules.screen_capture.capture.assert_called_once_with(self.runtime,native_hidden=True)
        modules.screen_capture.capture.return_value={'cancelled':True};self.assertTrue(self.call('vision_capture')['cancelled'])
    def test_pc(self):
        for op,text,expected in [('guide','Dosya aç','PC yardımı: Dosya aç'),('task','Hesap yap','PC görevi: Hesap yap'),('windows','','açık pencereleri listele'),('permissions','','PC izinleri'),('screen','','ekranı analiz et')]:
            self.assertTrue(self.call('pc_command',operation=op,text=text)['queued']);self.bridge.send.assert_called_with(expected,'a'*32)
        self.bridge.send.return_value=False
        with self.assertRaises(ValueError):self.call('pc_command',operation='windows')
    def test_stop_and_reflection(self):
        self.bridge.stop_task.return_value={'stopped':False,'msg':'Arka plan korundu'};self.assertFalse(self.call('stop_task')['stopped']);self.bridge.reflection.return_value={'week_commands':7};self.assertEqual(self.call('reflection')['week_commands'],7)
    def test_owner(self):
        with self.assertRaises(ValueError):self.call('vision_share',owner='bob',mode='screen')
        self.engine.set_share.assert_not_called()
        def switch():self.profile=SimpleNamespace(slug='bob',name='Bob');return {'tools':[]}
        self.bridge.map.side_effect=switch
        with self.assertRaises(ValueError):self.call('map_read')
    def test_news_routes_existing_engine(self):
        self.assertTrue(self.call('news',topic='')['queued'])
        self.bridge.send.assert_called_once_with('Bugünkü haberleri özetle','a'*32)
        self.assertTrue(self.call('news',topic='teknoloji')['queued'])
        self.bridge.send.assert_called_with('Güncel haberleri ara: teknoloji','a'*32)
    def test_news_rejection_and_owner(self):
        with self.assertRaises(ValueError):self.call('news',owner='bob',topic='teknoloji')
        self.bridge.send.assert_not_called()
        self.bridge.send.return_value=False
        with self.assertRaises(ValueError):self.call('news',topic='teknoloji')
    def test_news_length(self):
        with self.assertRaises(ValueError):self.call('news',topic='x'*201)
        self.bridge.send.assert_not_called()
    def test_capture_patch(self):
        source="def capture(runtime):\n    hidden = False\n    try:\n        if not hidden:\n            raise ValueError('Jarvis penceresi gizlenemedi; ekran görüntüsü alınmadı.')\n        return True\n    finally:\n        pass\n";p=patch_screen_capture(source);self.assertEqual(patch_screen_capture(p,True),source);ns={};exec(p,ns)
        with self.assertRaises(ValueError):ns['capture'](None)
        self.assertTrue(ns['capture'](None,native_hidden=True))
if __name__=='__main__':unittest.main(verbosity=2)
