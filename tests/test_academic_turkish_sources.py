"""Türkçe akademik kaynak: Crossref/DergiPark (kullanıcı isteği, 22 Kasım 2026).

Kullanıcı üç adres verdi: dergipark.org.tr, scholar.google.com, akademist.net. Ölçüm:
* DergiPark araması **bot doğrulamasına** düşüyor (arama doğrulama sayfası döndü),
* Google Akademik otomatik erişimi yasaklıyor (doğrulama sayfası),
* Akademist'in arama akışı yalnız statik sayfa döndürüyor.

DergiPark makalelerinin DOI'si Crossref'te olduğu için Türkçe kaynak **Crossref açık
API'sinden** gelir: anahtarsız, bot koruması yok, DOI bağlantısı doğrulanabilir.
Bot korumalı siteler kazınmaz; bu testler o sitelere istek atılmadığını da kilitler.
"""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import research_providers as rp

ROOT = Path(__file__).resolve().parents[1]

CROSSREF = {'status': 'ok', 'message': {'items': [
    {'title': ['Yapay Zeka Destekli Eğitim Araçları'],
     'DOI': '10.1234/dergipark.2026.1', 'language': 'tr',
     'abstract': '<jats:p>Bu çalışma yapay zeka araçlarının eğitimde kullanımını inceler.</jats:p>',
     'issued': {'date-parts': [[2026, 5, 3]]},
     'container-title': ['Eğitim Teknolojisi Dergisi']},
    {'title': ['Deep Learning for Weather'], 'DOI': '10.1234/en.2025.2', 'language': 'en',
     'abstract': 'A study about deep learning and weather forecasting.',
     'issued': {'date-parts': [[2025]]}, 'container-title': ['Journal of Weather']},
    {'title': ['Yapay Zeka ve Hukuk'], 'DOI': '10.1234/dergipark.2025.3',
     'abstract': 'Yapay zeka sistemlerinin hukuki sorumluluğu tartışılmaktadır.',
     'issued': {'date-parts': [[2025, 11]]},
     'container-title': ['Hukuk ve Teknoloji']},
]}}


def fetched(payload, url='https://api.crossref.org/works'):
    return {'body': json.dumps(payload).encode(), 'url': url}


class TurkishSearchTests(unittest.TestCase):
    def search(self, payload, query='yapay zeka', limit=5):
        with patch.object(rp.public_sources, 'fetch', return_value=fetched(payload)):
            return rp.search_turkish(query, limit=limit)

    def test_turkish_articles_come_back_with_doi_links(self):
        rows = self.search(CROSSREF)
        self.assertEqual(len(rows), 2)                       # İngilizce kayıt elendi
        self.assertEqual(rows[0]['title'], 'Yapay Zeka Destekli Eğitim Araçları')
        self.assertEqual(rows[0]['url'], 'https://doi.org/10.1234/dergipark.2026.1')
        self.assertEqual(rows[0]['provider'], 'crossref')
        self.assertEqual(rows[0]['published'], '2026-05-03')
        self.assertEqual(rows[0]['journal'], 'Eğitim Teknolojisi Dergisi')
        self.assertNotIn('<jats:p>', rows[0]['snippet'])      # HTML etiketi temizlenir
        self.assertEqual(rows[0]['language'], 'tr')

    def test_off_topic_records_are_dropped(self):
        payload = {'status': 'ok', 'message': {'items': [
            {'title': ['Tamamen Alakasız Bir Başlık'], 'DOI': '10.1234/x.1',
             'abstract': 'Konuyla ilgisi olmayan bir metin.'}]}}
        self.assertEqual(self.search(payload), [])

    def test_bad_answers_degrade_to_empty_list(self):
        for payload in ({'status': 'failed', 'message': []},
                        {'status': 'ok', 'message': {'items': 'bozuk'}},
                        {'status': 'ok'}):
            self.assertEqual(self.search(payload), [], payload)
        with patch.object(rp.public_sources, 'fetch', side_effect=ValueError('HTTP 429')):
            self.assertEqual(rp.search_turkish('yapay zeka'), [])
        with patch.object(rp.public_sources, 'fetch',
                          return_value={'body': b'<html>', 'url': 'https://api.crossref.org/works'}):
            self.assertEqual(rp.search_turkish('yapay zeka'), [])

    def test_invalid_doi_is_skipped(self):
        payload = {'status': 'ok', 'message': {'items': [
            {'title': ['Yapay Zeka Notları'], 'DOI': 'kötü-doi'}]}}
        self.assertEqual(self.search(payload), [])

    def test_bot_protected_sites_are_never_fetched(self):
        """DergiPark/Google Akademik kazınmaz; kaynak Crossref üzerinden gelir."""
        source = ROOT.joinpath('modules/research_providers.py').read_text(encoding='utf-8')
        for forbidden in ('dergipark.org.tr/tr/search', 'scholar.google', 'akademist.net'):
            self.assertNotIn(forbidden, source, forbidden)
        self.assertIn('api.crossref.org/works', source)


