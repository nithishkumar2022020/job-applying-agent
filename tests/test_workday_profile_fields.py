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
