"""Öğretilmiş kuralların kapsam sözleşmesi."""
import unittest

from modules import learning


class LearnedRuleScopeTests(unittest.TestCase):
    def test_rule_scope_needs_explicit_scope_phrase(self):
        cases = {
            'Haber araştırırken gerçek kaynağı doğrula.': 'research',
            'Excel görevlerinde hücredeki sonucu doğrula.': 'pc',
            'Mail gönderirken alıcıyı iki kez kontrol et.': 'communication',
            'Kod konusunda önce testi yaz.': 'project',
            'Sesli cevapta kısa konuş': 'global',
            'Cevaplarında kaynak göster': 'global',
            'Jarvis, bana otomatik haklısın deme': 'global',
        }
        for rule, scope in cases.items():
            with self.subTest(rule=rule):
                self.assertEqual(learning.rule_scope(rule), scope)


if __name__ == '__main__':
    unittest.main()