class MixedListingTests(unittest.TestCase):
    def test_turkish_rows_stay_turkish_and_arxiv_rows_are_translated(self):
        from modules.task_workers import academic_listing
        rows = [
            {'provider': 'crossref', 'title': 'Yapay Zeka ve Hukuk', 'url': 'https://doi.org/10.1/x',
             'published': '2025-11', 'snippet': 'Hukuki sorumluluk tartışılıyor.',
             'journal': 'Hukuk ve Teknoloji'},
            {'provider': 'arxiv', 'title': 'Attention Is All You Need',
             'url': 'https://arxiv.org/abs/1', 'published': '2017-06-12',
             'snippet': 'We propose the Transformer.'},
        ]
        answer = '{"items":[{"no":1,"baslik":"Dikkat Yeterli","ozet":"Transformer öneriliyor."}]}'
        with patch('modules.llm.ask', return_value=answer) as ask:
            out = academic_listing(rows, 'yapay zeka makaleleri', translate=True)
        self.assertEqual(ask.call_count, 1)                   # yalnız İngilizce kayıt çevrilir
        self.assertIn('Yapay Zeka ve Hukuk', out['text'])      # Türkçe kayıt aynen
        self.assertIn('Özet: Hukuki sorumluluk', out['text'])
        self.assertIn('Dikkat Yeterli', out['text'])           # arXiv çevrildi
        self.assertIn('https://arxiv.org/abs/1', out['text'])  # bağlantı kayıttan
        self.assertIn('· arXiv', out['text'])

    def test_all_turkish_rows_need_no_model_call(self):
        from modules.task_workers import academic_listing
        rows = [{'provider': 'crossref', 'title': 'Yapay Zeka', 'url': 'https://doi.org/10.1/y',
                 'published': '2026', 'snippet': 'Özet metni burada.'}]
        with patch('modules.llm.ask', side_effect=AssertionError('model çağrılmamalı')):
            out = academic_listing(rows, 'yapay zeka makaleleri', translate=True)
        self.assertIn('Yapay Zeka', out['text'])
        self.assertNotIn('arXiv', out['text'])


if __name__ == '__main__':
    unittest.main()


