import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from threading import Event
from unittest.mock import patch

from engine.company_feeds import Job
from engine.discovery import DiscoveryStore, assess, scan_sources


PROFILE = {
    'personal': {'email': 'private@example.invalid'},
    'career_details': {'preferred_work_types': ['Hybrid', 'Onsite'], 'minimum_ctc_inr': 500000,
                       'excluded_states': ['Telangana', 'Andhra Pradesh'], 'stretch_years': 1, 'maximum_required_years': 1},
    'skills_and_experience': {'skills': ['Python', 'RAG', 'FastAPI'], 'total_years_experience': 0.5},
    'education': {'graduation_year': 2025},
}
SOURCE = {'name': 'Fixture employer', 'kind': 'fixture', 'enabled': True, 'category': 'product'}


def job(**updates):
    values = dict(source=SOURCE['name'], source_kind='fixture', external_id='123',
                  title='Graduate AI Engineer', company='Fixture', location='Noida, India',
                  description='Python and RAG. 0-1 years experience. Electronics or related field.',
                  apply_url='https://example.invalid/jobs/123', salary_text='INR 600000 per annum', work_mode='hybrid', employment_type='FullTime')
    values.update(updates)
    return Job(**values)


class AssessmentTests(unittest.TestCase):
    def evaluate(self, **updates):
        data = asdict(job(**updates))
        data['category'] = 'product'
        return assess(data, PROFILE)

    def test_profile_match(self):
        result = self.evaluate()
        self.assertEqual(result['status'], 'shortlisted')
        self.assertIn('RAG', result['matched_skills'])

    def test_remote_and_overseas_excluded(self):
        self.assertEqual(self.evaluate(work_mode='remote')['status'], 'excluded')
        self.assertEqual(self.evaluate(location='London, UK')['status'], 'excluded')

    def test_excluded_states(self):
        for location in ['Hyderabad, India', 'Vijayawada, Andhra Pradesh']:
            with self.subTest(location=location):
                self.assertEqual(self.evaluate(location=location)['status'], 'excluded')

    def test_unknown_salary_or_work_mode_is_review_not_shortlist(self):
        self.assertEqual(self.evaluate(salary_text=None)['status'], 'review')
        self.assertEqual(self.evaluate(work_mode='')['status'], 'review')

    def test_salary_below_floor(self):
        self.assertEqual(self.evaluate(salary_text='INR 400000 per annum')['status'], 'review')
        data = asdict(job(salary_text='INR 400000 per annum'))
        data['category'] = 'startup'
        self.assertEqual(assess(data, PROFILE)['status'], 'excluded')

    def test_two_year_minimum_is_not_an_eligible_stretch(self):
        self.assertEqual(self.evaluate(description='Python. Requires 2 years experience.')['status'], 'excluded')
        self.assertEqual(self.evaluate(description='Python. Experience: 0-2 years. 15 years full time education.')['minimum_years'], 0)

    def test_mnc_pay_exception_and_unknown_pay_at_other_employers(self):
        data = asdict(job(salary_text='INR 350000 per annum'))
        data['category'] = 'mnc'
        result = assess(data, PROFILE)
        self.assertEqual(result['status'], 'review')
        self.assertEqual(result['annual_salary_inr'], 350000)
        self.assertTrue(result['salary_floor_exempt'])
        data.update(category='startup', salary_text=None)
        self.assertEqual(assess(data, PROFILE)['status'], 'review')

    def test_education_duration_is_not_work_experience(self):
        for description in ['Python. Minimum 0-2 year(s) of experience is required. 15 years full time education.',
                            'Python. Years of Experience: 0 to 1 year. Educational qualification: 16 years of education.']:
            result = self.evaluate(description=description)
            self.assertEqual(result['minimum_years'], 0)
            self.assertNotEqual(result['status'], 'excluded')

    def test_computational_science_associate_is_a_relevant_technical_role(self):
        self.assertNotEqual(self.evaluate(title='AI/ML Computational Science Associate')['status'], 'excluded')

    def test_fresher_product_support_excluded_but_work_mode_still_parsed(self):
        result = self.evaluate(title='IT Product Support', work_mode='', description='Python. Fresh graduates are encouraged to apply. This is a hybrid role.')
        self.assertEqual(result['minimum_years'], 0)
        self.assertEqual(result['work_mode'], 'hybrid')
        self.assertEqual(result['status'], 'excluded')
        self.assertEqual(self.evaluate(work_mode='', description='Python. This is a remote role.')['status'], 'excluded')

    def test_apprenticeship_excluded_and_local_residency_retained(self):
        result = self.evaluate(title='Apprentice - Engineer', description='Python. Number of years: Fresher. Only candidates residing in Mumbai are eligible.')
        self.assertEqual(result['minimum_years'], 0)
        self.assertTrue(any('local-residency' in warning for warning in result['warnings']))
        self.assertEqual(result['status'], 'excluded')
        self.assertTrue(any('apprenticeship' in reason for reason in result['reasons']))

    def test_experience_internship_not_added(self):
        result = self.evaluate(description='Python. Requires 1 year experience.')
        self.assertEqual(result['status'], 'review')
        self.assertTrue(any('0.5 full-time' in warning for warning in result['warnings']))
        self.assertEqual(self.evaluate(description='Python. 3+ years experience.')['status'], 'excluded')

    def test_senior_and_irrelevant_excluded(self):
        self.assertEqual(self.evaluate(title='Senior AI Engineer')['status'], 'excluded')
        self.assertEqual(self.evaluate(title='Marketing Associate')['status'], 'excluded')

    def test_professional_software_experience_cannot_slip_through(self):
        for description in ['3+ years of professional software engineering experience.',
                            'At least 3 years of relevant professional or applied research experience.',
                            '5+ years building infrastructure or platform software.',
                            'Required experience: 6+ years.']:
            with self.subTest(description=description):
                self.assertEqual(self.evaluate(description=description)['status'], 'excluded')

    def test_invalid_url_excluded(self):
        self.assertEqual(self.evaluate(apply_url='javascript:alert(1)')['status'], 'excluded')

    def test_mnc_technical_fresher_without_stack_match(self):
        data = asdict(job(title='Graduate Software Engineer', description='0-1 years experience.'))
        data['category'] = 'mnc'
        self.assertNotEqual(assess(data, PROFILE)['status'], 'excluded')


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.store = DiscoveryStore(self.base / 'jobs.db')

    def tearDown(self):
        self.temporary.cleanup()

    def test_found_jobs_persist_without_any_application(self):
        with patch.dict('engine.discovery.CONNECTORS', fixture=lambda source: [job()]):
            result = scan_sources(self.base, self.store, PROFILE, source_config=[SOURCE])
        self.assertEqual(len(result['jobs']), 1)
        self.assertEqual(result['scan']['fetched'], 1)
        self.assertEqual(DiscoveryStore(self.base / 'jobs.db').snapshot()['counts']['found'], 1)
        self.assertFalse((self.base / 'applications.db').exists())

    def test_snapshot_does_not_include_private_profile(self):
        with patch.dict('engine.discovery.CONNECTORS', fixture=lambda source: [job()]):
            scan_sources(self.base, self.store, PROFILE, source_config=[SOURCE])
        snapshot = (self.base / 'web/data/jobs.json').read_text()
        self.assertNotIn('private@example.invalid', snapshot)
        self.assertNotIn('personal', json.loads(snapshot))

    def test_dedup_and_successful_empty_marks_old_listing_inactive(self):
        self.store.save_source(SOURCE, [job(), job()], PROFILE)
        self.assertEqual(self.store.snapshot()['counts']['found'], 1)
        self.store.save_source(SOURCE, [], PROFILE)
        self.assertEqual(self.store.snapshot()['counts']['found'], 0)

    def test_source_failure_retains_cache_and_exposes_error(self):
        self.store.save_source(SOURCE, [job()], PROFILE)
        def fail(source):
            raise RuntimeError('HTTP 403')
        with patch.dict('engine.discovery.CONNECTORS', fixture=fail):
            result = scan_sources(self.base, self.store, PROFILE, source_config=[SOURCE])
        self.assertEqual(result['scan']['failed'], 1)
        self.assertIn('403', result['jobs'][0]['source_error'])
        self.assertEqual(result['counts']['found'], 1)

    def test_stop_before_scan_does_not_call_connector(self):
        stop = Event()
        stop.set()
        with patch.dict('engine.discovery.CONNECTORS', fixture=lambda source: self.fail('Connector should not run')):
            result = scan_sources(self.base, self.store, PROFILE, stop, source_config=[SOURCE])
        self.assertEqual(result['scan']['status'], 'stopped')
        self.assertEqual(result['scan']['completed'], 0)

    def test_priority_and_excluded_visible_on_request(self):
        self.store.save_source(dict(SOURCE, name='Startup fixture', category='startup'), [job(source='Startup fixture', external_id='startup')], PROFILE)
        self.store.save_source(SOURCE, [job(), job(external_id='remote', work_mode='remote')], PROFILE)
        self.assertEqual(self.store.snapshot()['jobs'][0]['category'], 'product')
        self.assertEqual(len(self.store.snapshot(include_excluded=True)['jobs']), 3)
        self.assertEqual(len(self.store.snapshot()['jobs']), 2)

    def test_profile_change_reassesses_existing_jobs(self):
        self.store.save_source(SOURCE, [job()], PROFILE)
        changed = {**PROFILE, 'career_details': {**PROFILE['career_details'], 'minimum_ctc_inr': 1000000, 'salary_floor_exempt_categories': []}}
        self.assertEqual(self.store.snapshot(changed)['counts']['candidates'], 0)


