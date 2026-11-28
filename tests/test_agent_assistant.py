import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from fastapi.testclient import TestClient

from engine.agent_assistant import AgentConfig, AgentUnavailable, FieldAgent
from engine.discovery import DiscoveryStore


class FieldAgentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.store = DiscoveryStore(Path(self.temporary.name) / 'fixture.db')
        self.requests = []
        self.proposals = [{'id': 'field-1', 'key': 'city'}]
        self.status_code = 200
        self.finish = 'STOP'
        self.clock = datetime(2026, 11, 28, 12, tzinfo=ZoneInfo('Asia/Kolkata'))

    def transport(self, request):
        self.requests.append(request)
        return httpx.Response(self.status_code, json={'candidates': [{'finishReason': self.finish,
            'content': {'parts': [{'text': json.dumps({'suggestions': self.proposals})}]}}]})

    def agent(self, **overrides):
        config = dict(enabled=True, provider='gemini', model='fixture-model', api_key='fixture-secret')
        config.update(overrides)
        return FieldAgent(self.store, AgentConfig(**config), httpx.MockTransport(self.transport), lambda: self.clock)

    def fields(self, label='Where do you currently reside?'):
        return [dict(id='field-1', label=label, type='text')]

    def test_default_disabled_and_missing_config_never_request(self):
        self.assertFalse(AgentConfig.from_environment(env={}).enabled)
        self.assertEqual(self.agent(enabled=False).classify(self.fields(), ['city'])['status'], 'disabled')
        self.assertEqual(self.agent(api_key='').classify(self.fields(), ['city'])['status'], 'unavailable')
        self.assertEqual(self.requests, [])
        self.assertEqual(self.agent().used_calls(), 0)

    def test_gemini_structured_metadata_only_and_secret_private(self):
        agent = self.agent()
        result = agent.classify(self.fields(), ['city'])
        self.assertEqual(result['suggestions'][0]['key'], 'city')
        request = self.requests[0]
        self.assertEqual(request.url.host, 'generativelanguage.googleapis.com')
        self.assertEqual(request.headers['x-goog-api-key'], 'fixture-secret')
        self.assertNotIn('fixture-secret', str(request.url))
        payload = json.loads(request.content)
        self.assertEqual(payload['generationConfig']['responseMimeType'], 'application/json')
        data = json.loads(payload['contents'][0]['parts'][0]['text'])
        self.assertEqual(data['available_keys'], ['city'])
        self.assertNotIn('profile', data)
        self.assertNotIn('fixture-secret', json.dumps(agent.status()))
        self.assertFalse(agent.status()['submission_enabled'])

    def test_sensitive_third_party_fields_never_sent(self):
        agent = self.agent()
        for label in ['Reference email', 'Gender', 'Salary expected', 'Emergency contact name', 'Visa authorization', 'expectedSalary']:
            self.assertFalse(agent.classify(self.fields(label), ['email'])['suggestions'])
        self.assertFalse(self.requests)

    def test_metadata_contact_strings_are_redacted(self):
        self.agent().classify(self.fields('Email fixture@example.invalid or visit https://example.invalid/private?secret=abc +919876543210'), ['city'])
        body = self.requests[0].content.decode()
        for private in ['fixture@example.invalid', 'https://example.invalid', '9876543210']:
            self.assertNotIn(private, body)

    def test_unknown_and_duplicate_suggestions_are_discarded(self):
        self.proposals = [{'id': 'field-1', 'key': 'city'}, {'id': 'field-1', 'key': 'country'},
                          {'id': 'other', 'key': 'city'}, {'id': 'field-1', 'key': 'salary'}]
        self.assertFalse(self.agent().classify(self.fields(), ['city', 'country'])['suggestions'])
        self.proposals = [{'id': 'field-1', 'key': 'city', 'value': 'INVENTED'}]
        self.assertFalse(self.agent().classify(self.fields(), ['city'])['suggestions'])

    def test_experience_and_location_boundaries(self):
        for key, label in [('full_time_years', 'Python experience years'), ('full_time_years', 'Full-time Python experience years'), ('full_time_months', 'Full-time experience years'),
                           ('notice_days', 'Notice period in months'), ('city', 'Preferred job location')]:
            self.proposals = [{'id': 'field-1', 'key': key}]
            self.assertFalse(self.agent().classify(self.fields(label), [key])['suggestions'])
        self.proposals = [{'id': 'field-1', 'key': 'full_time_months'}]
        self.assertTrue(self.agent().classify(self.fields('Full-time experience months'), ['full_time_months'])['suggestions'])

    def test_provider_failure_no_retry_and_quota_reserved(self):
        self.status_code = 429
        agent = self.agent()
        with self.assertRaises(AgentUnavailable) as caught:
            agent.classify(self.fields(), ['city'])
        self.assertNotIn('fixture-secret', str(caught.exception))
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(agent.used_calls(), 1)

    def test_incomplete_or_malformed_output_cannot_propose(self):
        self.finish = 'MAX_TOKENS'
        with self.assertRaises(AgentUnavailable):
            self.agent().classify(self.fields(), ['city'])
        agent = self.agent()
        with patch.object(agent, 'generate', return_value='not JSON'), self.assertRaises(AgentUnavailable):
            agent.classify(self.fields(), ['city'])

    def test_quota_is_durable_and_concurrent(self):
        agent = self.agent(daily_calls=2)

        def reserve():
            try:
                agent.reserve()
                return True
            except AgentUnavailable:
                return False

        with ThreadPoolExecutor(max_workers=6) as executor:
            self.assertEqual(sum(executor.map(lambda _: reserve(), range(8))), 2)
        self.assertEqual(self.agent(daily_calls=2).used_calls(), 2)
        self.clock = datetime(2026, 11, 29, 0, 1, tzinfo=ZoneInfo('Asia/Kolkata'))
        self.assertEqual(agent.used_calls(), 0)
        agent.reserve()
        self.assertEqual(agent.used_calls(), 1)

    def test_provider_switch_and_endpoint_validation(self):
        self.assertTrue(AgentConfig(provider='compatible', model='local-model', endpoint='http://127.0.0.1:11434/v1').ready())
        for endpoint in ['http://example.invalid/v1', 'https://user:secret@example.invalid/v1', 'https://example.invalid/v1?key=secret']:
            self.assertFalse(AgentConfig(provider='compatible', model='fixture', endpoint=endpoint, api_key='secret').ready())
        self.assertFalse(AgentConfig(model='../../evil', api_key='secret').ready())
        self.assertFalse(AgentConfig(model='gemini-2.0-flash', api_key='secret').ready())
        self.assertFalse(AgentConfig.from_environment(env={'ROLEATLAS_AGENT_DAILY_CALLS': 'invalid'}).ready())


