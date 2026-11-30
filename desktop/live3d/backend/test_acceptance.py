import json,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from desktop.live3d.backend.acceptance import outcome,CHECKS,process_samples
from desktop.live3d.backend.deploy_ui import deploy,payload,digest

class AcceptanceTests(unittest.TestCase):
    def test_gates(self):
        self.assertEqual(outcome({'integrity':'incomplete'}),'incomplete')
        r={'integrity':'passed','physical':{k:'passed' for k,_ in CHECKS},'unchanged':True,'idle_sample':{'stable_single_root':True}}
        self.assertEqual(outcome(r),'user_confirmed_pc_acceptance')
        r['physical'][CHECKS[0][0]]='not_tested';self.assertEqual(outcome(r),'incomplete')
        r['physical'][CHECKS[0][0]]='failed';self.assertEqual(outcome(r),'failed')
        r['physical'][CHECKS[0][0]]='passed';r['unchanged']=False;self.assertEqual(outcome(r),'failed')
        r['unchanged']=True;r['idle_sample']={};self.assertEqual(outcome(r),'incomplete')
        r['idle_sample']={'stable_single_root':False};self.assertEqual(outcome(r),'failed')
    def test_only_manifest_files_and_preflight(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/'package';target=Path(d)/'install';(base/'backend').mkdir(parents=True);target.mkdir();data=b'ui';(base/'main.cjs').write_bytes(data);(base/'world-map.js').write_bytes(b'map');(base/'unwanted.zip').write_bytes(b'other');(target/'user.txt').write_bytes(b'keep')
            (base/'backend/ui_manifest.json').write_text(json.dumps({'main.cjs':digest(data)}))
            source=base/'world-map.js'
            self.assertEqual(deploy(target,base,map_source=source),2)
            self.assertEqual(deploy(target,base,map_source=source),0)
            self.assertEqual((target/'world-map.js').read_bytes(),b'map')
            self.assertFalse((target/'unwanted.zip').exists())
            self.assertEqual((target/'user.txt').read_bytes(),b'keep')
            (base/'main.cjs').write_bytes(b'broken')
            with self.assertRaises(ValueError):deploy(target,base,map_source=source)
            self.assertEqual((target/'main.cjs').read_bytes(),data)
    def test_samples_count_only_managed_root(self):
        from types import SimpleNamespace
        class Proc:
            def __init__(self,pid,cmd,name='electron.exe',children=()):self.pid=pid;self.info={'name':name,'cmdline':cmd};self.kids=children;self.t=0
            def children(self,recursive):return self.kids
            def create_time(self):return 12
            def cpu_times(self):self.t+=.01;return (self.t,0)
            def memory_info(self):return SimpleNamespace(rss=1048576)
        child=Proc(2,['electron.exe','/install','--jarvis-parent','--type=renderer']);root=Proc(1,['electron.exe','/install','--jarvis-parent'],children=[child]);other=Proc(3,['electron.exe','/other','--jarvis-parent']);preview=Proc(4,['electron.exe','/install']);ps=SimpleNamespace(process_iter=lambda _: [root,child,other,preview],Error=Exception,cpu_count=lambda:4)
        with patch('desktop.live3d.backend.acceptance.time.sleep'):
            result=process_samples('/install',ps,count=2)
        self.assertTrue(result['stable_single_root']);self.assertEqual(result['median_rss_mib_sum'],2);self.assertTrue(all(r['processes_observed']==2 for r in result['samples']))
        ps.process_iter=lambda _: [root,Proc(5,['electron.exe','/install','--jarvis-parent'])]
        with patch('desktop.live3d.backend.acceptance.time.sleep'):
            self.assertFalse(process_samples('/install',ps,count=2)['stable_single_root'])
    def test_escape_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/'package';(base/'backend').mkdir(parents=True);(base.parent/'other').write_bytes(b'x');(base/'backend/ui_manifest.json').write_text(json.dumps({'../other':digest(b'x')}))
            with self.assertRaises(ValueError):payload(base)
if __name__=='__main__':unittest.main(verbosity=2)
