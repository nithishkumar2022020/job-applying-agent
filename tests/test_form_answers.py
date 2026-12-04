import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.form_answers import form_answers_router
from engine.application_documents import ApplicationDocuments, digest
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

    def test_model_proposals_are_rerendered_from_facts_and_never_auto_approved(self):
        from engine.answer_bridge import packet_for
        draft=self.answers.create(URL,[field('Describe your background')])
        packet=packet_for(draft)
        fact=next(item for item in packet['facts'] if item['kind']=='skill')
        proposals={'fixture':dict(state='proposed',answer='Fabricated claim must be ignored',fact_ids=[fact['id']],job_evidence_ids=[])}
        staged=self.answers.stage_model_proposals(draft['id'],draft['revision'],proposals)
        item=staged['answers'][0]
        self.assertEqual(item['state'],'proposed')
        self.assertTrue(item['review_required'])
        self.assertNotIn('Fabricated',item['answer'])
        self.assertIn(fact['text'],item['answer'])
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM form_answer_rules').fetchone()[0],0)
        with self.assertRaises(ValueError):self.answers.stage_model_proposals(draft['id'],draft['revision'],proposals)

    def test_model_cannot_stage_unknown_facts_or_sensitive_field_answers(self):
        draft=self.answers.create(URL,[field('Describe your background')])
        with self.assertRaises(ValueError):
            self.answers.stage_model_proposals(draft['id'],draft['revision'],{'fixture':dict(state='proposed',fact_ids=['invented'],job_evidence_ids=[])})
        draft=self.answers.create(URL,[field('Do you require sponsorship?')])
        with self.assertRaises(ValueError):
            self.answers.stage_model_proposals(draft['id'],draft['revision'],{'fixture':dict(state='missing',fact_ids=[],job_evidence_ids=[])})

    def test_local_answer_review_requires_explicit_action_and_never_reviews_sponsorship(self):
        from engine.playwright_application import review_local_answers
        draft=self.answers.create(URL,[field('Describe your background')])
        reference=dict(id=draft['id'],revision=draft['revision'])
        self.assertEqual(review_local_answers(self.answers,reference,ask=lambda prompt:'',show=lambda text:None),0)
        self.assertEqual(self.answers.get(draft['id'])['answers'][0]['state'],'proposed')
        self.assertEqual(review_local_answers(self.answers,reference,ask=lambda prompt:'APPROVE',show=lambda text:None),1)
        draft=self.answers.create(URL,[field('Do you require sponsorship?')])
        def never_ask(prompt):raise AssertionError('Sensitive question entered ordinary-answer review')
        self.assertEqual(review_local_answers(self.answers,dict(id=draft['id'],revision=draft['revision']),ask=never_ask,show=lambda text:None),0)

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

    def approve_answer(self,question,answer=None,**kwargs):
        draft=self.answers.create(URL,[question],**kwargs)
        return self.answers.approve(draft['id'],1,question['id'],answer,True)

    def test_approved_reuse_is_opt_in_and_persists_with_explicit_provenance(self):
        question=field('Tell us about yourself')
        approved=self.approve_answer(question)
        for kwargs in ({},{'reuse_approved':False}):
            item=self.answers.create(URL,[question],**kwargs)['answers'][0]
            self.assertEqual(item['state'],'proposed');self.assertTrue(item['review_required'])
            self.assertTrue(item['learned']);self.assertNotIn('approval_source',item)
        reused=self.answers.create(URL,[dict(question,id='rescanned')],None,False,True)
        item=reused['answers'][0]
        self.assertEqual(item['state'],'approved');self.assertFalse(item['review_required'])
        self.assertEqual(item['answer'],approved['answers'][0]['answer'])
        self.assertEqual(item['approval_source'],'previously_approved_same_context_reuse')
        self.assertLessEqual(item['approved_at'],item['reused_at'])
        self.assertEqual(self.answers.get(reused['id'])['answers'][0],item)
        self.assertFalse(reused['submission_enabled']);self.assertEqual(reused['external_model_calls'],0)

    def test_explicit_correction_of_unknown_question_can_be_reused_but_not_fabricated(self):
        question=field('What motivates you?')
        missing=self.answers.create(URL,[question],reuse_approved=True)['answers'][0]
        self.assertEqual(missing['state'],'missing');self.assertIsNone(missing['answer'])
        approved=self.approve_answer(question,'I want to build reliable software.')
        self.assertEqual(approved['answers'][0]['approval_source'],'candidate_confirmed_correction')
        reused=self.answers.create(URL,[question],reuse_approved=True)['answers'][0]
        self.assertEqual(reused['state'],'approved')
        self.assertEqual(reused['answer'],'I want to build reliable software.')
        self.assertEqual(reused['fact_ids'],[])

    def test_opt_in_never_approves_fresh_proposals_or_missing_facts(self):
        for label,state in [('Tell us about yourself','proposed'),('Describe a project','missing'),('Unknown question','missing')]:
            with self.subTest(label=label):
                item=self.answers.create(URL,[field(label)],reuse_approved=True)['answers'][0]
                self.assertEqual(item['state'],state);self.assertNotIn('approval_source',item)
                self.assertTrue(item.get('review_required',True))

    def test_reuse_requires_exact_application_question_context_and_constraints(self):
        question=field('Tell us about yourself')
        self.approve_answer(question)
        for changed in [dict(question,label='Describe your background'),dict(question,context='For this team only'),dict(question,max_length=20),dict(question,required=False)]:
            with self.subTest(field=changed):
                item=self.answers.create(URL,[changed],reuse_approved=True)['answers'][0]
                self.assertNotEqual(item['state'],'approved');self.assertFalse(item.get('learned',False))
        item=self.answers.create(URL+'/other',[question],reuse_approved=True)['answers'][0]
        self.assertEqual(item['state'],'proposed');self.assertNotIn('learned',item)

    def test_profile_changes_invalidate_reused_drafts_and_memory(self):
        question=field('Tell us about yourself')
        self.approve_answer(question)
        reused=self.answers.create(URL,[question],reuse_approved=True)
        self.profile['skills_and_experience']['full_time_months']=7
        with self.assertRaisesRegex(ValueError,'changed'):self.answers.get(reused['id'])
        item=self.answers.create(URL,[question],reuse_approved=True)['answers'][0]
        self.assertEqual(item['state'],'proposed');self.assertIn('7 months',item['answer'])
        self.assertNotIn('learned',item)

    def test_confirmed_fact_changes_invalidate_reused_drafts_and_memory(self):
        inventory=self.documents.seed(0)
        inventory=self.documents.add_fact(inventory['revision'],'project','Fixture project','Built a Python service.')
        question=field('Tell us about yourself')
        self.approve_answer(question)
        reused=self.answers.create(URL,[question],reuse_approved=True)
        self.documents.confirm(inventory['revision'],[inventory['facts'][-1]['id']])
        with self.assertRaisesRegex(ValueError,'changed'):self.answers.get(reused['id'])
        item=self.answers.create(URL,[question],reuse_approved=True)['answers'][0]
        self.assertEqual(item['state'],'proposed');self.assertNotIn('learned',item)
        self.assertIn('Python service',item['answer'])

    def test_job_evidence_changes_invalidate_reuse_and_binding_is_still_required(self):
        question=field('Why this role?')
        job=dict(id='fixture-job',active=True,status='new',company='Fixture',title='Developer',description='Responsibilities: Build Python services.')
        with patch.object(self.store,'get_job',return_value=job):
            self.approve_answer(question,job_id=job['id'],binding_confirmed=True)
            reused=self.answers.create(URL,[question],job['id'],True,True)
            self.assertEqual(reused['answers'][0]['state'],'approved')
            with self.assertRaisesRegex(ValueError,'Confirm'):
                self.answers.create(URL,[question],job['id'],False,True)
            job['description']='Responsibilities: Maintain RAG evaluation systems.'
            with self.assertRaisesRegex(ValueError,'changed'):self.answers.get(reused['id'])
            item=self.answers.create(URL,[question],job['id'],True,True)['answers'][0]
            self.assertEqual(item['state'],'proposed');self.assertNotIn('learned',item)
            job['active']=False
            with self.assertRaisesRegex(ValueError,'non-excluded'):
                self.answers.create(URL,[question],job['id'],True,True)

    def test_forget_removes_automatic_reuse_and_existing_reused_drafts(self):
        question=field('What motivates you?')
        self.approve_answer(question,'I want to build reliable software.')
        reused=self.answers.create(URL,[question],reuse_approved=True)
        self.assertEqual(self.answers.forget(URL)['forgotten'],1)
        with self.assertRaisesRegex(ValueError,'Unknown'):self.answers.get(reused['id'])
        item=self.answers.create(URL,[question],reuse_approved=True)['answers'][0]
        self.assertEqual(item['state'],'missing');self.assertIsNone(item['answer'])

    def test_duplicate_questions_require_individual_review_even_with_singleton_memory(self):
        question=field('Which previous company?')
        self.approve_answer(question,'Company One')
        fields=[dict(question,id='one'),dict(question,id='two')]
        repeated=self.answers.create(URL,fields,reuse_approved=True)
        for item in repeated['answers']:
            self.assertFalse(item['rememberable']);self.assertEqual(item['state'],'missing')
            self.assertIsNone(item['answer']);self.assertNotIn('approval_source',item)
        approved=self.answers.approve(repeated['id'],1,'one','Company Two',True)
        self.answers.approve(approved['id'],2,'two','Company Three',True)
        self.assertEqual(self.answers.create(URL,[question],reuse_approved=True)['answers'][0]['answer'],'Company One')
        self.assertTrue(all(item['state']=='missing' for item in self.answers.create(URL,fields,reuse_approved=True)['answers']))

    def test_sensitive_and_manual_fields_cannot_reuse_even_stored_memory(self):
        for label,kind in [('Expected salary','text'),('Work authorization','textarea'),('I certify all answers are accurate','checkbox'),('Upload resume','file'),('Skills','select')]:
            with self.subTest(label=label):
                question=dict(field(label),type=kind)
                context=self.answers.context(URL)
                rule=dict(answer='Yes',source='explicit_candidate_approval',form_scope=context['form_scope'])
                signature=digest({key:value for key,value in question.items() if key!='id'})
                with self.store.connect() as connection:
                    connection.execute('INSERT OR REPLACE INTO form_answer_rules VALUES (?,?)',(digest([context['hash'],signature]),json.dumps(rule)))
                draft=self.answers.create(URL,[question],reuse_approved=True)
                self.assertEqual(draft['answers'][0]['state'],'manual')
                self.assertIsNone(draft['answers'][0]['answer'])
                with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture','Yes',True)

    def test_memory_requires_candidate_approval_provenance_and_matching_scope(self):
        question=field('Tell us about yourself')
        approved=self.approve_answer(question)
        identifier=digest([approved['context_hash'],approved['answers'][0]['signature']])
        for rule in [dict(answer='Unapproved answer',form_scope=approved['context']['form_scope']),dict(answer='Wrong scope',source='explicit_candidate_approval',form_scope='other')]:
            with self.subTest(rule=rule):
                with self.store.connect() as connection:
                    connection.execute('UPDATE form_answer_rules SET data=? WHERE id=?',(json.dumps(rule),identifier))
                item=self.answers.create(URL,[question],reuse_approved=True)['answers'][0]
                self.assertEqual(item['state'],'proposed');self.assertNotIn('learned',item)

    def test_api_reuse_is_strict_opt_in_and_does_not_change_fresh_drafts(self):
        app=FastAPI();pairing=ProfileSync(self.store)
        app.include_router(form_answers_router(lambda:self.answers,lambda:pairing))
        question=field('Tell us about yourself');self.approve_answer(question)
        with TestClient(app) as client:
            payload=dict(form_url=URL,fields=[question]);headers={'Origin':'http://testserver'}
            for extra,state in [({},'proposed'),({'reuse_approved':False},'proposed'),({'reuse_approved':True},'approved')]:
                response=client.post('/api/agent/answers/draft',headers=headers,json=dict(payload,**extra))
                self.assertEqual(response.status_code,200,response.text)
                self.assertEqual(response.json()['answers'][0]['state'],state)
            for invalid in ('true',1,None,[],{}):
                response=client.post('/api/agent/answers/draft',headers=headers,json=dict(payload,reuse_approved=invalid))
                self.assertEqual(response.status_code,422,response.text)
            response=client.post('/api/agent/answers/draft',headers=headers,json=dict(payload,fields=[field('Describe your education')],reuse_approved=True))
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['answers'][0]['state'],'proposed')
        with self.assertRaisesRegex(ValueError,'boolean'):self.answers.create(URL,[question],reuse_approved='true')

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
