import tempfile
import json
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.research import research_router
from engine.continuous import DiscoveryLease
from engine.discovery import DiscoveryStore
from engine.events import EventLog
from engine.research_runner import ResearchEngine
from engine.search_provider import SearchResponse
from test_discovery import PROFILE


class ResearchApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = DiscoveryStore(Path(self.temp.name) / 'jobs.db')
        self.profile = dict(PROFILE)
        (Path(self.temp.name) / 'config').mkdir()
        (Path(self.temp.name) / 'config/employers.json').write_text(json.dumps({'employers': []}))
        self.engine = ResearchEngine(Path(self.temp.name), self.store, lambda: self.profile, power=lambda: dict(ac=True, online=True), courtesy=lambda seconds: None)
        app = FastAPI()
        app.include_router(research_router(Path(self.temp.name), self.store, lambda: self.profile, lambda: EventLog(self.store), self.engine))
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def create(self):
        response = self.client.post('/api/research/runs', json={})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_lifecycle_zero_results_and_no_false_execution(self):
        self.assertFalse(self.client.get('/api/research/status').json()['unattended_search'])
        run = self.create()
        root = '/api/research/runs/' + run['id']
        self.assertEqual(run['counts']['queries_complete'], 0)
        self.assertEqual(self.client.post(root + '/next-round', json={}).status_code, 409)
        for query in run['queries']:
            self.assertEqual(self.client.post(root + '/complete-query', json={'query_id': query['id']}).status_code, 200)
        self.assertEqual(self.client.post(root + '/next-round', json={}).json()['round'], 2)

    def test_settings_reject_keys_and_reset_billing_confirmation_on_model_change(self):
        self.assertEqual(self.client.post('/api/research/settings', json={'api_key': 'not-accepted'}).status_code, 422)
        self.assertEqual(self.client.post('/api/research/settings', json={'enabled': 'yes'}).status_code, 422)
        changed = self.client.post('/api/research/settings', json={'model': 'gemini-2.5-flash-lite', 'enabled': True, 'billing_disabled_confirmed': True}).json()
        self.assertFalse(changed['settings']['billing_disabled_confirmed'])
        self.assertFalse(changed['gate']['ready'])
        self.assertEqual(self.client.post('/api/research/start', json={}).status_code, 409)
        self.assertEqual(self.client.post('/api/research/pause', json={}).json()['settings']['enabled'], False)
        self.assertEqual(self.client.get('/api/research/pilot').json()['status'], 'not_started')

    def test_automatic_start_completes_through_api_without_real_provider_calls(self):
        from types import SimpleNamespace
        from test_search_provider import CONFIG, CLOCK
        self.store.meta('research_settings', CONFIG)
        self.engine.clock = lambda: CLOCK
        self.engine.provider_factory = lambda config: SimpleNamespace(search=lambda query: SearchResponse([], [], [query]))
        with patch.dict('os.environ', GEMINI_API_KEY='synthetic-fixture-key'):
            response = self.client.post('/api/research/start', json={})
            self.assertEqual(response.status_code, 200)
            for attempt in range(200):
                status = self.client.get('/api/research/status').json()
                if not status['automation']['progress']['running']:
                    break
                time.sleep(.01)
        self.assertEqual(status['run']['execution']['state'], 'completed')
        self.assertEqual(status['automation']['quota']['attempted'], 12)
        self.assertFalse(status['unattended_search'])

    def test_invalid_schema_profile_changes_and_discovery_lease(self):
        self.assertEqual(self.client.post('/api/research/runs', json={'auto_apply': True}).status_code, 422)
        run = self.create()
        root = '/api/research/runs/' + run['id']
        item = dict(query_id=run['queries'][0]['id'], employer_id='fixture', company='Fixture', title='AI Engineer', url='https://example.invalid/jobs/123')
        self.assertEqual(self.client.post(root + '/results', json={'items': [item]}).status_code, 200)
        with DiscoveryLease(self.store.path):
            self.assertEqual(self.client.post(root + '/verify', json={}).status_code, 409)
        self.profile = dict(PROFILE, education={'graduation_year': 2024})
        self.assertEqual(self.client.post(root + '/verify', json={}).status_code, 409)
        self.assertEqual(self.client.post(root + '/results', json={'items': [item]}).status_code, 409)

    def test_bounded_background_verification_records_decisions(self):
        run = self.create()
        root = '/api/research/runs/' + run['id']
        items = [dict(query_id=run['queries'][0]['id'], employer_id='fixture', company='Fixture', title='AI Engineer', url='https://example.invalid/jobs/' + str(index)) for index in range(4)]
        self.client.post(root + '/results', json={'items': items})
        with patch('api.research.ResearchVerifier.verify', return_value=dict(status='needs_review', reason='Fixture details missing', evidence=[])) as verify:
            self.assertTrue(self.client.post(root + '/verify', json={}).json()['started'])
            for attempt in range(100):
                status = self.client.get('/api/research/status').json()
                if not status['progress']['running']:
                    break
                time.sleep(.01)
            self.assertEqual(verify.call_count, 3)
        self.assertEqual(status['run']['counts']['needs_review'], 3)
        self.assertEqual(status['run']['counts']['pending'], 1)
