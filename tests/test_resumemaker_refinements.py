import json
import os
import tempfile
import threading
import unittest
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import yaml

from engine.company_feeds import (
    Job,
    fetch_openroles,
    fetch_workday_cxs_fallback,
    pace_request,
    parse_workday_target,
    rate_limit_key,
)
from engine.discovery import DiscoveryStore, assess
from engine.resumemaker_bridge import (
    infer_ats_platform_and_external_id,
    pull_resumemaker_status_map,
    push_jobs_to_resumemaker,
    to_external_discovered_job,
    validate_loopback_target,
)


BASE_DIR = Path(__file__).resolve().parent.parent


class RefinementTests(unittest.TestCase):
    def setUp(self):
        self.default_profile = yaml.safe_load((BASE_DIR / 'config/profile.example.yaml').read_text())

    def test_bengaluru_onsite_fullstack_ai_shortlists_while_telangana_and_remote_are_excluded(self):
        blr_job = asdict(Job(
            source='Fixture',
            source_kind='greenhouse',
            external_id='blr-1',
            title='AI Engineer (Python + React)',
            company='Fixture AI',
            location='Bengaluru, Karnataka, India',
            description='Build production RAG & LLM agents with Python, FastAPI, TypeScript, and React. 0-1 years experience. B.Tech in Electronics or related field.',
            apply_url='https://job-boards.greenhouse.io/fixture/jobs/101',
            salary_text='INR 1200000 per annum',
            work_mode='hybrid',
            employment_type='FullTime',
        ))
        blr_job['category'] = 'product'
        res_blr = assess(blr_job, self.default_profile)
        self.assertEqual(res_blr['status'], 'shortlisted')
        self.assertIn('Karnataka', res_blr['states'])
        self.assertIn('React', res_blr['matched_skills'])

        # Telangana-only (Hyderabad) and Andhra Pradesh MUST be excluded
        for excluded_loc in ('Hyderabad, Telangana, India', 'Secunderabad, India', 'Visakhapatnam, Andhra Pradesh, India'):
            hyd_job = dict(blr_job, external_id='hyd-1', location=excluded_loc)
            res_hyd = assess(hyd_job, self.default_profile)
            self.assertEqual(res_hyd['status'], 'excluded', msg=excluded_loc)
            self.assertTrue(any('Excluded state' in r for r in res_hyd['reasons']))

        # Remote / WFH / Global-Remote MUST be excluded
        for rem_loc, rem_mode in (('Remote, India', 'remote'), ('Remote - Global', 'remote'), ('Bengaluru, India', 'remote'), ('Work from home, India', '')):
            rem_job = dict(blr_job, external_id='rem-1', location=rem_loc, work_mode=rem_mode)
            res_rem = assess(rem_job, self.default_profile)
            self.assertEqual(res_rem['status'], 'excluded', msg=f'{rem_loc}/{rem_mode}')

    def test_two_to_four_years_experience_is_soft_review_not_hard_excluded(self):
        for years_text in ('2+ years experience.', '2-4 years experience.', '3 years experience.', '4 years experience.'):
            record = asdict(Job(
                source='Fixture',
                source_kind='lever',
                external_id='exp-1',
                title='AI Engineer',
                company='ProductCo',
                location='Bengaluru, India',
                description=f'Build LLM & RAG systems in Python and FastAPI. {years_text}',
                apply_url='https://jobs.lever.co/productco/exp-1',
                work_mode='hybrid',
                employment_type='FullTime',
            ))
            record['category'] = 'product'
            result = assess(record, self.default_profile)
            self.assertEqual(result['status'], 'review', msg=years_text)
        five_plus = dict(record, description='Build LLM systems in Python. 5+ years experience required.')
        self.assertEqual(assess(five_plus, self.default_profile)['status'], 'excluded')

    def test_workday_shard_rate_limit_key_and_cxs_fallback_on_robots_429(self):
        self.assertEqual(rate_limit_key('https://crowdstrike.wd5.myworkdayjobs.com/crowdstrikecareers'), 'wd5.myworkdayjobs.com')
        self.assertEqual(rate_limit_key('redhat.wd5.myworkdayjobs.com'), 'wd5.myworkdayjobs.com')
        self.assertEqual(parse_workday_target('workday:crowdstrike.wd5/crowdstrikecareers'), ('crowdstrike', 'wd5', 'crowdstrikecareers'))

        sleeps = []
        with patch.dict(os.environ, {'ROLEATLAS_WORKDAY_INTERVAL_SEC': '1.25'}), patch('engine.company_feeds.REQUEST_TIMES', {}), patch('engine.company_feeds.time.monotonic', side_effect=[10.0, 10.2]), patch('engine.company_feeds.time.sleep', side_effect=sleeps.append):
            pace_request('crowdstrike.wd5.myworkdayjobs.com')
            pace_request('redhat.wd5.myworkdayjobs.com')
        self.assertEqual(len(sleeps), 1)
        self.assertAlmostEqual(sleeps[0], 1.05, places=2)

        class FakeResp:
            def __init__(self, status, payload):
                self.status = status
                self._bytes = payload if isinstance(payload, bytes) else json.dumps(payload).encode('utf-8')
            def read(self, *_):
                return self._bytes
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass

        def fake_urlopen(req, timeout=20):
            url = req.full_url
            if url.endswith('/robots.txt'):
                return FakeResp(200, b'User-agent: *\nAllow: /\n')
            if url.endswith('/jobs'):
                return FakeResp(200, {'jobPostings': [{'title': 'AI Software Engineer', 'externalPath': '/job/Bengaluru/AI-Engineer_JR100', 'locationsText': 'Bengaluru, India'}]})
            return FakeResp(200, {'jobPostingInfo': {'jobDescription': '<p>Build Python RAG microservices. 1-2 years experience.</p>', 'location': 'Bengaluru, India', 'timeType': 'Full time'}})

        import openroles
        source = {'name': 'CrowdStrike Workday', 'company': 'CrowdStrike', 'kind': 'openroles', 'target': 'workday:crowdstrike.wd5/crowdstrikecareers', 'queries': ['India'], 'detail_limit': 5}
        with patch.dict(os.environ, {'ROLEATLAS_WORKDAY_INTERVAL_SEC': '0', 'ROLEATLAS_WORKDAY_BACKOFF_SEC': '0'}), \
             patch('openroles.fetch', side_effect=openroles.BoardError('robots.txt on crowdstrike.wd5.myworkdayjobs.com could not be read (HTTP 429)')), \
             patch('engine.company_feeds.urllib.request.urlopen', side_effect=fake_urlopen):
            res = fetch_openroles(source)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].title, 'AI Software Engineer')
        self.assertIn('RAG', res[0].description)

    def test_discovery_store_in_memory_cache_hits_and_invalidates_on_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = DiscoveryStore(Path(tmp) / 'cache.db')
            src = {'name': 'Fixture', 'kind': 'greenhouse', 'enabled': True, 'category': 'product'}
            store.save_source(src, [Job(
                source='Fixture', source_kind='greenhouse', external_id='1',
                title='AI Engineer', company='Fixture', location='Bengaluru, India',
                description='Python and RAG. 0-1 years experience.', apply_url='https://job-boards.greenhouse.io/fixture/jobs/1',
            )], self.default_profile)
            snap1 = store.snapshot(self.default_profile)
            self.assertEqual(snap1['counts']['found'], 1)
            job_id = snap1['jobs'][0]['id']
            with patch.object(store, '_build_records', wraps=store._build_records) as builder:
                self.assertEqual(store.get_job(job_id, self.default_profile)['title'], 'AI Engineer')
                self.assertEqual(store.snapshot(self.default_profile)['counts']['found'], 1)
                self.assertEqual(builder.call_count, 0)
            # Mutate DB directly via store.connect() and confirm cache invalidation
            with store.connect() as conn:
                conn.execute('DELETE FROM jobs')
            self.assertEqual(store.snapshot(self.default_profile)['counts']['found'], 0)

    def test_resumemaker_bridge_push_and_status_pull(self):
        received_batches = []

        class MockSidecar(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                if self.path == '/api/jobs/status-map':
                    body = json.dumps({'stripe:42': {'id': 'uuid-1', 'stage': 'submitted', 'atsPlatform': 'greenhouse', 'jobUrl': 'https://job-boards.greenhouse.io/stripe/jobs/42', 'companyName': 'Stripe', 'jobTitle': 'AI Engineer'}}).encode()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(body)
            def do_POST(self):
                if self.path == '/api/jobs/ingest-batch':
                    length = int(self.headers.get('Content-Length', 0))
                    payload = json.loads(self.rfile.read(length).decode())
                    received_batches.append(payload)
                    body = json.dumps({'addedCount': len(payload.get('jobs', []))}).encode()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(body)

        server = HTTPServer(('127.0.0.1', 0), MockSidecar)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)

        with tempfile.TemporaryDirectory() as tmp:
            store = DiscoveryStore(Path(tmp) / 'disc.db')
            app_db = Path(tmp) / 'apps.db'
            src = {'name': 'Stripe', 'kind': 'greenhouse', 'enabled': True, 'category': 'product'}
            store.save_source(src, [Job(
                source='Stripe', source_kind='greenhouse', external_id='42',
                title='AI Engineer', company='Stripe', location='Bengaluru, India',
                description='Python, LLMs, RAG. 0-2 years experience.',
                apply_url='https://job-boards.greenhouse.io/stripe/jobs/42',
            )], self.default_profile)

            target = f'http://127.0.0.1:{server.server_port}'
            with patch.dict(os.environ, {'ROLEATLAS_APPLICATIONS_DB': str(app_db)}):
                report = push_jobs_to_resumemaker(store, profile=self.default_profile, target_url=target)
            self.assertEqual(report['pushedCount'], 1)
            self.assertEqual(report['addedCount'], 1)
            self.assertEqual(received_batches[0]['jobs'][0]['externalId'], 'stripe:42')
            self.assertEqual(received_batches[0]['jobs'][0]['atsPlatform'], 'greenhouse')
            self.assertEqual(report['statusSync']['submittedSyncedCount'], 1)
            with self.assertRaises(ValueError):
                validate_loopback_target('https://evil.example.com')


if __name__ == '__main__':
    unittest.main()
