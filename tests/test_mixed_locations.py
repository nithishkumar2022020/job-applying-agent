import unittest
from dataclasses import asdict

from engine.company_feeds import detail_candidate
from engine.discovery import assess
from test_discovery import PROFILE, job


class MixedLocationTests(unittest.TestCase):
    def test_mixed_requisition_is_retained_once_with_warning_not_confirmed_fit(self):
        record = asdict(job(location='Bengaluru, India; Hyderabad, India', description='Build Python RAG APIs. 0 years professional experience. Work on-site. Full time.'))
        result = assess(dict(record, category='mnc'), PROFILE)
        self.assertNotEqual(result['status'], 'excluded')
        self.assertTrue(result['mixed_locations'])
        self.assertFalse(result['office_experience_confirmed'])
        self.assertEqual(result['allowed_location_states'], ['Karnataka'])
        self.assertIn('Telangana', result['excluded_location_states'])
        self.assertTrue(any('not guaranteed' in warning for warning in result['warnings']))

    def test_excluded_only_or_remote_stays_excluded(self):
        for location, mode in [('Hyderabad, India', 'hybrid'), ('Visakhapatnam, India', 'onsite'),
                               ('Bengaluru, India; Hyderabad, India', 'remote')]:
            result = assess(dict(asdict(job(location=location, work_mode=mode)), category='mnc'), PROFILE)
            self.assertEqual(result['status'], 'excluded')

    def test_detail_priority_does_not_drop_mixed_locations_or_recruiting_team_suffix(self):
        source = dict(_excluded_states=['Telangana', 'Andhra Pradesh'])
        self.assertTrue(detail_candidate('Graduate AI Engineer', 'Bengaluru, Hyderabad, India', source, '1'))
        self.assertFalse(detail_candidate('Graduate AI Engineer', 'Hyderabad, India', source, '2'))
        self.assertTrue(detail_candidate('Software Dev Engineer I, Amazon University Talent Acquisition', 'Bengaluru, India', source, '3'))
