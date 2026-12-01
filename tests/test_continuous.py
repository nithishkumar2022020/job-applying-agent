import asyncio
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from engine.alerts import AlertStore, delivery_time
from engine.continuous import ContinuousEngine, DiscoveryLease, research_targets
from engine.employer_discovery import INSPECTION_VERSION
from engine.discovery import DiscoveryStore
from engine.local_service import service_definition

CLOCK = datetime(2026, 11, 28, 9, tzinfo=timezone.utc)


def lead(identifier='known', **updates):
    return dict(id=identifier, aliases=[identifier], source='Fixture', title='Graduate Python Engineer', company='Fixture',
                active=True, status='review', office_experience_confirmed=True, match_track='genai_stack',
                freshness={'status': 'verified'}, warnings=['Salary not disclosed'], annual_salary_inr=None, **updates)


def snapshot(jobs, source='Fixture'):
    return dict(jobs=jobs, sources={source: dict(status='ok')})


class AlertsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = DiscoveryStore(Path(self.temp.name) / 'test.db')
        self.alerts = AlertStore(self.store)
        self.alerts.observe(snapshot([lead()]), CLOCK)

    def test_initial_baseline_is_silent(self):
        self.assertEqual(self.alerts.listing()['items'], [])

    def test_canonical_aliases_suppress_repeat_discovery(self):
        changed = lead('canonical')
        changed['aliases'] = ['known', 'canonical']
        self.alerts.observe(snapshot([changed]), CLOCK)
        self.assertEqual(self.alerts.listing()['items'], [])

    def test_claim_prevents_two_tabs_and_requested_does_not_mark_read(self):
        self.alerts.observe(snapshot([lead(), lead('new')]), CLOCK)
        first = self.alerts.claim([lead('new')], CLOCK + timedelta(minutes=6))
        self.assertEqual(len(first['items']), 1)
        self.assertFalse(self.alerts.claim([lead('new')], CLOCK + timedelta(minutes=6))['items'])
        ids = [item['id'] for item in first['items']]
        self.alerts.acknowledge(ids, first['token'])
        self.assertEqual(self.alerts.listing()['unread'], 1)
        self.assertEqual(self.alerts.listing()['items'][0]['delivery'], 'requested')
        self.alerts.read(ids)
        self.assertEqual(self.alerts.listing()['unread'], 0)

    def test_notification_failure_can_release_claim(self):
        self.alerts.observe(snapshot([lead('new')]), CLOCK)
        claimed = self.alerts.claim([lead('new')], CLOCK + timedelta(minutes=6))
        ids = [item['id'] for item in claimed['items']]
        self.alerts.acknowledge(ids, claimed['token'])
        self.alerts.acknowledge(ids, 'wrong-token', True)
        self.assertEqual(self.alerts.listing()['items'][0]['delivery'], 'requested')
        self.alerts.acknowledge(ids, claimed['token'], True)
        self.assertEqual(self.alerts.listing()['items'][0]['delivery'], 'pending')

    def test_expired_claim_is_recoverable(self):
        self.alerts.observe(snapshot([lead('new')]), CLOCK)
        first = self.alerts.claim([lead('new')], CLOCK + timedelta(minutes=6))
        second = self.alerts.claim([lead('new')], CLOCK + timedelta(minutes=8))
        self.assertEqual(len(second['items']), 1)
        self.assertNotEqual(first['token'], second['token'])

    def test_closed_or_changed_job_is_not_notified(self):
        self.alerts.observe(snapshot([lead('new')]), CLOCK)
        changed = lead('new')
        changed['office_experience_confirmed'] = False
        self.assertFalse(self.alerts.claim([changed], CLOCK + timedelta(minutes=6))['items'])
        self.assertEqual(self.alerts.listing()['items'][0]['delivery'], 'cancelled')

    def test_source_backfill_is_review_only(self):
        new = lead('new')
        new['source'] = 'New employer'
        self.alerts.observe(snapshot([new], 'New employer'), CLOCK)
        self.assertEqual(self.alerts.listing()['items'][0]['kind'], 'review')
        self.assertFalse(self.alerts.claim([new], CLOCK + timedelta(minutes=6))['items'])

    def test_fit_improvement_notifies_once(self):
        review = lead('review')
        review['office_experience_confirmed'] = False
        self.alerts.observe(snapshot([review]), CLOCK)
        self.alerts.observe(snapshot([lead('review')]), CLOCK + timedelta(minutes=1))
        self.alerts.observe(snapshot([lead('review')]), CLOCK + timedelta(minutes=2))
        self.assertEqual([item['kind'] for item in self.alerts.listing()['items']], ['strong', 'review'])

    def test_quiet_hours_and_daily_digest_catch_up(self):
        review = lead('review')
        review['office_experience_confirmed'] = False
        self.alerts.observe(snapshot([review]), CLOCK)
        before_nine = CLOCK.replace(hour=3, minute=0)
        self.alerts.digest(before_nine)
        self.assertEqual(len(self.alerts.listing()['items']), 1)
        self.alerts.digest(CLOCK)
        self.alerts.digest(CLOCK + timedelta(hours=1))
        self.assertEqual(len(self.alerts.listing()['items']), 2)
        self.assertFalse(self.alerts.claim([review], CLOCK.replace(hour=18))['items'])
        after_quiet = datetime.fromisoformat(delivery_time(CLOCK.replace(hour=18)))
        self.assertEqual(after_quiet.hour, 2)
        self.assertEqual(after_quiet.minute, 30)

    def test_inbox_pagination_survives_reopen(self):
        self.alerts.observe(snapshot([lead(str(index)) for index in range(35)]), CLOCK)
        first = self.alerts.listing(limit=30)
        reopened = AlertStore(self.store)
        second = reopened.listing(first['next_cursor'])
        self.assertEqual(len(first['items']), 30)
        self.assertEqual(len(second['items']), 5)


class EngineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.store = DiscoveryStore(self.base / 'test.db')
        self.scan, self.research = AsyncMock(), AsyncMock()
        self.engine = ContinuousEngine(self.base, self.store, lambda: {}, self.scan, self.research, lambda: False)
        self.power = patch('engine.continuous.environment', return_value=dict(ac=True, online=True))
        self.power.start()
        self.addCleanup(self.power.stop)
        self.assertion = patch.object(self.engine, 'assert_power')
        self.assertion.start()
        self.addCleanup(self.assertion.stop)

    async def test_six_hour_schedule_and_missed_intervals_coalesce(self):
        self.store.meta('engine_schedule', dict(next_research=(CLOCK + timedelta(days=30)).isoformat()))
        await self.engine.tick(CLOCK)
        await self.engine.tick(CLOCK + timedelta(hours=1))
        self.assertEqual(self.scan.await_count, 1)
        await self.engine.tick(CLOCK + timedelta(days=3))
        self.assertEqual(self.scan.await_count, 2)
        self.assertEqual(datetime.fromisoformat(self.store.meta('engine_schedule')['next_scan']), CLOCK + timedelta(days=3, hours=6))

    async def test_adaptive_research_is_separate_from_feed_and_employer_schedules(self):
        from types import SimpleNamespace
        observed = []
        adaptive = SimpleNamespace(tick=AsyncMock(), observe_pilot=lambda clock: observed.append(clock))
        self.engine.adaptive = adaptive
        self.store.meta('engine_schedule', dict(next_scan=(CLOCK+timedelta(hours=6)).isoformat(), next_research=(CLOCK+timedelta(days=1)).isoformat()))
        await self.engine.tick(CLOCK)
        adaptive.tick.assert_awaited_once_with(CLOCK, dict(ac=True, online=True))
        self.assertEqual(observed, [CLOCK])
        self.scan.assert_not_awaited()
        self.research.assert_not_awaited()

    async def test_battery_offline_and_user_pause_do_not_search(self):
        for power in [dict(ac=False, online=True), dict(ac=True, online=False), dict(ac=None, online=None)]:
            with patch('engine.continuous.environment', return_value=power):
                await self.engine.tick(CLOCK)
        self.store.meta('engine_settings', dict(enabled=False))
        await self.engine.tick(CLOCK)
        self.scan.assert_not_awaited()

    async def test_busy_manual_run_blocks_scheduler(self):
        self.engine.busy = lambda: True
        await self.engine.tick(CLOCK)
        self.scan.assert_not_awaited()

    async def test_long_source_warning_is_emitted_once(self):
        self.engine.busy = lambda: True
        self.store.meta('scan', dict(status='running', run_id='fixture', current_source='Fixture source', source_started_at=(CLOCK-timedelta(minutes=6)).isoformat()))
        await self.engine.tick(CLOCK)
        await self.engine.tick(CLOCK + timedelta(seconds=30))
        warnings = self.engine.logs.listing(level='warning', category='health')['items']
        self.assertEqual(len(warnings), 1)
        self.assertIn('not proof of a hang', warnings[0]['message'])

    async def test_battery_requests_one_cooperative_stop(self):
        self.engine.busy = lambda: True
        self.engine.pause_scan = AsyncMock()
        with patch('engine.continuous.environment', return_value=dict(ac=False, online=True)):
            await self.engine.tick(CLOCK)
            await self.engine.tick(CLOCK + timedelta(seconds=30))
        self.engine.pause_scan.assert_awaited_once()

    async def test_restart_recovers_interrupted_schedule(self):
        self.store.meta('scan', dict(status='interrupted'))
        self.store.meta('engine_schedule', dict(next_scan=(CLOCK + timedelta(days=30)).isoformat()))
        with patch.object(self.engine, 'tick', side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                await self.engine.run()
        self.assertFalse(self.engine.running)
        self.assertLess(datetime.fromisoformat(self.store.meta('engine_schedule')['next_scan']), datetime.now(timezone.utc) + timedelta(seconds=1))

    def test_background_access_failure_cools_down_without_losing_jobs(self):
        from engine.discovery import scan_sources
        from test_discovery import PROFILE, SOURCE, job
        self.store.save_source(SOURCE, [job()], PROFILE)
        self.store.meta('sources', {SOURCE['name']: dict(status='error', error='HTTP 403', checked_at=datetime.now(timezone.utc).isoformat())})
        with patch.dict('os.environ', ROLEATLAS_BACKGROUND='1'), patch.dict('engine.discovery.CONNECTORS', fixture=lambda source: self.fail('Restricted source was retried')):
            result = scan_sources(self.base, self.store, PROFILE, source_config=[SOURCE])
        self.assertEqual(result['scan']['deferred_sources'], 1)
        self.assertEqual(result['counts']['found'], 1)

    async def test_daily_research_uses_same_execution_path(self):
        self.store.meta('engine_schedule', dict(next_scan=(CLOCK + timedelta(hours=6)).isoformat()))
        with patch('engine.continuous.research_targets', return_value=['fixture']):
            await self.engine.tick(CLOCK)
            await self.engine.tick(CLOCK + timedelta(minutes=1))
        self.research.assert_awaited_once_with(['fixture'])

    def test_cross_process_lock_is_exclusive_and_released(self):
        first, second = DiscoveryLease(self.store.path), DiscoveryLease(self.store.path)
        self.assertTrue(first.acquire())
        self.assertFalse(second.acquire())
        first.release()
        self.assertTrue(second.acquire())
        second.release()

    def test_launch_agent_is_loopback_service_without_native_app(self):
        definition = service_definition(self.base, 8011)
        self.assertTrue(definition['KeepAlive'])
        self.assertEqual(definition['ProgramArguments'][-3:], ['run', '--port', '8011'])
        self.assertEqual(definition['EnvironmentVariables']['ROLEATLAS_BACKGROUND'], '1')

    def test_research_rotates_established_and_ai_with_cooldowns(self):
        (self.base / 'config').mkdir()
        employers = [dict(id=f'mnc-{index}', name=f'MNC {index}', category='mnc', industry='IT services', priority_tier=1) for index in range(12)]
        employers += [dict(id=f'ai-{index}', name=f'AI {index}', category='startup', industry='AI', priority_tier=2) for index in range(12)]
        (self.base / 'config/employers.json').write_text(json.dumps(dict(employers=employers)))
        (self.base / 'config/discovery_sources.json').write_text(json.dumps(dict(sources=[])))
        chosen = research_targets(self.base, self.store, CLOCK)
        self.assertEqual(len(chosen), 20)
        self.assertEqual(sum(identifier.startswith('mnc-') for identifier in chosen), 10)
        self.store.meta('employer_verification', {identifier: dict(checked_at=CLOCK.isoformat(), access_notes=[], inspection_version=INSPECTION_VERSION) for identifier in chosen})
        remaining = research_targets(self.base, self.store, CLOCK + timedelta(days=1))
        self.assertFalse(set(chosen) & set(remaining))

    async def test_new_feed_requires_successful_retrieval_before_activation(self):
        import api.server as server
        (self.base / 'config').mkdir()
        path = self.base / 'config/discovery_sources.json'
        path.write_text(json.dumps(dict(sources=[])))
        def research(*args):
            path.write_text(json.dumps(dict(sources=[dict(name='New employer', employer_id='fixture', enabled=False, activation_status='pending_retrieval')])) )
            return dict(status='complete', completed=1, boards_found=1)
        def scan(*args):
            self.store.meta('sources', {'New employer': dict(status='partial', coverage=dict(listings_complete=True))})
            return dict(jobs=[])
        with patch.object(server, 'base_dir', self.base), patch.object(server, 'discovery', self.store), patch.object(server, 'state', server.AgentState()), patch.object(server, 'load_profile', return_value={}), patch.object(server, 'expand_coverage', side_effect=research), patch.object(server, 'scan_sources', side_effect=scan):
            await server.run_coverage(1, ['fixture'])
        self.assertTrue(json.loads(path.read_text())['sources'][0]['enabled'])

    def test_alert_endpoints_are_private_and_keep_read_separate(self):
        from fastapi.testclient import TestClient
        import api.server as server
        with patch.object(server, 'discovery', self.store), patch.object(server, 'load_profile', return_value={}):
            with TestClient(server.app) as client:
                self.assertEqual(client.get('/api/alerts').json()['unread'], 0)
                self.assertFalse(client.get('/api/engine').json()['running'])
                self.assertEqual(client.post('/api/engine/settings', json={'enabled': False}, headers={'Origin': 'https://evil.invalid'}).status_code, 403)
                self.assertEqual(client.post('/api/engine/settings', json={'enabled': False}).status_code, 200)
                self.assertFalse(self.store.meta('engine_settings')['enabled'])


if __name__ == '__main__':
    unittest.main()
