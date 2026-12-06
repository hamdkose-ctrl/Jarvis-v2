"""BRAIN-07: remaining historical non-scheduled task journal CAS.

Real SQLite and filesystem persistence; no provider calls or external effects.
"""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import task_worker_adapter
from modules import llm, requests_state, service_store, task_agents, task_queue


class DurableQueuedWorkerFenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        for module, attr, value in (
            (task_agents, 'STORE', base / 'jobs'),
            (service_store, 'ROOT', base / 'sqlite'),
        ):
            p = patch.object(module, attr, value)
            p.start()
            self.addCleanup(p.stop)
        token = llm._key_context.set('alice')
        self.addCleanup(llm._key_context.reset, token)

    def saved(self):
        return {'id': 'a' * 12, 'state': 'running', 'tasks': [], 'outputs': {}}

    def test_stale_snapshot_cannot_overwrite_newer_job_across_independent_loads(self):
        root = task_agents._root('alice')
        job = self.saved()
        task_agents._save(root, job)
        first = task_agents._load('alice', job['id'])
        second = task_agents._load('alice', job['id'])
        second['state'] = 'cancelled'
        task_agents._save(root, second)
        first['state'] = 'done'
        with self.assertRaisesRegex(ValueError, 'başka yürütmede'):
            task_agents._save(root, first)
        self.assertEqual(task_agents._load('alice', job['id'])['state'], 'cancelled')

    def test_external_cancel_keeps_original_cancel_exception_not_stale_write(self):
        import threading
        started = threading.Event()
        release = threading.Event()
        result = []
        active_id = []
        def work(owner, task, deps):
            active_id.append(task['execution']['job_id'])
            started.set()
            release.wait(8)
            return {'state':'done','text':'late'}
        def worker_thread():
            try:
                task_agents.execute('alice', [{'id':'a','agent':'research'}])
            except requests_state.Cancelled:
                result.append('cancelled')
        with patch.object(task_worker_adapter, 'worker', side_effect=work):
            thread = threading.Thread(target=worker_thread)
            thread.start()
            self.assertTrue(started.wait(5))
            job = task_agents.cancel_job('alice', active_id[0])
            release.set()
            thread.join(10)
            self.assertFalse(thread.is_alive())
        self.assertEqual(result, ['cancelled'])
        self.assertEqual(task_agents._load('alice', job['id'])['state'], 'cancelled')

if __name__ == '__main__':
    unittest.main()
