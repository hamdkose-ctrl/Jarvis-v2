import unittest, sys, tempfile, threading, json
from types import SimpleNamespace, ModuleType
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock
modules=ModuleType('modules');modules.__path__=[];sys.modules['modules']=modules
for name in ('diagnostics','hooks','llm','mascot_settings','nxapi','requests_state','history'):
    m=ModuleType('modules.'+name);setattr(modules,name,m);sys.modules[m.__name__]=m
modules.diagnostics.record_failure=Mock();modules.hooks.register=Mock()
modules.llm.owner_context=lambda owner:nullcontext();modules.mascot_settings._pinned=lambda runtime,profile:nullcontext()
from mascot_office import perform,OfficeRequests
class FilesTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.base=Path(d.name).resolve()
        self.root=self.base/'Documents';self.jarvis=self.root/'Jarvis Dosyaları';self.jarvis.mkdir(parents=True)
        self.a=self.jarvis/'a.pdf';self.a.write_bytes(b'pdf');self.b=self.root/'b.txt';self.b.write_text('hello');self.out=self.base/'other';self.out.write_text('outside')
        self.profile=SimpleNamespace(slug='alice',name='Alice');self.rid='a'*32
        modules.requests_state.panel_outputs=Mock(return_value=[])
        modules.nxapi.FILES_DIR=self.jarvis;modules.nxapi.home_folder=lambda n:self.root if n=='Documents' else None;modules.nxapi.ACTIONS={'analiz':'analiz'}
        def allowed(raw):
            p=Path(raw).resolve();return p if p==self.root or self.root in p.parents else None
        modules.nxapi.allowed=allowed
        def row(p):return dict(path=str(p),name=p.name,ext=p.suffix[1:],size=p.stat().st_size,mtime=p.stat().st_mtime,where='Belgeler',secret='hidden')
        report=dict(folder=str(self.root),total_files=2,truncated=False,by_extension={'pdf':1,'txt':1},duplicate_groups=[],similar_groups=[],empty=[],old=[],temp=[])
        self.bridge=SimpleNamespace(files_list=Mock(return_value={'files':[row(self.a),row(self.b)],'dir':str(self.jarvis)}),files_search=Mock(return_value=[row(self.b)]),file_preview=Mock(return_value={'owner':'alice','image':'data:image/webp;base64,YQ=='}),file_open=Mock(return_value=True),files_dir_open=Mock(return_value=True),file_do=Mock(return_value='command'),file_compare=Mock(return_value='compare command'),send=Mock(return_value=True),file_inventory_run=Mock(return_value=report),file_inventory_excel=Mock(return_value={'path':str(self.root/'report.xlsx')}),folder_import=Mock(return_value={'ok':2,'total':2}))
        self.runtime=SimpleNamespace(_p=lambda:self.profile,bridge=self.bridge)
    def call(self,action,**args):return perform(self.runtime,'files',{'action':action,**args},self.rid)
    def test_list_real_roots(self):
        d=self.call('list',force=True);self.assertEqual([x['folder'] for x in d['files']],[0,2]);self.assertNotIn('secret',d['files'][0]);self.bridge.files_list.assert_called_once_with(True)
    def test_scoped_list_and_search(self):
        self.bridge.files_scope=Mock(return_value={'files':[],'total':0,'offset':100,'scan_limited':False})
        self.call('list',force=True,scope=2,query='rapor',offset=100)
        self.bridge.files_scope.assert_called_once_with(2,'rapor',100,force=True)
        self.bridge.files_scope_search=Mock(return_value={'files':[],'scanned':3,'skipped':0,'limited':False})
        self.call('search',owner='alice',scope=2,query='rapor')
        self.bridge.files_scope_search.assert_called_once_with(2,'rapor')
        with self.assertRaises(ValueError):self.call('list',force=True,scope=5,query='',offset=0)
    def test_search(self):
        self.bridge.files_scope_search=Mock(return_value={'files':[{'path':str(self.b),'name':self.b.name}],'limited':False,'scanned':1,'skipped':0})
        d=self.call('search',owner='alice',query='hello');self.assertEqual(d['files'][0]['path'],str(self.b));self.bridge.files_scope_search.assert_called_once_with(6,'hello');self.bridge.files_search.assert_not_called()
    def test_preview_and_open(self):
        self.call('preview',owner='alice',path=str(self.a));self.bridge.file_preview.assert_called_once_with(str(self.a),'alice');self.call('open',owner='alice',path=str(self.a),reveal=True);self.bridge.file_open.assert_called_once_with(str(self.a),True)
    def test_action_and_attach(self):
        self.call('do',owner='alice',path=str(self.a),operation='analiz');self.bridge.file_do.assert_called_once_with(str(self.a),'analiz',self.rid);d=self.call('attach',owner='alice',paths=[str(self.a),str(self.b)]);self.assertEqual([x['name'] for x in d['files']],['a.pdf','b.txt']);self.bridge.send.assert_not_called()
    def test_mutation_delegates_to_existing_queue_bridge(self):
        self.bridge.file_mutation=Mock(return_value='rename')
        payload=dict(operation='rename',paths=[str(self.a)],folder='',name='new.pdf',content='')
        result=self.call('mutate',owner='alice',**payload)
        self.assertEqual(result['rid'],self.rid)
        self.bridge.file_mutation.assert_called_once_with('rename',[str(self.a)],'','new.pdf','',self.rid)
        with self.assertRaises(ValueError):self.call('mutate',owner='bob',**payload)
        self.bridge.file_mutation.assert_called_once()
    def test_workbench_forwards_all_exact_paths_to_one_request(self):
        self.bridge.file_workbench=Mock(return_value='table')
        args=dict(operation='table',paths=[str(self.a),str(self.b)])
        result=self.call('workbench',owner='alice',**args)
        self.assertEqual(result['rid'],self.rid)
        self.bridge.file_workbench.assert_called_once_with('table',args['paths'],self.rid)
        with self.assertRaises(ValueError):self.call('workbench',owner='bob',**args)
        with self.assertRaises(ValueError):self.call('workbench',owner='alice',operation='merge',paths=[str(self.out)])
        self.bridge.file_workbench.assert_called_once()
    def test_multi_summary_uses_one_owner_bound_file_request(self):
        self.bridge.file_workbench=Mock(return_value='summary')
        paths=[str(self.a),str(self.b)]
        result=self.call('workbench',owner='alice',operation='ozet',paths=paths)
        self.assertEqual(result['rid'],self.rid)
        self.bridge.file_workbench.assert_called_once_with('ozet',paths,self.rid)
        self.bridge.send.assert_not_called()

    def test_workbench_options_forward_without_reinterpretation(self):
        self.bridge.file_workbench=Mock(return_value='ask')
        options={'question':'Belge ne diyor?'}
        result=self.call('workbench',owner='alice',operation='ask',paths=[str(self.b)],options=options)
        self.assertEqual(result['rid'],self.rid)
        self.bridge.file_workbench.assert_called_once_with('ask',[str(self.b)],self.rid,options=options)
    def test_watcher_routes_to_existing_queue_bridge_with_owner(self):
        self.bridge.file_watch=Mock(return_value='watch')
        proposal={'operation':'list'}
        result=self.call('watcher',owner='alice',proposal=proposal)
        self.assertEqual(result['rid'],self.rid)
        self.bridge.file_watch.assert_called_once_with(proposal,self.rid)
        with self.assertRaises(ValueError):self.call('watcher',owner='bob',proposal=proposal)
        self.bridge.file_watch.assert_called_once()
    def test_compare_uses_existing_chat(self):
        self.call('compare',owner='alice',paths=[str(self.a),str(self.b)]);self.bridge.file_compare.assert_called_once_with([str(self.a),str(self.b)],self.rid);self.bridge.send.assert_not_called()
        with self.assertRaises(ValueError):self.call('compare',owner='alice',paths=[str(self.a),str(self.a)])
    def test_result_is_owner_request_and_surface_bound(self):
        modules.requests_state.request_state=Mock(return_value='done')
        modules.history.read=Mock(return_value=[])
        self.runtime.engine=SimpleNamespace(_event_lock=threading.Lock(),event_log=[
            dict(rid=self.rid,user='Alice',kind='assistant',source='dosyalar',text='Seçilen belge sonucu'),
            dict(rid='b'*32,user='Alice',kind='assistant',source='dosyalar',text='Başka istek'),
            dict(rid=self.rid,user='Bob',kind='assistant',source='dosyalar',text='Başka kullanıcı'),
            dict(rid=self.rid,user='Alice',kind='assistant',source='yazı',text='Başka yüzey')])
        r=self.call('result',owner='alice',rid=self.rid)
        self.assertEqual(r['replies'],['Seçilen belge sonucu'])
        self.assertEqual(r['state'],'done')
        modules.requests_state.request_state.assert_called_once_with('alice',self.rid)
        with self.assertRaises(ValueError):self.call('result',owner='bob',rid=self.rid)
        self.runtime.engine.event_log=[]
        modules.history.read.return_value=[{'text':'Kalıcı yanıt'}]
        self.assertEqual(self.call('result',owner='alice',rid=self.rid)['replies'],['Kalıcı yanıt'])
        modules.history.read.assert_called_with('alice',limit=3,source='dosyalar',rid=self.rid,role='assistant')
        modules.requests_state.request_state.return_value=None
        self.assertEqual(self.call('result',owner='alice',rid=self.rid)['replies'],[])
    def test_open_result_requires_actual_owner_rid_output_and_current_identity(self):
        import hashlib, os
        def proof_for(path):
            path=Path(path)
            stat=path.stat()
            return {'path':str(path),'size':stat.st_size,'mtime_ns':stat.st_mtime_ns,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        stat=self.a.stat()
        proof=proof_for(self.a)
        modules.requests_state.panel_output_proof=Mock(side_effect=proof_for)
        modules.requests_state.panel_outputs.side_effect=lambda owner,rid:[proof] if (owner,rid)==('alice',self.rid) else []
        self.call('open_result',owner='alice',rid=self.rid,path=str(self.a),reveal=False)
        self.bridge.file_open.assert_called_once_with(str(self.a),False)
        for args in (dict(owner='bob',rid=self.rid,path=str(self.a)),dict(owner='alice',rid='b'*32,path=str(self.a)),dict(owner='alice',rid=self.rid,path=str(self.b))):
            with self.assertRaises(ValueError):self.call('open_result',reveal=False,**args)
        self.a.write_bytes(b'new')
        os.utime(self.a,ns=(stat.st_atime_ns,stat.st_mtime_ns))
        with self.assertRaises(ValueError):self.call('open_result',owner='alice',rid=self.rid,path=str(self.a),reveal=False)
        proof.pop('sha256')
        with self.assertRaises(ValueError):self.call('open_result',owner='alice',rid=self.rid,path=str(self.a),reveal=False)
        self.bridge.file_open.assert_called_once()

    def test_result_card_ignores_redirected_receipt_path(self):
        import hashlib
        target=self.b
        st=target.stat()
        proof={'path':str(self.a),'size':st.st_size,'mtime_ns':st.st_mtime_ns,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
        modules.nxapi.allowed=lambda raw:target
        modules.requests_state.panel_outputs.return_value=[proof]
        modules.requests_state.request_state=Mock(return_value='done')
        modules.history.read=Mock(return_value=[{'text':'Done'}])
        data=self.call('result',owner='alice',rid=self.rid)
        self.assertEqual(data['outputs'],[])
        with self.assertRaises(ValueError):
            self.call('open_result',owner='alice',rid=self.rid,path=str(target),reveal=False)
        self.bridge.file_open.assert_not_called()

    def test_file_requests_can_be_restored_after_reopen(self):
        modules.requests_state.panel_requests=Mock(return_value=[{'rid':self.rid,'state':'queued','name':'a.pdf','operation':'analiz'}])
        self.assertEqual(self.call('results',owner='alice')['requests'][0]['rid'],self.rid)
        modules.requests_state.panel_requests.assert_called_once_with('alice')
    def test_inventory_excel(self):
        d=self.call('inventory',owner='alice',path=str(self.root));self.assertEqual(d['total_files'],2);self.assertEqual(d['groups']['empty']['count'],0);self.call('excel',owner='alice',path=str(self.root));self.bridge.file_inventory_excel.assert_called_once_with(str(self.root))
    def test_stale_owner_invalid_path_and_operation(self):
        for kwargs in [dict(owner='bob',path=str(self.a),operation='analiz'),dict(owner='alice',path=str(self.out),operation='analiz'),dict(owner='alice',path=str(self.a),operation='delete')]:
            with self.assertRaises(ValueError):self.call('do',**kwargs)
        self.bridge.file_do.assert_not_called()
        with self.assertRaises(ValueError):self.call('attach',owner='alice',paths=[str(self.a),str(self.out)])
    def test_import_and_dir(self):
        self.call('import_folder',owner='alice',path=str(self.root));self.bridge.folder_import.assert_called_once_with(str(self.root));self.call('dir',owner='alice');self.bridge.files_dir_open.assert_called_once_with()
    def test_owner_switch_during_listing(self):
        def listing(*a):self.profile=SimpleNamespace(slug='bob',name='Bob');return {'files':[],'dir':str(self.jarvis)}
        self.bridge.files_list.side_effect=listing
        with self.assertRaises(ValueError):self.call('list',force=False)
    def test_rpc_dispatch(self):
        done=threading.Event();messages=[]
        def write(data):messages.append(json.loads(data));done.set()
        rpc=OfficeRequests(self.runtime,write,threading.Event());rpc.request({'op':'files','id':self.rid,'args':{'action':'list','force':False}});self.assertTrue(done.wait(2));self.assertTrue(messages[0]['ok'])
if __name__=='__main__':unittest.main(verbosity=2)
