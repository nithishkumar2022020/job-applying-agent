import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.form_answers import form_answers_router
from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers
from engine.profile_sync import ProfileSync


PROFILE=dict(personal=dict(full_name='Fixture Candidate'),education=dict(degree='B.Tech',field_of_study='ECE',graduation_year=2025),skills_and_experience=dict(full_time_months=6,internship_months_minimum=7,skills=['Python','RAG']))
URL='https://employer.example.invalid/apply/123'


def field(label,**extra):
    return dict(id='fixture',label=label,context='',type='textarea',required=True,options=[],max_length=2000,**extra)


class FormAnswerTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.base=Path(self.temporary.name)
        self.store=DiscoveryStore(self.base/'discovery.db');self.profile=copy.deepcopy(PROFILE)
        self.documents=ApplicationDocuments(self.base,self.store,lambda:self.profile)
        self.answers=FormAnswers(self.store,lambda:self.profile,self.documents)

    def tearDown(self):self.temporary.cleanup()

    def test_background_is_composed_not_just_a_field_key_and_never_combines_internship(self):
        draft=self.answers.create(URL,[field('Tell us about yourself')])
        item=draft['answers'][0]
        self.assertEqual(item['state'],'proposed')
        self.assertIn('6 months of full-time experience',item['answer'])
        self.assertIn('Python, RAG',item['answer'])
        self.assertNotIn('13 months',item['answer'])
        self.assertNotIn('expert',item['answer'])
        self.assertTrue(item['fact_ids'])
        self.assertFalse(draft['submission_enabled'])
        self.assertEqual(draft['external_model_calls'],0)

    def test_short_why_this_role_answer_is_grounded_and_concise(self):
        item=self.answers.create(URL,[field('Why this role? (2–3 lines)')])['answers'][0]
        self.assertEqual(item['state'],'proposed')
        self.assertIn('6 months',item['answer'])
        self.assertLess(len(item['answer'].split()),60)
        self.assertNotIn('passionate',item['answer'])

    def test_missing_project_facts_generate_a_question_not_a_fake_project(self):
        item=self.answers.create(URL,[field('Describe a project you built')])['answers'][0]
        self.assertEqual(item['state'],'missing');self.assertIsNone(item['answer'])
        self.assertIn('confirmed facts',item['question'])

    def test_confirmed_history_can_ground_background_without_summing_internship(self):
        self.profile['application_history']=dict(employment=[dict(id='internship',confirmed=True,company='Fixture Research',title='Research Intern',employment_type='internship',description='Evaluated retrieval quality on synthetic documents.')],education=[dict(id='college',confirmed=True,institution='Fixture College',degree='B.Tech')])
        item=self.answers.create(URL,[field('Describe your background')])['answers'][0]
        self.assertIn('My internship role at Fixture Research',item['answer'])
        self.assertIn('6 months of full-time',item['answer'])
        self.assertIn('history:internship',item['fact_ids'])
        item=self.answers.create(URL,[field('Describe your education')])['answers'][0]
        self.assertIn('Fixture College',item['answer'])

    def test_only_confirmed_current_inventory_project_facts_are_used(self):
        inventory=self.documents.seed(0)
        inventory=self.documents.add_fact(inventory['revision'],'project','Fixture project','Built a RAG evaluation service with Python.')
        self.assertEqual(self.answers.create(URL,[field('Describe a project')])['answers'][0]['state'],'missing')
        inventory=self.documents.confirm(inventory['revision'],[inventory['facts'][-1]['id']])
        item=self.answers.create(URL,[field('Describe a project')])['answers'][0]
        self.assertIn('I built a RAG evaluation service',item['answer'])
        self.profile['skills_and_experience']['skills'].append('SQL')
        self.assertEqual(self.answers.create(URL,[field('Describe a project')])['answers'][0]['state'],'proposed')

    def test_3plus_year_question_gets_actual_tenure_not_an_eligibility_yes(self):
        item=self.answers.create(URL,[field('Describe your experience. The role requires 3+ years.')])['answers'][0]
        self.assertIn('6 months',item['answer'])
        self.assertNotIn('3 years',item['answer'])
        item=self.answers.create(URL,[field('Do you have 3+ years of Python experience?')])['answers'][0]
        self.assertEqual(item['state'],'missing')

    def test_sensitive_and_unsupported_controls_stay_manual(self):
        for label,kind in [('Expected salary','text'),('Work authorization','textarea'),('I certify all answers are accurate','checkbox'),('Upload resume','file'),('Skills','select')]:
            item=self.answers.create(URL,[dict(field(label),type=kind)])['answers'][0]
            self.assertEqual(item['state'],'manual',label)
            with self.assertRaises(ValueError):self.answers.approve(self.answers.create(URL,[dict(field(label),type=kind)])['id'],1,'fixture','Yes',True)

    def test_skill_years_are_not_derived_from_total_experience(self):
        item=self.answers.create(URL,[field('How many years of RAG experience do you have?')])['answers'][0]
        self.assertEqual(item['state'],'missing')

    def test_approval_and_correction_are_revision_bound_and_question_job_scoped(self):
        draft=self.answers.create(URL,[field('What motivates you?')])
        with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture','A factual answer',False)
        approved=self.answers.approve(draft['id'],1,'fixture','I want to build reliable software.',True)
        self.assertEqual(approved['revision'],2)
        self.assertEqual(approved['answers'][0]['state'],'approved')
        with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture',None,True)
        reused=self.answers.create(URL,[field('What motivates you?')])['answers'][0]
        self.assertTrue(reused['learned']);self.assertTrue(reused['review_required'])
        self.assertEqual(self.answers.create(URL+'/other',[field('What motivates you?')])['answers'][0]['state'],'missing')
        self.assertEqual(self.answers.forget(URL)['forgotten'],1)
        with self.assertRaises(ValueError):self.answers.get(draft['id'])
        self.assertEqual(self.answers.create(URL,[field('What motivates you?')])['answers'][0]['state'],'missing')

    def test_profile_change_and_expiry_invalidate_approval(self):
        draft=self.answers.create(URL,[field('Describe your background')])
        self.profile['skills_and_experience']['full_time_months']=7
        with self.assertRaisesRegex(ValueError,'changed'):self.answers.get(draft['id'])
        draft=self.answers.create(URL,[field('Describe your background')])
        with patch('engine.form_answers.time.time',return_value=draft['created']+1801):
            with self.assertRaisesRegex(ValueError,'expired'):self.answers.get(draft['id'])

    def test_identical_repeated_questions_are_not_remembered_as_the_same_answer(self):
        fields=[dict(field('Which previous company?'),id='one'),dict(field('Which previous company?'),id='two')]
        draft=self.answers.create(URL,fields)
        self.assertFalse(draft['answers'][0]['rememberable'])
        draft=self.answers.approve(draft['id'],1,'one','Company One',True)
        draft=self.answers.approve(draft['id'],2,'two','Company Two',True)
        repeated=self.answers.create(URL,fields)
        self.assertTrue(all(item['state']=='missing' and item['answer'] is None for item in repeated['answers']))

    def test_length_limits_do_not_silently_truncate(self):
        item=self.answers.create(URL,[dict(field('Tell us about yourself'),max_length=10)])['answers'][0]
        self.assertEqual(item['state'],'missing')
        draft=self.answers.create(URL,[dict(field('A truthful answer'),max_length=10)])
        with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture','This is longer than allowed',True)

    def test_job_evidence_requires_binding_and_cannot_override_excluded_role(self):
        with self.assertRaisesRegex(ValueError,'Confirm'):self.answers.create(URL,[field('Why should we hire you?')],'123')
        with patch.object(self.store,'get_job',return_value=dict(active=True,status='excluded')):
            with self.assertRaisesRegex(ValueError,'non-excluded'):self.answers.create(URL,[field('Why should we hire you?')],'123',True)

    def test_api_is_private_strict_and_has_no_provider_calls(self):
        app=FastAPI();pairing=ProfileSync(self.store)
        app.include_router(form_answers_router(lambda:self.answers,lambda:pairing))
        with TestClient(app) as client:
            payload=dict(form_url=URL,fields=[field('Tell us about yourself')])
            self.assertEqual(client.post('/api/agent/answers/draft',json=payload).status_code,403)
            self.assertEqual(client.post('/api/agent/answers/draft',headers={'Origin':'https://evil.invalid'},json=payload).status_code,403)
            response=client.post('/api/agent/answers/draft',headers={'Origin':'http://testserver'},json=payload)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['external_model_calls'],0)
            payload['api_key']='not-accepted'
            self.assertEqual(client.post('/api/agent/answers/draft',headers={'Origin':'http://testserver'},json=payload).status_code,422)

    def test_real_middleware_allows_only_paired_extension_and_fresh_reads(self):
        import api.server as server
        pairing=ProfileSync(self.store);origin='chrome-extension://'+'a'*32
        token=pairing.pair(origin,pairing.challenge()['code'])['token']
        with patch.object(server,'discovery',self.store),patch.object(server,'load_profile',return_value=self.profile):
            with TestClient(server.app) as client:
                value=dict(form_url=URL,fields=[field('Tell us about yourself')])
                self.assertEqual(client.post('/api/agent/answers/draft',headers={'Origin':origin},json=value).status_code,403)
                headers={'Origin':origin,'Authorization':'Bearer '+token}
                response=client.post('/api/agent/answers/draft',headers=headers,json=value)
                self.assertEqual(response.status_code,200,response.text)
                draft=response.json()
                fetched=client.get('/api/agent/answers/draft/'+draft['id'],headers=headers)
                self.assertEqual(fetched.status_code,200)
                self.assertEqual(fetched.headers['Access-Control-Allow-Origin'],origin)
                self.assertEqual(fetched.headers['Cache-Control'],'no-store')
