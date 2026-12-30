import json
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import httpx

from engine.search_provider import GeminiSearchProvider, SearchQuotaExceeded, SearchUnavailable, gate, grounded_response

CLOCK = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
CONFIG = dict(enabled=True, provider='gemini', model='gemini-2.5-flash-lite', billing_disabled_confirmed=True)


def response(items=None, citations=None):
    items = items if items is not None else [dict(title='AI Engineer', company='Fixture', url='https://example.invalid/jobs/123')]
    citations = citations if citations is not None else ['https://example.invalid/jobs/123']
    return dict(modelVersion='gemini-2.5-flash-lite', candidates=[dict(finishReason='STOP', content=dict(parts=[dict(text=json.dumps({'items': items}))]),
                groundingMetadata=dict(webSearchQueries=['AI engineer India'], groundingChunks=[dict(web=dict(uri=url, title='Fixture')) for url in citations], searchEntryPoint=dict(renderedContent='<div>Search suggestions</div>')))])


class SearchProviderTests(unittest.TestCase):
    @patch.dict(os.environ, {'GEMINI_API_KEY': 'synthetic-fixture-key'})
    def test_free_gate_rejects_unknown_expired_disabled_and_paid_configurations(self):
        self.assertTrue(gate(CONFIG, CLOCK)['ready'])
        self.assertTrue(gate({**CONFIG, 'model': 'gemini-2.5-flash'}, CLOCK)['ready'])
        for updates in [dict(enabled=False), dict(model='gemini-2.0-flash'), dict(model='gemini-4-carbon'), dict(billing_disabled_confirmed=False), dict(provider='other')]:
            self.assertFalse(gate({**CONFIG, **updates}, CLOCK)['ready'])
        self.assertFalse(gate(CONFIG, CLOCK.replace(year=2030))['ready'])

    def test_missing_credentials_is_blocked(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(gate(CONFIG, CLOCK)['ready'])

    def test_fabricated_urls_and_uncited_descriptions_are_rejected(self):
        data = response([dict(title='AI Engineer', company='Fixture', url='https://fabricated.invalid/job/123')])
        parsed = grounded_response(data, lambda url: url)
        self.assertEqual(parsed.items, [])
        self.assertEqual(parsed.rejected, 1)
        data = response()
        data['candidates'][0]['groundingMetadata'].pop('webSearchQueries')
        with self.assertRaises(SearchUnavailable):
            grounded_response(data)

    def test_zero_result_search_is_valid_but_prose_or_truncation_is_not(self):
        self.assertEqual(grounded_response(response([], [])).items, [])
        for field, value in [('finishReason', 'MAX_TOKENS'), ('content', dict(parts=[dict(text='No matching jobs found')]))]:
            data = response()
            data['candidates'][0][field] = value
            with self.assertRaises(SearchUnavailable):
                grounded_response(data)

    @patch.dict(os.environ, {'GEMINI_API_KEY': 'synthetic-fixture-key'})
    def test_transport_is_bounded_no_retries_and_key_is_not_in_url(self):
        requests = []
        def handler(request):
            requests.append(request)
            return httpx.Response(200, json=response())
        provider = GeminiSearchProvider(CONFIG, httpx.MockTransport(handler), lambda url: url)
        with patch('engine.search_provider.gate', return_value={'ready': True}):
            self.assertEqual(len(provider.search('AI engineer India').items), 1)
        self.assertEqual(len(requests), 1)
        self.assertNotIn('synthetic-fixture-key', str(requests[0].url))
        self.assertIn('google_search', requests[0].content.decode())
        requests.clear()
        provider.config = {**CONFIG, 'enabled': False}
        with self.assertRaises(SearchUnavailable):
            provider.search('AI engineer India')
        self.assertFalse(requests)

    @patch.dict(os.environ, {'GEMINI_API_KEY': 'synthetic-fixture-key'})
    def test_quota_and_model_change_do_not_trigger_fallback(self):
        for code, data, error in [(429, {}, SearchQuotaExceeded), (500, {}, SearchUnavailable),
                                  (200, {**response(), 'modelVersion': 'different-model'}, SearchUnavailable)]:
            calls = []
            def handler(request):
                calls.append(request)
                return httpx.Response(code, json=data)
            provider = GeminiSearchProvider(CONFIG, httpx.MockTransport(handler))
            with patch('engine.search_provider.gate', return_value={'ready': True}), self.assertRaises(error):
                provider.search('AI engineer India')
            self.assertEqual(len(calls), 1)
