"""Actual temporary filesystem publication, with mocked live job/OS boundaries."""
import copy, hashlib, os, sys, re, tempfile, unittest, uuid
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock, patch
from contextlib import nullcontext
import patch_fixture as install, agent_workspace

# Exact report publication block of task_workers.py (393ed45), no provider.
WORKER = '''def publish(owner,task,text,filename):
    if True:
        from modules import nxapi, file_resource_guard
        if not isinstance(owner, str) or not re.fullmatch(r'[\\w-]{1,100}', owner):
            raise ValueError('Rapor sahibi geçersiz.')
        base=Path(nxapi.FILES_DIR)/'Jarvis Görevler'
        root=base/owner
        # A redirected owner directory must not publish report bytes outside
        # the developer-selected output root.
        if base.is_symlink() or root.is_symlink():
            raise PermissionError('Rapor dizini yönlendirmesi reddedildi.')
        root.mkdir(parents=True,exist_ok=True)
        if base.is_symlink() or root.is_symlink():
            raise PermissionError('Rapor dizini değiştirildi.')
        path=root/(uuid.uuid4().hex[:8]+'-'+filename)
        # A complete fsynced staging file is atomically linked to the
        # public name under the SAME OS-account physical claim as file_ops.
        # No partial published report survives a crash, and an existing
        # generated target is never opened, overwritten or adopted.
        with file_resource_guard.claim_paths(path):
            staged=None
            published=False
            try:
                with tempfile.NamedTemporaryFile(
                    mode='w', encoding='utf-8', dir=root,
                    prefix='.jarvis-report-', suffix='.md', delete=False,
                ) as report:
                    staged=Path(report.name)
                    report.write(text)
                    report.flush()
                    os.fsync(report.fileno())
                os.link(staged,path)
                published=True
                if path.read_text(encoding='utf-8')!=text:
                    raise OSError('Rapor doğrulanamadı.')
                digest=hashlib.sha256(path.read_bytes()).hexdigest()
            except BaseException:
                if published:
                    path.unlink(missing_ok=True)
                raise
            finally:
                if staged is not None:
                    staged.unlink(missing_ok=True)
        return path,digest
'''

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)/'Jarvis Dosyaları'
        self.modules=ModuleType('modules'); self.modules.__path__=[]
        self.modules.nxapi=SimpleNamespace(FILES_DIR=self.base,open_path=Mock(return_value=True))
        self.modules.agent_workspace=agent_workspace
        self.modules.file_resource_guard=SimpleNamespace(claim_paths=Mock(side_effect=lambda *a:nullcontext()))
        self.modules.team_center=SimpleNamespace(members=lambda owner:[{'id':'research'},{'id':'finance'}] if owner=='alice' else [{'id':'store'}])
        self.task={'id':'s1','agent':'writer','input':{'instruction':'Rapor yaz'},'execution':{'owner':'alice','task_id':'s1','job_id':'a'*16}}
        self.job={'id':'a'*16,'owner':'alice','preferred_specialist':'research','steps':[{'id':'s1','tool':'writer','input':self.task['input'],'state':'running','specialist':{'id':'research','name':'Araştırma'}}]}
        self.modules.goal_executor=SimpleNamespace(read_job=Mock(side_effect=lambda owner,ident:copy.deepcopy(self.job)))
        patcher=patch.dict(sys.modules,{'modules':self.modules});patcher.start();self.addCleanup(patcher.stop)
        ns=dict(Path=Path, re=re, uuid=uuid, tempfile=tempfile, os=os, hashlib=hashlib)
        exec(install.patch_worker(WORKER),ns);self.publish=ns['publish']
    def test_real_report_written_to_specialist_directory_and_digest(self):
        old=self.base/'Jarvis Görevler'/'alice'/'old.md';old.parent.mkdir(parents=True);old.write_text('old')
        a,d=self.publish('alice',self.task,'Türkçe rapor','rapor.md')
        self.job['preferred_specialist']='finance';self.job['steps'][0]['specialist']['id']='finance'
        b,e=self.publish('alice',self.task,'Finans raporu','rapor.md')
        self.assertEqual(a.parent,old.parent/'Ajanlar'/'uzman-research');self.assertEqual(b.parent,old.parent/'Ajanlar'/'uzman-finance')
        self.assertEqual(a.read_text(encoding='utf8'),'Türkçe rapor');self.assertEqual(d,hashlib.sha256(a.read_bytes()).hexdigest());self.assertEqual(e,hashlib.sha256(b.read_bytes()).hexdigest())
        self.assertEqual(old.read_text(),'old');self.assertEqual(len(list(old.parent.rglob('.jarvis-report-*'))),0)
        self.assertEqual(self.modules.file_resource_guard.claim_paths.call_count,2)
    def test_existing_unattributed_report_path_preserved(self):
        self.job.pop('preferred_specialist');self.job['steps'][0].pop('specialist')
        a,_=self.publish('alice',self.task,'legacy','rapor.md');self.assertEqual(a.parent,self.base/'Jarvis Görevler'/'alice')
    def test_invalid_attribution_no_write(self):
        for invalid in ('../escape','C:/outside','research-other'):
            self.job['steps'][0]['specialist']['id']=invalid
            with self.assertRaises((ValueError,PermissionError)):self.publish('alice',self.task,'bad','rapor.md')
        self.assertFalse(self.base.exists())
    def test_wrong_owner_and_mismatched_step(self):
        with self.assertRaises(PermissionError):self.publish('bob',self.task,'bad','rapor.md')
        self.job['steps'][0]['state']='done'
        with self.assertRaises(PermissionError):self.publish('alice',self.task,'bad','rapor.md')
        self.assertFalse(self.base.exists())
    def test_open_uses_registered_member_and_existing_open_service(self):
        r=agent_workspace.open_workspace('alice','finance')
        root=self.base/'Jarvis Görevler'/'alice'/'Ajanlar'/'uzman-finance'
        self.assertTrue(root.is_dir());self.assertEqual(r['relative'],'Jarvis Görevler/alice/Ajanlar/uzman-finance')
        self.modules.nxapi.open_path.assert_called_once_with(str(root))
        for owner,specialist in [('alice','../finance'),('alice','store'),('bob','finance')]:
            with self.assertRaises(ValueError):agent_workspace.open_workspace(owner,specialist)
        self.assertEqual(self.modules.nxapi.open_path.call_count,1)
    def test_symlink_directory_is_rejected(self):
        root=agent_workspace.root_for('alice','finance');root.rmdir()
        outside=Path(self.tmp.name)/'outside';outside.mkdir()
        try:root.symlink_to(outside,target_is_directory=True)
        except (NotImplementedError,OSError):self.skipTest('OS symlink unavailable')
        with self.assertRaises(PermissionError):agent_workspace.root_for('alice','finance')
        self.assertEqual(list(outside.iterdir()),[])
    def test_owner_folders_separate(self):
        self.assertNotEqual(agent_workspace.root_for('alice','finance'),agent_workspace.root_for('bob','finance'))
        with self.assertRaises(ValueError):agent_workspace.root_for('../outside','finance')
    def test_source_patch_reversible_and_idempotent(self):
        s=install.patch_worker(WORKER);self.assertEqual(install.patch_worker(s,True),WORKER)
        p=Path(self.tmp.name)/'task_workers.py';p.write_text(WORKER,encoding='utf8');base=install.blob(WORKER.encode())
        old,new=install.prepared(p,base,install.patch_worker,'OFFICE_V43_WORKSPACE');p.write_bytes(new)
        self.assertEqual(install.prepared(p,base,install.patch_worker,'OFFICE_V43_WORKSPACE'),(new,new))
        p.write_bytes(new+b'\n# different local change')
        with self.assertRaises(ValueError):install.prepared(p,base,install.patch_worker,'OFFICE_V43_WORKSPACE')
if __name__=='__main__':unittest.main(verbosity=2)
