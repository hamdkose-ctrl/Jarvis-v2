"""Exercise the exact injected functions against simulated canonical registry and journal."""
import copy, sys, tempfile, unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch, Mock
import patch_fixture as install

class CanonicalOfficeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.ident='a'*16
        (self.root/(self.ident+'.goalstate.json')).write_text('{}')
        self.mods=ModuleType('modules')
        self.mods.goal_job_control=SimpleNamespace(canonical=Mock(return_value={'authority':'canonical','state':'running'}))
        self.mods.task_queue=SimpleNamespace(_CANONICAL_WORKERS={},scheduler_active=lambda:True)
        self.mock_modules=patch.dict(sys.modules,{'modules':self.mods});self.mock_modules.start();self.addCleanup(self.mock_modules.stop)
        ns={};exec(install.CANONICAL_VIEW,ns);self.view=ns['_office_canonical_view']
        self.job={'id':self.ident,'kind':'goal','state':'running','record_state':'running','steps':[{'id':'a','state':'running'},{'id':'b','state':'queued'}]}
    def worker(self,owner='alice',job=None,step='a',alive=True,quarantined=False):
        self.mods.task_queue._CANONICAL_WORKERS[(owner,job or self.ident,step,1)]=SimpleNamespace(is_alive=lambda:alive,_canonical_lifecycle={'quarantined':quarantined})
    def test_running_only_real_worker(self):
        self.worker();self.assertTrue(self.view('alice',self.job,self.root));self.assertEqual(self.job['state'],'running');self.assertEqual(self.job['steps'][0]['state'],'running')
    def test_other_owner_or_job_or_dead_worker_never_counts(self):
        self.worker(owner='bob');self.worker(job='b'*16);self.worker(alive=False)
        self.view('alice',self.job,self.root);self.assertEqual(self.job['state'],'interrupted');self.assertEqual(self.job['steps'][0]['state'],'interrupted')
    def test_quarantine_is_not_working(self):
        self.worker(quarantined=True);self.view('alice',self.job,self.root);self.assertEqual(self.job['state'],'interrupted')
    def test_queued_and_disabled_scheduler(self):
        self.job['steps'][0]['state']='queued';original=copy.deepcopy(self.job)
        self.view('alice',self.job,self.root);self.assertEqual(self.job['state'],'queued')
        self.mods.task_queue.scheduler_active=lambda:False
        self.view('alice',original,self.root);self.assertEqual(original['state'],'pending')
    def test_cancel_and_pause_from_core(self):
        for state in ('cancelled','paused','failed'):
            self.mods.goal_job_control.canonical.return_value={'authority':'canonical','state':state}
            j=copy.deepcopy(self.job);self.worker();self.view('alice',j,self.root);self.assertEqual(j['state'],state)
    def test_invalid_state_not_live_or_completed(self):
        self.mods.goal_job_control.canonical.side_effect=ValueError('invalid');self.worker()
        self.view('alice',self.job,self.root);self.assertEqual(self.job['state'],'unavailable');self.assertEqual(self.job['steps'][0]['state'],'unavailable')
    def test_legacy_and_terminal(self):
        self.mods.goal_job_control.canonical.return_value={'authority':'legacy','state':'running'}
        original=copy.deepcopy(self.job);self.assertFalse(self.view('alice',self.job,self.root));self.assertEqual(self.job,original)
        self.mods.goal_job_control.canonical.return_value={'authority':'canonical','state':'done'}
        self.view('alice',self.job,self.root);self.assertEqual(self.job['state'],'review')
        j={**original,'state':'incomplete'};self.view('alice',j,self.root);self.assertEqual(j['state'],'incomplete')
    def test_dispatch_assigns_before_start_and_does_not_overwrite(self):
        source='def claim(selected, step, job):\n    if True:\n        step["state"] = "running"\n    return step\n'
        changed=install.patch_dispatch(source);self.assertEqual(install.patch_dispatch(changed,True),source)
        self.mods.team_center=SimpleNamespace(assign=Mock(return_value={'id':'research','name':'Araştırmacı'}))
        ns={'_record_failure':Mock()};exec(changed,ns)
        selected=SimpleNamespace(owner='alice');step={'tool':'research','state':'queued'}
        ns['claim'](selected,step,{'request':'Kaynak araştır'});self.assertEqual(step['specialist']['id'],'research');self.assertEqual(step['state'],'running');self.mods.team_center.assign.assert_called_once_with('alice','research','Kaynak araştır')
        self.mods.team_center.assign.reset_mock();ns['claim'](selected,step,{'request':'Kaynak araştır'});self.mods.team_center.assign.assert_not_called()
    def test_corrupt_specialist_directory_does_not_block_tool(self):
        source='def claim(selected, step, job):\n    if True:\n        step["state"] = "running"\n    return step\n'
        self.mods.team_center=SimpleNamespace(assign=Mock(side_effect=ValueError('corrupt')))
        ns={'_record_failure':Mock()};exec(install.patch_dispatch(source),ns)
        step={'tool':'research'};ns['claim'](SimpleNamespace(owner='alice'),step,{'request':'a'});self.assertEqual(step['specialist']['id'],'jarvis');self.assertEqual(step['state'],'running');ns['_record_failure'].assert_called_once()
    def test_team_patch_upgrade_from_v40(self):
        from test_install import TEAM
        base=TEAM+'''\ndef jobs_snapshot(owner):
    for kind,paths in []:
        entries={}
        for path in paths:
            ident=path.stem
            if ident!='latest':entries.setdefault(ident,path)
    for job in jobs:
        engine = goal_executor if job['kind']=='goal' else task_agents
'''
        v40=install.patch_team(base);v41=install.patch_team_live(v40)
        self.assertEqual(install.patch_team_v41(v41,True),base)
        p=self.root/'team_center.py';p.write_text(v40,encoding='utf-8')
        with patch.object(install,'TEAM_BASE',install.blob(base.encode())):
            old,new=install.prepared_team_v41(p);self.assertEqual(old,v40.encode());self.assertEqual(new,v41.encode());p.write_bytes(new)
            self.assertEqual(install.prepared_team_v41(p),(new,new));p.write_bytes(new+b'\n# unrelated change\n')
            with self.assertRaises(ValueError):install.prepared_team_v41(p)
if __name__=='__main__':unittest.main(verbosity=2)
