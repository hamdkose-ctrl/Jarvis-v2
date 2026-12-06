"""Faz 2 parts must run in the live paths, not only as standalone modules."""
import hashlib
import hmac
import http.client
import json
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from modules import task_workers
from modules import (
    advisory_router, brain_entry, event_channels, event_webhooks, goal_state_store, hooks, llm,
    publish_services, runtime_subscription, service_store, task_agents, task_queue, webhook_server,
)
from test_brain_pr8b_advisor_echo import entry


class OwnerFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for obj, name, value in ((service_store, 'ROOT', self.root / 'services'),
                                 (runtime_subscription, 'DATA_DIR', self.root),
                                 (task_agents, 'STORE', self.root / 'tasks')):
            p = patch.object(obj, name, value); p.start(); self.addCleanup(p.stop)
        token = llm._key_context.set('alice'); self.addCleanup(llm._key_context.reset, token)
        hooks.clear(); self.addCleanup(hooks.clear)
        p = patch('modules.privacy.blocked', return_value=None); p.start(); self.addCleanup(p.stop)


class QueueTests(OwnerFixture):
    PLAN = [{'id': 'mail', 'agent': 'account', 'input': {'service': 'gmail', 'operation': 'list_unread', 'limit': 5}}]

    def test_queue_list_uses_real_line_breaks_and_offers_run_now(self):
        qid = task_queue.enqueue('alice', self.PLAN, 'kontrol', cron='0 9 * * *')
        text = task_queue.render_rows(task_queue.rows('alice'))
        self.assertNotIn('\\n', text)
        self.assertIn('\nCron: 0 9 * * *', text)
        self.assertIn('Şimdi çalıştır: kuyruk çalıştır ' + qid, text)

    def test_run_now_never_revives_cancelled_or_finished_work(self):
        qid = task_queue.enqueue('alice', self.PLAN, 'kontrol', delay=600)
        task_queue.configure('alice', qid, operation='pause')
        before = task_queue.rows('alice')[0]
        self.assertRegex(before['job_id'], r'^[a-f0-9]{16}$')
        self.assertEqual(task_queue.run_now('alice', qid), qid)
        after = task_queue.rows('alice')[0]
        self.assertEqual(after['state'], 'queued')
        self.assertEqual(after['job_id'], before['job_id'])
        self.assertEqual(after['last_job_id'], before['last_job_id'])
        task_queue.cancel('alice', qid)
        with self.assertRaises(ValueError):
            task_queue.run_now('alice', qid)
        self.assertEqual(task_queue.rows('alice')[0]['state'], 'cancelled')

    def test_script_schedule_accepts_only_model_free_workers(self):
        with self.assertRaises(ValueError):
            task_queue.enqueue_script('alice', [{'id': 'r', 'agent': 'research', 'depends': [],
                                                 'input': {'url': 'https://example.org'}}], cron='0 9 * * *')
        qid = task_queue.enqueue_script('alice', self.PLAN, cron='0 9 * * *')
        self.assertEqual(task_queue.rows('alice')[0]['id'], qid)

    def test_chat_commands_run_now_and_script_cron_without_model(self):
        with patch.object(llm, 'ask', side_effect=AssertionError('model çağrılmamalı')):
            text = task_agents.handle('alice', 'betik cron */10 * * * *: ' + json.dumps({'tasks': self.PLAN}))
        self.assertIn('Cron: */10 * * * *', text)
        qid = task_queue.rows('alice')[0]['id']
        self.assertIn('öne aldım', task_agents.handle('alice', 'kuyruk çalıştır ' + qid))

    def test_scheduled_chat_commands_share_one_model_proposal_and_persist_timing(self):
        cases = (
            ('görev zamanla 600: Mail listesi', '', 0, 600),
            ('görev tekrarla 300: Mail listesi', '', 300, 300),
            ('görev cron */10 * * * *: Mail listesi', '*/10 * * * *', 0, None),
        )
        for command, cron, repeat, delay in cases:
            with self.subTest(command=command):
                before = {row['id'] for row in task_queue.rows('alice')}
                with patch.object(llm, 'ask', return_value=json.dumps({'tasks': self.PLAN})) as model:
                    start = time.time()
                    reply = task_agents.handle('alice', command)
                model.assert_called_once()
                self.assertEqual(model.call_args.args, ('Mail listesi',))
                rows = [row for row in task_queue.rows('alice') if row['id'] not in before]
                self.assertEqual(len(rows), 1)
                row = rows[0]
                self.assertIn(row['id'], reply)
                self.assertEqual((row['instruction'], row['cron'], row['repeat_seconds'], row['state']),
                                 ('Mail listesi', cron, repeat, 'queued'))
                if delay is not None:
                    self.assertGreaterEqual(row['due'], start + delay)
                    self.assertLessEqual(row['due'], time.time() + delay)

    def test_invalid_timing_never_spends_a_model_call_or_persists_a_task(self):
        for command in ('görev zamanla 2592001: Mail listesi',
                        'görev tekrarla 299: Mail listesi',
                        'görev tekrarla 0: Mail listesi',
                        'görev cron 61 * * * *: Mail listesi'):
            with self.subTest(command=command), patch.object(llm, 'ask') as model:
                with self.assertRaises(ValueError):
                    task_agents.handle('alice', command)
                model.assert_not_called()
        self.assertEqual(task_queue.rows('alice'), [])

    def test_model_plan_cannot_admit_a_disallowed_scheduled_capability(self):
        proposal = {'tasks': [{'id': 'send', 'agent': 'publish', 'input': {
            'service': 'gmail', 'destination': 'a@example.com', 'subject': 'x', 'text': 'x'}}]}
        with patch.object(llm, 'ask', return_value=json.dumps(proposal)) as model:
            with self.assertRaises(ValueError):
                task_agents.handle('alice', 'görev zamanla 600: Mail gönder')
        model.assert_called_once()
        self.assertEqual(task_queue.rows('alice'), [])


