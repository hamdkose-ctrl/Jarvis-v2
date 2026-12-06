"""Variation regressions: real journal/file flows; external transport/model boundaries are mocked."""
from datetime import datetime,timezone,timedelta
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import copy
import unittest
from unittest.mock import patch,Mock
from modules import goal_executor as goals, goal_tools, publisher_news, brain_delegate, specialist_orchestrator
import test_goal_executor as fixture

REQUEST='Son 7 gündeki Türkiye yapay zekâ gelişmelerini araştır ve raporu dosyaya kaydet'

class RecoveryVariations(unittest.TestCase):
    def case(self):
        case=fixture.GoalTests();case.setUp();self.addCleanup(case.doCleanups);return case

    def test_public_question_inflections_and_private_scope(self):
        for q in ['Başka kaynakları paylaşır mısın?','Hangi kurumun duyurularını tarayayım?',
                  'Hangi ek kaynak incelensin?','Hangi üniversitenin haberlerini tarayayım?','Akademik yayınların adreslerini belirt.','Bir URL verir misin?']:
            with self.subTest(q=q):self.assertTrue(goals._self_resolvable_question(q,REQUEST))
        for q in ['Bu kaynağa giriş izni verir misin?','Hangi kuruma göndereyim?',
                  'Hangi kişinin hesabını kullanayım?','Hangi dosyayı okuyayım?','Özel kaynağının URL adresi nedir?','Hangi dosyalardaki kaynakları kullanayım?','API anahtarını ver.']:
            with self.subTest(q=q):self.assertFalse(goals._self_resolvable_question(q,REQUEST))
        self.assertFalse(goals._self_resolvable_question('Hangi ek kurum incelensin?',REQUEST+' https://example.org/story'))

    def test_catalog_requires_executed_exact_index_and_receipt(self):
        from modules import news_pipeline
        self.assertFalse(hasattr(publisher_news,'catalog_attempted'))
        self.assertFalse(hasattr(publisher_news,'catalog_keys'))
        self.assertFalse(news_pipeline.enough_evidence([{'news_article':{'url':'https://a.example/one'}},
                                                      {'news_article':{'url':'https://a.example/two'}}],REQUEST))
        self.assertTrue(news_pipeline.enough_evidence([{'news_article':{'url':'https://a.example/one'}},
                                                     {'news_article':{'url':'https://b.example/two'}}],REQUEST))

    def test_final_catalog_gate_is_explicit_and_not_latest_job_dependent(self):
        from modules import news_pipeline
        self.assertFalse(hasattr(publisher_news,'require_catalog'))
        with patch.object(goals,'latest',side_effect=AssertionError('No hidden journal lookup')):
            self.assertTrue(news_pipeline.enough_evidence([{'news_article':{'url':'https://a.example/story'}}],
                            'Sadece https://a.example/story haberini araştır'))

    def test_durable_specialist_selection_uses_existing_execution_and_identity(self):
        case=self.case();case.responses(case.plan('Notu kaydet'),
              {**case.tool('action',{'action':'note_add','params':{'text':'Deneme'}}),'specialist':'operations'},case.done('s1'))
        bridge=SimpleNamespace(note_add=Mock(return_value={'id':1,'text':'Deneme'}))
        original=specialist_orchestrator.execute_step
        with patch.object(goal_tools.app_actions,'_owned',return_value=nullcontext(bridge)),patch.object(specialist_orchestrator,'execute_step',wraps=original) as execute:
            goals.run(case.runtime,'Bir not kaydet: Deneme')
        job=goals.latest('alice');self.assertEqual(job['state'],'done')
        self.assertEqual(job['steps'][0]['specialist']['id'],'operations')
        self.assertEqual(execute.call_args.args[1]['id'],job['id'])
        self.assertEqual(execute.call_args.args[3]['job_id'],job['id'])
        bridge.note_add.assert_called_once();self.assertEqual(case.ask.call_count,3)
        self.assertTrue(goals._context(job)['specialists'])
        for call in case.ask.call_args_list:
            self.assertNotIn('Uzman ekipleri',call.kwargs['system'])
            self.assertIn('specialists',call.args[0])

    def test_incompatible_specialist_cannot_execute_or_grant_permissions(self):
        self.case()
        with self.assertRaises(ValueError):brain_delegate.assign('alice','publish','mail gönder','development')
        with self.assertRaises(PermissionError):
            specialist_orchestrator.execute_step(SimpleNamespace(profile=SimpleNamespace(slug='bob')),{'owner':'alice'},{},{})

