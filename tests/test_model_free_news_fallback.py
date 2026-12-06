import unittest
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from modules import model_free_news, specialist_orchestrator, task_results


class ModelFreeNewsFallbackTests(unittest.TestCase):
    def test_literal_news_selection_is_relevant_and_exact(self):
        article={
            'url':'https://news.example.org/a',
            'title':'İstanbul gündemi',
            'published':'2026-10-17',
            'text':'İstanbul gündemi İstanbul genelinde sabah saatlerinde yoğun yağış etkili oldu. Bazı vapur seferlerinde gecikmeler yaşandı. Ankara için ayrı bir açıklama yapıldı.'
        }
        quotes=model_free_news.quotes(article,'istanbul güncel haberler nelerdir')
        self.assertTrue(quotes)
        self.assertTrue(any('İstanbul' in q for q in quotes))
        normalized=' '.join(article['text'].split())
        self.assertTrue(all(' '.join(q.split()) in normalized for q in quotes))

    def test_breaking_news_phrase_does_not_create_a_false_topic(self):
        article = {'title': 'Kampüste etkinlik', 'text': 'Üniversite kampüsünde öğrenciler için kültür etkinliği düzenlendi ve katılımcılar çalışmalarını sundu.'}
        for request in ('son dakika haberleri', 'Son dakika haberleri!', 'son dakika haberler'):
            with self.subTest(request=request):
                self.assertEqual(model_free_news.terms(request), [])
                self.assertEqual(model_free_news.quotes(article, request), [article['text']])

    def test_breaking_news_keeps_the_requested_topic_and_rejects_unrelated_text(self):
        request = 'son dakika yapay zeka haberleri'
        self.assertEqual(model_free_news.terms(request), ['yapay', 'zeka'])
        with self.assertRaises(ValueError):
            model_free_news.quotes({'title': 'Kampüs', 'text': 'Üniversite kampüsünde öğrenciler için kültür etkinliği düzenlendi ve katılımcılar çalışmalarını sundu.'}, request)
        article = {'title': 'Teknoloji', 'text': 'Yapay zeka araştırmacıları yeni bir çalışma yayımladı ve sonuçları bilim dünyasıyla paylaştı.'}
        self.assertEqual(model_free_news.quotes(article, request), [article['text']])

    def test_minute_is_still_a_topic_outside_the_breaking_news_phrase(self):
        self.assertIn('dakika', model_free_news.terms('dakika başına üretim'))
        with self.assertRaises(ValueError):
            model_free_news.quotes({'title': 'Kampüs', 'text': 'Üniversite kampüsünde öğrenciler için kültür etkinliği düzenlendi ve katılımcılar çalışmalarını sundu.'}, 'dakika başına üretim')

    def test_news_step_uses_common_worker_with_no_model(self):
        from modules import task_worker_adapter
        runtime=SimpleNamespace(profile=SimpleNamespace(slug='hamdi'))
        request='istanbul güncel haberler nelerdir'
        job={'owner':'hamdi','request':request,'outputs':{}}
        url='https://news.example.org/a'
        step={'tool':'research','input':{'url':url,'question':'son durum'},'depends':[]}
        article={'url':url,'title':'İstanbul gündemi',
                 'published':datetime.now(timezone(timedelta(hours=3))).date().isoformat(),
                 'text':'İstanbul genelinde yeni ulaşım düzenlemesi kamuoyuna açıklandı. Yetkililer düzenlemenin ayrıntılarını vatandaşlarla paylaştı.'}
        with patch('modules.privacy.blocked',return_value=None), \
             patch('modules.public_sources.fetch',return_value={}) as fetch, \
             patch('modules.research_evidence.article',return_value=article), \
             patch('modules.model_wait.ask',side_effect=AssertionError('Unexpected model')), \
             patch.object(task_worker_adapter,'worker',wraps=task_worker_adapter.worker) as worker:
            result=specialist_orchestrator.execute_step(runtime,job,step,{'task_id':'read','request':request,'source_only':False})
        worker.assert_called_once()
        fetch.assert_called_once_with(url)
        self.assertTrue(task_results.verify(result,owner='hamdi'))
        self.assertEqual(result['news_article'],article)

if __name__=='__main__':
    unittest.main()

