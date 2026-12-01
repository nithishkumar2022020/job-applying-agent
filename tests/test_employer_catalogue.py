import unittest
from unittest.mock import patch

from engine.employer_catalogue import NeysaPage, fetch_employer_catalogue, neysa_identity


URL = 'https://neysa.ai/careers/job-openings/'
SOURCE = dict(name='Native fixture', company='Neysa', target=URL, kind='employer_catalogue', detail_limit=2)
CARD = '<div class="job-card"><h3 class="job-title">AI Engineer</h3><span class="details-highlight">Mumbai</span><a href="' + URL + '?job_id=123">Details</a></div>'
DETAIL = '<h1 class="job-title">AI Engineer</h1><div class="detail-item"><span class="label">Type</span><span class="value">Full-time</span></div><div class="detail-item"><span class="label">Location</span><span class="value">Mumbai (On-site)</span></div><div class="detail-item"><span class="label">Minimum qualifications</span><span class="value">B.Tech</span></div><div class="job-description"><h2>Requirements</h2><p>0–1 years experience with Python and LLM application deployment.</p></div>'


class EmployerCatalogueTests(unittest.TestCase):
    def test_native_cards_and_exact_details_with_independent_qualifications(self):
        with patch('engine.employer_catalogue.read_page', side_effect=[(CARD, URL), (DETAIL, URL + '?job_id=123')]):
            result = fetch_employer_catalogue(SOURCE)
        self.assertEqual(len(result.jobs), 1)
        job = result.jobs[0]
        self.assertEqual(job.external_id, '123')
        self.assertEqual(job.employment_type, 'Full-time')
        self.assertEqual(job.work_mode, 'onsite')
        self.assertIn('B.Tech', job.description)
        self.assertEqual(job.details_status, 'available')
        self.assertFalse(result.listings_complete)
        self.assertEqual(result.coverage_scope, 'employer_page')

    def test_budget_zero_preserves_metadata_not_marketing_evidence(self):
        with patch('engine.employer_catalogue.read_page', return_value=('<p>Python AI marketing</p>' + CARD, URL)):
            result = fetch_employer_catalogue({**SOURCE, 'detail_limit': 0})
        self.assertEqual(result.deferred_count, 1)
        self.assertEqual(result.jobs[0].description, '')
        self.assertEqual(result.jobs[0].work_mode, '')
        self.assertEqual(result.jobs[0].employment_type, '')

    def test_wrong_title_or_redirect_retains_uncertain_metadata(self):
        for content, final in [(DETAIL.replace('AI Engineer', 'Sales Manager'), URL + '?job_id=123'), (DETAIL, URL + '?job_id=999')]:
            with patch('engine.employer_catalogue.read_page', side_effect=[(CARD, URL), (content, final)]):
                result = fetch_employer_catalogue(SOURCE)
            self.assertEqual(result.jobs[0].description, '')
            self.assertTrue(result.errors)

    def test_missing_cards_is_failure_not_complete_empty_scan(self):
        with patch('engine.employer_catalogue.read_page', return_value=('<p>Loading jobs...</p>', URL)):
            with self.assertRaises(ValueError):
                fetch_employer_catalogue(SOURCE)

    def test_only_explicit_reviewed_requisition_urls(self):
        self.assertEqual(neysa_identity(URL + '?job_id=123'), '123')
        for url in (URL + '?job_id=123&token=private', URL + '?job_id=123&token=', 'https://[', URL + '?job_id=1&job_id=2', URL.replace('neysa.ai', 'neysa.ai.invalid') + '?job_id=1', URL + '?job_id=1#different', URL + '?job_id=abc'):
            self.assertIsNone(neysa_identity(url))

    def test_detail_failure_and_duplicate_cards_keep_one_requisition(self):
        with patch('engine.employer_catalogue.read_page', side_effect=[(CARD + CARD, URL), OSError('offline')]):
            result = fetch_employer_catalogue(SOURCE)
        self.assertEqual(len(result.jobs), 1)
        self.assertEqual(result.deferred_count, 1)
        self.assertTrue(result.errors)

    def test_host_and_company_configuration_cannot_be_repointed(self):
        for source in ({**SOURCE, 'company': 'Other'}, {**SOURCE, 'target': 'https://private.invalid/'}):
            with patch('engine.employer_catalogue.read_page') as reader:
                with self.assertRaises(ValueError):
                    fetch_employer_catalogue(source)
                reader.assert_not_called()