class HookAndGateTests(OwnerFixture):
    def test_task_run_emits_agent_tool_and_kanban_hooks(self):
        seen = []
        for name in ('agent', 'tool', 'kanban'):
            hooks.register(name, lambda event, name=name: seen.append((name, event['payload'])))
        with patch.object(task_workers, 'run', return_value={'state': 'done', 'text': 'tamam'}), \
             patch.object(task_agents.task_results, 'seal', side_effect=lambda kind, output: output):
            job = task_agents.execute('alice', [{'id': 'check', 'agent': 'verify', 'depends': [], 'input': {}}], 'kontrol')
        self.assertEqual(job['state'], 'done')
        names = [name for name, _ in seen]
        self.assertIn('agent', names); self.assertIn('kanban', names)
        tools = [payload for name, payload in seen if name == 'tool']
        self.assertEqual([t['phase'] for t in tools], ['start', 'end'])
        self.assertEqual(tools[-1]['state'], 'done')

    def test_broken_observer_never_breaks_the_run(self):
        hooks.register('tool', lambda event: (_ for _ in ()).throw(RuntimeError('gözlemci bozuk')))
        with patch.object(task_workers, 'run', return_value={'state': 'done', 'text': 'tamam'}), \
             patch.object(task_agents.task_results, 'seal', side_effect=lambda kind, output: output):
            job = task_agents.execute('alice', [{'id': 'check', 'agent': 'verify', 'depends': [], 'input': {}}], 'kontrol')
        self.assertEqual(job['state'], 'done')

    def test_shared_gate_stops_worker_when_job_is_not_running(self):
        job = {'id': 'job1', 'state': 'cancelled', 'instruction': 'kontrol'}
        task = {'id': 'check', 'agent': 'verify', 'state': 'running', 'input': {},
                'execution': {'owner': 'alice', 'job_id': 'job1'}}
        with self.assertRaises(PermissionError):
            task_agents._gate('alice', job, task)
        job['state'] = 'running'
        self.assertEqual(task_agents._gate('alice', job, task)['phase'], 'execute')
        publish = dict(task, agent='publish', input={'service': 'gmail', 'destination': 'a@example.com', 'text': 'x'})
        self.assertEqual(task_agents._gate('alice', job, publish)['phase'], 'prepare')

    def test_model_hook_reports_metadata_only(self):
        seen = []
        hooks.register('model', lambda event: seen.append(event))
        from provider_fixture import routed_response
        with routed_response('cevap'):
            self.assertEqual(llm.ask('gizli soru'), 'cevap')
        self.assertEqual(seen[0]['payload']['call'], 'ask')
        self.assertTrue(seen[0]['payload']['ok'])
        self.assertNotIn('gizli soru', json.dumps(seen[0], ensure_ascii=False))