class RelevanceAndFormatTests(unittest.TestCase):
    """Kullanıcı (22 Kasım 2026): "çıktıları bir düzene sokup verse, konudan çok saçma yazılar var"."""

    def rows(self, items, limit=3):
        payload = {'status': 'ok', 'message': {'items': items}}
        with patch.object(rp.public_sources, 'fetch',
                          return_value={'body': json.dumps(payload).encode(),
                                        'url': 'https://api.crossref.org/works'}):
            return rp.search_turkish('yapay zeka', limit=limit)

    def test_table_of_contents_and_foreword_records_are_dropped(self):
        rows = self.rows([
            {'title': ['Mutfakta Yapay Zeka'], 'DOI': '10.1/toc', 'issued': {'date-parts': [[2025]]},
             'abstract': 'İÇİNDEKİLER 1. Endüstriyel Mutfak Nedir? 2. YZ ve Mutfak'},
            {'title': ['Yapay Zeka ve Eğitim'], 'DOI': '10.1/ok', 'issued': {'date-parts': [[2026]]},
             'abstract': 'Bu çalışma yapay zeka araçlarının eğitimde kullanımını inceler.'},
        ])
        self.assertEqual([row['title'] for row in rows], ['Yapay Zeka ve Eğitim'])
        for head in ('ÖNSÖZ Bu kitap', 'CONTENTS Chapter 1', 'KISALTMALAR ABD', 'SUNUŞ Merhaba'):
            self.assertEqual(self.rows([{'title': ['Yapay Zeka Notları'], 'DOI': '10.1/x',
                                        'abstract': head + ' yapay zeka'}]), [], head)

    def test_title_matches_come_before_abstract_only_matches(self):
        rows = self.rows([
            {'title': ['Sağlıkta Dijital Dönüşüm'], 'DOI': '10.1/a',
             'abstract': 'Yapay zeka ve sağlık verisi üzerine bir inceleme.'},
            {'title': ['Yapay Zeka ile Teşhis'], 'DOI': '10.1/b',
             'abstract': 'Teşhis süreçlerinde kullanım.'},
        ])
        self.assertEqual(rows[0]['title'], 'Yapay Zeka ile Teşhis')

    def test_listing_uses_the_plain_block_layout(self):
        from modules.task_workers import academic_listing
        rows = [
            {'provider': 'crossref', 'title': 'Yapay Zeka ve Hukuk', 'url': 'https://doi.org/10.1/x',
             'published': '2025-11', 'snippet': 'Hukuki sorumluluk tartışılıyor.',
             'journal': 'Hukuk ve Teknoloji'},
            {'provider': 'arxiv', 'title': 'Attention Is All You Need', 'url': 'https://arxiv.org/abs/1',
             'published': '2017-06-12', 'snippet': 'We propose the Transformer.'},
        ]
        answer = '{"items":[{"no":1,"baslik":"Dikkat Yeterli","ozet":"Transformer öneriliyor."}]}'
        with patch('modules.llm.ask', return_value=answer):
            text = academic_listing(rows, 'yapay zeka makaleleri', translate=True)['text']
        # Kullanıcının istediği düzen: numaralı sade blok — başlık, Özet, Kaynak.
        self.assertIn('2 kayıt · Türkçe 1 · arXiv 1', text)
        self.assertIn('**1.** Yapay Zeka ve Hukuk — 2025-11', text)
        self.assertIn('\n\nÖzet: Hukuki sorumluluk tartışılıyor.\n', text)
        self.assertIn('Kaynak: https://doi.org/10.1/x', text)
        self.assertIn('**2.** Dikkat Yeterli — 2017-06-12 · arXiv', text)
        self.assertLess(text.index('**1.** Yapay Zeka ve Hukuk'), text.index('**2.** Dikkat Yeterli'))


class BudgetAndRepeatTests(unittest.TestCase):
    """Canlı kusurlar (22 Kasım 2026): (1) "5 kayıt" yazıp ekranda 3 kayıt görünüyordu
    çünkü yanıt önizlemesi 1200 karakterde kesiyordu; (2) aynı liste her hedef için
    yeniden basılıyordu."""

    def long_rows(self, count=5):
        return [{'provider': 'crossref', 'title': f'Yapay Zeka Çalışması {index} ' + 'Uzun Başlık ' * 8,
                 'url': f'https://doi.org/10.1/{index}', 'published': '2026-01-01',
                 'snippet': 'Bu çalışma yapay zeka konusunu uzun uzun anlatır. ' * 6,
                 'journal': 'Uzun Dergi Adı ' * 4} for index in range(count)]

    def test_listing_fits_the_preview_budget_and_count_matches(self):
        from modules import persona_contract
        from modules.task_workers import academic_listing
        out = academic_listing(self.long_rows(), 'yapay zeka makaleleri')
        self.assertLessEqual(len(out['text']), persona_contract.PREVIEW_CHARS['orta'])
        self.assertNotIn('Metnin devamı', out['text'])
        shown = sum(1 for line in out['text'].splitlines() if line.startswith(tuple(f'**{n}.**' for n in range(1, 10))))
        self.assertGreaterEqual(shown, 2)
        self.assertIn(f'{shown} kayıt', out['text'])
        self.assertIn('kaynak gösterildi', out['text'])       # kırpma sessiz değil

    def test_shared_evidence_is_printed_once(self):
        import test_goal_executor as fixture
        from modules import goal_executor as goals
        case = fixture.GoalTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        from test_model_free_academic import listing_output
        job = {'id': 'abcdefabcdefabcd', 'owner': 'alice', 'request': 'Yapay zeka makaleleri',
               'state': 'done', 'steps': [{'id': 's1', 'tool': 'research', 'state': 'done'}],
               'goals': [{'text': 'araştır', 'state': 'done', 'evidence': ['s1']},
                         {'text': 'doğrula', 'state': 'done', 'evidence': ['s1']},
                         {'text': 'raporla', 'state': 'done', 'evidence': ['s1']}],
               'outputs': {'s1': listing_output()}}
        goals._save(job)
        text = goals.render(job)
        self.assertEqual(text.count('Bulduğum akademik kaynaklar'), 1, text)


