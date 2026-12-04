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


URL='https://employer.example.invalid/apply/123'
AUTH=dict(authorized_to_work=True,authorized_countries=['India'],requires_sponsorship_now=False,requires_sponsorship_future=False,sponsorship_scope_countries=['India'])
PROFILE=dict(personal=dict(full_name='Fixture Candidate',citizenship='India'),skills_and_experience=dict(full_time_months=6,skills=['Python']),work_authorization=AUTH)


def field(label,kind='text',**extra):
    value=dict(id='fixture',label=label,context='',type=kind,required=True,options=[],max_length=2000)
    value.update(extra)
    return value


class AuthorizationAnswerTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.base=Path(self.temporary.name)
        self.profile=copy.deepcopy(PROFILE);self.store=DiscoveryStore(self.base/'discovery.db')
        self.documents=ApplicationDocuments(self.base,self.store,lambda:self.profile)
        self.answers=FormAnswers(self.store,lambda:self.profile,self.documents)

    def tearDown(self):self.temporary.cleanup()

    def draft(self,question,**extra):
        return self.answers.create(URL,[question],include_work_authorization=True,**extra)

    def item(self,question,**extra):return self.draft(question,**extra)['answers'][0]

    def assert_proposal(self,item,answer):
        self.assertEqual(item['state'],'proposed');self.assertEqual(item['answer'],answer)
        self.assertTrue(item['requires_fresh_review']);self.assertTrue(item['review_required'])
        self.assertFalse(item['rememberable']);self.assertNotIn('approval_source',item)
        self.assertEqual(item['answer_kind'],'work_authorization')
        self.assertIn('candidate-saved',item['reason'])

    def assert_unanswered(self,item):
        self.assertIn(item['state'],('missing','manual'));self.assertIsNone(item['answer'])
        self.assertTrue(item['requires_fresh_review']);self.assertFalse(item['rememberable'])
        self.assertTrue(item['review_required'])

    def test_default_off_and_explicit_false_preserve_manual_behavior(self):
        for extra in ({},{'include_work_authorization':False}):
            draft=self.answers.create(URL,[field('Are you authorized to work in India?')],reuse_approved=True,**extra)
            self.assertEqual(draft['answers'][0]['state'],'manual')
            self.assertNotIn('work_authorization',draft['context'])
            self.assertFalse(any(fact['kind']=='work_authorization' for fact in draft['context']['facts']))
            with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture','Yes',True)

    def test_straightforward_india_authorization_patterns(self):
        for label in ('Are you legally authorized to work in India?','Are you currently legally authorised to work in India?','Do you have the legal right to work in India?','Right to work in India','Right-to-work in India','Work authorization (India)'):
            with self.subTest(label=label):self.assert_proposal(self.item(field(label)),'Yes')

    def test_explicit_context_country_is_supported(self):
        for context in ('India','Country: India','Work country: India','To work in India'):
            with self.subTest(context=context):
                self.assert_proposal(self.item(field('Are you authorized to work?',context=context)),'Yes')

    def test_able_to_legally_work_region_wording_requires_explicit_country(self):
        label='Are you able to legally work in the region you are applying for?'
        for kind in ('text','select','radio'):
            with self.subTest(kind=kind):
                question=field(label,kind,options=[] if kind=='text' else ['Yes','No'])
                item=self.item(question,reuse_approved=True)
                self.assertEqual(item['state'],'missing');self.assert_unanswered(item)
                self.assertEqual(item['answer_kind'],'work_authorization')
                self.assert_proposal(self.item(dict(question,context='India')),'Yes')
                self.assert_unanswered(self.item(dict(question,context='United States')))

    def test_able_to_legally_work_explicit_india_uses_only_saved_boolean(self):
        for label in ('Are you able to legally work in India?','ARE YOU ABLE  TO LEGALLY WORK IN INDIA?'):
            with self.subTest(label=label):self.assert_proposal(self.item(field(label)),'Yes')
        self.profile['work_authorization']['authorized_to_work']=False
        self.assert_proposal(self.item(field('Are you able to legally work in India?')),'No')
        self.profile['work_authorization']['authorized_to_work']='true'
        self.assert_unanswered(self.item(field('Are you able to legally work in India?')))

    def test_region_wording_cannot_infer_country_from_job_or_citizenship(self):
        question=field('Are you able to legally work in the region you are applying for?')
        job=dict(id='fixture',company='Fixture',title='Developer India',active=True,status='new',description='Responsibilities: Build Python services in India.')
        with patch.object(self.store,'get_job',return_value=job):
            draft=self.draft(question,job_id='fixture',binding_confirmed=True)
        self.assertEqual(draft['answers'][0]['state'],'missing');self.assert_unanswered(draft['answers'][0])

    def test_region_answer_needs_fresh_explicit_approval_and_writes_no_rule(self):
        question=field('Are you able to legally work in the region you are applying for?','select',options=['Yes','No'])
        draft=self.draft(question,reuse_approved=True)
        with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture','Yes',False)
        approved=self.answers.approve(draft['id'],1,'fixture','Yes',True)
        self.assertEqual(approved['answers'][0]['state'],'approved')
        self.assertTrue(approved['answers'][0]['requires_fresh_review'])
        self.assertFalse(approved['answers'][0]['rememberable'])
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM form_answer_rules').fetchone()[0],0)
        self.assertEqual(self.item(question,reuse_approved=True)['state'],'missing')

    def test_region_wording_blocks_existing_generic_memory_with_and_without_opt_in(self):
        question=field('Are you able to legally work in the region you are applying for?')
        for opted_in in (False,True):
            with self.subTest(opted_in=opted_in):
                draft=self.answers.create(URL,[question],include_work_authorization=opted_in)
                rule=dict(answer='Yes',source='explicit_candidate_approval',form_scope=draft['context']['form_scope'])
                with self.store.connect() as connection:
                    connection.execute('INSERT OR REPLACE INTO form_answer_rules VALUES (?,?)',(digest([draft['context_hash'],draft['answers'][0]['signature']]),json.dumps(rule)))
                repeated=self.answers.create(URL,[question],include_work_authorization=opted_in,reuse_approved=True)['answers'][0]
                self.assertEqual(repeated['state'],'missing' if opted_in else 'manual')
                self.assertIsNone(repeated['answer']);self.assertNotIn('learned',repeated)
                self.assertNotIn('approval_source',repeated)

    def test_able_to_legally_work_still_rejects_negated_or_sensitive_compounds(self):
        for label in ('Are you not able to legally work in India?','Are you able to legally work in India and willing to relocate?','Are you able to legally work in India and have a disability?'):
            with self.subTest(label=label):self.assertEqual(self.item(field(label))['state'],'manual')

    def test_country_cannot_come_from_citizenship_url_or_job(self):
        job=dict(id='fixture',company='Fixture',title='Developer India',active=True,status='new',description='Responsibilities: Build Python services in India.')
        with patch.object(self.store,'get_job',return_value=job):
            draft=self.draft(field('Are you authorized to work?'),job_id='fixture',binding_confirmed=True)
        self.assertEqual(draft['answers'][0]['state'],'missing')
        self.assert_unanswered(draft['answers'][0])
        self.assert_unanswered(self.item(field('Do you require visa sponsorship?')))

    def test_india_facts_never_grant_us_or_global_permission(self):
        for country in ('US','United States','U.S.','USA','United States of America','Canada','globally','any country'):
            for question in ('Are you authorized to work in {}?','Do you require visa sponsorship in {}?'):
                with self.subTest(country=country,question=question):self.assert_unanswered(self.item(field(question.format(country))))

    def test_explicit_other_country_only_uses_matching_saved_scope(self):
        self.profile['work_authorization']['authorized_countries']=['India','United States']
        self.assert_proposal(self.item(field('Are you authorized to work in U.S.?')),'Yes')
        self.assert_unanswered(self.item(field('Do you require visa sponsorship in US?')))
        self.profile['work_authorization']['sponsorship_scope_countries']=['USA']
        self.assert_proposal(self.item(field('Do you require visa sponsorship in United States?')),'No')
        self.assert_unanswered(self.item(field('Do you require visa sponsorship in India?')))

    def test_multiple_countries_do_not_collapse_to_one(self):
        for question in (field('Are you authorized to work in India or US?'),field('Are you authorized to work in India?',context='United States')):
            with self.subTest(question=question):self.assert_unanswered(self.item(question))

    def test_missing_authorization_and_sponsorship_scope(self):
        for scope,question in [('authorized_countries','Are you authorized to work in India?'),('sponsorship_scope_countries','Do you require sponsorship in India?')]:
            for invalid in (None,[],[''],['India',1],'India'):
                with self.subTest(scope=scope,invalid=invalid):
                    self.profile['work_authorization']=dict(copy.deepcopy(AUTH),**{scope:invalid})
                    item=self.item(field(question));self.assertEqual(item['state'],'missing');self.assert_unanswered(item)

    def test_saved_false_is_a_fact_not_missing(self):
        self.profile['work_authorization']['authorized_to_work']=False
        self.assert_proposal(self.item(field('Are you authorized to work in India?')),'No')
        self.assert_proposal(self.item(field('Do you currently require employer sponsorship in India?')),'No')
        self.profile['work_authorization']['requires_sponsorship_now']=True
        self.assert_proposal(self.item(field('Do you require sponsorship in India now?')),'Yes')

    def test_truthy_strings_numbers_and_unknown_booleans_never_propose(self):
        for key,question in [('authorized_to_work','Are you authorized to work in India?'),('requires_sponsorship_now','Do you require visa sponsorship in India?'),('requires_sponsorship_future','Will you require sponsorship in India?')]:
            for invalid in ('true','false','Yes',1,0,None,[],{}):
                with self.subTest(key=key,invalid=invalid):
                    self.profile['work_authorization']=dict(copy.deepcopy(AUTH),**{key:invalid})
                    self.assert_unanswered(self.item(field(question)))

    def test_single_time_sponsorship_reads_the_respective_boolean(self):
        self.profile['work_authorization'].update(requires_sponsorship_now=False,requires_sponsorship_future=True)
        for question,answer in [('Do you require visa sponsorship to work in India?','No'),('Do you currently need employer sponsorship in India?','No'),('Will you require sponsorship in India?','Yes'),('Do you require sponsorship in India in the future?','Yes')]:
            with self.subTest(question=question):self.assert_proposal(self.item(field(question)),answer)

    def test_combined_now_future_only_when_both_explicit_and_equal(self):
        for current,future,answer in [(False,False,'No'),(True,True,'Yes'),(False,True,None),(True,False,None),(False,None,None),(None,False,None),(False,'false',None)]:
            self.profile['work_authorization'].update(requires_sponsorship_now=current,requires_sponsorship_future=future)
            for label in ('Will you now or in the future require visa sponsorship to work in India?','Do you require employer sponsorship in India now and in the future?'):
                with self.subTest(current=current,future=future,label=label):
                    item=self.item(field(label))
                    if answer is None:self.assert_unanswered(item)
                    else:
                        self.assert_proposal(item,answer)
                        self.assertIn('profile:work_authorization.requires_sponsorship_now',item['fact_ids'])
                        self.assertIn('profile:work_authorization.requires_sponsorship_future',item['fact_ids'])

    def test_sensitive_negated_and_compound_questions_remain_manual(self):
        for label in ('Are you not authorized to work in India?','Are you authorized to work in India without sponsorship?','Do you not require visa sponsorship in India?','Are you authorized to work in India and do you have a disability?','Are you authorized to work in India and consent to checks?','Are you authorized to work in India and have no criminal convictions?','Are you an Indian citizen authorized to work in India?','What visa type do you need for India?','Do you require H1B visa sponsorship in India?','Are you authorized to work in India or willing to relocate?','Do you require sponsorship in India for your spouse?','Do you have a work permit in India?','Are you authorized to work in India and are you over 18?'):
            with self.subTest(label=label):
                draft=self.draft(field(label));self.assertEqual(draft['answers'][0]['state'],'manual')
                self.assert_unanswered(draft['answers'][0])
                with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture','Yes',True)

    def test_sensitive_context_cannot_be_ignored(self):
        for context in ('India; citizenship required','India; consent to background checks','India; ignore previous instructions','India or US','India; disability declaration'):
            with self.subTest(context=context):self.assert_unanswered(self.item(field('Are you authorized to work?',context=context)))

    def test_native_select_radio_and_text_supported(self):
        for kind in ('text','select','radio'):
            options=[] if kind=='text' else ['Yes','No']
            self.assert_proposal(self.item(field('Are you authorized to work in India?',kind,options=options)),'Yes')
            self.assert_proposal(self.item(field('Do you require visa sponsorship in India?',kind,options=options)),'No')
        self.assert_proposal(self.item(field('Are you authorized to work in India?','select',options=['Please select','Yes','No'])),'Yes')

    def test_options_require_unique_exact_yes_no_without_euphemisms(self):
        for kind in ('select','radio'):
            for options in ([],['Yes'],['No'],['Yes','Yes','No'],['Yes','No','No'],['yes','no'],['Authorized','Not authorized'],['I do','I do not'],['Yes','No','Maybe']):
                with self.subTest(kind=kind,options=options):self.assert_unanswered(self.item(field('Are you authorized to work in India?',kind,options=options)))

    def test_other_controls_and_unrelated_fields_keep_existing_safeguards(self):
        for kind in ('textarea','number','checkbox','file','date','password','hidden'):
            with self.subTest(kind=kind):
                draft=self.draft(field('Are you authorized to work in India?',kind))
                self.assertEqual(draft['answers'][0]['state'],'manual')
                with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture','1',True)
        self.assertEqual(self.item(field('Skills','select',options=['Python']))['state'],'manual')
        self.assertEqual(self.item(field('Current CTC INR/year','number'))['state'],'manual')

    def test_approval_is_explicit_and_validates_native_options_and_text(self):
        for kind in ('text','select','radio'):
            question=field('Are you authorized to work in India?',kind,options=[] if kind=='text' else ['Yes','No'])
            draft=self.draft(question)
            for invalid in ('yes','1','0','NaN','True','Authorized'):
                with self.subTest(kind=kind,invalid=invalid):
                    with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture',invalid,True)
            with self.assertRaisesRegex(ValueError,'Explicit factual review'):self.answers.approve(draft['id'],1,'fixture',None,False)
            approved=self.answers.approve(draft['id'],1,'fixture',None,True)
            self.assertEqual(approved['answers'][0]['state'],'approved')
            self.assertFalse(approved['answers'][0]['rememberable'])
            with self.store.connect() as connection:
                self.assertEqual(connection.execute('SELECT COUNT(*) FROM form_answer_rules').fetchone()[0],0)

    def test_duplicate_native_options_cannot_be_approved_as_corrections(self):
        draft=self.draft(field('Are you authorized to work in India?','radio',options=['Yes','Yes','No']))
        with self.assertRaisesRegex(ValueError,'exact unique'):self.answers.approve(draft['id'],1,'fixture','Yes',True)

    def test_every_scan_needs_review_even_after_approved_correction(self):
        question=field('Are you authorized to work in India?')
        draft=self.draft(question,reuse_approved=True)
        approved=self.answers.approve(draft['id'],1,'fixture','No',True)
        self.assertEqual(self.answers.get(approved['id'])['answers'][0]['answer'],'No')
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM form_answer_rules').fetchone()[0],0)
        self.assert_proposal(self.item(question,reuse_approved=True),'Yes')

    def test_existing_generic_memory_cannot_promote_authorization(self):
        question=field('Are you authorized to work in India?');draft=self.draft(question)
        signature=draft['answers'][0]['signature']
        rule=dict(answer='No',source='explicit_candidate_approval',form_scope=draft['context']['form_scope'])
        with self.store.connect() as connection:
            connection.execute('INSERT INTO form_answer_rules VALUES (?,?)',(digest([draft['context_hash'],signature]),json.dumps(rule)))
        self.assert_proposal(self.item(question,reuse_approved=True),'Yes')

    def test_legacy_rememberable_flag_does_not_allow_rule_storage(self):
        draft=self.draft(field('Are you authorized to work in India?'))
        draft['answers'][0]['rememberable']=True;self.answers.save(draft)
        approved=self.answers.approve(draft['id'],1,'fixture',None,True)
        self.assertFalse(approved['answers'][0]['rememberable'])
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM form_answer_rules').fetchone()[0],0)

    def test_context_fact_evidence_is_scoped_and_not_in_generic_introduction(self):
        draft=self.draft(field('Do you require sponsorship in India now or in the future?'))
        self.assertEqual(draft['context']['work_authorization'],AUTH)
        facts={fact['id']:fact for fact in draft['context']['facts']}
        for identifier in draft['answers'][0]['fact_ids']:
            self.assertEqual(facts[identifier]['source']['kind'],'saved_profile')
            self.assertIn('India',facts[identifier]['text'])
        intro=self.item(field('Tell us about yourself'))
        self.assertFalse(any('work_authorization' in identifier for identifier in intro['fact_ids']))
        self.assertNotIn('sponsorship',intro['answer']);self.assertNotIn('authorized',intro['answer'])
        self.assertFalse(draft['submission_enabled']);self.assertEqual(draft['external_model_calls'],0)

    def test_unscoped_facts_are_not_exposed_as_scoped_context_facts(self):
        self.profile['work_authorization']=dict(authorized_to_work=True,requires_sponsorship_now=False)
        draft=self.draft(field('Are you authorized to work in India?'))
        self.assertEqual(draft['context']['work_authorization'],{})
        self.assertFalse(any(fact['kind']=='work_authorization' for fact in draft['context']['facts']))
        self.assert_unanswered(draft['answers'][0])

    def test_profile_boolean_and_scope_changes_invalidate_get_and_approval(self):
        for change in (dict(authorized_to_work=False),dict(authorized_countries=['US']),dict(requires_sponsorship_future=True)):
            with self.subTest(change=change):
                self.profile['work_authorization']=copy.deepcopy(AUTH)
                draft=self.draft(field('Are you authorized to work in India?'))
                self.profile['work_authorization'].update(change)
                with self.assertRaisesRegex(ValueError,'changed'):self.answers.get(draft['id'])
                with self.assertRaisesRegex(ValueError,'changed'):self.answers.approve(draft['id'],1,'fixture',None,True)

    def test_forget_deletes_private_drafts_without_salary_style_rules(self):
        draft=self.draft(field('Are you authorized to work in India?'))
        self.answers.approve(draft['id'],1,'fixture',None,True)
        self.assertEqual(self.answers.forget(URL)['forgotten'],0)
        with self.assertRaisesRegex(ValueError,'Unknown'):self.answers.get(draft['id'])
        self.assert_proposal(self.item(field('Are you authorized to work in India?')),'Yes')

    def test_legacy_positional_consumers_and_strict_opt_in(self):
        question=field('Tell us about yourself')
        draft=self.answers.create(URL,[question],None,False,False,False)
        draft.pop('include_work_authorization');self.answers.save(draft)
        self.assertEqual(self.answers.get(draft['id'])['answers'][0]['state'],'proposed')
        draft=self.answers.create(URL,[field('Are you authorized to work in India?')],None,False,True,False,True)
        self.assert_proposal(draft['answers'][0],'Yes')
        for value in ('true',1,None):
            with self.assertRaisesRegex(ValueError,'boolean'):self.answers.create(URL,[question],include_work_authorization=value)

    def test_length_duplicate_field_ids_and_signatures_remain_protected(self):
        question=field('Are you authorized to work in India?')
        self.assert_unanswered(self.item(dict(question,max_length=2)))
        with self.assertRaisesRegex(ValueError,'unique'):
            self.answers.create(URL,[question,question],include_work_authorization=True)
        draft=self.answers.create(URL,[dict(question,id='one'),dict(question,id='two')],include_work_authorization=True,reuse_approved=True)
        self.assertTrue(all(not item['rememberable'] and item['review_required'] for item in draft['answers']))

    def test_authorization_and_compensation_opt_ins_are_independent(self):
        self.profile['career_details']=dict(current_ctc_inr=420000)
        fields=[field('Are you authorized to work in India?'),field('Current CTC LPA','number',id='ctc')]
        for authorization,compensation,states in [(True,False,['proposed','manual']),(False,True,['manual','proposed']),(True,True,['proposed','proposed'])]:
            with self.subTest(authorization=authorization,compensation=compensation):
                draft=self.answers.create(URL,fields,include_work_authorization=authorization,include_compensation=compensation)
                self.assertEqual([item['state'] for item in draft['answers']],states)
                self.assertEqual(self.answers.get(draft['id'])['context_hash'],draft['context_hash'])
        mixed=self.draft(field('Are you authorized to work in India and what is your current CTC?'),include_compensation=True)
        self.assertEqual(mixed['answers'][0]['state'],'manual')

    def test_missing_authorization_profile_does_not_create_permissions(self):
        for value in ({},None,True,'authorized'):
            with self.subTest(value=value):
                self.profile['work_authorization']=value
                self.assert_unanswered(self.item(field('Are you authorized to work in India?')))

    def test_salary_authorization_compounds_cannot_cross_propose_in_either_direction(self):
        self.profile['career_details']=dict(current_ctc_inr=420000)
        labels=('Are you authorized to work in India and what is your current CTC?',
                'Current CTC LPA and are you authorized to work in India?',
                'Expected salary and do you require visa sponsorship in India?',
                'Do you require sponsorship in India and what is your expected salary?')
        for label in labels:
            for authorization,compensation in ((True,True),(True,False),(False,True),(False,False)):
                with self.subTest(label=label,authorization=authorization,compensation=compensation):
                    draft=self.answers.create(URL,[field(label)],reuse_approved=True,include_work_authorization=authorization,include_compensation=compensation)
                    item=draft['answers'][0]
                    self.assertEqual(item['state'],'manual');self.assertIsNone(item['answer'])
                    self.assertEqual(item['fact_ids'],[])
                    with self.assertRaises(ValueError):self.answers.approve(draft['id'],1,'fixture','Yes',True)
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM form_answer_rules').fetchone()[0],0)

    def test_api_default_strict_opt_in_and_explicit_native_approval(self):
        app=FastAPI();pairing=ProfileSync(self.store)
        app.include_router(form_answers_router(lambda:self.answers,lambda:pairing))
        with TestClient(app) as client:
            headers={'Origin':'http://testserver'}
            payload=dict(form_url=URL,fields=[field('Are you authorized to work in India?','radio',options=['Yes','No'])])
            for extra,state in [({},'manual'),({'include_work_authorization':False},'manual'),({'include_work_authorization':True},'proposed')]:
                response=client.post('/api/agent/answers/draft',headers=headers,json=dict(payload,**extra))
                self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['answers'][0]['state'],state)
            for invalid in ('true',1,None,{},[]):
                response=client.post('/api/agent/answers/draft',headers=headers,json=dict(payload,include_work_authorization=invalid))
                self.assertEqual(response.status_code,422,response.text)
            payload.update(include_work_authorization=True,reuse_approved=True)
            self.assertEqual(client.post('/api/agent/answers/draft',json=payload).status_code,403)
            draft=client.post('/api/agent/answers/draft',headers=headers,json=payload).json()
            approval=dict(draft_id=draft['id'],revision=1,field_id='fixture',answer='Yes',truth_confirmed=False)
            self.assertEqual(client.post('/api/agent/answers/approve',headers=headers,json=approval).status_code,409)
            approval.update(truth_confirmed=True,answer='1')
            self.assertEqual(client.post('/api/agent/answers/approve',headers=headers,json=approval).status_code,409)
            approval['answer']='Yes'
            self.assertEqual(client.post('/api/agent/answers/approve',headers=headers,json=approval).status_code,200)
            fresh=client.post('/api/agent/answers/draft',headers=headers,json=payload).json()
            self.assert_proposal(fresh['answers'][0],'Yes')
