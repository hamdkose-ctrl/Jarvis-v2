"""Patch and exercise the exact playback-start and receipt anchors, no fake audible device proof."""
import unittest,threading,json,sys
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock,patch
from patch_fixture import patch_voice_caption,patch_caption_surface,prepared,blob,upgrade
from pathlib import Path
from tempfile import TemporaryDirectory
VOICE='''class VoiceLane:
    def __init__(self):
        self._lock = threading.RLock()
        self._closed = False
        self._audible = threading.Event()
    def _stage_event(self, request, stage):
        if stage == "playback_started":
            with self._lock:
                self._audible.set()
    def _receipt(self, receipt):
        with self._lock:
            self._audible.clear()
    def audible(self) -> bool:
        return self._audible.is_set()
'''
SURFACE='''def frame(runtime, visible=None):
    state = runtime.hub.state
    data = {"state":state}
    if visible is not None:
        data["visible"] = bool(visible)
    return data
'''
class CaptionTests(unittest.TestCase):
    def setUp(self):
        ns={'threading':threading};exec(patch_voice_caption(VOICE),ns);self.lane=ns['VoiceLane']()
        self.request=SimpleNamespace(request_id='r1',owner='alice',text='Gerçek konuşma.')
    def test_only_playback_start(self):
        for stage in ('accepted','synthesizing','audio_ready'):
            self.lane._stage_event(self.request,stage);self.assertIsNone(self.lane.mascot_caption('alice'))
        self.lane._stage_event(self.request,'playback_started');self.assertEqual(self.lane.mascot_caption('alice'),{'id':'r1','text':'Gerçek konuşma.'});self.assertIsNone(self.lane.mascot_caption('bob'))
    def test_receipt_clears_and_closed(self):
        self.lane._stage_event(self.request,'playback_started');self.lane._receipt(SimpleNamespace(request_id='r1'));self.assertIsNone(self.lane.mascot_caption('alice'));self.lane._stage_event(self.request,'playback_started');self.lane._closed=True;self.assertIsNone(self.lane.mascot_caption('alice'))
    def test_bounded_caption(self):
        self.request.text='a'*500;self.lane._stage_event(self.request,'playback_started');self.assertEqual(self.lane.mascot_caption('alice')['text'],'a'*360+'…')
    def test_surface_state_and_mute(self):
        modules=ModuleType('modules');modules.voice_runtime=SimpleNamespace(active=lambda:self.lane);ns={'record_failure':Mock()};exec(patch_caption_surface(SURFACE),ns)
        rt=SimpleNamespace(hub=SimpleNamespace(state='speaking'),engine=SimpleNamespace(flags={'speak':True},pc_profile=lambda:SimpleNamespace(slug='alice')))
        with patch.dict(sys.modules,{'modules':modules}):
            self.assertNotIn('speech',ns['frame'](rt));self.lane._stage_event(self.request,'playback_started');self.assertEqual(ns['frame'](rt)['speech']['text'],self.request.text)
            rt.engine.flags['speak']=False;self.assertNotIn('speech',ns['frame'](rt));rt.engine.flags['speak']=True;rt.hub.state='working';self.assertNotIn('speech',ns['frame'](rt))
    def test_reversible_and_exact_source_fence(self):
        for original,transform in ((VOICE,patch_voice_caption),(SURFACE,patch_caption_surface)):
            modified=transform(original);self.assertEqual(transform(modified,True),original)
            with TemporaryDirectory() as d:
                f=Path(d)/'source.py';f.write_text(original);old,new=prepared(f,blob(original.encode()),transform,'MASCOT_V53_CAPTION');self.assertNotEqual(old,new);f.write_bytes(new);self.assertEqual(prepared(f,blob(original.encode()),transform,'MASCOT_V53_CAPTION'),(new,new));f.write_bytes(new+b'\n# unrelated');self.assertRaises(ValueError,prepared,f,blob(original.encode()),transform,'MASCOT_V53_CAPTION')
if __name__=='__main__':unittest.main(verbosity=2)
