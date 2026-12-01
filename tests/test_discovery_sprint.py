import json
import unittest
from unittest.mock import patch

from engine.apply_profile import export_apply_profile
from engine.company_feeds import detail_candidate
from engine.employer_discovery import inspect_employer


class DiscoverySprintTests(unittest.TestCase):
    def test_company_suffix_does_not_prevent_engineering_detail_fetch(self):
        source=dict(company='Principal Support Services',_excluded_states=['Telangana','Andhra Pradesh'])
        self.assertTrue(detail_candidate('Graduate Software Engineer, Principal Support Services','Noida, India',source,'1'))
        self.assertFalse(detail_candidate('Technical Support Engineer, Principal Support Services','Noida, India',source,'2'))

    def test_extension_uses_explicit_fulltime_months_not_internship_inflated_total(self):
        profile=dict(skills_and_experience=dict(full_time_months=6,total_years_experience=2,internship_months_minimum=18))
        fields=export_apply_profile(profile)['fields']
        self.assertEqual(fields['full_time_years'],'0.5')
        self.assertEqual(fields['full_time_months'],'6')
        profile['skills_and_experience']['full_time_months']=0
        self.assertEqual(export_apply_profile(profile)['fields']['full_time_years'],'0.0')

    def test_single_jobposting_is_not_promoted_as_an_entire_employer_board(self):
        html='<script type="application/ld+json">'+json.dumps({'@type':'JobPosting','title':'Remote Contract Trader','url':'https://careers.fixture.invalid/jobs/one'})+'</script>'
        with patch('engine.employer_discovery.public_html',return_value=(html,'https://careers.fixture.invalid/jobs/one')):
            result=inspect_employer(dict(homepage='https://careers.fixture.invalid/jobs/one'))
        self.assertEqual(result['verification_status'],'position_page_observed')
        self.assertFalse(result['boards'])
        self.assertTrue(result['remaining_manual_gap'])
        self.assertEqual(result['position_pages'][0]['coverage_scope'],'position_watchlist')
