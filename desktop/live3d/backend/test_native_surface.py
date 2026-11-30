"""Exercise V55 route changes; simulated process and Windows browser calls."""
import json, threading, unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from patch_fixture import patch_native_surface, patch_window, prepared, blob

SURFACE='''class Surface:
    def __init__(self, runtime, process):
        self.runtime, self.process = runtime, process
        self.active = False
        self.stopped = threading.Event()
        self.ready = threading.Event()
        self._write = Mock()
        self.office = OfficeRequests(runtime, self._write, self.stopped)
    def set_visible(self, visible):
        self.visible = visible
    def reveal_card(self):
        self.set_visible(True)
        self.runtime._show_main()
    def dispatch(self, kind):
        if kind == "ready":
            self.ready.set()
            return
'''
WINDOW='''def open_window(runtime, url: str) -> None:
    runtime.browser(url)

def _show_main(runtime) -> None:
    if runtime._win_action('show'):
        return
    with runtime.hub.lock:
        has = bool(runtime.hub.clients)
    if not has:
        runtime.open_window(runtime._url)
'''

class NativeTests(unittest.TestCase):
    def setUp(self):
        ns={'threading':threading,'Mock':Mock,'OfficeRequests':Mock()}
        exec(patch_native_surface(SURFACE),ns)
        self.s=ns['Surface'](Mock(),SimpleNamespace(poll=lambda:None))
        self.rt=SimpleNamespace(_mascot=self.s,browser=Mock(),_win_action=Mock(return_value=False),hub=SimpleNamespace(lock=threading.RLock(),clients=[]),open_window=Mock(),_url='http://127.0.0.1')
        self.ns={};exec(patch_window(WINDOW),self.ns)
    def ready(self):
        self.s.dispatch('ready_v55');self.s.dispatch('ready');self.s.active=True
    def test_old_or_not_ready_uses_fallback(self):
        self.s.dispatch('ready');self.s.active=True
        self.ns['_show_main'](self.rt);self.rt.open_window.assert_called_once_with(self.rt._url)
        self.s._write.assert_not_called()
    def test_ready_native_consumes_both_entry_points(self):
        self.ready();self.ns['_show_main'](self.rt);self.ns['open_window'](self.rt,self.rt._url)
        self.assertTrue(self.s.visible);self.assertEqual(self.s._write.call_count,2)
        self.assertEqual(json.loads(self.s._write.call_args.args[0]),{'v':1,'kind':'reveal_chat'})
        self.rt.browser.assert_not_called();self.rt.open_window.assert_not_called();self.rt._win_action.assert_not_called()
    def test_dead_pipe_or_process_falls_back(self):
        self.ready();self.s._write.side_effect=BrokenPipeError()
        self.ns['open_window'](self.rt,self.rt._url);self.rt.browser.assert_called_once()
        self.s._write.reset_mock();self.s.process.poll=lambda:1
        self.assertFalse(self.s.reveal_native());self.s._write.assert_not_called()
        self.s.process.poll=lambda:None;self.s.stopped.set();self.assertFalse(self.s.reveal_native())
    def test_reverse_and_idempotence(self):
        for src,transform in ((SURFACE,patch_native_surface),(WINDOW,patch_window)):
            self.assertEqual(transform(transform(src),True),src)
            with TemporaryDirectory() as d:
                f=Path(d)/'source.py';f.write_text(src);_,new=prepared(f,blob(src.encode()),transform,'MASCOT_V55_NATIVE');f.write_bytes(new)
                self.assertEqual(prepared(f,blob(src.encode()),transform,'MASCOT_V55_NATIVE'),(new,new))
                f.write_bytes(new+b'\n# change');self.assertRaises(ValueError,prepared,f,blob(src.encode()),transform,'MASCOT_V55_NATIVE')

if __name__=='__main__':unittest.main(verbosity=2)
