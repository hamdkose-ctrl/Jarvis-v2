"""Crash recovery, evidence integrity and owner isolation; no live services."""
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from modules import task_agents as agents, browser_agent as browser, requests_state, goal_executor, task_worker_adapter
from writer_consent_fixture import native_writer_after_consent

# Karar 2 Aşama C: salt-okunur mod legacy görev kuyruğunun kabul ettiği tek
# tarayıcı biçimidir; etkileşimli plan yalnız canonical Scheduler hedefidir.
READONLY={'url':'https://example.com','instruction':'sayfadaki başlıkları oku','mode':'readonly'}


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        for obj,name,value in [(agents,'STORE',self.root/'tasks'),(browser,'STORE',self.root/'browser'),(goal_executor,'STORE',self.root/'goals')]:
            p=patch.object(obj,name,value);p.start();self.addCleanup(p.stop)
        agents._ACTIVE.clear();agents._CANCEL_REQUESTED.clear()

    def plan(self):
        return [{'id':'read','agent':'research','input':{'url':'https://example.com'}},
                {'id':'write','agent':'research','depends':['read'],'input':{'url':'https://example.com/report'}},
                {'id':'verify','agent':'verify','depends':['write']}]

    def test_interrupted_archive_is_not_replayed_and_keeps_original_bytes(self):
        job = {'id':'archived-1','owner':'alice','state':'interrupted',
               'tasks':[{'id':'read','agent':'research','state':'interrupted','depends':[]}],
               'outputs':{},'instruction':'Araştır','updated':1}
        agents._save(agents._root('alice'), job)
        path = agents._job_path(agents._root('alice'), job['id'])
        before = path.read_bytes()
        with agents.llm.owner_context('alice'), patch.object(task_worker_adapter, 'worker') as worker:
            result = agents.handle('alice','görev devam '+job['id'])
            self.assertIn('Eski görev yeniden yürütülmez',result)
            worker.assert_not_called()
        self.assertEqual(path.read_bytes(), before)

    def test_changed_or_missing_artifact_blocks_verifier(self):
        report=self.root/'report.md';report.write_text('original')
        digest=hashlib.sha256(report.read_bytes()).hexdigest()
        tasks=[{'id':'write','agent':'research'},{'id':'verify','agent':'verify','depends':['write']}]
        with patch.object(task_worker_adapter, 'worker',side_effect=[{'state':'done','file':str(report),'sha256':digest},KeyboardInterrupt]):
            with self.assertRaises(KeyboardInterrupt):agents.execute('alice',tasks)
        job=agents.recent('alice');report.write_text('tampered')
        with self.assertRaises(ValueError):task_worker_adapter.worker('alice',{'agent':'verify'},{'write':job['outputs']['write']})

    def test_owner_cannot_read_cancel_resume_or_recall_another_job(self):
        with patch.object(task_worker_adapter, 'worker',return_value={'state':'done','text':'Alice only'}):job=agents.execute('alice',[{'id':'a','agent':'research'}],'Gizli rapor')
        for action in (agents.cancel_job,agents._load):
            with self.assertRaises(ValueError):action('bob',job['id'])
        from modules import team_center
        own, _ = team_center.jobs_snapshot('alice')
        foreign, _ = team_center.jobs_snapshot('bob')
        self.assertTrue(any(row['id'] == job['id'] for row in own))
        self.assertFalse(any(row['id'] == job['id'] for row in foreign))

    def test_owner_model_context_restores_even_after_abrupt_failure(self):
        token=agents.llm._key_context.set('bob')
        try:
            def work(owner,task,deps):
                self.assertEqual(agents.llm.current_user(),'alice');raise KeyboardInterrupt
            with patch.object(task_worker_adapter, 'worker',side_effect=work):
                with self.assertRaises(KeyboardInterrupt):agents.execute('alice',[{'id':'a','agent':'research'}])
            self.assertEqual(agents.llm.current_user(),'bob')
        finally:agents.llm._key_context.reset(token)

    def test_cancel_while_worker_runs_cannot_be_overwritten_by_done(self):
        started=threading.Event();release=threading.Event();failures=[]
        active_id=[]
        def work(owner,task,deps):
            active_id.append(task['execution']['job_id'])
            started.set();release.wait(3);return {'state':'done','text':'late result'}
        def run():
            try:agents.execute('alice',[{'id':'a','agent':'research'},{'id':'b','agent':'writer','depends':['a']}])
            except requests_state.Cancelled:failures.append('cancelled')
        with patch.object(task_worker_adapter, 'worker',side_effect=work) as mocked:
            thread=threading.Thread(target=run);thread.start();self.assertTrue(started.wait(2))
            job=agents.cancel_job('alice', active_id[0]);release.set();thread.join(3);self.assertFalse(thread.is_alive())
            self.assertEqual(mocked.call_count,1)
        self.assertEqual(failures,['cancelled']);self.assertEqual(agents.recent('alice')['state'],'cancelled')

    def test_archive_cancel_requires_exact_identity_and_preserves_other_jobs(self):
        root = agents._root('alice')
        jobs = [
            {'id': ident, 'owner': 'alice', 'state': 'interrupted',
             'tasks': [{'id': 'a', 'agent': 'research', 'state': 'interrupted'}],
             'outputs': {}}
            for ident in ('archive-a', 'archive-b')
        ]
        for job in jobs:
            agents._save(root, job)
        before = agents._job_path(root, 'archive-b').read_bytes()
        with self.assertRaises(TypeError):
            agents.cancel_job('alice')
        for bad in (None, '', '../archive-b'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                agents.cancel_job('alice', bad)
        self.assertEqual(agents._load('alice', 'archive-a')['state'], 'interrupted')
        self.assertEqual(agents.cancel_job('alice', 'archive-a')['state'], 'cancelled')
        self.assertEqual(agents._job_path(root, 'archive-b').read_bytes(), before)

    def test_atomic_storage_failure_does_not_start_worker(self):
        with patch.object(agents.os,'replace',side_effect=OSError('disk full')),patch.object(task_worker_adapter, 'worker') as work:
            with self.assertRaises(OSError):agents.execute('alice',[{'id':'a','agent':'research'}])
            work.assert_not_called()
        self.assertNotIn('alice',agents._ACTIVE)

    def test_input_plan_is_not_mutated_and_invalid_id_cannot_escape(self):
        tasks=[{'id':'a','agent':'research','input':{'question':'x'}}]
        def work(owner,task,deps):task['input']['question']='changed';return {'state':'done','text':'ok'}
        with patch.object(task_worker_adapter, 'worker',side_effect=work):agents.execute('alice',tasks)
        self.assertEqual(tasks[0]['input']['question'],'x')
        for value in ('../bob','x/y','',None):
            with self.assertRaises(ValueError):agents._load('alice',value)

    def pending(self,body):
        path=browser._root('alice')/'pending.json'
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(body),encoding='utf-8')
        return path

    def test_legacy_task_cancel_leaves_the_browser_plan_alone(self):
        # Karar 2 Aşama C: legacy görev günlükte tarayıcı onayı tutamaz, bu
        # yüzden bekleyen tarayıcı planını silme yetkisi de yoktur. Yayın
        # onayının iptali yalnız kendi outbox kaydını kapatır; planı düşüren
        # iki canlı valf vardır: kullanıcının 'tarayıcı iptal'i ve kendi token'ına
        # bağlı canonical hedef iptali.
        from modules import outbox
        with patch.object(task_worker_adapter, 'worker',return_value={'state':'approval','id':'exact'}):
            job=agents.execute('alice',[{'id':'p','agent':'publish','input':{'service':'gmail','destination':'a@b.c','subject':'Rapor','text':'gövde'}}])
        self.assertEqual(job['state'],'approval')
        path=self.pending({'id':'exact'})
        with patch.object(outbox,'cancel') as close:
            cancelled=agents.cancel_job('alice',job['id'])
        self.assertEqual(cancelled['state'],'cancelled')
        self.assertEqual(close.call_args.args,('alice','exact'))
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['id'],'exact')
        self.assertIn('iptal edildi',agents.handle('alice','tarayıcı iptal'))
        self.assertFalse(path.exists())

    def test_bound_plan_cancel_discards_only_the_matching_token(self):
        path=self.pending({'id':'exact'})
        with self.assertRaisesRegex(ValueError,'eşleşmiyor'):
            browser.cancel('alice',expected_token='other')
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['id'],'exact')
        with self.assertRaisesRegex(ValueError,'geçersiz'):
            browser.cancel('alice',expected_token='')
        self.assertTrue(path.exists())
        browser.cancel('alice',expected_token='exact')
        self.assertFalse(path.exists())

    def test_missing_success_record_cannot_be_reported_as_completed(self):
        agents._save(agents._root('alice'),{'id':'corrupt','state':'done','tasks':[{'id':'a','agent':'research','state':'done'}],'outputs':{}})
        with self.assertRaisesRegex(ValueError,'başarı kaydı'):agents.recent('alice')

    def test_request_owner_mismatch_stops_before_planning_or_work(self):
        token=requests_state._current.set(('bob','request'))
        try:
            with patch.object(agents.llm,'ask') as model,patch.object(task_worker_adapter, 'worker') as work:
                with self.assertRaises(PermissionError):agents.handle('alice','görev: araştır')
                with self.assertRaises(PermissionError):agents.execute('alice',[{'id':'a','agent':'research'}])
                model.assert_not_called();work.assert_not_called()
        finally:requests_state._current.reset(token)

    def test_actual_writer_digest_and_empty_result_rejected(self):
        from modules import nxapi
        with patch.object(nxapi,'FILES_DIR',self.root/'files'),patch.object(agents.llm,'ask',return_value='Rapor'),native_writer_after_consent():
            output=task_worker_adapter.worker('alice',{'agent':'writer','input':{'instruction':'write'}},{})
        from modules import task_results
        self.assertTrue(task_results.verify(output, owner='alice', expected_kind='writer'))
        self.assertEqual(len(output['sha256']),64)
        with patch.object(agents.llm,'ask',return_value=''),native_writer_after_consent():
            with self.assertRaisesRegex(ValueError,'boş'):task_worker_adapter.worker('alice',{'agent':'writer','input':{'instruction':'write'}},{})

    def test_archived_history_and_status_remain_readable(self):
        job={'id':'archive-2','owner':'alice','state':'done','tasks':[],
             'outputs':{},'instruction':'Robot araştırması','created':1,'updated':1}
        agents._save(agents._root('alice'),job)
        with agents.llm.owner_context('alice'), patch.object(task_worker_adapter, 'worker') as worker:
            self.assertIn(job['id'],agents.handle('alice','görev geçmişi'))
            self.assertIn('Görev tamamlandı',agents.handle('alice','görev durumu '+job['id']))
            worker.assert_not_called()


if __name__=='__main__':unittest.main()
