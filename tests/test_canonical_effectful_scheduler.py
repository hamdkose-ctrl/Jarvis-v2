"""Live canonical Scheduler/Core contracts for the three existing effect adapters.

Mock only model/external provider boundaries. Real durable plan,
approval, resource lease, effect journal, WorkerResult CAS and output
projection run under isolated owner and native file/Outbox stores.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import uuid
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from modules import (
    canonical_goal_control, canonical_goal_flow, canonical_restart_audit,
    canonical_scheduler_dispatch, goal_executor, goal_state_store,
    llm, model_wait, nxapi, outbox, publish_services, resource_leases,
    scheduler_resource_gate, service_store, task_agents, task_results, task_worker_adapter,
    untrusted_flow,
)


class CanonicalEffectfulSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.owner = 'alice'
        # The real task_queue Scheduler pins the owner in its worker thread
        # before any provider/account/outbox preflight. Recreate that genuine
        # owner scope here; never bypass service_store.identity in production.
        token = llm._key_context.set(self.owner)
        self.stack.callback(llm._key_context.reset, token)
        self.root = Path(self.temp.name)
        for target, attribute, value in (
            (goal_executor, 'STORE', self.root / 'goals'),
            (goal_executor, '_RESOURCE_LEASES', resource_leases.LeaseTable()),
            (scheduler_resource_gate, '_ACCOUNT_CLAIM_ROOT', self.root / 'claims'),
            (service_store, 'ROOT', self.root / 'services'),
            (nxapi, 'FILES_DIR', self.root / 'files'),
            (untrusted_flow, 'observe', lambda *_args, **_kwargs: None),
        ):
            self.stack.enter_context(patch.object(target, attribute, value))

    def create(self, task, request):
        return self.create_plan([task], request)

    def create_plan(self, tasks, request):
        rid = 'effect-' + uuid.uuid4().hex[:20]
        with patch.object(model_wait, 'ask', return_value=json.dumps({'tasks':tasks})):
            ident, _reply = canonical_goal_flow.try_create(self.owner, rid, request)
        self.assertIsInstance(ident, str)
        self.assertEqual(len(ident), 16)
        return ident

    def snapshots(self, ident):
        root = goal_executor._owner_root(self.owner)
        from modules import execution_record, goal_job_control
        with goal_job_control.locked(root, ident):
            return (
                goal_state_store.load(root / (ident + '.goalstate.json')),
                execution_record.load(root, self.owner, ident),
            )

    def offer(self, ident):
        options = canonical_scheduler_dispatch.discover(self.owner, max_offers=5)
        matches = [offer for offer in options if offer.selection.job_id == ident]
        self.assertEqual(len(matches), 1, options)
        return matches[0]

    def approve(self, ident):
        shown = goal_executor.read_job(self.owner, ident)
        # Writer and Publish each need their own exact waiting-step consent.
        waiting = [
            step for step in shown['steps']
            if step.get('id') == shown.get('waiting')
            and step.get('state') == 'approval'
        ]
        self.assertEqual(len(waiting), 1, shown)
        self.assertIn(waiting[0]['tool'], ('publish', 'writer'))
        key = goal_executor.control_key(shown)
        result = canonical_goal_control.approve_effect(
            self.owner, ident, expected_control=key,
        )
        self.assertIn('Scheduler', result)
        with self.assertRaises(PermissionError):
            canonical_goal_control.approve_effect(
                self.owner, ident, expected_control=key,
            )

    def test_writer_native_file_and_core_worker_result(self):
        ident = self.create({
            'id':'report', 'agent':'writer', 'depends':[],
            'input':{'instruction':'Kısa Markdown raporu yaz','filename':'report.md'},
        }, 'Kısa Markdown raporunu dosyaya kaydet.')
        with patch.object(model_wait, 'ask', side_effect=AssertionError('No writer before consent')) as model:
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offer(ident),
            ))
            model.assert_not_called()
        state, record = self.snapshots(ident)
        self.assertEqual(state['evidence'], [])
        self.assertEqual(record['steps'][0]['state'], 'approval')
        self.assertEqual(record['steps'][0]['attempts'], 0)
        self.assertIn('approval_pending',
                      [row.status for row in canonical_restart_audit.inspect(
                          self.owner,ident).nodes])
        self.assertEqual(list((self.root / 'files').rglob('report.md')), [])
        self.approve(ident)
        with patch.object(model_wait, 'ask', return_value='# Doğrulanmış rapor\n\nİçerik'):
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offer(ident),
            ))
        state, record = self.snapshots(ident)
        self.assertEqual(state['evidence'][0]['status'], 'succeeded')
        self.assertEqual(state['evidence'][0]['capability_id'], 'task.writer')
        self.assertEqual(state['evidence'][0]['command_id'], 'report:1:p1')
        output=record['outputs']['report']
        self.assertTrue(task_results.verify(output,owner=self.owner))
        self.assertTrue(Path(output['file']).is_file())
        self.assertEqual(output['sha256'],task_results.file_digest(output['file']))
        self.assertEqual(record['steps'][0]['attempts'],1)
        self.assertEqual(canonical_scheduler_dispatch.discover(self.owner), ())


    def test_publish_requires_approval_and_outbox_sends_once(self):
        address='person@example.com'
        ident=self.create({
            'id':'send','agent':'publish','depends':[],
            'input':{'service':'gmail','destination':address,
                     'subject':'Merhaba','text':'Kısa mesaj'},
        }, 'person@example.com adresine kısa mesaj gönder.')
        receipt={'scope':'provider_accepted','service':'gmail',
                 'destination':address,'remote_id':'message-123'}
        with patch.object(outbox,'_permission_decision',return_value=('ask','Consent required')),\
             patch.object(publish_services,'send',return_value=receipt) as sender:
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner),self.offer(ident),
            ))
            sender.assert_not_called()
            state, record=self.snapshots(ident)
            self.assertFalse(state['evidence'])
            self.assertEqual(record['steps'][0]['state'],'approval')
            self.assertEqual(canonical_scheduler_dispatch.discover(self.owner),())
            self.approve(ident)
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner),self.offer(ident),
            ))
            state, record=self.snapshots(ident)
            output=record['outputs']['send']
            self.assertTrue(task_results.verify(output,owner=self.owner))
            self.assertEqual(state['evidence'][0]['capability_id'],'task.publish')
            self.assertEqual(state['evidence'][0]['status'],'succeeded')
            self.assertEqual(outbox.get(self.owner,output['id'])['state'],'accepted')
            self.assertEqual(outbox.dispatch(self.owner,output['id'],approve=True)['state'],'done')
            self.assertEqual(canonical_scheduler_dispatch.discover(self.owner),())
            sender.assert_called_once()


    def test_instagram_preparing_stays_in_one_approved_worker(self):
        from modules import goal_tools
        payload={'service':'instagram','destination':'123','text':'Caption',
                 'media_type':'REELS','video_url':'https://example.com/video.mp4'}
        ident=self.create({'id':'send','agent':'publish','input':payload},
                          '123 Instagram hesabına videoyu yayınla.')
        receipt={'scope':'provider_accepted','service':'instagram',
                 'destination':'123','remote_id':'published'}
        calls=[]
        def provider(owner, data, progress, checkpoint=None):
            calls.append(checkpoint)
            if len(calls)==1:
                progress({'container_id':'456'})
                raise publish_services.Preparing('preparing')
            self.assertEqual(checkpoint, {'container_id':'456'})
            return receipt
        with patch.object(outbox,'_permission_decision',return_value=('allow','approved')), \
             patch.object(publish_services,'connection_digest',return_value='test-connection'), \
             patch.object(publish_services,'send',side_effect=provider), \
             patch.object(goal_tools.time,'sleep',return_value=None):
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offer(ident)))
            self.approve(ident)
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offer(ident)))
        state, record=self.snapshots(ident)
        self.assertEqual(record['steps'][0]['attempts'],1)
        self.assertEqual(len(state['evidence']),1)
        self.assertTrue(task_results.verify(record['outputs']['send'],owner=self.owner))
        self.assertEqual(len(calls),2)
        self.assertFalse(canonical_scheduler_dispatch.discover(self.owner))

    def test_preparing_cancel_stops_before_second_provider_call(self):
        from modules import goal_tools, requests_state
        payload={'service':'instagram','destination':'123','text':'Caption',
                 'media_type':'REELS','video_url':'https://example.com/video.mp4'}
        ident=self.create({'id':'send','agent':'publish','input':payload},
                          '123 Instagram hesabına videoyu yayınla.')
        def provider(owner, data, progress, checkpoint=None):
            progress({'container_id':'456'})
            raise publish_services.Preparing('preparing')
        def stop(_seconds):
            goal_executor.cancel_job(self.owner,ident)
        with patch.object(outbox,'_permission_decision',return_value=('allow','approved')), \
             patch.object(publish_services,'connection_digest',return_value='test-connection'), \
             patch.object(publish_services,'send',side_effect=provider) as send, \
             patch.object(goal_tools.time,'sleep',side_effect=stop):
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner), self.offer(ident)))
            self.approve(ident)
            with self.assertRaises(Exception):
                canonical_scheduler_dispatch.execute_offer(
                    SimpleNamespace(slug=self.owner), self.offer(ident))
            send.assert_called_once()
        state,record=self.snapshots(ident)
        self.assertEqual(state['state'],'cancelled')
        self.assertFalse(canonical_scheduler_dispatch.discover(self.owner))

    def test_publish_never_resends_after_core_acceptance_and_projection_crash(self):
        """Accepted provider result without ExecutionRecord projection is NOT retryable."""
        destination='person@example.com'
        ident=self.create({
            'id':'send','agent':'publish','depends':[],
            'input':{'service':'gmail','destination':destination,
                     'subject':'One', 'text':'one message'},
        },'person@example.com adresine bir mesaj gönder.')
        receipt={'scope':'provider_accepted','service':'gmail',
                 'destination':destination,'remote_id':'one-remote-id'}
        with patch.object(outbox,'_permission_decision',return_value=('ask','consent')),\
             patch.object(publish_services,'send',return_value=receipt) as sender:
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner),self.offer(ident),
            ))
            self.approve(ident)
            with patch('modules.canonical_output_projection.project_accepted',
                       side_effect=OSError('simulated crash after Core CAS')):
                with self.assertRaises(OSError):
                    canonical_scheduler_dispatch.execute_offer(
                        SimpleNamespace(slug=self.owner),self.offer(ident),
                    )
            state, journal=self.snapshots(ident)
            self.assertEqual(len(state['evidence']),1)
            self.assertEqual(state['evidence'][0]['status'],'succeeded')
            self.assertNotIn('send',journal['outputs'])
            self.assertEqual(
                canonical_restart_audit.inspect(self.owner,ident).nodes[0].status,
                'accepted_unprojected',
            )
            self.assertEqual(canonical_scheduler_dispatch.discover(self.owner),())
            # Provider accepted message, persisted Outbox state remains
            # immutable. New approval/worker attempts cannot send again.
            sender.assert_called_once()
            from modules import effect_recovery_runtime
            self.assertIsNone(effect_recovery_runtime.reconcile(
                {
                    'owner':self.owner,'job_id':ident,'step_id':'send',
                    'command_id':'send:1:p1','attempt':1,
                    'expected_job_version':state['evidence'][0]['expected_job_version'],
                    'capability_id':'task.publish','capability_version':'1',
                    'input_digest':state['evidence'][0]['input_digest'],
                    'plan_version':1,'node_digest':state['evidence'][0]['node_digest'],
                },
                lambda: (_ for _ in ()).throw(AssertionError('No second send')),
                receipt_readback=True,
            ))
            sender.assert_called_once()

    def test_publish_writer_dependency_approved_source_tamper_blocks_send(self):
        """A previously approved draft must not authorize different file bytes."""
        destination='person@example.com'
        ident=self.create_plan([
            {'id':'draft','agent':'writer','depends':[],
             'input':{'instruction':'Write draft','filename':'draft.md'}},
            {'id':'send','agent':'publish','depends':['draft'],
             'input':{'service':'gmail','destination':destination,
                      'subject':'Draft','text_from_task':'draft'}},
        ], 'Raporu dosyaya kaydet, sonra person@example.com adresine gönder.')
        with patch.object(model_wait,'ask',side_effect=AssertionError('No unapproved draft')):
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner),self.offer(ident),
            ))
        self.approve(ident)
        with patch.object(model_wait,'ask',return_value='**Immutable draft**'):
            self.assertTrue(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner),self.offer(ident),
            ))
        state, journal=self.snapshots(ident)
        self.assertTrue(task_results.verify(journal['outputs']['draft'],owner=self.owner))
        self.assertFalse(canonical_scheduler_dispatch.execute_offer(
            SimpleNamespace(slug=self.owner),self.offer(ident),
        ))
        self.approve(ident)
        path=Path(journal['outputs']['draft']['file'])
        path.write_text('changed after approval',encoding='utf-8')
        self.assertEqual(canonical_scheduler_dispatch.discover(self.owner),())
        with patch.object(publish_services,'send',
                          side_effect=AssertionError('Never send changed source')) as sender:
            sender.assert_not_called()
            self.assertEqual(canonical_scheduler_dispatch.discover(self.owner),())


    def test_publish_connection_swap_after_approval_is_not_sent(self):
        """Outbox provider identity must not change after user consent."""
        address = 'person@example.com'
        ident = self.create({
            'id':'send', 'agent':'publish', 'depends':[],
            'input':{'service':'gmail','destination':address,
                     'subject':'Immutable','text':'Hello'},
        }, 'person@example.com adresine Hello mesajını gönder.')
        connection = ['a' * 64]
        with patch.object(publish_services,'connection_digest',
                          side_effect=lambda *_args: connection[0]), \
             patch.object(publish_services,'send',
                          side_effect=AssertionError('Swapped account must never send')) as sent:
            self.assertFalse(canonical_scheduler_dispatch.execute_offer(
                SimpleNamespace(slug=self.owner),self.offer(ident),
            ))
            self.approve(ident)
            connection[0] = 'b' * 64
            with self.assertRaises(PermissionError):
                canonical_scheduler_dispatch.execute_offer(
                    SimpleNamespace(slug=self.owner),self.offer(ident),
                )
            sent.assert_not_called()
            self.assertEqual(canonical_scheduler_dispatch.discover(self.owner),())
