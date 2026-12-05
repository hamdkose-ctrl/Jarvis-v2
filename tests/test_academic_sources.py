"""Academic worker source ordering and deduplication."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from modules import task_workers

ROW = {'provider': 'crossref', 'title': 'Ortodontide Yapay Zeka Kullanımı',
       'url': 'https://doi.org/10.70269/x', 'published': '2026-06',
       'snippet': 'Ortodontide yapay zeka uygulamaları.'}


class AcademicSourceTests(unittest.TestCase):
    def test_turkish_rows_come_first_in_one_place(self):
        """Arama kuralı tek tanım: Türkçe kaynak önce, arXiv sonra, tekrar yok."""
        turkce = [dict(ROW, url='https://doi.org/10.1/tr')]
        arxiv = [dict(ROW, provider='arxiv', url='https://arxiv.org/abs/1'),
                 dict(ROW, provider='arxiv', url='https://doi.org/10.1/tr')]
        with patch('modules.research_providers.search_turkish', return_value=turkce), \
             patch('modules.research_providers.search_academic', return_value=arxiv):
            rows = task_workers.search_academic_rows('yapay zeka')
        self.assertEqual([row['url'] for row in rows],
                         ['https://doi.org/10.1/tr', 'https://arxiv.org/abs/1'])
