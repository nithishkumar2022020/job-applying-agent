import json
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from fastapi import FastAPI

from api.field_learning import learning_router
from engine.discovery import DiscoveryStore
from engine.field_learning import FieldLearning, fingerprint, scopes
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

    def test_able_to_legally_work_region_is_not_a_global_mapping_answer_or_profile_value(self):
        label='Are you able to legally work in the region you are applying for?'
        for info in ({**FIELD,'label':label},{**FIELD,'label':'Current employer','context':label}):
            with self.subTest(info=info):
                question=self.observe({**info,'suggested_key':'email','reason_code':'missing_profile_value'})
                self.assertFalse(question['can_map']);self.assertFalse(question['can_answer']);self.assertFalse(question['can_update_profile'])
                for mode,value in (('mapping','email'),('answer','Yes')):
                    with self.assertRaises(ValueError):self.learning.approve(question['question_id'],question['revision'],mode,value)
                profile=dict(personal={})
                with self.assertRaises(ValueError):self.learning.missing_value(profile,question['question_id'],'email','fixture@example.invalid',synced_profile(profile)['revision'])

    def test_legacy_generic_rules_for_region_authorization_are_not_returned(self):
        info={**FIELD,'label':'Are you able to legally work in the region you are applying for?'}
        question=self.observe(info)
        signature=fingerprint(self.learning.question(question['question_id'])['metadata'])
        for kind,scope,payload in [('mapping',scopes(URL)[1],dict(key='email')),('answer',scopes(URL)[2],dict(answer='Yes'))]:
            with self.subTest(kind=kind):
                with self.store.connect() as connection:
                    connection.execute('INSERT OR REPLACE INTO learning_rules VALUES (?,?,?,?,?)',(fingerprint([kind,scope,signature]),question['question_id'],kind,json.dumps(payload),0))
                repeated=self.observe(info)
                self.assertIsNone(repeated['rule']);self.assertFalse(repeated['can_map']);self.assertFalse(repeated['can_answer'])
                self.assertNotEqual(self.learning.question(repeated['question_id'])['status'],'approved')
    def test_page_values_and_private_urls_are_not_imported(self):
        with self.assertRaises(ValueError):self.observe({**FIELD,'value':'must not be imported'})
        with self.assertRaises(ValueError):self.observe(url=URL+'?token=private')
        self.observe({**FIELD,'label':'Email fixture@example.invalid'})
        self.assertNotIn('fixture@example.invalid',str(self.learning.listing()))
    def test_numbered_history_never_learns_global_profile_mapping_or_answer(self):
        for kind in ('employment','education'):
            question=self.observe({**FIELD,'label':'Job title','history_scope':dict(kind=kind,index=1),'reason_code':'history_review','suggested_key':'current_job_title'})
            self.assertTrue(question['needs_history'])
            self.assertEqual(question['history_scope'],dict(kind=kind,index=1))
            self.assertFalse(question['can_map']);self.assertFalse(question['can_answer']);self.assertFalse(question['can_update_profile'])
            for mode,value in (('mapping','current_job_title'),('answer','Fixture answer')):
                with self.assertRaises(ValueError):self.learning.approve(question['question_id'],question['revision'],mode,value)
    def test_history_scope_is_strict_and_affects_question_identity(self):
        for scope in (None,{},dict(kind='other',index=1),dict(kind='employment',index=True),dict(kind='education',index=0),dict(kind='employment',index=1,confirmed=True)):
            with self.assertRaises(ValueError):self.observe({**FIELD,'history_scope':scope})
        global_question=self.observe()
        first=self.observe({**FIELD,'history_scope':dict(kind='employment',index=1)})
        second=self.observe({**FIELD,'history_scope':dict(kind='employment',index=2)})
        education=self.observe({**FIELD,'history_scope':dict(kind='education',index=1)})
        self.assertEqual(len({item['question_id'] for item in (global_question,first,second,education)}),4)
    def test_global_rule_does_not_leak_into_numbered_history(self):
        question=self.observe();self.learning.approve(question['question_id'],1,'mapping','email')
        history=self.observe({**FIELD,'history_scope':dict(kind='employment',index=1)})
        self.assertIsNone(history['rule'])
        profile=dict(personal={},career_details={},education={},skills_and_experience={})
        with self.assertRaises(ValueError):self.learning.missing_value(profile,history['question_id'],'email','fixture@example.invalid',synced_profile(profile)['revision'])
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
