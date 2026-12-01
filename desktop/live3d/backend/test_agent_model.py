"""Worker route restrictions and installer fragment contracts; no provider I/O."""
import unittest, sys, threading, json, hashlib
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import patch
from dataclasses import dataclass
from contextvars import copy_context
from contextlib import nullcontext
import tempfile
import agent_model as model
import patch_fixture as install
from test_install import TEAM

@dataclass(frozen=True)
class Request:
    owner:str='alice'
    profile:str='long_worker'
    needs_call:bool=True
    exclude_providers:frozenset=frozenset()
    selection_mode:str='configured'
    data_scope:str='selected_content'
    connection_id:str|None=None

@dataclass(frozen=True)
class Spec:
    provider:str
    model:str
    connection_id:str|None=None

@dataclass(frozen=True)
class Plan:
    candidates:tuple=()
    alternatives:tuple=()
    skipped:tuple=()
    deferred_local:bool=False

class ModelTests(unittest.TestCase):
    def setUp(self):
        self.members=[{'id':'research','model_preference':{'provider':'groq','model':'configured-groq'}},{'id':'local','model_preference':{'provider':'ollama','model':''}},{'id':'auto','model_preference':{'provider':'auto','model':''}}]
        self.modules=ModuleType('modules');self.modules.team_center=SimpleNamespace(members=lambda owner:self.members if owner=='alice' else []);self.modules.agent_model=model
        p=patch.dict(sys.modules,{'modules':self.modules});p.start();self.addCleanup(p.stop)
        self.calls=[]
    def original(self,req):
        self.calls.append(req)
        return Plan((Spec('gemini','g'),Spec('groq','configured-groq')), (Spec('cloudflare','c'),Spec('custom','paid','x'),Spec('ollama','local')),(),True)
    def test_exact_preference_and_no_other_candidate(self):
        with model.worker_scope('alice',{'id':'research'}):
            plan=model.plan(Request(),self.original)
        self.assertEqual(plan.candidates,(Spec('groq','configured-groq'),));self.assertEqual(plan.alternatives,());self.assertFalse(plan.deferred_local)
        self.assertEqual(self.calls[-1].exclude_providers,{'gemini','cloudflare','ollama'})
    def test_model_mismatch_refuses_no_fallback(self):
        self.members[0]['model_preference']['model']='missing'
        with model.worker_scope('alice',{'id':'research'}):plan=model.plan(Request(),self.original)
        self.assertFalse(plan.candidates);self.assertFalse(plan.alternatives);self.assertFalse(plan.deferred_local);self.assertEqual(plan.skipped[-1]['reason_code'],'SPECIALIST_MODEL_UNAVAILABLE')
    def test_auto_and_no_scope_preserve_original(self):
        for member in ('auto','unknown'):
            with model.worker_scope('alice',{'id':member}):self.assertEqual(model.plan(Request(),self.original),self.original(Request()))
        self.assertEqual(model.plan(Request(),self.original),self.original(Request()))
    def test_brain_and_conversation_unchanged(self):
        with model.worker_scope('alice',{'id':'research'}):
            for profile in ('brain_understanding','conversation','custom_explicit','connection_test'):
                req=Request(profile=profile);self.assertEqual(model.plan(req,self.original),self.original(req))
    def test_owner_scope_and_policy_preservation(self):
        with model.worker_scope('alice',{'id':'research'}):
            with self.assertRaises(PermissionError):model.plan(Request(owner='bob'),self.original)
            req=Request(selection_mode='local_only',exclude_providers=frozenset({'groq'}),data_scope='public',connection_id='explicit')
            def denied(r):
                self.assertEqual(r.selection_mode,'local_only');self.assertEqual(r.connection_id,'explicit');self.assertEqual(r.data_scope,'public');self.assertIn('groq',r.exclude_providers);return Plan((),(),({'provider':'groq','reason':'denied'},),True)
            self.assertFalse(model.plan(req,denied).candidates)
    def test_scope_thread_copy_and_reset(self):
        with model.worker_scope('alice',{'id':'local'}):
            ctx=copy_context();out=[]
            t=threading.Thread(target=lambda:out.append(ctx.run(model.plan,Request(),self.original)));t.start();t.join()
            self.assertEqual(out[0].candidates,(Spec('ollama','local'),))
            with model.worker_scope('alice',{'id':'auto'}):self.assertEqual(model.plan(Request(),self.original),self.original(Request()))
            self.assertEqual(model.plan(Request(),self.original).candidates,(Spec('ollama','local'),))
        self.assertEqual(model.plan(Request(),self.original),self.original(Request()))
    def test_invalid_prefs(self):
        for value in ({'provider':'claude','model':''},{'provider':'auto','model':'x'},{'provider':'groq','model':'a b'},'groq',{'provider':'groq','model':'','api_key':'x'}):
            with self.assertRaises(ValueError):model.validate(value)
    def test_router_and_worker_patch_contract(self):
        src='def plan(request):\n    with llm.owner_context(request.owner):return _plan_request(request)\n'
        patched=install.patch_router(src);self.assertEqual(install.patch_router(patched,True),src)
        ns={'llm':SimpleNamespace(owner_context=lambda owner:nullcontext()),'_plan_request':self.original};exec(patched,ns)
        with model.worker_scope('alice',{'id':'research'}):self.assertEqual(ns['plan'](Request()).candidates,(Spec('groq','configured-groq'),))
        src='def execute(runtime,job,step,identity,approval,specialist):\n    if True:\n        output=_execute_step(runtime,job,step,identity,approval=approval)\n    return output\n'
        patched=install.patch_orchestrator(src);self.assertEqual(install.patch_orchestrator(patched,True),src)
        ns={'_execute_step':lambda *a,**k:model.plan(Request(),self.original)};exec(patched,ns)
        self.assertEqual(ns['execute'](None,{'owner':'alice'},{},{},None,{'id':'research'}).candidates,(Spec('groq','configured-groq'),));self.assertEqual(model.plan(Request(),self.original),self.original(Request()))
    def test_save_and_old_ui_preservation(self):
        src=install.patch_team(TEAM);patched=install.patch_team_models(src);self.assertEqual(install.patch_team_models(patched,True),src)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'alice.json';base={'id':'research','name':'Araştırma','tags':[],'tools':['research']}
            ns={'_LOCK':threading.RLock(),'_path':lambda owner:path,'json':json,'release_guard':SimpleNamespace(atomic=lambda p,b:p.write_bytes(b)),'members':lambda owner:json.loads(path.read_text()) if path.exists() else [base], 'revision':lambda rows:hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()}
            exec(patched,ns);save=ns['save_members'];members=ns['members'];rev=ns['revision']
            value={'provider':'groq','model':'configured-groq'}
            stored=save('alice',[{**base,'model_preference':value}],rev(members('alice')));self.assertEqual(stored[0]['model_preference'],value)
            stored=save('alice',[{**base,'name':'Yeni'}],rev(stored));self.assertEqual(stored[0]['model_preference'],value)
            stored=save('alice',[{**base,'model_preference':{'provider':'auto','model':''}}],rev(stored));self.assertEqual(stored[0]['model_preference']['provider'],'auto')

if __name__=='__main__':unittest.main()
