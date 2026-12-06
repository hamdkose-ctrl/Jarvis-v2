import unittest, sys, tempfile, threading, json
from types import SimpleNamespace, ModuleType
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock
modules = ModuleType('modules'); modules.__path__=[];sys.modules['modules']=modules
for name in ('diagnostics','hooks','llm','conversation_reset','mascot_settings','nxapi','requests_state'):
    mod=ModuleType('modules.'+name); setattr(modules,name,mod);sys.modules[mod.__name__]=mod
modules.diagnostics.record_failure=Mock(); modules.hooks.register=Mock()
modules.llm.owner_context=lambda owner:nullcontext()
modules.mascot_settings._pinned=lambda runtime,profile:nullcontext()
from mascot_office import perform,OfficeRequests
class ChatTests(unittest.TestCase):
    def setUp(self):
        self.profile=SimpleNamespace(name='Alice',slug='alice')
        self.rows=[{'id':'a','ts':'2026-11-30 10:00:00','role':'user','text':'Merhaba','source':'yazı','secret':'no'}, {'id':'b','ts':'2026-11-30 10:01:00','role':'assistant','text':'Merhaba','source':'ses'}]
        self.bridge=SimpleNamespace(history=Mock(return_value=self.rows),send=Mock(return_value=True),chat_reset=Mock(return_value=True))
        self.runtime=SimpleNamespace(_p=lambda:self.profile,bridge=self.bridge)
        modules.conversation_reset.recent=Mock(side_effect=lambda owner,rows:rows[1:])
        self.rid='a'*32
    def call(self,**args):return perform(self.runtime,'chat',args,self.rid)
    def test_history_current_and_past(self):
        data=self.call(action='read',past=False)
        self.assertEqual([r['id'] for r in data['rows']],['b']);self.assertEqual(data['owner'],'alice')
        modules.conversation_reset.recent.assert_called_once_with('alice',self.rows)
        data=self.call(action='read',past=True);self.assertEqual(len(data['rows']),2);self.assertNotIn('secret',data['rows'][0]);self.bridge.history.assert_called_with('',60)
    def test_submit_exact_request(self):
        self.assertTrue(self.call(action='send',owner='alice',text='  merhaba ')['queued']);self.bridge.send.assert_called_once_with('merhaba',self.rid,[])
    def test_immediate_command(self):
        self.bridge.send.return_value=False;self.assertFalse(self.call(action='send',owner='alice',text='dur')['queued']);self.bridge.send.assert_called_once_with('dur',self.rid,[])
    def test_submit_carries_attachments_as_separate_context(self):
        files=[{'path':'C:/Users/alice/.jarvis/uploads/alice/a.pdf','name':'a.pdf'}]
        self.assertTrue(self.call(action='send',owner='alice',text='özetle',attachments=files)['queued'])
        self.bridge.send.assert_called_once_with('özetle',self.rid,files)

    def test_reset_uses_existing_bridge(self):
        self.assertTrue(self.call(action='reset',owner='alice')['reset']);self.bridge.chat_reset.assert_called_once_with()
    def test_owner_stale_and_unknown_fields(self):
        for args in ({'action':'send','owner':'bob','text':'x'}, {'action':'send','owner':'alice','text':'x','unexpected':True}, {'action':'reset','owner':'bob'}, {'action':'send','owner':'alice','text':''}):
            with self.assertRaises(ValueError):self.call(**args)
        self.bridge.send.assert_not_called();self.bridge.chat_reset.assert_not_called()
    def test_owner_switch_during_read(self):
        def read(*args):self.profile=SimpleNamespace(name='Bob',slug='bob');return self.rows
        self.bridge.history.side_effect=read
        with self.assertRaises(ValueError):self.call(action='read',past=True)
    def test_bounded_history(self):
        self.bridge.history.return_value=[{'id':str(i),'role':'assistant','text':'𐍈'*50000} for i in range(60)]
        data=self.call(action='read',past=True);self.assertTrue(data['limited']);self.assertLess(len(json.dumps(data)),900000);self.assertIn('kısaltıldı',data['rows'][-1]['text'])
    def test_native_upload_uses_existing_storage(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.txt';path.write_bytes(b'hello')
            def upload(name,stream,*,owner):self.assertEqual(owner,'alice');self.assertEqual(stream.read(),b'hello');return Path(d)/('saved_'+name)
            modules.nxapi.profile_upload_allowed=lambda path,owner:True
            modules.nxapi.save_upload_stream=Mock(side_effect=upload)
            r=self.call(action='upload',owner='alice',paths=[str(path)])
            self.assertEqual(r['files'][0]['name'],'saved_test.txt');modules.nxapi.save_upload_stream.assert_called_once()
            with self.assertRaises(ValueError):self.call(action='upload',owner='alice',paths=[str(path),'nonexistent'])
            self.assertEqual(modules.nxapi.save_upload_stream.call_count,1)
    def test_chat_exposes_only_owner_bound_published_file_receipts(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'report.xlsx';p.write_bytes(b'output')
            st=p.stat()
            proof={'path':str(p),'size':st.st_size,'mtime_ns':st.st_mtime_ns,'sha256':'a'*64}
            modules.nxapi.allowed=lambda raw:Path(raw)
            modules.requests_state.panel_outputs=Mock(side_effect=lambda owner,rid:[proof] if (owner,rid)==('alice',self.rid) else [])
            self.bridge.history.return_value=[
                {'id':'ordinary','role':'assistant','source':'ses','rid':self.rid,'text':'Not a file receipt'},
                {'id':'forged','role':'assistant','source':'dosyalar','rid':'b'*32,'text':str(p)},
                {'id':'older','role':'assistant','source':'dosyalar','rid':self.rid,'text':'Earlier reply'},
                {'id':'latest','role':'assistant','source':'dosyalar','rid':self.rid,'text':'Done'}]
            rows=self.call(action='read',past=True)['rows']
            self.assertNotIn('outputs',rows[0])
            self.assertEqual(rows[1]['outputs'],[])
            self.assertNotIn('outputs',rows[2])
            self.assertEqual(rows[3]['outputs'],[{'name':p.name,'path':str(p)}])
            modules.requests_state.panel_outputs.assert_any_call('alice',self.rid)
            p.write_bytes(b'changed size')
            self.assertEqual(self.call(action='read',past=True)['rows'][-1]['outputs'],[])

    def test_history_output_receipt_does_not_follow_redirected_path(self):
        with tempfile.TemporaryDirectory() as d:
            original=Path(d)/'old.xlsx';target=Path(d)/'new.xlsx'
            target.write_bytes(b'output')
            st=target.stat()
            proof={'path':str(original),'size':st.st_size,'mtime_ns':st.st_mtime_ns,'sha256':'a'*64}
            modules.nxapi.allowed=lambda raw:target
            modules.requests_state.panel_outputs=Mock(return_value=[proof])
            self.bridge.history.return_value=[{'role':'assistant','source':'dosyalar','rid':self.rid,'text':'Done'}]
            self.assertEqual(self.call(action='read',past=True)['rows'][0]['outputs'],[])

    def test_rpc_dispatch(self):
        messages=[]; done=threading.Event()
        def write(data):messages.append(json.loads(data));done.set()
        rpc=OfficeRequests(self.runtime,write,threading.Event());rpc.request({'op':'chat','id':self.rid,'args':{'action':'send','owner':'alice','text':'merhaba'}})
        self.assertTrue(done.wait(2));self.assertTrue(messages[0]['ok']);self.assertTrue(messages[0]['data']['queued'])
    def test_exact_stop_bypasses_busy_and_is_owner_scoped(self):
        messages=[]; done=threading.Event(); entered=threading.Event(); release=threading.Event()
        def write(data):
            messages.append(json.loads(data));done.set()
        def stop(text,rid,attachments):
            entered.set()
            if not release.wait(3):raise RuntimeError('test release missing')
            return False
        self.bridge.send.side_effect=stop
        rpc=OfficeRequests(self.runtime,write,threading.Event())
        rpc.busy.acquire()
        try:
            def send(ident,owner,text,**extra):
                rpc.request({'op':'chat','id':ident*32,'args':{'action':'send','owner':owner,'text':text,**extra}})
            send('b','alice','merhaba')
            self.assertTrue(done.wait(2));self.assertFalse(messages[-1]['ok']);done.clear()
            send('c','bob','dur')
            self.assertTrue(done.wait(2));self.assertFalse(messages[-1]['ok']);done.clear()
            self.bridge.send.assert_not_called()
            send('d','alice','dur',extra=True)
            self.assertTrue(done.wait(2));self.assertFalse(messages[-1]['ok']);done.clear()
            send('e','alice','dur')
            self.assertTrue(entered.wait(2))
            send('f','alice','dur')
            self.assertTrue(done.wait(2));self.assertFalse(messages[-1]['ok']);done.clear()
            release.set()
            self.assertTrue(done.wait(2));self.assertTrue(messages[-1]['ok'])
            self.assertFalse(messages[-1]['data']['queued'])
            self.bridge.send.assert_called_once_with('dur','e'*32,[])
        finally:
            release.set();rpc.busy.release()
if __name__=='__main__':unittest.main(verbosity=2)
