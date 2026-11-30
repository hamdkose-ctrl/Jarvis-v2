"""V42 fragment/contract tests. No live provider, real repo or OS is exercised."""
import unittest, copy, re, sys, tempfile
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock, patch
import patch_fixture as install

# Exact validate_goal_plan source at 393ed45 (lines 77–114).
STATE = '''def validate_goal_plan(plan):
    """Bounded canonical plan proposal, not execution state or worker authority."""
    if not isinstance(plan, dict) or set(plan) != {'plan_version', 'nodes'}:
        raise ValueError('GoalState goal_plan şeması geçersiz.')
    version = plan['plan_version']
    if type(version) is not int or version < 1:
        raise ValueError('GoalState plan_version geçersiz.')
    nodes = plan['nodes']
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 8:
        raise ValueError('GoalState plan node sayısı geçersiz.')
    seen = set()
    for node in nodes:
        if not isinstance(node, dict) or set(node) != {
            'id', 'depends_on', 'capability_id', 'input', 'expected_output', 'acceptance',
        }:
            raise ValueError('GoalState plan node şeması geçersiz.')
        node_id = node['id']
        if not isinstance(node_id, str) or not _JOB_ID.fullmatch(node_id) or node_id in seen:
            raise ValueError('GoalState plan node kimliği geçersiz.')
        deps = node['depends_on']
        if (not isinstance(deps, list)
                or any(not isinstance(dep, str) for dep in deps)
                or len(deps) != len(set(deps))
                or any(dep not in seen for dep in deps)):
            raise ValueError('GoalState plan bağımlılığı geçersiz.')
        for field in ('capability_id', 'expected_output', 'acceptance'):
            value = node[field]
            if not isinstance(value, str) or not value.strip() or len(value) > 2000:
                raise ValueError('GoalState plan alanı geçersiz.')
        if not isinstance(node['input'], dict):
            raise ValueError('GoalState plan input geçersiz.')
        _json_only(node['input'])
        seen.add(node_id)
    _json_only(plan)
    return copy.deepcopy(plan)
'''
CLAIM='def claim(selected, step, job, node):\n    if True:\n        step["state"] = "running"\n    return step\n'
class DirectContract(unittest.TestCase):
    def setUp(self):
        import json
        self.mod=ModuleType('modules');self.mod.__path__=[]
        self.module_patch=patch.dict(sys.modules,{'modules':self.mod});self.module_patch.start();self.addCleanup(self.module_patch.stop)
        self.state={'re':re,'copy':copy,'_JOB_ID':re.compile(r'[a-zA-Z0-9_.-]{1,100}\Z'),'_json_only':lambda v:json.dumps(v,allow_nan=False)}
        exec(install.patch_goal_state(STATE),self.state)
        self.mod.goal_state=SimpleNamespace(validate_goal_plan=self.state['validate_goal_plan'])
        self.members=[{'id':'research','name':'Araştırma','tools':['research','verify'],'enabled':True},{'id':'writer','name':'Yazar','tools':['writer']}]
        self.ns={'re':re,'copy':copy,'members':lambda owner:copy.deepcopy(self.members if owner=='alice' else [])}
        exec(install.PIN_HELPER,self.ns)
        self.pin=self.ns['pin_specialist_plan']
        self.plan={'plan_version':1,'nodes':[{'id':'a','depends_on':[],'capability_id':'task.research','input':{'query':'x'},'expected_output':'proof','acceptance':'verified'}]}
        self.mod.team_center=SimpleNamespace(assign=Mock(return_value={'id':'writer','name':'Yazar'}))
        self.claim={'copy':copy,'_record_failure':Mock(),'canonical_scheduler_lane':SimpleNamespace(DispatchFenceError=ValueError)}
        exec(install.patch_dispatch_v42(CLAIM),self.claim)
    def test_pins_all_nodes_without_changing_inputs(self):
        plan=copy.deepcopy(self.plan);plan['nodes'].append({**plan['nodes'][0],'id':'b','depends_on':['a'],'capability_id':'task.verify'})
        pinned=self.pin('alice',plan,'research')
        self.assertEqual([n['specialist']['id'] for n in pinned['nodes']],['research','research'])
        self.assertNotIn('specialist',plan['nodes'][0]);self.assertEqual(pinned['nodes'][1]['depends_on'],['a'])
    def test_incompatible_disabled_and_wrong_owner(self):
        plan=copy.deepcopy(self.plan);plan['nodes'][0]['capability_id']='task.writer'
        with self.assertRaises(ValueError):self.pin('alice',plan,'research')
        with self.assertRaises(ValueError):self.pin('bob',self.plan,'research')
        self.members[0]['enabled']=False
        with self.assertRaises(ValueError):self.pin('alice',self.plan,'research')
    def test_schema_rejects_fake_metadata(self):
        for invalid in ({'id':'research','name':'X','permission':'yes'},{'id':'../a','name':'X'}, {'id':'research','name':''},'research'):
            plan=copy.deepcopy(self.plan);plan['nodes'][0]['specialist']=invalid
            with self.assertRaises(ValueError):self.state['validate_goal_plan'](plan)
        self.assertEqual(self.state['validate_goal_plan'](self.plan),self.plan)
    def test_claim_exact_node_not_other_agent(self):
        node=self.pin('alice',self.plan,'research')['nodes'][0];step={'tool':'research','specialist':{'id':'writer'},'state':'queued'}
        job={'request':'x','preferred_specialist':'research'}
        self.claim['claim'](SimpleNamespace(owner='alice'),step,job,node)
        self.assertEqual(step['specialist'],node['specialist']);self.assertEqual(step['state'],'running');self.mod.team_center.assign.assert_not_called()
    def test_missing_or_mismatched_pin_never_auto_assigns(self):
        job={'request':'x','preferred_specialist':'research'};step={'tool':'research','state':'queued'}
        for node in (self.plan['nodes'][0],{**self.plan['nodes'][0],'specialist':{'id':'writer','name':'Yazar'}}):
            with self.assertRaises(ValueError):self.claim['claim'](SimpleNamespace(owner='alice'),step,job,node)
            self.assertEqual(step['state'],'queued')
        self.mod.team_center.assign.assert_not_called()
    def test_automatic_assignment_preserved(self):
        step={'tool':'research','state':'queued'};self.claim['claim'](SimpleNamespace(owner='alice'),step,{'request':'x'},self.plan['nodes'][0]);self.mod.team_center.assign.assert_called_once_with('alice','research','x')
    def test_upgrade_v41_and_idempotence(self):
        self.assertEqual(install.patch_goal_state(install.patch_goal_state(STATE),True),STATE)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'dispatch.py';path.write_text(install.patch_dispatch(CLAIM),encoding='utf8')
            old,new=install.upgrade(path,install.blob(CLAIM.encode()),install.patch_dispatch_v42,'OFFICE_V42_PIN',[('OFFICE_V41_SPECIALIST',install.patch_dispatch)])
            self.assertNotEqual(old,new);path.write_bytes(new)
            self.assertEqual(install.upgrade(path,install.blob(CLAIM.encode()),install.patch_dispatch_v42,'OFFICE_V42_PIN',[]),(new,new))
            path.write_bytes(new+b'\n# unrelated\n')
            with self.assertRaises(ValueError):install.upgrade(path,install.blob(CLAIM.encode()),install.patch_dispatch_v42,'OFFICE_V42_PIN',[])
if __name__=='__main__':unittest.main(verbosity=2)
