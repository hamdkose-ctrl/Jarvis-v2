"""Muted responses use real Hub-shaped events and the verified Surface patch."""
import queue, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from patch_fixture import SILENT_CAPTION, patch_silent_caption, upgrade, blob

SOURCE='''def frame(runtime, visible=None):
    data = {}
    if visible is not None:
        data["visible"] = bool(visible)
    return data

class Surface:
    def pump(self):
        ticks = 30
        try:
            while not self.stopped.is_set():
                payload = frame(self.runtime, self.visible)
                self._write(payload)
        finally:
            try:
                self.process.stdin.close()
            except OSError:
                pass
'''

class SilentCaptionTests(unittest.TestCase):
    def setUp(self):
        ns={};exec(SILENT_CAPTION,ns);self.caption=ns['SilentCaption']();self.q=queue.Queue()
        self.owner='alice';self.rt=SimpleNamespace(engine=SimpleNamespace(flags={'speak':False},pc_profile=lambda:SimpleNamespace(slug=self.owner)))
    def put(self,text='Gerçek yanıt',owner='alice',kind='assistant',stamp=100):
        self.q.put({'k':kind,'t':text,'user':owner,'ts':stamp})
    def poll(self,now=10,wall=100,visible=True):return self.caption.poll(self.rt,self.q,visible,now,wall)
    def test_fresh_answer_expires(self):
        self.assertIsNone(self.poll());self.put();self.assertEqual(self.poll()['text'],'Gerçek yanıt');self.assertIsNotNone(self.poll(15));self.assertIsNone(self.poll(17))
    def test_mute_and_unmute_never_replay(self):
        self.rt.engine.flags['speak']=True;self.put();self.assertIsNone(self.poll());self.rt.engine.flags['speak']=False;self.assertIsNone(self.poll());self.put();self.assertIsNotNone(self.poll());self.rt.engine.flags['speak']=True;self.assertIsNone(self.poll())
    def test_no_cross_owner_or_stale_reply(self):
        self.put(owner='bob');self.put(stamp=90);self.assertIsNone(self.poll());self.put();self.assertIsNotNone(self.poll());self.owner='bob';self.assertIsNone(self.poll());self.put(owner='alice');self.assertIsNone(self.poll());self.put(owner='bob');self.assertIsNotNone(self.poll())
    def test_hide_sleep_user_and_reconcile(self):
        for mode in ['hide','sleep','user','reconcile']:
            self.put();self.assertIsNotNone(self.poll());
            if mode=='hide':self.assertIsNone(self.poll(visible=False))
            elif mode=='sleep':self.rt.engine.flags['sleep']=True;self.assertIsNone(self.poll());self.rt.engine.flags['sleep']=False
            else:self.put(kind=mode);self.assertIsNone(self.poll())
    def test_bounded_text_and_distinct_id(self):
        self.put('a'*700);first=self.poll();self.assertEqual(first['text'],'a'*360+'…');self.put('a'*700);self.assertNotEqual(first['id'],self.poll()['id'])
    def test_source_patch_and_frame(self):
        patched=patch_silent_caption(SOURCE);self.assertEqual(patch_silent_caption(patched,True),SOURCE);ns={};exec(patched,ns)
        reply={'id':'reply-1','text':'Yanıt'};self.assertEqual(ns['frame'](self.rt,True,reply),{'reply':reply,'visible':True});self.rt.engine.flags['speak']=True;self.assertEqual(ns['frame'](self.rt,True,reply),{'visible':True})
        with TemporaryDirectory() as d:
            f=Path(d)/'surface.py';f.write_text(SOURCE);_,new=upgrade(f,blob(SOURCE.encode()),patch_silent_caption,'MASCOT_V61_REPLY',[]);f.write_bytes(new);self.assertEqual(upgrade(f,blob(SOURCE.encode()),patch_silent_caption,'MASCOT_V61_REPLY',[]),(new,new))
if __name__=='__main__':unittest.main(verbosity=2)