class RuntimeSubscriptionProductionTests(OwnerFixture):
    def test_source_gets_one_waiting_goalstate_and_survives_version_moves(self):
        first = runtime_subscription.ensure_source('alice', 'watch1', goal='Kaynak takibi', fresh_after=0.0)
        self.assertEqual(runtime_subscription.ensure_source('alice', 'watch1', goal='Kaynak takibi', fresh_after=0.0), first)
        path = Path(runtime_subscription.rows('alice')[0]['goal_state_path'])
        state = goal_state_store.load(path)
        self.assertEqual(state['state'], 'waiting'); self.assertEqual(state['authority'], 'canonical')
        self.assertEqual(runtime_subscription.publish('alice', 'watch1', {'title': 'bir'}, occurred_at=time.time()), [first])
        # Another writer moves the version; evidence must still be appended.
        with service_store.database('alice') as db:
            db.execute('UPDATE runtime_subscriptions SET expected_job_version=0 WHERE id=?', (first,))
        self.assertEqual(runtime_subscription.publish('alice', 'watch1', {'title': 'iki'}, occurred_at=time.time()), [first])
        self.assertEqual(len(goal_state_store.load(path)['evidence']), 2)

    def test_removed_source_closes_subscription_and_goalstate(self):
        runtime_subscription.ensure_source('alice', 'watch2', goal='Kaynak takibi', fresh_after=0.0)
        path = Path(runtime_subscription.rows('alice')[0]['goal_state_path'])
        self.assertEqual(runtime_subscription.close_source('alice', 'watch2'), 1)
        self.assertEqual(goal_state_store.load(path)['state'], 'cancelled')
        self.assertEqual(runtime_subscription.publish('alice', 'watch2', {'title': 'x'}), [])