class PreviewPassThroughTests(unittest.TestCase):
    """Canlı kusur (22 Kasım 20:1x): liste "4 kayıt" diyordu ama tek kayıt görünüyordu;
    `research_evidence.preview` metni **ilk** "Kaynak:" satırında kesiyordu."""

    def test_listing_preview_keeps_every_record(self):
        from modules import research_evidence
        text = ('Bulduğum akademik kaynaklar (2 kayıt · Türkçe 2):\n'
                '1) Birinci Makale — 2026-01-01\n\nÖzet: Birinci özet.\n'
                'Kaynak: https://doi.org/10.1/a\n\n'
                '2) İkinci Makale — 2025-02-02\n\nÖzet: İkinci özet.\n'
                'Kaynak: https://doi.org/10.1/b')
        out = research_evidence.preview({'academic_listing': True, 'text': text,
                                         'source': 'https://doi.org/10.1/a', 'state': 'done'})
        self.assertIn('1) Birinci Makale', out)  # preview metni olduğu gibi
        self.assertIn('2) İkinci Makale', out)          # ikinci kayıt kaybolmaz
        self.assertIn('https://doi.org/10.1/b', out)

    def test_long_listing_preview_is_capped_not_cut_mid_word(self):
        from modules import research_evidence
        text = 'Bulduğum akademik kaynaklar (1 kayıt · Türkçe 1):\n' + ('kaynak metni ' * 300)
        out = research_evidence.preview({'academic_listing': True, 'text': text})
        self.assertLessEqual(len(out), 1201)
        self.assertTrue(out.endswith('…'))


class FreshnessOrderTests(unittest.TestCase):
    """Kullanıcı "güncel" diyor: aynı isabet sınıfında en yeni kayıt önce gelmeli."""

    def test_newest_titles_come_first_within_the_same_match_class(self):
        payload = {'status': 'ok', 'message': {'items': [
            {'title': ['Yapay Zeka Eski Çalışma'], 'DOI': '10.1/old', 'issued': {'date-parts': [[2019, 3]]}},
            {'title': ['Yapay Zeka Yeni Çalışma'], 'DOI': '10.1/new', 'issued': {'date-parts': [[2026, 9, 12]]}},
            {'title': ['Yapay Zeka Orta Çalışma'], 'DOI': '10.1/mid', 'issued': {'date-parts': [[2023]]}},
        ]}}
        with patch.object(rp.public_sources, 'fetch',
                          return_value={'body': json.dumps(payload).encode(),
                                        'url': 'https://api.crossref.org/works'}):
            rows = rp.search_turkish('yapay zeka', limit=3)
        self.assertEqual([row['title'] for row in rows],
                         ['Yapay Zeka Yeni Çalışma', 'Yapay Zeka Orta Çalışma', 'Yapay Zeka Eski Çalışma'])


class RepeatedGoalLineTests(unittest.TestCase):
    """Canlı (22 Kasım 20:40): liste bir kez yazıldıktan sonra "✓ doğrula / ✓ raporla"
    satırları boş gürültü olarak kalıyordu."""

    def test_goal_lines_with_already_printed_evidence_are_hidden(self):
        import test_goal_executor as fixture
        from test_model_free_academic import listing_output
        from modules import goal_executor as goals
        case = fixture.GoalTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        job = {'id': 'abcdefabcdefabce', 'owner': 'alice', 'request': 'Yapay zeka makaleleri',
               'state': 'done', 'steps': [{'id': 's1', 'tool': 'research', 'state': 'done'}],
               'goals': [{'text': 'güncel makaleleri araştır', 'state': 'done', 'evidence': ['s1']},
                         {'text': 'kaynakları doğrula', 'state': 'done', 'evidence': ['s1']},
                         {'text': 'sonuçları raporla', 'state': 'done', 'evidence': ['s1']}],
               'outputs': {'s1': listing_output()}}
        goals._save(job)
        text = goals.render(job)
        self.assertIn('güncel makaleleri araştır', text)       # ilk hedef başlığı kalır
        self.assertNotIn('kaynakları doğrula', text)           # kanıtı zaten yazıldı
        self.assertNotIn('sonuçları raporla', text)
        self.assertEqual(text.count('Bulduğum akademik kaynaklar'), 1)


