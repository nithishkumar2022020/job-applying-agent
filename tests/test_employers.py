import json
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from engine.company_feeds import Job
from engine.discovery import DiscoveryStore
from engine.employers import company_key, employer_directory, export_employers, source_identity
from engine.employer_discovery import CareerLinks, expand_coverage, inspect_employer, parse_board_url, research_url


class EmployerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        (self.base / 'config').mkdir()
        self.employer = dict(id='fixture', name='Fixture', category='product', industry='Software', priority_tier=1,
                             homepage='https://fixture.invalid', career_url=None, employee_count=None, employee_count_source=None)
        (self.base / 'config/employers.json').write_text(json.dumps({'scope_note': 'Research only', 'employers': [self.employer]}))
        (self.base / 'config/discovery_sources.json').write_text(json.dumps({'sources': []}))
        self.store = DiscoveryStore(self.base / 'jobs.db')

    def tearDown(self):
        self.temp.cleanup()

    def test_research_is_not_a_live_feed_or_vacancy(self):
        result = employer_directory(self.base, self.store)
        self.assertEqual(result['counts']['total'], 1)
        self.assertEqual(result['counts']['live_feeds'], 0)
        self.assertEqual(result['employers'][0]['coverage'], 'research')
        self.assertEqual(result['employers'][0]['candidate_count'], 0)

    def test_linked_feed_is_ready_until_a_real_scan_succeeds(self):
        with patch('engine.employer_discovery.inspect_employer', return_value={'verification_status': 'linked_board', 'career_url': 'https://fixture.invalid/careers', 'boards': [{'ats': 'greenhouse', 'token': 'fixture', 'found': 'linked'}]}):
            progress = expand_coverage(self.base, self.store, limit=1)
        self.assertEqual(progress['boards_found'], 1)
        registry = json.loads((self.base / 'config/discovery_sources.json').read_text())['sources']
        self.assertTrue(registry[0]['enabled'])
        self.assertEqual(registry[0]['slug'], 'fixture')
        result = employer_directory(self.base, self.store)
        self.assertEqual(result['employers'][0]['coverage'], 'ready')
        self.assertEqual(result['counts']['live_feeds'], 0)
        self.store.meta('sources', {registry[0]['name']: {'status': 'ok', 'fetched': 0, 'checked_at': '2026-11-28T00:00:00Z'}})
        result = employer_directory(self.base, self.store)
        self.assertEqual(result['counts']['live_feeds'], 1)
        self.assertEqual(result['employers'][0]['candidate_count'], 0)

    def test_repeat_research_does_not_duplicate_sources(self):
        result = {'verification_status': 'linked_board', 'boards': [{'ats': 'workday', 'token': 'fixture.wd1/Careers', 'found': 'linked'}]}
        with patch('engine.employer_discovery.inspect_employer', return_value=result):
            expand_coverage(self.base, self.store, employer_ids=['fixture'])
            expand_coverage(self.base, self.store, employer_ids=['fixture'])
        sources = json.loads((self.base / 'config/discovery_sources.json').read_text())['sources']
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]['target'], 'workday:fixture.wd1/Careers')

    def test_official_smartrecruiters_link_uses_native_connector(self):
        html = '<a href="https://careers.smartrecruiters.com/Fixture1">Open jobs</a>'
        with patch('engine.employer_discovery.public_html', return_value=(html, 'https://fixture.invalid/careers')):
            found = inspect_employer(self.employer)
        self.assertEqual(found['boards'], [{'ats': 'smartrecruiters', 'token': 'Fixture1', 'found': 'linked'}])
        with patch('engine.employer_discovery.inspect_employer', return_value=found):
            expand_coverage(self.base, self.store, limit=1, activate=False)
        source = json.loads((self.base / 'config/discovery_sources.json').read_text())['sources'][0]
        self.assertEqual(source['kind'], 'smartrecruiters')
        self.assertEqual(source['slug'], 'Fixture1')
        self.assertFalse(source['enabled'])

    def test_native_ats_parser_rejects_insecure_and_lookalike_urls(self):
        self.assertEqual(parse_board_url('https://api.smartrecruiters.com/v1/companies/Fixture1/postings').token, 'Fixture1')
        for url in ['http://careers.smartrecruiters.com/Fixture1', 'https://careers.smartrecruiters.com.evil.invalid/Fixture1', 'https://user:pass@careers.smartrecruiters.com/Fixture1']:
            self.assertIsNone(parse_board_url(url))

    def test_research_reuses_previously_verified_career_route(self):
        self.store.meta('employer_verification', {'fixture': {'career_url': 'https://fixture.invalid/india/jobs'}})
        with patch('engine.employer_discovery.inspect_employer', return_value={'boards': [], 'verification_status': 'manual_check_required'}) as inspect:
            expand_coverage(self.base, self.store, employer_ids=['fixture'])
        self.assertEqual(inspect.call_args.args[0]['career_url'], 'https://fixture.invalid/india/jobs')

    def test_research_url_removes_repeat_tracking_but_preserves_board_and_filters(self):
        url = research_url('https://fixture.invalid/careers/jobs?for=board&country=IN&hsLang=en&utm_source=nav#openings')
        self.assertEqual(url, 'https://fixture.invalid/careers/jobs?for=board&country=IN')

    def test_multi_board_names_are_unique_and_url_aliases_share_identity(self):
        result = {'verification_status': 'linked_board', 'boards': [
            {'ats': 'greenhouse', 'token': 'fixture-india', 'found': 'linked'},
            {'ats': 'greenhouse', 'token': 'fixture-global', 'found': 'linked'}]}
        with patch('engine.employer_discovery.inspect_employer', return_value=result):
            expand_coverage(self.base, self.store, employer_ids=['fixture'])
        sources = json.loads((self.base / 'config/discovery_sources.json').read_text())['sources']
        self.assertEqual(len({source['name'] for source in sources}), 2)
        self.assertEqual(source_identity({'kind': 'openroles', 'target': 'https://fixture.wd1.myworkdayjobs.com/Careers'}),
                         source_identity({'kind': 'openroles', 'target': 'workday:fixture.wd1/Careers'}))

    def test_failure_is_reported_without_inventing_a_feed(self):
        with patch('engine.employer_discovery.inspect_employer', side_effect=RuntimeError('HTTP 429')):
            expand_coverage(self.base, self.store, limit=1)
        result = employer_directory(self.base, self.store)
        self.assertEqual(result['counts']['live_feeds'], 0)
        self.assertIn('429', result['employers'][0]['verification_note'])
        self.assertEqual(result['employers'][0]['verification_status'], 'error')

    def test_preexisting_stop_is_respected(self):
        stop = Event()
        stop.set()
        with patch('engine.employer_discovery.inspect_employer') as inspect:
            result = expand_coverage(self.base, self.store, stop=stop)
        inspect.assert_not_called()
        self.assertEqual(result['status'], 'stopped')
        self.assertEqual(result['completed'], 0)

    def test_export_contains_public_directory_only(self):
        result = export_employers(self.base, self.store)
        exported = json.loads((self.base / 'web/data/employers.json').read_text())
        self.assertEqual(exported, result)
        self.assertNotIn('profile', exported)
        self.assertNotIn('contacts', exported)

    def test_india_evidence_does_not_imply_profile_eligibility(self):
        profile = {'skills_and_experience': {'skills': ['Python'], 'total_years_experience': 0.5}}
        job = Job(source='Fixture', source_kind='fixture', external_id='senior', title='Senior AI Engineer',
                  company='Fixture', location='Bengaluru, India', description='Python. 5+ years experience.',
                  apply_url='https://fixture.invalid/jobs/senior', work_mode='onsite')
        self.store.save_source({'name': 'Fixture', 'category': 'product'}, [job], profile)
        company = employer_directory(self.base, self.store)['employers'][0]
        self.assertEqual(company['india_hiring_status'], 'listings_observed')
        self.assertEqual(company['india_listing_count'], 1)
        self.assertEqual(company['candidate_count'], 0)

    def test_curated_company_catalogue_schema(self):
        base = Path(__file__).resolve().parent.parent
        companies = json.loads((base / 'config/employers.json').read_text())['employers']
        self.assertGreaterEqual(len(companies), 600)
        self.assertEqual(len({item['id'] for item in companies}), len(companies))
        for company in companies:
            self.assertTrue(company['homepage'].startswith('https://'))
            if company['employee_count'] is not None:
                self.assertTrue(company['employee_count_source'])
        self.assertEqual(company_key('TCS'), company_key('Tata Consultancy Services'))

    def test_career_link_parser_does_not_collect_unrelated_links(self):
        parser = CareerLinks()
        parser.feed('<a href="/careers">Careers</a><a href="/privacy">Privacy</a><a href="/jobs/engineering">Jobs</a>')
        self.assertEqual(parser.links, ['/careers', '/jobs/engineering'])


if __name__ == '__main__':
    unittest.main()
