import unittest
from unittest.mock import patch

from engine.company_feeds import fetch_smartrecruiters, fetch_ashby


class FeedPaginationTests(unittest.TestCase):
    def test_later_listing_timeout_preserves_earlier_metadata(self):
        item = {'id': '1', 'name': 'Junior Python Engineer', 'location': {'country': 'in', 'city': 'Noida'}}
        with patch('engine.company_feeds.fetch_json', side_effect=[{'content': [item], 'totalFound': 101}, RuntimeError('timeout')]):
            result = fetch_smartrecruiters({'name': 'Fixture', 'slug': 'fixture', 'detail_limit': 0})
        self.assertEqual(len(result), 1)
        self.assertFalse(result.listings_complete)
        self.assertIn('timeout', result.errors[0])

    def test_detail_budget_preserves_every_india_listing(self):
        items = [{'id': str(index), 'name': 'Junior Python Engineer', 'location': {'country': 'in', 'city': 'Noida'}} for index in range(3)]
        detail = {'name': 'Junior Python Engineer', 'location': {'city': 'Noida'}, 'jobAd': {'sections': {'jobDescription': {'text': 'Python. 0–2 years experience.'}}}, 'applyUrl': 'https://example.invalid/1'}
        with patch('engine.company_feeds.fetch_json', side_effect=[{'content': items, 'totalFound': 3}, detail]):
            result = fetch_smartrecruiters({'name': 'Fixture', 'slug': 'fixture', 'detail_limit': 1})
        self.assertEqual(len(result), 3)
        self.assertTrue(result.listings_complete)
        self.assertFalse(result.details_complete)
        self.assertEqual(result.deferred_count, 2)
        self.assertTrue(all(job.apply_url for job in result))

    def test_detail_error_keeps_metadata(self):
        item = {'id': '1', 'name': 'Junior Python Engineer', 'location': {'country': 'in', 'city': 'Noida'}}
        with patch('engine.company_feeds.fetch_json', side_effect=[{'content': [item], 'totalFound': 1}, RuntimeError('HTTP 403')]):
            result = fetch_smartrecruiters({'name': 'Fixture', 'slug': 'fixture'})
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].details_status, 'deferred')
        self.assertIn('403', result.errors[0])

    def test_ashby_structured_salary_does_not_guess_multilocation_pay(self):
        item = dict(id='123', title='Python Engineer', location='Noida, India', workplaceType='Hybrid', compensation={'summaryComponents': [{'compensationType': 'Salary', 'currencyCode': 'INR', 'interval': '1 YEAR', 'minValue': 600000}]})
        with patch('engine.company_feeds.fetch_json', return_value={'jobs': [item]}):
            self.assertEqual(fetch_ashby({'name': 'Fixture', 'slug': 'fixture'})[0].compensation['minimum'], 600000)
        item['secondaryLocations'] = [{'location': 'London'}]
        with patch('engine.company_feeds.fetch_json', return_value={'jobs': [item]}):
            self.assertFalse(fetch_ashby({'name': 'Fixture', 'slug': 'fixture'})[0].compensation)

    def test_incomplete_listing_page_cannot_retire_existing_jobs(self):
        with patch('engine.company_feeds.fetch_json', return_value={'content': [], 'totalFound': 300}):
            result = fetch_smartrecruiters({'name': 'Fixture', 'slug': 'fixture', 'max_pages': 1})
            self.assertFalse(result.listings_complete)
            self.assertIn('absent cached records were not retired', result.errors[0])

    def test_support_metadata_is_retained_without_spending_detail_budget(self):
        item = {'id': '123', 'name': 'IT Product Support', 'location': {'country': 'in'}}
        detail = {'name': item['name'], 'location': {'city': 'Bangalore'}, 'jobAd': {'sections': {
            'jobDescription': {'text': 'Python. Fresh graduates are encouraged to apply.'}}}, 'applyUrl': 'https://example.invalid/123'}
        with patch('engine.company_feeds.fetch_json', side_effect=[{'content': [item], 'totalFound': 1}, detail]) as fetch:
            jobs = fetch_smartrecruiters({'name': 'Fixture', 'slug': 'fixture'})
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, 'IT Product Support')
        self.assertEqual(jobs[0].details_status, 'deferred')
        self.assertEqual(fetch.call_count, 1)
