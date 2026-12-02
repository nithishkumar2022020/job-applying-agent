import copy
import unittest
from engine.apply_profile import export_apply_profile,validate_extra_profile
from engine.profile_sync import synced_profile


HISTORY=dict(employment=[dict(id='work-one',company='Fixture Fulltime',title='AI Engineer',employment_type='full_time',start_month='2025-07',end_month='2025-12',confirmed=True),dict(id='intern-two',company='Fixture Internship',title='Intern',employment_type='internship',start_month='2024-01',end_month='2024-07',confirmed=False)],education=[dict(id='degree-one',institution='Fixture College',degree='B.Tech',field_of_study='ECE',start_month='2021-08',end_month='2025-05',gpa=8.4,gpa_scale=10,confirmed=True)])


class ProfileRecordTests(unittest.TestCase):
    def test_order_confirmation_and_revision_survive_sync_without_recalculating_tenure(self):
        profile=dict(personal=dict(first_name='Fixture'),skills_and_experience=dict(full_time_months=6),application_history=copy.deepcopy(HISTORY))
        validate_extra_profile(profile)
        exported=export_apply_profile(profile)
        self.assertEqual(exported['fields']['full_time_years'],'0.5')
        self.assertFalse(exported['records']['employment'][1]['confirmed'])
        self.assertEqual(exported['records']['employment'][1]['id'],'intern-two')
        first=synced_profile(profile)['revision'];profile['application_history']['employment'][1]['confirmed']=True
        self.assertNotEqual(synced_profile(profile)['revision'],first)
        self.assertEqual(export_apply_profile(profile)['fields']['full_time_years'],'0.5')

    def test_invalid_dates_identity_and_confirmation_rejected(self):
        for name,value in [('start_month','2025-13'),('end_month','2024-01'),('current',True),('confirmed','yes'),('id','bad space'),('employment_type','guess'),('company','')]:
            history=copy.deepcopy(HISTORY);history['employment'][0][name]=value
            with self.subTest(name=name):
                with self.assertRaises(ValueError):validate_extra_profile(dict(application_history=history))
        history=copy.deepcopy(HISTORY);history['employment'][1]['id']='work-one'
        with self.assertRaises(ValueError):validate_extra_profile(dict(application_history=history))

    def test_grade_scale_unknown_extra_fields_and_large_arrays_rejected(self):
        for change in [dict(gpa=11),dict(gpa_scale=0),dict(gpa=True),dict(secret='not allowed')]:
            history=copy.deepcopy(HISTORY);history['education'][0].update(change)
            with self.assertRaises(ValueError):validate_extra_profile(dict(application_history=history))
        with self.assertRaises(ValueError):validate_extra_profile(dict(application_history=dict(employment=[{}]*21)))
