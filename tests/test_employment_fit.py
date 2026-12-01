import unittest
import tempfile
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from engine.company_feeds import fetch_ashby, fetch_lever
from engine.discovery import assess, DiscoveryStore
from test_discovery import PROFILE, SOURCE, job


class EmploymentFitTests(unittest.TestCase):
    def evaluate(self, **updates):
        return assess(dict(asdict(job(**updates)), category='mnc'), PROFILE)

    def test_non_permanent_titles_override_full_time_hours(self):
        for title in ['AI Engineer Intern', 'AI Engineering Internship', 'Apprentice - Engineer',
                      'Software Engineer Apprenticeship', 'Python Developer (Part-time)',
                      'Contract AI Engineer', 'Freelance Python Developer', 'Temporary Software Engineer',
                      'AI Volunteer', 'AI Engineer - Fixed-term']:
            with self.subTest(title=title):
                self.assertEqual(self.evaluate(title=title)['status'], 'excluded')

    def test_structured_commitments_reject_generic_titles(self):
        for employment in ['Intern', 'Internship', 'Apprenticeship', 'PartTime', 'Contract', 'Temporary', 'Freelance', 'Volunteer', 'FullTime / Contract']:
            with self.subTest(employment=employment):
                self.assertEqual(self.evaluate(employment_type=employment)['status'], 'excluded')

    def test_explicit_description_type_overrides_broad_title(self):
        for description in ['Employment type: Part-time. Python.', 'This is a six-month internship. Python.',
                            'Job type: Contract. Python.', 'This position is a full-time internship. Python.',
                            'This is a temporary role. Python.']:
            self.assertEqual(self.evaluate(description=description)['status'], 'excluded')

    def test_regular_graduate_and_trainee_jobs_stay(self):
        for title in ['Graduate Software Engineer', 'Graduate Engineer Trainee', 'Internal Tools Software Engineer']:
            self.assertNotEqual(self.evaluate(title=title)['status'], 'excluded')

    def test_past_experience_or_future_conversion_is_not_current_type(self):
        for description in ['Python. Prior internship experience preferred. Full-time position.',
                            'Python. Manage contract testing and mentor interns. Employment type: Full time.',
                            'Python. This role is a permanent position supporting contract management software.']:
            self.assertNotEqual(self.evaluate(description=description)['status'], 'excluded')
        self.assertEqual(self.evaluate(title='AI Intern', description='Python. Conversion to a permanent full-time role possible.')['status'], 'excluded')

    def test_missing_employment_type_is_unknown_not_confirmed(self):
        result = self.evaluate(employment_type='')
        self.assertEqual(result['employment_fit'], 'unknown')
        self.assertEqual(result['status'], 'review')
        self.assertTrue(any('employment type unconfirmed' in warning for warning in result['warnings']))

    def test_documented_ats_commitment_fields_are_preserved(self):
        source = {'name': 'Fixture', 'slug': 'fixture'}
        with patch('engine.company_feeds.fetch_json', return_value=[{'id': '1', 'text': 'AI Engineer', 'categories': {'commitment': 'Internship'}}]):
            self.assertEqual(fetch_lever(source)[0].employment_type, 'Internship')
        with patch('engine.company_feeds.fetch_json', return_value={'jobs': [{'id': '1', 'title': 'AI Engineer', 'employmentType': 'PartTime'}]}):
            self.assertEqual(fetch_ashby(source)[0].employment_type, 'PartTime')

    def test_current_commitment_overrides_old_cached_details(self):
        with tempfile.TemporaryDirectory() as directory:
            store = DiscoveryStore(Path(directory) / 'fixture.db')
            store.save_source(SOURCE, [job(employment_type='FullTime')], PROFILE)
            store.save_source(SOURCE, [job(description='', employment_type='PartTime')], PROFILE)
            record = store.snapshot(PROFILE, include_excluded=True)['jobs'][0]
            self.assertEqual(record['employment_fit'], 'part_time')
            self.assertEqual(record['status'], 'excluded')


if __name__ == '__main__':
    unittest.main()
