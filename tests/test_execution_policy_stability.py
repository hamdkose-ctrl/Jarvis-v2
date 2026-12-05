import unittest
from pathlib import Path
from unittest.mock import patch

from modules import account_tools, diagnose, failure_policy, goal_tools, learning, smart_router


class ServerNotFoundError(Exception):
    pass


class Http429(Exception):
    code = 429


class FakeProfile:
    def __init__(self):
        self.data = {
            'rules': [
                'Beni otomatik onaylama; yanlışsam açıkça söyle.',
                'Haber araştırırken yayın tarihini ve gerçek kaynağı doğrula.',
                'Excel görevlerinde hücredeki sonucu doğrula.',
                'Mail gönderirken alıcıyı iki kez kontrol et.',
            ],
            'facts': [],
            'items': [],
        }


class ExecutionPolicyTests(unittest.TestCase):
    def test_local_results_carry_outcome_contract(self):
        result = goal_tools.local_result('alice', 'system', 'Ses seviyesi: 30')
        self.assertEqual(result['outcome_contract']['id'], 'OUTCOME-PC-SYSTEM-VERIFIED')
        self.assertEqual(result['outcome_contract']['scope'], 'local')
        self.assertTrue(goal_tools.verify(result, 'alice'))

    def test_failure_policy_classifies_core_failures(self):
        dns = ServerNotFoundError('Unable to find the server at www.googleapis.com')
        self.assertEqual(failure_policy.classify(dns), failure_policy.DNS)
        self.assertTrue(failure_policy.network_unavailable(dns))
        self.assertTrue(account_tools._network_unavailable(dns))
        # Hata sınıflandırması gerçek ağın durumuna bağlı olmamalı.
        with patch('modules.ollama_hint.internet_up', return_value=True):
            self.assertIn('DNS', diagnose.explain(dns))
        with patch('modules.ollama_hint.internet_up', return_value=False):
            self.assertEqual(diagnose.explain(dns), 'İnternet bağlantın yok, bağlanınca tekrar dene.')

        quota = Http429('RESOURCE_EXHAUSTED')
        self.assertEqual(failure_policy.classify(quota), failure_policy.RATE_LIMIT)
        self.assertEqual(smart_router.failure_kind(quota), 'quota')
        self.assertEqual(smart_router.cooldown('gemini', quota), 300)
        self.assertEqual(failure_policy.recovery_action(failure_policy.RATE_LIMIT, context='planner'), 'alternate_provider')

        self.assertEqual(failure_policy.classify(PermissionError('izin gerekli')), failure_policy.PERMISSION)
        self.assertEqual(failure_policy.classify(ValueError('Tekil haber kaynağı doğrulanamadı')), failure_policy.SOURCE_INVALID)

    def test_core_requires_a_verified_plan_for_execution(self):
        import test_brain_production_entry as fixtures
        from modules.brain_contracts import RequestKind

        for text in ("Ayarları aç ve Bluetooth'u kapat", "Bu özellik için formal spec oluştur"):
            with self.subTest(action=text):
                semantic, dispatch = fixtures.dispatch_for(text, request_id='rid-mode')
                self.assertIs(semantic.request_kind, RequestKind.CAPABILITY)
                self.assertIsNone(dispatch)

        semantic, dispatch = fixtures.dispatch_for('İstanbul güncel haberler nelerdir', request_id='rid-mode')
        self.assertEqual(semantic.capability_hint, 'research.search')
        self.assertEqual(dispatch['intent'], 'task')

        for text in ('HTTP nedir?', 'Chrome nasıl açılır?'):
            with self.subTest(explanation=text):
                semantic, dispatch = fixtures.dispatch_for(text, request_id='rid-mode')
                self.assertIs(semantic.request_kind, RequestKind.CHAT)
                self.assertEqual(dispatch['intent'], 'chat')

    def test_rules_are_scoped_by_query(self):
        self.assertEqual(learning.rule_scope('Haber araştırırken gerçek kaynağı doğrula.'), 'research')
        self.assertEqual(learning.rule_scope('Excel görevlerinde hücredeki sonucu doğrula.'), 'pc')
        self.assertEqual(learning.rule_scope('Mail gönderirken alıcıyı iki kez kontrol et.'), 'communication')
        self.assertEqual(learning.rule_scope('Beni otomatik onaylama; yanlışsam açıkça söyle.'), 'global')

        profile = FakeProfile()
        research = learning.rules_prompt(profile, 'İstanbul güncel haberlerini araştır')
        self.assertIn('otomatik onaylama', research)
        self.assertIn('yayın tarihini', research)
        self.assertNotIn('Excel görevlerinde', research)
        self.assertNotIn('Mail gönderirken', research)

        pc = learning.rules_prompt(profile, 'Excel’i açıp A1 hücresine Merhaba yaz')
        self.assertIn('otomatik onaylama', pc)
        self.assertIn('Excel görevlerinde', pc)
        self.assertNotIn('yayın tarihini', pc)

        legacy = learning.rules_prompt(profile)
        self.assertIn('yayın tarihini', legacy)
        self.assertIn('Excel görevlerinde', legacy)
        self.assertIn('Mail gönderirken', legacy)

    def test_startup_update_check_is_non_blocking_and_measured(self):
        root = Path(__file__).resolve().parents[1]
        gui = (root / 'gui.py').read_text(encoding='utf-8')
        web = (root / 'web.py').read_text(encoding='utf-8')
        update_call = '\n    _start_update_check()\n'
        self.assertIn('def _start_update_check', gui)
        self.assertIn('threading.Thread(target=_check_updates_background', gui)
        self.assertIn(update_call, gui)
        self.assertLess(gui.index('import web'), gui.index(update_call))
        self.assertIn("startup_metrics.mark('web_imported')", gui)
        self.assertIn("startup_metrics.ready('window_open')", web)
        self.assertLess(web.index('open_window(url)'), web.index("startup_metrics.ready('window_open')"))


if __name__ == '__main__':
    unittest.main()
