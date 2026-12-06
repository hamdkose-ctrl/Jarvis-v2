"""Provider quota cooldown and per-owner isolation tests; no live network calls."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from modules import llm, smart_router

class _Chat:
    body = {'error': {'message': 'Quota exceeded PerMinute', 'status': 'RESOURCE_EXHAUSTED'}}

    def __init__(self, sent, model):
        self.sent, self.model = sent, model

    def send_message(self, prompt):
        self.sent.append(self.model)
        raise llm.errors.ClientError(429, self.body)


class RateLimitMemoryTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        for name,value in (('_STORE',Path(folder.name)),('_HEALTH',{})):
            p=patch.object(smart_router,name,value);p.start();self.addCleanup(p.stop)
        plan=smart_router.RoutePlan(tuple(smart_router.ModelSpec('gemini',m) for m in ('lite','flash')),(),2)
        p=patch.object(smart_router,'plan',return_value=plan);p.start();self.addCleanup(p.stop)
        self.sent, self.sleeps, self.user = [], [], 'alice'
        cli = SimpleNamespace(chats=SimpleNamespace(create=lambda model, config, history: _Chat(self.sent, model)))
        for target, name, kwargs in [
            (llm, '_cli', {'return_value': cli}), (llm, 'provider', {'return_value': 'gemini'}),
            (llm, 'model_names', {'return_value': ['lite', 'flash']}), (llm, 'user_groq_key', {'return_value': ''}),
            (llm, 'current_user', {'side_effect': lambda: self.user}),
            (llm, '_rate_limited', {'new': {}}), (llm, '_fallback_states', {'new': {}}),
            (llm.time, 'sleep', {'side_effect': self.sleeps.append}),
        ]:
            p = patch.object(target, name, **kwargs); p.start(); self.addCleanup(p.stop)
        p = patch.object(llm, 'privacy', SimpleNamespace(mode=lambda: 'normal', redact=lambda t, **_: t))
        p.start(); self.addCleanup(p.stop)
        llm.take_route(); self.addCleanup(llm.take_route)

    def ask(self):
        with self.assertRaises(RuntimeError):
            request=smart_router.ModelRequest(owner=self.user)
            smart_router.run_request(request,lambda spec:llm._send_provider(spec.provider,'yapay zeka nedir','sistem',2000,None,model=spec.model))   # Gemini aktarımı; sağlayıcıyı Router seçer

    def test_429_model_is_not_retried_or_slept_on(self):
        self.ask()
        self.assertEqual(self.sent, ['lite', 'flash'])   # eskiden lite, flash, flash, flash + 1 ve 2 sn bekleme
        self.assertEqual(self.sleeps, [])

    def test_following_calls_skip_limited_models_until_wait_ends(self):
        self.ask(); self.ask(); self.ask()
        self.assertEqual(self.sent, ['lite', 'flash'])
        with patch.object(llm.time, 'monotonic', return_value=llm.time.monotonic() + 301):
            self.ask()
        self.assertEqual(self.sent, ['lite', 'flash', 'lite', 'flash'])

    def test_gemini_429_uses_retry_delay_from_error_body(self):
        retry = {'error': {'message': 'Quota exceeded PerMinute', 'status': 'RESOURCE_EXHAUSTED',
                           'details': [{'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '300s'}]}}
        with patch.object(_Chat, 'body', retry):
            self.ask()
        until = min(v['until'] for v in smart_router._HEALTH.values())
        self.assertAlmostEqual(until - llm.time.monotonic(), 300, delta=3)   # eskiden hep 60 sn

    def test_gemini_daily_quota_ignores_short_retry_delay(self):
        daily = {'error': {'message': 'Quota exceeded PerDay', 'status': 'RESOURCE_EXHAUSTED',
                           'details': [{'retryDelay': '20s'}]}}
        with patch.object(_Chat, 'body', daily):
            self.ask()
        until = min(v['until'] for v in smart_router._HEALTH.values())
        self.assertAlmostEqual(until - llm.time.monotonic(), 3600, delta=3)

    def test_limit_is_per_user(self):
        self.ask()
        self.user = 'bob'
        self.ask()
        self.assertEqual(self.sent, ['lite', 'flash', 'lite', 'flash'])

    def test_daily_quota_waits_longer(self):
        self.assertEqual(llm._limit_seconds(True), 3600)
        self.assertEqual(llm._limit_seconds(False), 60)
        self.assertEqual(llm._limit_seconds(False, '12'), 12)
        self.assertEqual(llm._limit_seconds(False, 'bozuk'), 60)


class GroqRateLimitMemoryTests(unittest.TestCase):
    def setUp(self):
        for name, kwargs in [('GROQ_MODELS', {'new': ['a', 'b']}), ('_fallback_states', {'new': {}}),
                             ('_rate_limited', {'new': {}}), ('groq_model', {'return_value': 'a'}),
                             ('current_user', {'return_value': 'alice'}), ('user_groq_key', {'return_value': 'k'})]:
            p = patch.object(llm, name, **kwargs); p.start(); self.addCleanup(p.stop)
        from modules import smart_router
        p = patch.object(smart_router, 'settings', return_value={'gemini_scopes':['conversation']}); p.start(); self.addCleanup(p.stop)
        llm.take_route(); self.addCleanup(llm.take_route)

    def test_groq_429_uses_retry_after_and_skips_model_next_call(self):
        limited = Mock(status_code=429, headers={'retry-after': '20'}, text='Rate limit reached on tokens per minute')
        with patch.object(llm.requests, 'post', return_value=limited) as post:
            with self.assertRaises(llm.CloudError): llm._groq([], '', 100)
            with self.assertRaises(llm.CloudError): llm._groq([], '', 100)
        self.assertEqual(post.call_count, 1)   # router dışı doğrudan çağrı da sınırlı modeli yeniden çağırmaz
        until = max(v[0] for v in llm._rate_limited.values())
        self.assertAlmostEqual(until - llm.time.monotonic(), 20, delta=2)


if __name__ == '__main__':
    unittest.main()