class AgentAPITests(unittest.TestCase):
    def setUp(self):
        import api.server as server
        self.server = server
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.store = DiscoveryStore(Path(self.temporary.name) / 'fixture.db')
        self.patches = [patch.object(server, 'discovery', self.store), patch.dict('os.environ', {
            'ROLEATLAS_AGENT_ENABLED': '0', 'ROLEATLAS_AGENT_EXTENSION_ID': 'a' * 32,
        })]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        self.client = TestClient(server.app)
        self.payload = dict(approved=True, fields=[dict(id='field-1', label='Current city', type='text')], available_keys=['city'])

    def test_optin_required_no_values_or_arbitrary_keys(self):
        payload = {**self.payload, 'approved': False}
        self.assertEqual(self.client.post('/api/agent/field-matches', json=payload).status_code, 409)
        for changes in [{'profile': {'email': 'PRIVATE'}}, {'available_keys': ['salary']}, {'approved': 'yes'},
                        {'fields': [dict(id='field-1', label='City', value='PRIVATE')]}]:
            response = self.client.post('/api/agent/field-matches', json={**self.payload, **changes})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn('PRIVATE', response.text)

    def test_disabled_status_and_exact_extension_scope(self):
        origin = 'chrome-extension://' + 'a' * 32
        response = self.client.post('/api/agent/field-matches', json=self.payload, headers={'Origin': origin})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'disabled')
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], origin)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(self.client.post('/api/profile', json={}, headers={'Origin': origin}).status_code, 403)
        self.assertEqual(self.client.post('/api/agent/field-matches', json=self.payload, headers={'Origin': 'chrome-extension://' + 'b' * 32}).status_code, 403)
        self.assertEqual(self.client.post('/api/agent/field-matches', json=self.payload, headers={'Origin': 'https://evil.invalid'}).status_code, 403)
        preflight = self.client.options('/api/agent/field-matches', headers={'Origin': origin, 'Access-Control-Request-Method': 'POST'})
        self.assertEqual(preflight.status_code, 204)
        self.assertEqual(preflight.headers['Access-Control-Allow-Origin'], origin)

    def test_duplicate_ids_and_large_body_rejected(self):
        self.assertEqual(self.client.post('/api/agent/field-matches', json={**self.payload, 'fields': self.payload['fields'] * 2}).status_code, 422)
        self.assertEqual(self.client.post('/api/agent/field-matches', content='x' * 24001).status_code, 413)
        self.assertEqual(self.client.post('/api/agent/field-matches', content='not JSON').status_code, 422)


if __name__ == '__main__':
    unittest.main()