class ApiTests(unittest.TestCase):
    def test_dead_worker_does_not_leave_dashboard_permanently_running(self):
        import api.server as server
        with tempfile.TemporaryDirectory() as directory:
            store = DiscoveryStore(Path(directory) / 'jobs.db')
            store.meta('scan', {'status': 'running', 'worker_pid': 99999999})
            with patch.object(server, 'discovery', store), patch.object(server.os, 'kill', side_effect=ProcessLookupError):
                self.assertFalse(server.worker_running('scan'))
            self.assertEqual(store.meta('scan')['status'], 'interrupted')

    def test_live_search_stores_before_application_and_stops_worker(self):
        import time
        from fastapi.testclient import TestClient
        import api.server as server
        ready = Event()
        with tempfile.TemporaryDirectory() as directory:
            store = DiscoveryStore(Path(directory) / 'jobs.db')
            def scan(base, storage, profile, stop, notify):
                storage.save_source(SOURCE, [job()], profile)
                ready.set()
                if not stop.wait(3):
                    raise RuntimeError('Test stop did not reach worker')
                storage.meta('scan', {'status': 'stopped'})
                return storage.snapshot(profile)
            with patch.object(server, 'discovery', store), patch.object(server, 'load_profile', return_value=PROFILE), patch.object(server, 'scan_sources', scan):
                with TestClient(server.app) as client:
                    self.assertEqual(client.post('/api/discovery/start').status_code, 200)
                    self.assertTrue(ready.wait(2))
                    self.assertEqual(client.get('/api/jobs').json()['counts']['candidates'], 1)
                    self.assertEqual(client.post('/api/discovery/start').status_code, 409)
                    self.assertEqual(client.post('/api/stop').status_code, 200)
                    for attempt in range(100):
                        if not server.state.is_running:
                            break
                        time.sleep(0.01)
                    self.assertFalse(server.state.is_running)
                    self.assertTrue(server.state.active_task.done())

    def test_api_returns_discovered_jobs_and_blocks_old_submission_entry(self):
        from fastapi.testclient import TestClient
        import api.server as server
        with tempfile.TemporaryDirectory() as directory:
            store = DiscoveryStore(Path(directory) / 'jobs.db')
            store.save_source(SOURCE, [job()], PROFILE)
            with patch.object(server, 'discovery', store), patch.object(server, 'load_profile', return_value=PROFILE):
                with TestClient(server.app) as client:
                    self.assertEqual(client.get('/api/jobs').json()['counts']['candidates'], 1)
                    self.assertEqual(client.post('/api/run/copilot').status_code, 409)
                    self.assertEqual(client.post('/api/discovery/start', headers={'Origin': 'https://evil.invalid'}).status_code, 403)
                    self.assertEqual(client.get('/api/jobs', headers={'Host': 'evil.invalid'}).status_code, 400)


if __name__ == '__main__':
    unittest.main()