class NumberingSurvivesMarkdownTests(unittest.TestCase):
    r"""Canlı kusur (22 Kasım 2026): "numara olsun" dendi, numaralar ekranda görünmedi.

    Sebep arayüzde: `webui/nx.js` markdown'ı `^\s*\d+[.)]\s+` satırını numaralı listeye
    çevirip numarayı yutuyor; liste stili numarasız olduğu için ekranda hiç numara yok.
    Numara artık kalın metin olarak yazılır (`**1.**`), markdown listeye çevirmez.
    """

    def test_numbers_are_bold_text_not_a_markdown_list(self):
        from modules.task_workers import academic_listing
        rows = [{'provider': 'crossref', 'title': 'Yapay Zeka ve Hukuk', 'url': 'https://doi.org/10.1/x',
                 'published': '2025-11', 'snippet': 'Özet.'}]
        text = academic_listing(rows, 'yapay zeka')['text']
        self.assertIn('**1.** Yapay Zeka ve Hukuk — 2025-11', text)
        for line in text.splitlines():
            self.assertIsNone(__import__('re').match(r'\s*\d+[.)]\s+', line),
                              'markdown listesine dönüşen satır: ' + line)

    def test_ui_markdown_turns_plain_numbers_into_a_list(self):
        """Kanıt: eski biçim gerçekten listeye dönüşüyordu (kusurun kaynağı)."""
        import re
        source = (Path(__file__).resolve().parents[1] / 'webui/nx.js').read_text(encoding='utf-8')
        self.assertIn(r"/^\s*\d+[.)]\s+(.*)/", source)
        self.assertTrue(re.match(r"\s*\d+[.)]\s+", '1) Başlık'))


class JarvisReadsTheSourceTests(unittest.TestCase):
    """Kullanıcı (22 Kasım 2026): "kaynağı bi kendine al orada düzenle sonra ver" —
    kendine = Jarvis. Özet, başlıkla yetinmeyip okunan kaynak metnine dayanır."""

    TEMPLATE = {'provider': 'crossref', 'title': 'Ortodontide Yapay Zeka', 'url': 'https://doi.org/10.1/a',
                'published': '2026-06', 'snippet': 'Kısa kayıt özeti.'}

    def test_first_sources_are_read_but_only_a_few(self):
        from modules import task_workers
        rows = [dict(self.TEMPLATE, url=f'https://doi.org/10.1/{index}') for index in range(4)]
        calls = []

        def fake_extract(url):
            calls.append(url)
            return {'url': url, 'text': 'Kaynak metni ' * 60}

        with patch.object(rp, 'extract_source', side_effect=fake_extract):
            read = task_workers._read_source_texts(rows)
        self.assertEqual(read, task_workers._OKUMA_ADEDI)        # ilk N kaynak
        self.assertEqual(len(calls), task_workers._OKUMA_ADEDI)  # fazlası okunmaz (gecikme sınırı)
        self.assertTrue(all(row.get('_kaynak_metni') for row in rows[:task_workers._OKUMA_ADEDI]))

    def test_unreadable_source_falls_back_to_the_record_summary(self):
        from modules import task_workers
        rows = [dict(self.TEMPLATE, url='https://doi.org/10.1/bad')]
        with patch.object(rp, 'extract_source', side_effect=ValueError('HTTP 403')):
            read = task_workers._read_source_texts(rows)
        self.assertEqual(read, 0)
        self.assertNotIn('_kaynak_metni', rows[0])
        out = task_workers.academic_listing(rows, 'yapay zeka')
        self.assertIn('Kısa kayıt özeti.', out['text'])          # kayıt özetiyle devam, tur düşmez

    def test_summary_prompt_uses_the_read_source_text(self):
        from modules.task_workers import academic_listing
        rows = [{'provider': 'crossref', 'title': 'Ortodontide Yapay Zeka', 'url': 'https://doi.org/10.1/a',
                 'published': '2026-06', 'snippet': 'Kısa özet.',
                 '_kaynak_metni': 'OKUNAN KAYNAK METNI: ASPECTS skorlaması ve damar tıkanıklığı.'}]
        answer = '{"items":[{"no":1,"baslik":"Ortodontide Yapay Zeka Uygulamaları","ozet":"Tanı ve tedavi kararlarını iyileştirir."}]}'
        with patch.object(rp, 'extract_source', return_value={'url': 'https://doi.org/10.1/a',
                                                             'text': rows[0]['_kaynak_metni']}), \
             patch('modules.llm.ask', return_value=answer) as ask:
            out = academic_listing(rows, 'yapay zeka', translate=True)
        prompt = ask.call_args.args[0]
        self.assertIn('OKUNAN KAYNAK METNI', prompt)             # özet okunan metne dayanır
        self.assertIn('metnine dayanmalı', prompt)
        self.assertIn('**1.** Ortodontide Yapay Zeka Uygulamaları', out['text'])
        self.assertIn('Özet: Tanı ve tedavi kararlarını iyileştirir.', out['text'])
