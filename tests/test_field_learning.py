import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from fastapi import FastAPI

from api.field_learning import learning_router
from engine.discovery import DiscoveryStore
from engine.field_learning import FieldLearning
from engine.profile_sync import ProfileSync, synced_profile

URL='https://jobs.ashbyhq.com/employer/role-one'
FIELD=dict(id='field-one',label='Candidate contact',context='Personal details',type='text',role='',adapter='input',options=[],constraints=[],reason_code='unmatched_label')


class FieldLearningTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.store=DiscoveryStore(Path(self.directory.name)/'jobs.db');self.learning=FieldLearning(self.store)
    def tearDown(self):self.directory.cleanup()
    def observe(self,field=None,url=URL):return self.learning.observe(url,[field or FIELD])[0]
    def test_approved_mapping_is_employer_scoped_and_requires_current_revision(self):
        question=self.observe();rule=self.learning.approve(question['question_id'],1,'mapping','email')
        self.assertEqual(self.observe(url=URL.replace('role-one','role-two'))['rule']['key'],'email')
        self.assertIsNone(self.observe(url=URL.replace('employer','other-employer'))['rule'])
        with self.assertRaises(ValueError):self.learning.approve(question['question_id'],1,'mapping','phone')
        self.learning.forget(rule['id']);self.assertIsNone(self.observe()['rule'])
    def test_explicit_answers_are_specific_to_question_options_and_job(self):
        question=self.observe();self.learning.approve(question['question_id'],1,'answer','fixture answer')
        self.assertEqual(self.observe()['rule']['answer'],'fixture answer')
        self.assertIsNone(self.observe(url=URL.replace('role-one','role-two'))['rule'])
        self.assertIsNone(self.observe({**FIELD,'options':['Different choice']})['rule'])
    def test_sensitive_unsupported_and_inferred_unit_learning_is_blocked(self):
        for label in ('Expected salary','ExpectedSalary','Do you need sponsorship?','I certify my answers','Gender','Why join us?','Reference phone','Passport number'):
            question=self.observe({**FIELD,'label':label})
            self.assertFalse(question['can_answer'],label)
            with self.assertRaises(ValueError):self.learning.approve(question['question_id'],1,'answer','Yes')
        question=self.observe({**FIELD,'label':'Resume','adapter':'','type':'file'})
        self.assertFalse(question['can_map'])
        with self.assertRaises(ValueError):self.learning.approve(question['question_id'],1,'mapping','email')
        question=self.observe({**FIELD,'label':'Years of Python experience'})
        with self.assertRaises(ValueError):self.learning.approve(question['question_id'],1,'mapping','full_time_years')
    def test_only_missing_safe_profile_values_are_saved_without_overwrite(self):
        question=self.observe({**FIELD,'label':'School or University','suggested_key':'institution','reason_code':'missing_profile_value'})
        profile=dict(personal=dict(first_name='Fixture'),education={},career_details={},skills_and_experience={})
        updated=self.learning.missing_value(profile,question['question_id'],'institution','Fixture University',synced_profile(profile)['revision'])
        self.assertEqual(updated['education']['institution'],'Fixture University');self.assertNotIn('institution',profile['education'])
        with self.assertRaises(ValueError):self.learning.missing_value(updated,question['question_id'],'institution','Other University',synced_profile(updated)['revision'])
        with self.assertRaises(ValueError):self.learning.missing_value(profile,question['question_id'],'institution','Other University','stale')
    def test_page_values_and_private_urls_are_not_imported(self):
        with self.assertRaises(ValueError):self.observe({**FIELD,'value':'must not be imported'})
        with self.assertRaises(ValueError):self.observe(url=URL+'?token=private')
        self.observe({**FIELD,'label':'Email fixture@example.invalid'})
        self.assertNotIn('fixture@example.invalid',str(self.learning.listing()))
    def test_api_needs_explicit_approval_and_valid_pairing(self):
        pairing=ProfileSync(self.store);code=pairing.challenge()['code'];origin='chrome-extension://'+'a'*32;token=pairing.pair(origin,code)['token']
        profile=dict(personal={});app=FastAPI()
        async def save(updated):profile.update(updated)
        app.include_router(learning_router(lambda:self.learning,lambda:pairing,lambda:profile,save))
        with TestClient(app) as client:
            headers={'Origin':origin,'Authorization':'Bearer '+token}
            self.assertEqual(client.post('/api/learning/observe',headers={'Origin':origin},json={'job_url':URL,'fields':[FIELD]}).status_code,403)
            question=client.post('/api/learning/observe',headers=headers,json={'job_url':URL,'fields':[FIELD]}).json()['questions'][0]
            body=dict(question_id=question['question_id'],revision=1,kind='mapping',value='email',approved=False)
            self.assertEqual(client.post('/api/learning/approve',headers=headers,json=body).status_code,409)
            self.assertEqual(client.post('/api/learning/approve',headers=headers,json={**body,'approved':True}).status_code,200)
            pairing.revoke()
            self.assertEqual(client.get('/api/learning/questions',headers=headers).status_code,403)
