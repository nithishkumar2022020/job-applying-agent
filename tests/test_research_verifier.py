import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from engine.discovery import DiscoveryStore
from engine.research_verifier import ResearchVerifier
from test_discovery import PROFILE


class ResearchVerifierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        (self.base / 'config').mkdir()
        (self.base / 'config/employers.json').write_text(json.dumps({'employers': [dict(id='fixture', name='Fixture', category='product', homepage='https://fixture.example.invalid')]}))
        (self.base / 'config/discovery_sources.json').write_text(json.dumps({'sources': []}))
        self.store = DiscoveryStore(self.base / 'jobs.db')
        self.verifier = ResearchVerifier(self.base, self.store)
        self.url = 'https://careers.fixture.example.invalid/jobs/123'
        self.candidate = dict(employer_id='fixture', company='Fixture', title='Graduate AI Engineer', url=self.url)
        self.posting = dict(**{'@type': 'JobPosting'}, title='Graduate AI Engineer', url=self.url,
                            description='Build Python APIs and RAG applications. 0 years experience. Full time. Work on-site. ' * 3,
                            employmentType='FULL_TIME', jobLocation={'address': {'addressLocality': 'Noida', 'addressCountry': 'IN'}})

    def verify(self, html=None):
        html = html if html is not None else '<script type="application/ld+json">' + json.dumps(self.posting) + '</script>'
        with patch('engine.research_verifier.read_structured_page', return_value=(html, self.url)):
            return self.verifier.verify(self.candidate, PROFILE)

    def test_structured_evidence_imports_real_job_not_search_snippet(self):
        self.candidate['discovery_note'] = 'Guaranteed 20 LPA and no experience required'
        result = self.verify()
        self.assertEqual(result['status'], 'verified_review')
        job = self.store.get_job(result['job_id'], PROFILE)
        self.assertEqual(job['employment_fit'], 'full_time')
        self.assertNotIn('20 LPA', job['description'])
        self.assertIsNone(job['annual_salary_inr'])
        self.assertEqual(result['evidence'][0]['source_url'], self.url)

    def test_hard_exclusions_stay_authoritative(self):
        for title in ['Technical Support Engineer', 'Sales Engineer', 'AI Engineer Intern', 'Senior AI Engineer']:
            self.posting['title'] = self.candidate['title'] = title
            self.assertEqual(self.verify()['status'], 'excluded', title)
        self.posting['title'] = self.candidate['title'] = 'Graduate AI Engineer'
        self.posting['description'] = 'Python developer. Requires 3 years of professional experience.'
        self.assertEqual(self.verify()['status'], 'excluded')

    def test_unverified_owner_is_not_fetched(self):
        for url in ['http://careers.fixture.example.invalid/jobs/123', 'https://127.0.0.1/jobs/123',
                    'https://fixture.example.invalid.evil.invalid/jobs/123', 'https://fixture.example.invalid:8080/jobs/123']:
            self.candidate['url'] = url
            with patch('engine.research_verifier.read_structured_page') as fetch:
                self.assertEqual(self.verifier.verify(self.candidate, PROFILE)['status'], 'needs_review')
                fetch.assert_not_called()

    def test_ats_tenant_must_belong_to_employer(self):
        (self.base / 'config/discovery_sources.json').write_text(json.dumps({'sources': [dict(kind='lever', slug='fixture', employer_id='fixture')]}))
        self.candidate['url'] = 'https://jobs.lever.co/fixture/123'
        self.assertIn('jobs.lever.co', self.verifier.source(self.candidate)['allowed_hosts'])
        self.candidate['url'] = 'https://jobs.lever.co/other/123'
        with self.assertRaises(ValueError):
            self.verifier.source(self.candidate)

    def test_missing_details_title_mismatch_expiry_and_redirect_are_not_imported(self):
        self.assertEqual(self.verify('<h1>Graduate AI Engineer</h1><p>Join our talent network</p>')['status'], 'needs_review')
        self.posting['title'] = 'Different Job'
        self.assertEqual(self.verify()['status'], 'needs_review')
        self.posting['title'] = self.candidate['title']
        self.posting['validThrough'] = '2020-01-01T00:00:00Z'
        self.assertEqual(self.verify()['status'], 'closed')
        with patch('engine.research_verifier.read_structured_page', return_value=('<h1>Jobs</h1>', 'https://fixture.example.invalid/careers')):
            self.assertEqual(self.verifier.verify(self.candidate, PROFILE)['status'], 'needs_review')
        self.assertEqual(self.store.snapshot(PROFILE)['jobs'], [])

    def test_access_failure_does_not_delete_cached_job(self):
        result = self.verify()
        for status in [403, 429, 404]:
            with patch('engine.research_verifier.read_structured_page', side_effect=urllib.error.HTTPError(self.url, status, 'fixture', {}, io.BytesIO())):
                failed = self.verifier.verify(self.candidate, PROFILE)
            self.assertEqual(failed['status'], 'access_blocked' if status in [403, 429] else 'needs_review')
            self.assertTrue(self.store.get_job(result['job_id'], PROFILE)['active'])

    def test_semantic_role_ignores_navigation_and_company_ai(self):
        html = '<nav>Python RAG FastAPI</nav><h1>Graduate AI Engineer</h1><div itemprop="jobLocation">Noida, India</div><div itemprop="description">Build Python and RAG systems. Fresh graduates welcome. On-site full time. ' + 'Implement APIs and unit tests. ' * 5 + '</div>'
        self.assertEqual(self.verify(html)['status'], 'verified_review')
        html = '<nav>Python RAG FastAPI</nav><h1>Graduate AI Engineer</h1><footer>' + 'Build RAG Python applications. ' * 20 + '</footer>'
        self.assertEqual(self.verify(html)['status'], 'needs_review')

    def test_partial_research_never_retires_other_positions(self):
        first = self.verify()
        self.candidate['url'] = self.url = self.posting['url'] = self.url.replace('123', '456')
        second = self.verify()
        self.assertNotEqual(first['job_id'], second['job_id'])
        self.assertTrue(self.store.get_job(first['job_id'], PROFILE)['active'])
