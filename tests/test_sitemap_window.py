import unittest
from dataclasses import asdict
from unittest.mock import patch

from openroles.models import Job as PublicJob
from engine.company_feeds import fetch_openroles, result_for, openroles_job
from engine.job_evidence import annual_compensation


class SitemapWindowTests(unittest.TestCase):
    def setUp(self):
        self.source = dict(name='Fixture official careers', company='Fixture', kind='openroles',
                           target='careersite:https://example.invalid/careers', detail_limit=1)
        self.old = 'https://example.invalid/careers/jobs/old'
        self.new = 'https://example.invalid/careers/jobs/new'
        self.selections = []

    def reader(self, token, queries, limit, skip, report):
        selected = [url for url in (self.old, self.new) if not skip(url)][:limit]
        self.selections.extend(selected)
        report.update(pages_listed=2, pages_read=len(selected), page_errors={})
        return [PublicJob(id=url.rsplit('/', 1)[-1], ats='careersite', board=token, title='Graduate Python Engineer',
                          url=url, location='Noida, India', employment_type='FULL_TIME', description='Python. 0-1 years experience.',
                          deadline='2027-01-31', salary_min=600000, salary_currency='INR', salary_period='year') for url in selected]

    def test_sitemap_windows_rotate_past_known_urls_without_claiming_completeness(self):
        self.source['_known_detail_urls'] = [self.old]
        with patch('openroles.providers.careersite.job_pages', return_value=[(self.old, ''), (self.new, '')]), patch('openroles.providers.careersite.fetch', side_effect=self.reader):
            result = result_for(self.source, fetch_openroles(self.source))
        self.assertEqual(self.selections, [self.new])
        self.assertFalse(result.listings_complete)
        self.assertFalse(result.details_complete)
        self.assertEqual(result.coverage_scope, 'sitemap_window')
        self.assertEqual(result.deferred_count, 1)
        self.assertEqual(result.jobs[0].employment_type, 'FULL_TIME')
        self.assertEqual(result.jobs[0].valid_through, '2027-01-31')
        self.assertEqual(result.jobs[0].compensation['minimum'], 600000)
        self.assertEqual(annual_compensation(asdict(result.jobs[0]))[0], 600000)

    def test_all_known_recent_urls_can_be_deferred_without_false_closure(self):
        self.source.update(_known_detail_urls=[self.old, self.new], _recent_detail_urls=[self.old, self.new])
        with patch('openroles.providers.careersite.job_pages', return_value=[(self.old, ''), (self.new, '')]), patch('openroles.providers.careersite.fetch', side_effect=self.reader):
            result = fetch_openroles(self.source)
        self.assertFalse(result.jobs)
        self.assertFalse(result.listings_complete)
        self.assertEqual(result.deferred_count, 2)

    def test_multicountry_pay_is_not_assigned_to_india(self):
        item = PublicJob(id='x', ats='careersite', board='fixture', title='Python Engineer', url=self.new,
                         location='Noida, India; London, UK', locations=['Noida, India', 'London, UK'],
                         salary_min=600000, salary_currency='INR', salary_period='year')
        self.assertFalse(openroles_job(self.source, item).compensation)


if __name__ == '__main__':
    unittest.main()
