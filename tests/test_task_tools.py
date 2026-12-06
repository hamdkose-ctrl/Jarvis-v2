import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from modules import task_tools as tools, task_agents as agents, browser_agent, task_worker_adapter, task_workers


class ToolContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for module, name in ((agents, 'tasks'), (browser_agent, 'browser')):
            p = patch.object(module, 'STORE', Path(self.tmp.name) / name)
            p.start()
            self.addCleanup(p.stop)

    def test_invalid_inputs_do_not_call_worker(self):
        cases = [('research', {}), ('research', {'url': 'file:///secret'}),
                 ('browser', {'url': 'https://example.com', 'instruction': False, 'mode': 'readonly'}),
                 ('browser', {'url': 'https://example.com', 'instruction': 'oku'}),
                 ('writer', {'instruction': 'write', 'filename': '../secret.md'}),

                 ('verify', {'approval': True})]
        with patch.object(task_workers, 'run') as work:
            for kind, data in cases:
                with self.subTest(kind=kind, data=data), self.assertRaises(ValueError):
                    task_worker_adapter.worker('alice', {'agent': kind, 'input': data}, {})
            work.assert_not_called()

    def test_invalid_plan_rejected_before_any_worker_or_record(self):
        cases = [ {'agent': []}, {'agent': 'verify', 'id': []},
                  {'agent': 'verify', 'depends': [[]]},
                  {'agent': 'verify', 'depends': ['a', 'a']},
                  {'agent': 'writer', 'input': {'instruction': 7}},
                  {'agent': 'browser', 'input': {'url': 'https://u:p@example.com',
                                                 'instruction': 'oku', 'mode': 'readonly'}} ]
        with patch.object(task_worker_adapter, 'worker') as work:
            for extra in cases:
                tasks = [{'id': 'a', 'agent': 'verify'}, {'id': 'b', 'agent': 'verify', **extra}]
                with self.subTest(extra=extra), self.assertRaises(ValueError):
                    agents.execute('alice', tasks)
            work.assert_not_called()
        self.assertFalse(list(agents.STORE.glob('**/*.json')))

    def test_contract_saved_before_effect_and_cannot_be_spoofed(self):
        # publish is the remaining legacy non-replay-safe kind: interactive
        # browser and desktop work are canonical Scheduler goals since Karar 2 Aşama C.
        task = {'id': 'a', 'agent': 'publish',
                'input': {'service': 'gmail', 'destination': 'a@example.com', 'subject': 'x', 'text': 'x'},
                'execution': {'owner': 'bob', 'risk': 'read', 'replay_safe': True}}
        def effect(owner, step, deps):
            record = agents.recent(owner)['tasks'][0]['execution']
            self.assertEqual(record['owner'], 'alice')
            self.assertEqual(record['risk'], 'external_publish')
            self.assertFalse(record['replay_safe'])
            self.assertEqual(record['attempt'], 1)
            self.assertEqual(record['outcome'], 'pending')
            raise RuntimeError('Timeout after external effect')
        with patch.object(task_worker_adapter, 'worker', side_effect=effect):
            job = agents.execute('alice', [task])
        self.assertEqual(job['tasks'][0]['execution']['outcome'], 'effect_unknown')
        self.assertEqual(task['execution']['owner'], 'bob')

    def test_read_failure_is_recorded_without_success(self):
        with patch.object(task_worker_adapter, 'worker', side_effect=RuntimeError('offline')):
            job = agents.execute('alice', [{'id':'a','agent':'research'}])
        self.assertEqual(job['tasks'][0]['execution']['outcome'], 'failed')
        self.assertNotEqual(job['state'], 'done')


if __name__ == '__main__': unittest.main()
