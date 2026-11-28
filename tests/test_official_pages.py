import json
import unittest
import urllib.error
from unittest.mock import patch

from engine.official_pages import fetch_accenture_pages, fetch_qualcomm_positions


ACCENTURE_URL = 'https://www.accenture.com/in-en/careers/jobdetails?id=AIOC-FIXTURE_en&title=AI'


class OfficialPageTests(unittest.TestCase):
    def test_accenture_reads_live_role_not_navigation_or_education_years(self):
        content = '<h1>AI/ML Computational Science Associate</h1><p>Job No. AIOC-FIXTURE | Pune</p><p>Save this job</p><h2>Job Description</h2><p>Python. Years of Experience: 0 to 1 year. Qualifications: BE/BTech.</p><h2>Additional Information</h2>'
        source = {'name': 'Accenture official', 'listings': [{'url': ACCENTURE_URL}]}
        with patch('engine.official_pages.read_public', return_value=(content, ACCENTURE_URL)):
            jobs = fetch_accenture_pages(source)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].location, 'Pune')
        self.assertIn('0 to 1 year', jobs[0].description)
        self.assertEqual(jobs[0].title, 'AI/ML Computational Science Associate')

    def test_expired_redirect_does_not_become_fake_job(self):
        source = {'name': 'Accenture official', 'listings': [{'url': ACCENTURE_URL}]}
        with patch('engine.official_pages.read_public', return_value=('<h1>Search jobs</h1>', 'https://www.accenture.com/in-en/careers/jobsearch')):
            self.assertEqual(fetch_accenture_pages(source), [])

    def test_qualcomm_preserves_real_unknown_experience_and_office_mode(self):
        response = {'status': 200, 'data': {'id': 446721997186, 'name': 'Associate Engineer', 'locations': ['Bangalore, India'], 'jobDescription': '<p>Bachelor degree in Engineering. Software development.</p>', 'workLocationOption': 'onsite'}}
        with patch('engine.official_pages.read_public', return_value=(json.dumps(response), 'https://careers.qualcomm.com/api/pcsx/position_details')):
            jobs = fetch_qualcomm_positions({'name': 'Qualcomm official', 'position_ids': ['446721997186']})
        self.assertEqual(jobs[0].work_mode, 'onsite')
        self.assertEqual(jobs[0].company, 'Qualcomm')
        self.assertNotIn('0 years', jobs[0].description)
        self.assertIsNone(jobs[0].salary_text)

    def test_rate_limit_is_reported_not_retried_or_declared_empty(self):
        error = urllib.error.HTTPError('https://careers.qualcomm.com', 429, 'Rate limited', {}, None)
        with patch('engine.official_pages.read_public', side_effect=error) as read:
            with self.assertRaises(urllib.error.HTTPError):
                fetch_qualcomm_positions({'name': 'Qualcomm official', 'position_ids': ['446721997186']})
        self.assertEqual(read.call_count, 1)

    def test_invalid_or_foreign_urls_rejected(self):
        with self.assertRaises(ValueError):
            fetch_accenture_pages({'name': 'Fake', 'listings': [{'url': 'https://evil.invalid/careers/jobdetails?id=FIXTURE'}]})
        with self.assertRaises(ValueError):
            fetch_qualcomm_positions({'name': 'Fake', 'position_ids': ['../private']})


if __name__ == '__main__':
    unittest.main()
