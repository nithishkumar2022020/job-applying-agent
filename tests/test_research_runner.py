import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.continuous import DiscoveryLease
from engine.discovery import DiscoveryStore
from engine.research_runner import ResearchEngine
from engine.search_provider import SearchQuotaExceeded, SearchResponse, SearchUnavailable
from test_discovery import PROFILE
from test_search_provider import CLOCK, CONFIG


class FakeProvider:
    def __init__(self):
        self.calls = []
        self.error = None

    def search(self, query):
        self.calls.append(query)
        if self.error:
            raise self.error
        return SearchResponse([dict(title='Graduate AI Engineer', company='Fixture', url='https://example.invalid/jobs/123')],
                              [dict(url='https://example.invalid/jobs/123', title='Fixture')], [query])


class FakeVerifier:
    def verify(self, candidate, profile):
        return dict(status='needs_review', reason='Fixture role needs office and employment verification', evidence=[])


class ResearchRunnerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        (self.base / 'config').mkdir()
        (self.base / 'config/employers.json').write_text(json.dumps({'employers': [dict(id='fixture', name='Fixture')]}))
        self.store = DiscoveryStore(self.base / 'jobs.db')
        self.store.meta('research_settings', CONFIG)
        self.provider = FakeProvider()
        self.power = dict(ac=True, online=True)
        self.engine = self.make_engine()
        self.environment = patch.dict(os.environ, {'GEMINI_API_KEY': 'synthetic-fixture-key'})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def make_engine(self):
        return ResearchEngine(self.base, self.store, lambda: PROFILE, lambda config: self.provider,
                              lambda base, store: FakeVerifier(), lambda: self.power, lambda seconds: None, lambda: CLOCK)

    async def finish(self):
        await asyncio.wait_for(self.engine.task, 5)

    async def test_full_loop_caps_requests_deduplicates_and_completes_three_rounds(self):
        result = await self.engine.start()
        await self.finish()
        run = self.engine.workspace.get_run(result['run_id'])
        self.assertEqual(run['execution']['state'], 'completed')
        self.assertEqual(run['round'], 3)
        self.assertEqual(run['counts']['candidates'], 1)
        self.assertEqual(run['counts']['queries_complete'], 12)
        self.assertEqual(self.engine.quota()['attempted'], 12)
        with self.assertRaises(SearchQuotaExceeded):
            await self.engine.start()

    async def test_quota_failure_stops_day_and_counts_attempt(self):
        self.provider.error = SearchQuotaExceeded('Fixture 429')
        result = await self.engine.start()
        await self.finish()
        self.assertEqual(len(self.provider.calls), 1)
        self.assertTrue(self.engine.quota()['provider_exhausted'])
        self.assertEqual(self.engine.quota()['attempted'], 1)
        self.assertEqual(self.engine.workspace.get_run(result['run_id'])['counts']['queries_failed'], 1)
        with self.assertRaises(SearchQuotaExceeded):
            await self.engine.start(result['run_id'])

    async def test_interrupted_inflight_is_counted_not_repeated(self):
        run = self.engine.workspace.create_run(PROFILE)
        query = run['queries'][0]
        self.engine.reserve(run['id'], query['id'])
        await self.engine.start(run['id'])
        await self.finish()
        self.assertNotIn(query['query'], self.provider.calls)
        self.assertEqual(len(self.provider.calls), 11)
        self.assertEqual(self.engine.workspace.get_run(run['id'])['queries'][0]['status'], 'failed')

    async def test_received_response_replays_without_searching_again(self):
        run = self.engine.workspace.create_run(PROFILE)
        query = run['queries'][0]
        self.engine.reserve(run['id'], query['id'])
        self.engine.response(run['id'], query['id'], dict(items=[], queries=['actual search'], citations=[], suggestions='', rejected=0))
        await self.engine.start(run['id'])
        await self.finish()
        self.assertNotIn(query['query'], self.provider.calls)
        self.assertEqual(self.engine.workspace.get_run(run['id'])['queries'][0]['search_queries'], ['actual search'])

    async def test_power_gate_and_shared_lease_prevent_execution(self):
        self.power = dict(ac=False, online=True)
        with self.assertRaises(SearchUnavailable):
            await self.engine.start()
        self.power = dict(ac=True, online=True)
        with DiscoveryLease(self.store.path), self.assertRaises(SearchUnavailable):
            await self.engine.start()
        self.assertFalse(self.provider.calls)

    async def test_pause_preserves_pending_work_without_new_calls(self):
        self.store.meta('research_settings', {**CONFIG, 'enabled': False})
        with self.assertRaises(SearchUnavailable):
            await self.engine.start()
        self.assertFalse(self.provider.calls)

    async def test_observation_records_actual_requests_without_claiming_seven_days(self):
        pilot = self.engine.observe_pilot(CLOCK)
        self.assertEqual(pilot['status'], 'observing')
        self.assertEqual(len(pilot['days']), 1)
        first = next(iter(pilot['days'].values()))
        self.assertEqual(first['provider_attempts'], 0)
        self.assertEqual(first['successful_provider_responses'], 0)
        self.assertFalse(self.provider.calls)

    async def test_restart_marks_runtime_interrupted_and_completed_requests_stay_counted(self):
        run = self.engine.workspace.create_run(PROFILE)
        self.engine.reserve(run['id'], run['queries'][0]['id'])
        self.engine.update(running=True, action='searching')
        restarted = self.make_engine()
        self.assertFalse(restarted.status()['progress']['running'])
        self.assertEqual(restarted.status()['progress']['action'], 'interrupted')
        self.assertEqual(restarted.quota()['attempted'], 1)

    async def test_unknown_employer_remains_unresolved_and_candidate_cap_is_thirty(self):
        counter = [0]
        def search(query):
            counter[0] += 1
            return SearchResponse([dict(title='AI Engineer', company='Unknown employer', url=f'https://example.invalid/jobs/{counter[0]}-{index}') for index in range(10)], [], [query])
        self.provider.search = search
        result = await self.engine.start()
        await self.finish()
        run = self.engine.workspace.get_run(result['run_id'])
        self.assertEqual(run['counts']['candidates'], 30)
        self.assertEqual(self.engine.quota()['attempted'], 3)
        self.assertEqual(run['counts']['queries_deferred'], 1)
        self.assertTrue(all(candidate['status'] == 'needs_review' for candidate in run['candidates']))