class EventChannelTests(unittest.TestCase):
    def runtime(self, prefs):
        profile = SimpleNamespace(slug='alice', data={'prefs': prefs})
        spoken = []
        return SimpleNamespace(list_users=lambda: ['Alice'], _get_profile=lambda name: profile,
                               _emit_for=Mock(), notify=SimpleNamespace(send=Mock(return_value=True)),
                               log=Mock(), events=SimpleNamespace(put=Mock(side_effect=spoken.append)),
                               spoken=spoken)

    def silence(self, on):
        # The switch is the user's, read from the real settings seam; the test fixes
        # its value so no run depends on the developer's own Ayarlar › Ses choice.
        return patch('config.load_settings', return_value={'voice_announce_results': on})

    def test_one_event_reaches_ui_phone_and_log(self):
        runtime = self.runtime({'ntfy_topic': 'jarvis-x'})
        with self.silence(False):
            result = event_channels.deliver(runtime, 'alice', {'source': 'webhook:github', 'kind': 'incoming', 'payload': {'text': 'Yeni PR'}})
        self.assertEqual(result, {'ui': 'delivered', 'ntfy': 'delivered', 'log': 'delivered'})
        runtime._emit_for.assert_called_once()
        runtime.notify.send.assert_called_once()

    def test_phone_is_skipped_without_topic_and_total_failure_raises(self):
        runtime = self.runtime({})
        with self.silence(False):
            self.assertNotIn('ntfy', event_channels.deliver(runtime, 'alice', {'source': 's', 'kind': 'k', 'payload': {}}))
        runtime = self.runtime({'event_channels': ['ui']}); runtime._emit_for.side_effect = RuntimeError('ui yok')
        with self.silence(False), self.assertRaises(RuntimeError):
            event_channels.deliver(runtime, 'alice', {'source': 's', 'kind': 'k', 'payload': {}})

    def test_a_finished_result_is_spoken_only_when_the_user_asked_for_it(self):
        event = {'source': 'canonical_goal', 'kind': 'completed',
                 'payload': {'text': 'Araştırma bitti.', 'job_id': 'job-1',
                             'event_id': 'canonical:job-1'}}
        runtime = self.runtime({})
        with self.silence(False):
            self.assertNotIn('voice', event_channels.deliver(runtime, 'alice', event))
        self.assertEqual(runtime.spoken, [])
        with self.silence(True):
            self.assertEqual(event_channels.deliver(runtime, 'alice', event)['voice'], 'delivered')
        # The words travel on the seam the engine loop already consumes for a
        # reminder: owner-bound, so a background notice never speaks over another
        # user's turn and the single lane, not this module, decides when.
        self.assertEqual(runtime.spoken, [('say', 'Araştırma bitti.', 'alice', {
            'event_id': 'canonical:job-1', 'ttl_seconds': event_channels.SPEECH_TTL_SECONDS})])

    def test_a_spoken_result_names_the_record_it_announces(self):
        # Without a record id the queue could not tell a retry from new news, and an
        # empty identity would silence deduplication altogether.
        def identity_for(payload, source='task_queue', kind='done'):
            runtime = self.runtime({})
            with self.silence(True):
                event_channels.deliver(runtime, 'alice', {'source': source, 'kind': kind,
                                                          'payload': {'text': 'Bitti.', **payload}})
            return runtime.spoken[0][3]

        self.assertEqual(identity_for({'job_id': 'job-9'})['event_id'], 'job-9')
        self.assertEqual(identity_for({'queue_id': 'q-3'})['event_id'], 'q-3')
        self.assertEqual(identity_for({})['event_id'], 'task_queue:done')
        self.assertTrue(all(item['event_id'] for item in
                            [identity_for({'job_id': 'job-9'}), identity_for({})]))
        named = identity_for({'event_id': 'canonical:job-1', 'goal_id': 'hedef-1',
                              'state_version': 4})
        self.assertEqual((named['event_id'], named['goal_id'], named['state_version']),
                         ('canonical:job-1', 'hedef-1', 4))

    def test_a_speech_failure_never_costs_the_written_notice(self):
        # The user must still see the result even if the speaker path is broken;
        # channel isolation is the existing fanout contract, voice included.
        runtime = self.runtime({})
        runtime.events.put.side_effect = RuntimeError('kuyruk kapalı')
        with self.silence(True):
            result = event_channels.deliver(runtime, 'alice', {'source': 's', 'kind': 'k',
                                                               'payload': {'text': 'Yazılı kalır'}})
        self.assertEqual(result['ui'], 'delivered')
        self.assertTrue(result['voice'].startswith('failed:'))

    def test_a_stale_result_expires_on_the_way_instead_of_being_read_late(self):
        # The user may be nowhere near the PC when a long job finishes: the written
        # notice stands on its own, so the audio carries a bound the queue obeys
        # (the lane's own TTL behaviour is proven in test_voice_runtime_bridge).
        identity = event_channels.speech_identity(
            {'source': 'canonical_goal', 'kind': 'completed',
             'payload': {'text': 'Araştırma bitti.', 'event_id': 'canonical:job-1'}})
        self.assertEqual(identity['ttl_seconds'], event_channels.SPEECH_TTL_SECONDS)
        self.assertGreater(identity['ttl_seconds'], 0)
        self.assertLess(identity['ttl_seconds'], 3600)


