import unittest
from copy import deepcopy

from engine.apply_profile import export_apply_profile, validate_extra_profile
from engine.profile_sync import synced_profile


class WorkdayProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = dict(personal=dict(middle_name='Middle',phone_country_code='+91',address_line2='Block B',languages=['English','Hindi']),
                            socials=dict(portfolio='https://portfolio.example.invalid'),
                            education=dict(degree='Bachelor of Technology',field_of_study='ECE',institution='Fixture University',gpa=8.4,gpa_scale=10),
                            employment=dict(status='employed',current_employer='Fixture Company',current_job_title='AI Engineer'),
                            career_details=dict(available_start_date='2026-12-10'))

    def test_saved_fields_are_in_synced_allowlist_without_inventing_unknown_values(self):
        validate_extra_profile(self.profile)
        fields = synced_profile(self.profile)['profile']['fields']
        for key, expected in dict(middle_name='Middle',address_line2='Block B',portfolio='https://portfolio.example.invalid',institution='Fixture University',degree='Bachelor of Technology',gpa='8.4',gpa_scale='10',languages='English, Hindi',current_employer='Fixture Company',current_job_title='AI Engineer',available_start_date='2026-12-10').items():
            self.assertEqual(fields[key], expected)
        self.assertNotIn('current_employer', export_apply_profile({})['fields'])
        self.profile['employment']['status'] = 'not_employed'
        fields = export_apply_profile(self.profile)['fields']
        self.assertNotIn('current_employer', fields)
        self.assertNotIn('current_job_title', fields)

    def test_invalid_values_are_rejected_without_converting_or_guessing(self):
        changes = [('education','gpa',11),('education','gpa_scale',0),('education','gpa',True),('personal','languages','English'),('socials','portfolio','javascript:alert(1)'),('socials','portfolio','https://user:secret@example.invalid'),('career_details','available_start_date','2026-02-30'),('employment','status','maybe')]
        for section, key, value in changes:
            with self.subTest(key=key, value=value):
                profile = deepcopy(self.profile)
                profile[section][key] = value
                with self.assertRaises(ValueError):
                    validate_extra_profile(profile)

    def test_compensation_preferences_preserve_negotiability_range_and_no_single_number(self):
        self.profile['career_details'].update(current_ctc_inr=420000,expected_ctc_inr=None,expected_compensation=dict(currency='INR',period='year',preference='negotiable_then_range',fallback_min_inr=500000,fallback_max_inr=900000,single_amount_policy='ask_candidate'))
        self.profile['work_authorization']=dict(authorized_to_work=True,authorized_countries=['India'],requires_sponsorship_now=False,requires_sponsorship_future=False,sponsorship_scope_countries=['India'])
        validate_extra_profile(self.profile)
        fields=export_apply_profile(self.profile)['fields']
        self.assertNotIn('expected_ctc_inr',fields)
        self.assertNotIn('requires_sponsorship_now',fields)
        self.assertIsNone(self.profile['career_details']['expected_ctc_inr'])
        for section,key,value in [('career_details','current_ctc_inr',True),('career_details','current_ctc_inr',float('nan')),('career_details','expected_ctc_inr',450000),('work_authorization','requires_sponsorship_now','no'),('work_authorization','sponsorship_scope_countries',[])]:
            with self.subTest(key=key):
                profile=deepcopy(self.profile);profile[section][key]=value
                with self.assertRaises(ValueError):validate_extra_profile(profile)
        for change in [dict(fallback_min_inr=1000000),dict(fallback_max_inr=True),dict(period='month'),dict(currency='USD'),dict(single_amount_policy='midpoint')]:
            with self.subTest(change=change):
                profile=deepcopy(self.profile);profile['career_details']['expected_compensation'].update(change)
                with self.assertRaises(ValueError):validate_extra_profile(profile)
