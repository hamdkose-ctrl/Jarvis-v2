"""Academic results use the common worker and never create unplanned work."""
import unittest
from unittest.mock import patch

from modules import goal_executor as goals, llm
import test_goal_executor as fixture

ACADEMIC = 'Kuantum bilgisayarlar üzerine güncel akademik makaleleri listele'

ROWS = [
    {'provider': 'arxiv', 'title': 'Quantum metainterfaces', 'url': 'https://arxiv.org/abs/2604.08195v1',
     'published': '2026-11-20', 'snippet': 'We study normal contact of metainterfaces.'},
    {'provider': 'arxiv', 'title': 'Ikinci makale', 'url': 'https://arxiv.org/abs/2604.00002v1',
     'published': '2026-11-18', 'snippet': 'Second abstract.'},
]


def listing_output():
    """Verified listing fixture for historical result presentation tests."""
    from modules import task_results
    from modules.task_workers import academic_listing
    return task_results.seal('research', dict(academic_listing(
        [dict(row) for row in ROWS], ACADEMIC), owner='alice'))


class ModelFreeAcademicDeliveryTests(unittest.TestCase):
    def case(self):
        case = fixture.GoalTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        return case

    def test_planning_failure_never_launches_an_academic_worker(self):
        case = self.case()
        case.responses(llm.LocalModelError('Ollama kapalı'))
        with patch('modules.llm.quota_wait_seconds', return_value=0), \
             patch('modules.specialist_orchestrator.execute_step') as worker, \
             patch('modules.task_workers.search_academic_rows') as search:
            reply = goals.run(case.runtime, ACADEMIC)
        worker.assert_not_called()
        search.assert_not_called()
        job = goals.latest('alice')
        self.assertEqual(job['state'], 'paused', reply)
        self.assertEqual(job['steps'], [])
        self.assertEqual(job['outputs'], {})
        self.assertNotIn('Quantum metainterfaces', reply)

    def test_listing_does_not_complete_other_requested_goals(self):
        case = self.case()
        case.responses(case.plan('Akademik yayınları listele', 'Rapor dosyası oluştur'),
                       case.tool('research', {'query': ACADEMIC}),
                       case.done('s1'), RuntimeError('HTTP 429'))
        with patch('modules.llm.quota_wait_seconds', return_value=0), \
             patch('modules.specialist_orchestrator.execute_step',
                   return_value=listing_output()) as worker:
            reply = goals.run(case.runtime, ACADEMIC + ' ve raporu dosyaya kaydet')
        worker.assert_called_once()
        job = goals.latest('alice')
        self.assertEqual(job['state'], 'paused', reply)
        self.assertEqual([goal['state'] for goal in job['goals']], ['done', 'pending'])
        self.assertEqual(job['goals'][1]['evidence'], [])
        self.assertFalse(any(output.get('file') for output in job['outputs'].values()))


if __name__ == '__main__':
    unittest.main()
