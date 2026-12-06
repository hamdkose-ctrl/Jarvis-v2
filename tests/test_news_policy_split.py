"""Haber tamamlanma/kurtarma politikası news_policy'de durur; goal_executor yalnız aynı adlı sarmalayıcıyı çağırır.

Taşıma davranış değiştirmemeli: iki giriş noktası aynı sonucu vermeli. Model ve ağ yoktur.
"""
import unittest
from unittest.mock import patch

from modules import goal_executor as goals, news_policy


def discovery_only_job(request):
    return {'request': request, 'state': 'running', 'goals': [], 'partial_report': None,
            'steps': [{'id': 's1', 'tool': 'data', 'input': {'operation': 'headlines'}, 'depends': []}],
            'outputs': {'s1': {'state': 'done', 'text': 'başlık listesi'}}}


class NewsPolicySplitTests(unittest.TestCase):
    GOAL = {'text': 'Haberleri araştır ve rapor yaz'}

    def test_headline_list_alone_never_completes_news_research(self):
        job = discovery_only_job('Son yapay zekâ haberlerini araştır ve rapor dosyası oluştur')
        with self.assertRaises(ValueError) as direct:
            news_policy.check_completion(job, self.GOAL, ['s1'])
        with self.assertRaises(ValueError) as wrapped:
            goals._check_news_completion(job, self.GOAL, ['s1'])
        self.assertEqual(str(direct.exception), str(wrapped.exception))
        self.assertIn('tekil haber gövdesi', str(direct.exception))

    def test_non_news_request_is_not_checked(self):
        job = discovery_only_job('Masaüstündeki dosyayı Word yap')
        self.assertIsNone(news_policy.check_completion(job, self.GOAL, ['s1']))
        self.assertIsNone(goals._check_news_completion(job, self.GOAL, ['s1']))

if __name__ == '__main__':
    unittest.main()
