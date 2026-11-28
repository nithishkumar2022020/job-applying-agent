import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from engine.discovery import DiscoveryStore, scan_sources
from engine.events import EventLog, redact
from test_discovery import PROFILE, SOURCE, job


class EventTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.store = DiscoveryStore(self.base / 'jobs.db')
        self.logs = EventLog(self.store)

    def test_logs_survive_reopen_and_filter_without_sql_interpolation(self):
        first = self.logs.write('Started', category='scheduler')
        self.logs.write('HTTP 403 blocked', 'error', 'discovery', 'Fixture')
        reopened = EventLog(DiscoveryStore(self.base / 'jobs.db'))
        self.assertEqual(len(reopened.listing()['items']), 2)
        error = reopened.listing(level='error', source='fix', query='403')['items']
        self.assertEqual(len(error), 1)
        self.assertEqual(error[0]['source'], 'Fixture')
        self.assertEqual(len(reopened.listing(after=first['id'])['items']), 1)
        self.assertEqual(reopened.listing(query="' OR 1=1 --")['items'], [])

    def test_cursor_pages_are_chronological_and_do_not_skip_filtered_events(self):
        for index in range(7):
            self.logs.write(str(index), 'warning' if index % 2 else 'info')
        recent = self.logs.listing(limit=3)
        self.assertEqual([item['message'] for item in recent['items']], ['4', '5', '6'])
        older = self.logs.listing(before=recent['next_before'], limit=3)
        self.assertEqual([item['message'] for item in older['items']], ['1', '2', '3'])
        page = self.logs.listing(after=1, limit=2, level='warning')
        self.assertEqual([item['message'] for item in page['items']], ['1', '3'])
        next_page = self.logs.listing(after=page['next_after'], level='warning')
        self.assertEqual([item['message'] for item in next_page['items']], ['5'])

    def test_redaction_and_structured_allowlist(self):
        message = 'Authorization: Bearer topsecret password=badsecret user@example.invalid +91 9989928002 https://user:pass@example.invalid/jobs?id=123&token=badtoken'
        self.logs.write(message, details=dict(count=2, profile={'email': 'private'}, token='private-token'))
        item = self.logs.listing()['items'][0]
        for secret in ['topsecret', 'badsecret', 'user@example.invalid', '9989928002', 'user:pass', 'badtoken']:
            self.assertNotIn(secret, item['message'])
        self.assertEqual(item['details'], {'count': 2})
        self.assertNotIn('Private Name', redact('while parsing a block mapping: full_name: Private Name'))

    def test_old_events_expire_and_history_is_bounded(self):
        clock = datetime.now(timezone.utc)
        self.logs.write('old', clock=clock-timedelta(days=15))
        self.logs.write('current', clock=clock)
        self.assertEqual([item['message'] for item in self.logs.listing()['items']], ['current'])
        with self.store.connect() as connection:
            connection.executemany("INSERT INTO events(created_at,level,category,source,run_id,message,details) VALUES (?,'info','test','','','row','{}')", [(clock.isoformat(),)]*20001)
        self.logs.write('cap', clock=clock)
        self.assertEqual(self.logs.listing()['retained'], 20000)

    def test_source_failures_have_source_run_duration_and_cache_reason(self):
        self.store.save_source(SOURCE, [job()], PROFILE)
        with patch.dict('engine.discovery.CONNECTORS', fixture=lambda source: (_ for _ in ()).throw(RuntimeError('HTTP 403 token=private'))):
            scan_sources(self.base, self.store, PROFILE, source_config=[SOURCE])
        events = self.logs.listing(level='error')['items']
        self.assertEqual(events[0]['source'], SOURCE['name'])
        self.assertTrue(events[0]['run_id'])
        self.assertIn('duration_seconds', events[0]['details'])
        self.assertIn('cached listings retained', events[0]['message'])
        self.assertNotIn('private', events[0]['message'])

    def test_api_export_validation_and_no_private_context(self):
        from fastapi.testclient import TestClient
        import api.server as server
        self.logs.write('warning source', 'warning', source='Fixture')
        with patch.object(server, 'discovery', self.store), patch.object(server, 'load_profile', return_value=PROFILE):
            with TestClient(server.app) as client:
                self.assertEqual(len(client.get('/api/logs?level=warning').json()['items']), 1)
                export = client.get('/api/logs?download=true')
                self.assertEqual(export.status_code, 200)
                self.assertIn('attachment', export.headers['content-disposition'])
                self.assertNotIn('private@example.invalid', export.text)
                self.assertEqual(client.get('/api/logs?after=-1').status_code, 422)
                self.assertEqual(client.get('/api/logs?after='+'9'*100).status_code, 422)
                info = client.get('/api/apply-assistant/extension-info').json()
                self.assertFalse(info['automatic_updates'])
                self.assertIn('version', info)


if __name__ == '__main__':
    unittest.main()
