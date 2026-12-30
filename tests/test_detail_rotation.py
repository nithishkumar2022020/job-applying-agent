import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from engine.company_feeds import detail_candidate, fetch_smartrecruiters, role_priority
from engine.discovery import DiscoveryStore, scan_sources
from test_discovery import PROFILE


class DetailRotationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.store = DiscoveryStore(self.base / 'fixture.db')
        self.source = dict(name='Fixture', company='Fixture', kind='smartrecruiters', slug='fixture', enabled=True, category='product', detail_limit=1)
        self.requested = []
        self.listings = [dict(id='1', name='Junior Python Engineer', location={'country': 'in', 'city': 'Noida'}),
                         dict(id='2', name='Graduate AI Engineer', location={'country': 'in', 'city': 'Noida'}),
                         dict(id='3', name='Technical Support Engineer', location={'country': 'in', 'city': 'Noida'})]

    def fetch(self, url):
        if '?' in url:
            return dict(content=self.listings, totalFound=len(self.listings))
        identifier = url.rsplit('/', 1)[-1]
        self.requested.append(identifier)
        item = next(item for item in self.listings if item['id'] == identifier)
        return dict(name=item['name'], location=dict(city='Noida'), applyUrl='https://example.invalid/' + identifier,
                    jobAd=dict(sections=dict(jobDescription=dict(text='Python and RAG. 0-1 years experience. This is a hybrid role. Employment type: Full time.'))))

    def scan(self):
        return scan_sources(self.base, self.store, PROFILE, source_config=[self.source])

    def test_repeated_scans_rotate_unseen_details_and_preserve_metadata(self):
        with patch('engine.company_feeds.fetch_json', side_effect=self.fetch):
            first = self.scan()
            self.assertEqual(len(self.requested), 1)
            first_id = self.requested[0]
            self.assertEqual(len(self.store.snapshot(PROFILE, include_excluded=True)['jobs']), 3)
            second = self.scan()
        self.assertEqual(len(self.requested), 2)
        self.assertNotEqual(self.requested[1], first_id)
        coverage = second['sources']['Fixture']['coverage']
        self.assertEqual(coverage['fetched_details'], 1)
        self.assertEqual(coverage['reused_details'], 1)
        self.assertFalse(coverage['details_complete'])
        records = self.store.snapshot(PROFILE, include_excluded=True)['jobs']
        self.assertEqual(sum(bool(item['description']) for item in records), 2)
        self.assertEqual(next(item for item in records if item['external_id'] == first_id)['details_status'], 'cached')
        self.assertTrue(all('_recent_detail_titles' not in source for source in first['registry']))
        self.assertNotIn('_recent_detail_titles', self.source)

    def test_expired_details_and_changed_titles_are_rechecked(self):
        with patch('engine.company_feeds.fetch_json', side_effect=self.fetch):
            self.scan()
            fetched_id = self.requested[0]
            runtime = self.store.detail_context(self.source, PROFILE)
            self.assertIn(fetched_id, runtime['_recent_detail_titles'])
            self.assertTrue(detail_candidate('GenAI Engineer - changed', 'Noida, India', runtime, fetched_id))
            with self.store.connect() as connection:
                for identifier, data in connection.execute('SELECT id,data FROM jobs').fetchall():
                    record = json.loads(data)
                    record['last_checked'] = (datetime.now(timezone.utc)-timedelta(hours=25)).isoformat()
                    connection.execute('UPDATE jobs SET data=? WHERE id=?', (json.dumps(record), identifier))
            self.assertFalse(self.store.detail_context(self.source, PROFILE)['_recent_detail_titles'])
            self.scan()
            self.assertNotEqual(self.requested[-1], fetched_id)
            self.scan()
            self.assertEqual(self.requested[-1], fetched_id)

    def test_profile_hard_exclusions_save_budget_but_not_metadata(self):
        source = dict(_excluded_states=['Telangana', 'Andhra Pradesh'], _preferred_work_types=['Hybrid', 'Onsite'])
        for title, location in [('AI Engineer Intern', 'Noida, India'), ('Python Engineer Apprentice', 'Noida, India'),
                                ('Sales Engineer', 'Noida, India'), ('Technical Support Engineer', 'Noida, India'),
                                ('Senior AI Engineer', 'Noida, India'), ('AI Engineer', 'Hyderabad, India'),
                                ('AI Engineer', 'Visakhapatnam, India'), ('AI Engineer', 'Remote, India'),
                                ('Python Engineer', 'London, UK')]:
            with self.subTest(title=title, location=location):
                self.assertFalse(detail_candidate(title, location, source, 'id'))
        default_source = dict()
        self.assertTrue(detail_candidate('AI Engineer', 'Hyderabad, India', default_source, 'id'))
        self.assertTrue(detail_candidate('AI Engineer', 'Remote, India', default_source, 'id'))
        self.assertTrue(detail_candidate('AI Engineer', 'Remote - Global', default_source, 'id'))
        self.assertFalse(detail_candidate('AI Engineer', 'Remote - US Only', default_source, 'id'))
        self.assertTrue(detail_candidate('GenAI / Agentic AI Specialists', 'Pune, India', source, 'id'))
        self.assertTrue(detail_candidate('Associate Engineer', 'Noida, India', source, 'id'))

    def test_relevance_precedes_alphabetical_order(self):
        self.assertLess(role_priority('Graduate GenAI Engineer'), role_priority('Associate Engineer'))

    def test_native_commitment_and_publication_date_survive_deferred_details(self):
        self.listings[0].update(typeOfEmployment={'label': 'Internship'}, releasedDate='2026-11-20T12:00:00Z')
        with patch('engine.company_feeds.fetch_json', side_effect=self.fetch):
            result = fetch_smartrecruiters(self.source)
        record = next(item for item in result if item.external_id == '1')
        self.assertEqual(record.employment_type, 'Internship')
        self.assertEqual(record.posted_at, '2026-11-20T12:00:00Z')
        self.assertEqual(record.details_status, 'deferred')
        self.assertNotIn('1', self.requested)


if __name__ == '__main__':
    unittest.main()
