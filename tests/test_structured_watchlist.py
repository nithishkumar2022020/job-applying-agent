import io
import json
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from engine.official_pages import EmployerRedirect, fetch_structured_watchlist, read_structured_page


class StructuredWatchlistTests(unittest.TestCase):
    def test_semantic_watch_is_explicit_not_enabled_for_jsonld_sources(self):
        self.source['kind'] = 'official_role_pages'
        html = '<h1>Graduate AI Engineer</h1><div itemprop="jobLocation">Noida, India</div><div itemprop="description">' + 'Build Python RAG applications and APIs. ' * 6 + '</div>'
        with patch('engine.official_pages.read_structured_page', return_value=(html, self.url)):
            result = fetch_structured_watchlist(self.source)
        self.assertEqual(len(result.jobs), 1)
        self.assertEqual(result.jobs[0].source_kind, 'official_role_pages')
        self.source['kind'] = 'official_jsonld'
        with patch('engine.official_pages.read_structured_page', return_value=(html, self.url)):
            self.assertFalse(fetch_structured_watchlist(self.source).jobs)

    def setUp(self):
        self.url = 'https://employer.example.invalid/jobs/123'
        self.source = dict(name='Official fixture', company='Fixture', kind='official_jsonld',
                           allowed_hosts=['employer.example.invalid'], listings=[dict(url=self.url, title='Graduate AI Engineer')])
        self.posting = {'@context': 'https://schema.org', '@type': 'JobPosting', 'title': 'Graduate AI Engineer',
                        'url': self.url, 'description': '<p>Python. 0-1 years experience.</p>', 'employmentType': 'FULL_TIME',
                        'jobLocation': {'@type': 'Place', 'address': {'@type': 'PostalAddress', 'addressLocality': 'Noida', 'addressCountry': 'IN'}}}

    def html(self):
        return '<script type="application/ld+json">' + json.dumps(self.posting) + '</script>'

    def test_only_exact_real_structured_posting_is_imported(self):
        with patch('engine.official_pages.read_structured_page', return_value=(self.html(), self.url)):
            result = fetch_structured_watchlist(self.source)
        self.assertEqual(len(result.jobs), 1)
        self.assertEqual(result.jobs[0].employment_type, 'FULL_TIME')
        self.assertEqual(result.jobs[0].source_kind, 'official_jsonld')
        self.assertEqual(result.coverage_scope, 'position_watchlist')
        self.assertTrue(result.listings_complete)

    def test_unrelated_landing_page_or_missing_detail_is_not_a_listing(self):
        self.posting['url'] = 'https://employer.example.invalid/jobs/other'
        for html in [self.html(), '<h1>Careers</h1>Sign up to our talent pool']:
            with patch('engine.official_pages.read_structured_page', return_value=(html, self.url)):
                result = fetch_structured_watchlist(self.source)
            self.assertFalse(result.jobs)
            self.assertFalse(result.listings_complete)

    def test_freshteam_slug_alias_requires_same_tenant_and_position_id(self):
        self.source.update(allowed_hosts=['fixture.freshteam.com'], listings=[dict(url='https://fixture.freshteam.com/jobs/abc123/graduate-ai-engineer', title='Graduate AI Engineer')])
        self.posting['url'] = 'https://fixture.freshteam.com/jobs/abc123/Graduate%20AI%20Engineer'
        with patch('engine.official_pages.read_structured_page', return_value=(self.html(), self.source['listings'][0]['url'])):
            self.assertEqual(len(fetch_structured_watchlist(self.source)), 1)
        self.posting['url'] = 'https://other.freshteam.com/jobs/abc123/Graduate%20AI%20Engineer'
        with patch('engine.official_pages.read_structured_page', return_value=(self.html(), self.source['listings'][0]['url'])):
            self.assertFalse(fetch_structured_watchlist(self.source).jobs)

    def test_explicit_closed_signal_and_gone_are_not_access_failures(self):
        with patch('engine.official_pages.read_structured_page', return_value=('<p>This position has been filled</p>', self.url)):
            self.assertTrue(fetch_structured_watchlist(self.source).listings_complete)
        for status in [404, 410, 403, 429]:
            with patch('engine.official_pages.read_structured_page', side_effect=urllib.error.HTTPError(self.url, status, 'fixture', {}, io.BytesIO())):
                result = fetch_structured_watchlist(self.source)
            self.assertEqual(result.listings_complete, status in [404, 410])
            self.assertFalse(result.jobs)

    def test_reviewed_hosts_and_robots_are_not_bypassed(self):
        with self.assertRaises(ValueError):
            read_structured_page('http://employer.example.invalid/jobs/123', {'employer.example.invalid'})
        with patch('openroles._http.robots_allows', return_value=(False, 'robots disallow')), patch('urllib.request.build_opener') as opener:
            with self.assertRaises(ValueError):
                read_structured_page(self.url, {'employer.example.invalid'})
            opener.assert_not_called()
        handler = EmployerRedirect({'employer.example.invalid'})
        for url in ['http://employer.example.invalid/x', 'https://evil.invalid/x', 'https://user:secret@employer.example.invalid/x']:
            with self.assertRaises(ValueError):
                handler.redirect_request(urllib.request.Request(self.url), None, 302, '', {}, url)


if __name__ == '__main__':
    unittest.main()