class EventWebhookTests(OwnerFixture):
    SECRET = 'olay-imza-anahtari-uzun'

    def setUp(self):
        super().setUp()
        config = {'enabled': True, 'sources': {'github': {'secret': self.SECRET}}}
        p = patch.object(publish_services, 'configuration', return_value=config); p.start(); self.addCleanup(p.stop)
        event_webhooks._SEEN.clear(); self.addCleanup(event_webhooks._SEEN.clear)

    def sign(self, raw, timestamp):
        return 'sha256=' + hmac.new(self.SECRET.encode(), timestamp.encode() + b'.' + raw, hashlib.sha256).hexdigest()

    def headers(self, raw, timestamp=None, signature=None):
        timestamp = str(int(time.time())) if timestamp is None else timestamp
        return {'X-Jarvis-Timestamp': timestamp, 'X-Jarvis-Signature': signature or self.sign(raw, timestamp)}

    def test_signed_event_reaches_fanout_and_goalstate(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), webhook_server.Handler)
        server.allowed_owners = {'alice'}; server.event_notify = Mock()
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            raw = json.dumps({'action': 'opened', 'text': 'Yeni PR açıldı'}).encode()
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            headers = self.headers(raw)
            connection.request('POST', '/event/alice/github', raw, headers)
            response = connection.getresponse(); self.assertEqual(response.status, 200); response.read(); connection.close()
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            connection.request('POST', '/event/alice/github', raw, headers)
            response = connection.getresponse(); self.assertEqual(response.status, 403); response.read(); connection.close()
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            connection.request('POST', '/event/alice/github', raw, self.headers(raw, signature='sha256=' + '0' * 64))
            response = connection.getresponse(); self.assertEqual(response.status, 403); response.read(); connection.close()
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            connection.request('POST', '/event/alice/unknown', raw, self.headers(raw))
            response = connection.getresponse(); self.assertEqual(response.status, 403); response.read(); connection.close()
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=2)
        server.event_notify.assert_called_once()
        event = server.event_notify.call_args.args[1]
        self.assertEqual(event['source'], 'webhook:github')
        self.assertEqual(event['payload']['action'], 'opened')
        path = Path(runtime_subscription.rows('alice')[0]['goal_state_path'])
        self.assertEqual(goal_state_store.load(path)['evidence'][0]['payload']['action'], 'opened')

    def test_body_must_be_one_json_object(self):
        raw = b'[1,2]'
        with self.assertRaises(ValueError):
            event_webhooks.ingest('alice', 'github', raw, self.sign(raw, '1000'), '1000', now=1000)

    def test_verified_signature_is_rejected_after_process_restart(self):
        raw = b'{"a":1}'
        signature = self.sign(raw, '1000')
        self.assertEqual(event_webhooks.ingest('alice', 'github', raw, signature, '1000', now=1100), {'a': 1})
        # Simulate a fresh webhook process: RAM cache is gone, durable replay record remains.
        event_webhooks._SEEN.clear()
        with self.assertRaises(PermissionError):
            event_webhooks.ingest('alice', 'github', raw, signature, '1000', now=1101)

    def test_timestamp_is_signed_required_and_fresh(self):
        raw = b'{"a":1}'
        self.assertEqual(event_webhooks.ingest('alice', 'github', raw, self.sign(raw, '1000'), '1000', now=1100), {'a': 1})
        with self.assertRaises(PermissionError):   # missing timestamp
            event_webhooks.ingest('alice', 'github', raw, self.sign(raw, '1000'), '', now=1000)
        with self.assertRaises(PermissionError):   # too old
            event_webhooks.ingest('alice', 'github', raw, self.sign(raw, '1000'), '1000', now=1000 + event_webhooks.MAX_SKEW + 1)
        with self.assertRaises(PermissionError):   # timestamp swapped under an old signature
            event_webhooks.ingest('alice', 'github', raw, self.sign(raw, '1000'), '1001', now=1001)
        with self.assertRaises(PermissionError):   # same signed request again
            event_webhooks.ingest('alice', 'github', raw, self.sign(raw, '1000'), '1000', now=1101)


class AdvisoryTests(unittest.TestCase):
    def test_schema_mismatch_never_shows_raw_json(self):
        raw = '{"options":[{"name":"A","pros":[],"cons":[]}],"recommendation":{"option":"A","rationale":"Hız önemli"}}'
        with brain_entry.bind(entry('Hangisi daha iyi?', mode='decision')):
            text = advisory_router.finalize('Hangisi daha iyi?', raw, settings={})
        self.assertNotIn('{', text); self.assertIn('Hız önemli', text)

    def test_prose_suggestion_line_is_rendered_or_dropped_by_setting(self):
        raw = 'Plan uygun görünüyor.\nÖneri (risk): Önce yedek al.'
        with brain_entry.bind(entry('planım hazır')):
            self.assertEqual(advisory_router.finalize('planım hazır', raw, settings={}),
                             'Plan uygun görünüyor.\n\nBurada dikkat et: Önce yedek al.')
            self.assertEqual(advisory_router.finalize('planım hazır', raw, settings={'proactive_suggestions': False}),
                             'Plan uygun görünüyor.')

if __name__ == '__main__':
    unittest.main()
