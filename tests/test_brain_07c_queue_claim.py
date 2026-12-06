"""Scheduled definitions use the existing Core and Canonical Scheduler.

SQLite, GoalState, ExecutionRecord, real worker admission, evidence and
completion are exercised; only the external Gmail worker is a fixture.
"""
from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_brain_pr3_raw_text_authority import _CanonicalAuthorityHarness
from modules import (
    account_tools, canonical_goal_flow, canonical_scheduler_dispatch,
    execution_record, goal_executor, goal_state_store, llm, model_wait,
    scheduler_resource_gate, service_store, task_agents, task_queue,
    task_results, task_worker_adapter, untrusted_flow,
)

TASKS = [{'id': 'mail', 'agent': 'account', 'input': {
    'service': 'gmail', 'operation': 'list_unread', 'limit': 5}}]


class ScheduledCoreTests(_CanonicalAuthorityHarness):
    def setUp(self):
        super().setUp()
        self.root = Path(self.temp.name)
        for module, attr, value in (
            (service_store, 'ROOT', self.root / 'services'),
            (task_agents, 'STORE', self.root / 'old_tasks'),
            (scheduler_resource_gate, '_ACCOUNT_CLAIM_ROOT', self.root / 'provider_claims'),
        ):
            self.enterContext(patch.object(module, attr, value))
        token = llm._key_context.set(self.owner)
        self.addCleanup(llm._key_context.reset, token)

    def row(self, qid):
        return next(r for r in task_queue.rows(self.owner) if r['id'] == qid)

    def pair(self, job_id):
        root = goal_executor._owner_root(self.owner)
        return (goal_state_store.load(root / (job_id + '.goalstate.json')),
                execution_record.load(root, self.owner, job_id))

    def due(self, qid):
        task_queue.run_now(self.owner, qid)
        task_queue.tick(self.owner)
        return self.row(qid)['job_id']

    def offers(self, job_id):
        return [o for o in canonical_scheduler_dispatch.discover(self.owner)
                if o.selection.job_id == job_id]

    def admit_workflow(self, command, rid):
        import hashlib
        from modules import requests_state
        token = requests_state._current.set((self.owner, rid))
        try:
            with patch.object(task_queue, 'scheduler_active', return_value=True), \
                 patch.object(task_agents, 'execute', side_effect=AssertionError('old executor')), \
                 patch.object(model_wait, 'ask', side_effect=AssertionError('fixed workflow must not plan')):
                reply = task_agents.handle(self.owner, command, summary=True)
                self.assertIn('arka plana', reply)
        finally:
            requests_state._current.reset(token)
        return hashlib.sha256((self.owner + '\x00' + rid).encode('utf-8')).hexdigest()[:16]

    def test_fixed_report_and_mail_workflows_enter_same_core_without_planner(self):
        report = self.admit_workflow(
            'görev akışı rapor: https://example.test/article | kısa rapor',
            'fixed-report')
        mail = self.admit_workflow('görev akışı mail: M1 | cevap taslağı',
                                   'fixed-mail')
        for ident, expected in ((report, ['research', 'writer']),
                                (mail, ['account', 'writer'])):
            state, record = self.pair(ident)
            self.assertEqual([s['tool'] for s in record['steps']], expected)
            self.assertEqual(state['evidence'], [])
            self.assertEqual([o.selection.node_id for o in self.offers(ident)],
                             [record['steps'][0]['id']])
            self.assertFalse((task_agents.STORE / self.owner / (ident + '.json')).exists())

    def test_fixed_workflow_rejects_unrequested_effect_and_foreign_owner(self):
        from modules import requests_state, task_workflows
        command = 'görev akışı mail: M1 | cevap taslağı'
        tasks = task_workflows.fixed_text_plan(command)
        tasks[0]['input']['message_id'] = 'other'
        with self.assertRaises(ValueError):
            canonical_goal_flow.try_create(self.owner, 'mutated', command, direct_tasks=tasks)
        token = requests_state._current.set(('foreign-owner', 'wrong-owner'))
        try:
            with self.assertRaises(PermissionError):
                task_agents.handle(self.owner, command)
        finally:
            requests_state._current.reset(token)
        self.assertFalse(list(goal_executor._owner_root(self.owner).glob('*.execution.json')))

    def test_fixed_report_failed_source_never_admits_writer(self):
        ident = self.admit_workflow(
            'görev akışı rapor: https://example.test/article | özet',
            'failed-source')
        with patch.object(task_worker_adapter, 'worker',
                          side_effect=RuntimeError('source unavailable')) as worker:
            with self.assertRaises(Exception):
                canonical_scheduler_dispatch.execute_offer(
                    SimpleNamespace(slug=self.owner), self.offers(ident)[0])
            self.assertFalse(self.offers(ident))
            worker.assert_called_once()
        self.assertEqual(self.pair(ident)[1]['steps'][1]['attempts'], 0)

    def test_fixed_mail_writer_waits_for_core_then_writes_verified_local_file(self):
        from modules import canonical_goal_control, google_api, nxapi
        ident = self.admit_workflow('görev akışı mail: M1 | kısa cevap taslağı',
                                   'approved-mail')
        service = Mock()
        messages = service.users.return_value.messages.return_value
        messages.get.return_value.execute.return_value = {
            'id': 'M1', 'payload': {
                'mimeType': 'text/plain', 'body': {'data': 'SGVsbG8='},
                'headers': [{'name': 'Subject', 'value': 'Meeting'}]}}
        with patch.object(nxapi, 'FILES_DIR', self.root / 'files'), \
             patch.object(google_api, '_service', return_value=service), \
             patch.object(account_tools.privacy, 'blocked', return_value=None), \
             patch.object(untrusted_flow, 'observe', lambda *_: None), \
             patch.object(model_wait, 'ask', side_effect=AssertionError('no model before consent')):
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(ident)[0]))
            self.assertEqual([o.selection.node_id for o in self.offers(ident)], ['reply'])
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(ident)[0]))
            state, record = self.pair(ident)
            self.assertEqual(record['steps'][1]['state'], 'approval')
            self.assertFalse(list((self.root / 'files').rglob('*.md')))
            shown = goal_executor.read_job(self.owner, ident)
            canonical_goal_control.approve_effect(
                self.owner, ident, expected_control=goal_executor.control_key(shown))
            messages.get.assert_called_once_with(userId='me', id='M1', format='full')
        with patch.object(nxapi, 'FILES_DIR', self.root / 'files'), \
             patch.object(model_wait, 'ask', return_value='Teşekkür ederim.'):
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(ident)[0]))
        result = self.pair(ident)[1]['outputs']['reply']
        self.assertTrue(task_results.verify(result, owner=self.owner))
        self.assertTrue(Path(result['file']).is_file())
        self.assertEqual(task_results.file_digest(result['file']), result['sha256'])
        self.assertFalse(self.offers(ident))
        messages.send.assert_not_called()

    def test_due_occurrence_publishes_once_and_never_uses_legacy_worker(self):
        qid = task_queue.enqueue(self.owner, TASKS, 'Mail listesi', delay=600)
        job_id = self.row(qid)['job_id']
        with patch.object(task_agents, 'execute', side_effect=AssertionError('legacy execute')), \
             patch.object(task_agents, 'continue_job', side_effect=AssertionError('legacy resume')), \
             patch.object(model_wait, 'ask', side_effect=AssertionError('timer must not plan')):
            task_queue.tick(self.owner)
            self.assertFalse(self.offers(job_id))
            self.assertEqual(self.due(qid), job_id)
            state, record = self.pair(job_id)
            self.assertEqual(state['authority'], 'canonical')
            self.assertEqual(record['schedule_id'], qid)
            self.assertEqual(self.row(qid)['state'], 'running')
            self.assertEqual([o.selection.node_id for o in self.offers(job_id)], ['mail'])
            task_queue.tick(self.owner)
            self.assertEqual(self.pair(job_id), (state, record))
            self.assertEqual(len(self.offers(job_id)), 1)
        self.assertFalse((task_agents.STORE / self.owner / (job_id + '.json')).exists())

    def test_cancel_exact_occurrence_fences_worker_and_recurrence(self):
        first = task_queue.enqueue(self.owner, TASKS, 'Mail listesi', repeat_seconds=300)
        second = task_queue.enqueue(self.owner, TASKS, 'İkinci liste', delay=600)
        job_id = self.due(first)
        with patch.object(task_worker_adapter, 'worker') as worker:
            task_queue.cancel(self.owner, first)
            task_queue.tick(self.owner)
            self.assertEqual(self.pair(job_id)[0]['state'], 'cancelled')
            self.assertFalse(self.offers(job_id))
            worker.assert_not_called()
        self.assertEqual(self.row(first)['state'], 'cancelled')
        self.assertEqual(self.row(second)['state'], 'queued')
        self.assertEqual(self.row(first)['job_id'], job_id)
        with self.assertRaises(ValueError):
            task_queue.run_now(self.owner, first)

    def test_invalid_or_changed_definition_never_publishes(self):
        invalid = [{'id': 'check', 'agent': 'verify', 'input': {}}]
        with self.assertRaises(ValueError):
            task_queue.enqueue(self.owner, invalid)
        qid = task_queue.enqueue(self.owner, TASKS, repeat_seconds=300)
        job_id = self.row(qid)['job_id']
        with service_store.database(self.owner) as db:
            db.execute('UPDATE queue SET tasks=? WHERE id=?',
                       (service_store.encode(invalid), qid))
        task_queue.tick(self.owner)
        self.assertEqual(self.row(qid)['state'], 'blocked')
        self.assertFalse(self.offers(job_id))
        self.assertEqual(self.row(qid)['job_id'], job_id)

    def test_partial_publication_never_replays_or_advances_cron(self):
        qid = task_queue.enqueue(self.owner, TASKS, cron='*/5 * * * *')
        job_id = self.row(qid)['job_id']
        actual = canonical_goal_flow.release_guard.atomic
        def fail_record(path, data):
            if str(path).endswith('.execution.json'):
                raise OSError('simulated interrupted publication')
            return actual(path, data)
        with patch.object(canonical_goal_flow.release_guard, 'atomic', side_effect=fail_record):
            self.due(qid)
        self.assertEqual(self.row(qid)['state'], 'blocked')
        task_queue.tick(self.owner)
        self.assertEqual(self.row(qid)['job_id'], job_id)
        self.assertFalse(self.offers(job_id))

    def test_pre_cutover_pending_definition_migrates_but_old_attempt_does_not(self):
        qid = task_queue.enqueue(self.owner, TASKS)
        old_id = 'a' * 12
        with service_store.database(self.owner) as db:
            db.execute('UPDATE queue SET job_id=? WHERE id=?', (old_id, qid))
        task_queue.tick(self.owner)
        new_id = self.row(qid)['job_id']
        self.assertRegex(new_id, r'^[a-f0-9]{16}$')
        self.assertNotEqual(new_id, old_id)
        task_queue.tick(self.owner)
        self.assertEqual(self.pair(new_id)[1]['schedule_id'], qid)

        old_qid = task_queue.enqueue(self.owner, TASKS)
        old_id = 'b' * 12
        with service_store.database(self.owner) as db:
            db.execute("UPDATE queue SET job_id=?,state='running' WHERE id=?", (old_id, old_qid))
        job = {'id': old_id, 'queue_id': old_qid, 'state': 'interrupted',
               'tasks': TASKS, 'outputs': {}}
        task_agents._save(task_agents._root(self.owner), job)
        with patch.object(task_agents, 'worker') as worker:
            task_queue.tick(self.owner)
            self.assertEqual(self.row(old_qid)['state'], 'blocked')
            with self.assertRaises(ValueError):
                task_agents.continue_job(self.owner, old_id)
            worker.assert_not_called()
        self.assertEqual(task_agents._load(self.owner, old_id)['state'], 'interrupted')

    def test_script_completion_uses_real_core_evidence_and_recurs_once_without_model(self):
        qid = task_queue.enqueue_script(self.owner, TASKS, cron='*/5 * * * *')
        job_id = self.due(qid)
        def account_worker(owner, task, deps):
            self.assertEqual((owner, task['id'], deps), (self.owner, 'mail', {}))
            snapshot = {
                'owner': owner, 'service': 'gmail', 'operation': 'list_unread',
                'limit': 5, 'items': [{'id': 'mail_1', 'from': 'sender@example.test',
                                      'subject': 'Scheduled mail'}],
                'fetched_at': time.time(), 'query': 'is:unread in:inbox',
                'has_more': False,
            }
            return task_results.seal('account', {
                'state': 'done', 'text': account_tools.render_snapshot(snapshot),
                'snapshot': snapshot, 'sha256': account_tools.digest(snapshot),
            })
        sink = Mock(return_value={'ui': 'delivered'})
        with patch.object(model_wait, 'ask', side_effect=AssertionError('modelsiz betik')), \
             patch.object(llm, 'ask', side_effect=AssertionError('modelsiz betik')), \
             patch.object(task_worker_adapter, 'worker', side_effect=account_worker) as worker, \
             patch.object(untrusted_flow, 'observe', lambda *_: None):
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(job_id)[0]))
            self.assertTrue(canonical_goal_flow.complete_and_deliver(self.owner, job_id, sink))
            self.assertEqual(self.pair(job_id)[0]['state'], 'done')
            task_queue.tick(self.owner)
            row = self.row(qid)
            self.assertEqual(row['state'], 'queued')
            self.assertEqual(row['last_job_id'], job_id)
            self.assertNotEqual(row['job_id'], job_id)
            self.assertGreater(row['due'], time.time())
            task_queue.tick(self.owner)
            self.assertEqual(self.row(qid), row)
            worker.assert_called_once()
            sink.assert_called_once()
        with service_store.database(self.owner) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM queue_runs WHERE qid=?',
                                        (qid,)).fetchone()[0], 1)

    def test_failed_worker_never_spawns_successor(self):
        qid = task_queue.enqueue(self.owner, TASKS, repeat_seconds=300)
        job_id = self.due(qid)
        notify = Mock()
        with patch.object(task_worker_adapter, 'worker',
                          side_effect=RuntimeError('provider result unknown')) as worker:
            with self.assertRaises(Exception):
                canonical_scheduler_dispatch.execute_offer(
                    SimpleNamespace(slug=self.owner), self.offers(job_id)[0])
            task_queue.tick(self.owner, notify)
            task_queue.tick(self.owner, notify)
            worker.assert_called_once()
        self.assertEqual(self.row(qid)['state'], 'blocked')
        self.assertEqual(self.row(qid)['job_id'], job_id)
        self.assertFalse(self.offers(job_id))
        notify.assert_called_once_with(self.owner, qid, 'blocked', job_id)

    def test_indexed_gmail_attachment_reads_exact_accepted_message(self):
        from modules import google_api
        tasks = TASKS + [{'id': 'attachment', 'agent': 'account',
                          'depends': ['mail'], 'input': {
                              'service': 'gmail', 'operation': 'read_attachment',
                              'index': 1, 'attachment_index': 1}}]
        for bad in (
                [{**tasks[1], 'depends': []}],
                [tasks[0], {**tasks[1], 'input': {**tasks[1]['input'], 'index': 6}}],
                [tasks[0], {**tasks[1], 'input': {**tasks[1]['input'], 'message_id': 'other'}}]):
            with self.assertRaises(ValueError):
                task_queue.enqueue(self.owner, bad)
        qid = task_queue.enqueue_script(self.owner, tasks)
        job_id = self.due(qid)
        service = Mock()
        messages = service.users.return_value.messages.return_value
        messages.list.return_value.execute.return_value = {'messages': [{'id': 'mail_1'}]}
        requested = []
        def fetch(**kwargs):
            requested.append((kwargs['id'], kwargs['format']))
            self.assertEqual(kwargs['id'], 'mail_1')
            response = Mock()
            if kwargs['format'] == 'metadata':
                response.execute.return_value = {'id': 'mail_1', 'payload': {'headers': []}}
            else:
                response.execute.return_value = {'id': 'mail_1', 'payload': {
                    'parts': [{'filename': 'note.txt', 'mimeType': 'text/plain',
                               'body': {'size': 5, 'data': 'SGVsbG8='}}]}}
            return response
        messages.get.side_effect = fetch
        with patch.object(google_api, '_service', return_value=service), \
             patch.object(account_tools.privacy, 'blocked', return_value=None), \
             patch.object(untrusted_flow, 'observe', lambda *_: None), \
             patch.object(model_wait, 'ask', side_effect=AssertionError('script model call')):
            self.assertEqual([x.selection.node_id for x in self.offers(job_id)], ['mail'])
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(job_id)[0]))
            self.assertEqual([x.selection.node_id for x in self.offers(job_id)], ['attachment'])
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(job_id)[0]))
            output = self.pair(job_id)[1]['outputs']['attachment']
            self.assertEqual(output['snapshot']['message_id'], 'mail_1')
            self.assertEqual(output['snapshot']['attachment']['body'], 'Hello')
            self.assertTrue(task_results.verify(output, owner=self.owner))
            self.assertEqual(requested, [('mail_1', 'metadata'), ('mail_1', 'full')])
            self.assertTrue(canonical_goal_flow.complete_and_deliver(
                self.owner, job_id, Mock(return_value={'ui': 'delivered'})))

    def test_media_verify_rechecks_real_file_digest_without_second_render(self):
        from modules import media_tools, nxapi
        image = self.root / 'source.png'
        image.write_bytes(b'fixture image')
        video = self.root / 'render.mp4'
        video.write_bytes(b'fixture video')
        meta = {'width': 1280, 'height': 720, 'duration': 3.0, 'has_audio': False}
        tasks = [{'id': 'video', 'agent': 'media', 'input': {
            'image': str(image), 'image_sha256': task_results.file_digest(image),
            'duration': 3}}, {'id': 'check', 'agent': 'verify',
                               'depends': ['video'], 'input': {}}]
        with patch.object(nxapi, 'FILES_DIR', self.root / 'files'), \
             patch.object(media_tools, 'run', return_value={
                 'state': 'done', 'text': 'Video fixture', 'file': str(video),
                 'sha256': task_results.file_digest(video), 'media': meta}) as render, \
             patch.object(media_tools, 'probe', return_value=meta), \
             patch.object(untrusted_flow, 'observe', lambda *_: None):
            qid = task_queue.enqueue_script(self.owner, tasks)
            job_id = self.due(qid)
            self.assertEqual([x.selection.node_id for x in self.offers(job_id)], ['video'])
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(job_id)[0]))
            self.assertEqual([x.selection.node_id for x in self.offers(job_id)], ['check'])
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(job_id)[0]))
            self.assertEqual(self.pair(job_id)[1]['outputs']['check']['checks'], {'video': True})
            self.assertTrue(canonical_goal_flow.complete_and_deliver(
                self.owner, job_id, Mock(return_value={'ui': 'delivered'})))
            self.assertFalse(self.offers(job_id))
            render.assert_called_once()

    def test_writer_schedule_waits_for_real_core_approval(self):
        qid = task_queue.enqueue(self.owner, [
            {'id': 'report', 'agent': 'writer',
             'input': {'instruction': 'Rapor oluştur', 'filename': 'rapor.md'}}])
        job_id = self.due(qid)
        with patch.object(task_worker_adapter, 'worker') as worker:
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offers(job_id)[0]))
            worker.assert_not_called()
        self.assertEqual(self.pair(job_id)[1]['steps'][0]['state'], 'approval')
        task_queue.tick(self.owner)
        self.assertEqual(self.row(qid)['state'], 'running')
        self.assertFalse(self.offers(job_id))

    def test_old_queue_schema_is_migrated_without_losing_rows(self):
        service_store.ROOT.mkdir(parents=True, exist_ok=True)
        old = service_store.ROOT / (self.owner + '.sqlite3')
        # sqlite3.Connection.__exit__ commits but does NOT close its handle.
        # Windows cannot remove the temporary database while the handle lives.
        with closing(sqlite3.connect(old)) as connection, connection as db:
            db.execute(
                "CREATE TABLE queue (id TEXT PRIMARY KEY, tasks TEXT, instruction TEXT, "
                "due REAL, state TEXT, job_id TEXT, created REAL, error TEXT, "
                "lease REAL DEFAULT 0, cron TEXT DEFAULT '')"
            )
            db.execute(
                "INSERT INTO queue(id,tasks,instruction,due,state,job_id,created,error) "
                "VALUES(?,?,?,?,?,?,?,?)",
                ('old-entry', '[]', 'legacy', 1.0, 'queued', 'old-job', 1.0, ''),
            )
        with service_store.database(self.owner) as db:
            columns = {row[1] for row in db.execute('PRAGMA table_info(queue)')}
            self.assertIn('lease_token', columns)
            self.assertEqual(db.execute(
                "SELECT lease_token FROM queue WHERE id='old-entry'"
            ).fetchone()[0], '')

