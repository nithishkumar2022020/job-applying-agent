import copy
import json
import socket
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.form_answers import form_answers_router
from engine.answer_bridge import AnswerBridge, ENGINE, render_plans
from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers
from engine.profile_sync import ProfileSync


URL='https://employer.example.invalid/apply/123'
PROFILE=dict(personal=dict(full_name='Private Fixture Name',email='private-fixture@example.invalid'),education=dict(degree='B.Tech',field_of_study='ECE'),skills_and_experience=dict(full_time_months=6,skills=['Python','RAG']),career_details=dict(current_ctc_inr=420000),work_authorization=dict(authorized_to_work=True,authorized_countries=['India']))


def field(label='What motivates you?',**extra):
    result=dict(id='fixture',label=label,context='',type='textarea',required=True,options=[],max_length=2000)
    result.update(extra)
    return result


def plan(field_id='fixture',action='facts',fact_ids=None,job_evidence_ids=None):
    return dict(field_id=field_id,action=action,fact_ids=['profile:skill:0'] if fact_ids is None else fact_ids,job_evidence_ids=[] if job_evidence_ids is None else job_evidence_ids)


class AnswerBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.base=Path(self.temporary.name)
        self.profile=copy.deepcopy(PROFILE);self.store=DiscoveryStore(self.base/'discovery.db')
        self.documents=ApplicationDocuments(self.base,self.store,lambda:self.profile)
        self.answers=FormAnswers(self.store,lambda:self.profile,self.documents)
        self.bridge=AnswerBridge(self.store,self.answers)
        self.job=dict(id='fixture-job',company='Fixture',title='Developer',active=True,status='new',description='Responsibilities: Build Python services. Requirements: Must have RAG skills.')
        self.job_patch=patch.object(self.store,'get_job',return_value=self.job);self.job_patch.start()

    def tearDown(self):self.job_patch.stop();self.temporary.cleanup()

    def draft(self,fields=None,**extra):return self.answers.create(URL,fields or [field()],**extra)

    def request(self,draft=None):
        draft=draft or self.draft()
        return self.bridge.request(draft['id'],draft['revision'],True)

    def assert_no_rules(self):
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM form_answer_rules').fetchone()[0],0)

    def test_explicit_request_only_and_default_composer_unchanged(self):
        draft=self.draft();self.assertEqual(draft['answers'][0]['state'],'missing')
        self.assertEqual(self.bridge.pending(),dict(tasks=[]))
        for approved in (False,None,1,'true'):
            with self.assertRaisesRegex(ValueError,'Explicit'):self.bridge.request(draft['id'],1,approved)
        self.assertEqual(self.answers.get(draft['id']),draft)
        self.assertEqual(self.bridge.pending(),dict(tasks=[]))

    def test_flat_status_pending_and_five_minute_scan_expiry(self):
        draft=self.draft();task=self.request(draft)
        self.assertEqual(set(task),{'id','revision','status','draft_id','draft_revision','expires_at','field_count'})
        self.assertEqual(task['status'],'pending');self.assertEqual(task['draft_revision'],1)
        self.assertEqual(task['field_count'],1)
        self.assertLessEqual(task['expires_at'],draft['created']+300)
        self.assertEqual(self.bridge.pending(),dict(tasks=[task]))
        self.assertEqual(self.bridge.status(task['id']),task)
        self.assertNotIn('facts',json.dumps(task))

    def test_idempotent_durable_request_and_immutable_packet(self):
        draft=self.draft();task=self.request(draft);packet=self.bridge.packet(task['id'])
        self.assertEqual(self.request(draft),task)
        fresh=AnswerBridge(self.store,self.answers)
        self.assertEqual(fresh.status(task['id']),task);self.assertEqual(fresh.packet(task['id']),packet)
        packet['facts'].clear();packet['fields'][0]['label']='Mutated locally'
        self.assertTrue(fresh.packet(task['id'])['facts'])
        self.assertEqual(fresh.packet(task['id'])['fields'][0]['label'],'What motivates you?')

    def test_packet_excludes_private_profile_sensitive_fields_and_answers(self):
        fields=[field(),field('Tell us about yourself',id='intro'),field('Current CTC LPA',id='salary',type='number'),field('Are you authorized to work in India?',id='auth',type='text'),field('Upload resume',id='upload',type='file'),field('Skills',id='select',type='select',options=['Python']),field('Other background',id='approved')]
        draft=self.draft(fields,include_compensation=True,include_work_authorization=True)
        draft=self.answers.approve(draft['id'],1,'approved','Private approved correction',True)
        packet=self.bridge.packet(self.request(draft)['id'])
        self.assertEqual({value['id'] for value in packet['fields']},{'fixture','intro'})
        text=json.dumps(packet)
        for private in ('Private Fixture Name','private-fixture@example.invalid','420000','authorized_to_work','Private approved correction','profile_hash','sources','resume'):
            self.assertNotIn(private,text)
        self.assertTrue(all(fact['kind'] in ('education','experience','internship','project','skill') for fact in packet['facts']))
        self.assertNotIn('answer',packet['fields'][0]);self.assertNotIn('context_hash',packet)

    def test_only_confirmed_current_inventory_facts_enter_packet(self):
        inventory=self.documents.seed(0)
        inventory=self.documents.add_fact(inventory['revision'],'project','Public fixture','Built a retrieval evaluation service.')
        project=inventory['facts'][-1]['id']
        packet=self.bridge.packet(self.request()['id'])
        self.assertNotIn('inventory:'+project,{fact['id'] for fact in packet['facts']})
        self.documents.confirm(inventory['revision'],[project])
        packet=self.bridge.packet(self.request()['id'])
        self.assertIn('inventory:'+project,{fact['id'] for fact in packet['facts']})

    def test_sensitive_fact_text_is_not_exposed(self):
        inventory=self.documents.seed(0)
        inventory=self.documents.add_fact(inventory['revision'],'project','Public fixture','Current salary is a private value.')
        self.documents.confirm(inventory['revision'],[inventory['facts'][-1]['id']])
        packet=self.bridge.packet(self.request()['id'])
        self.assertNotIn('Current salary',json.dumps(packet))

    def test_no_eligible_fields_or_stale_request_revision_is_rejected(self):
        for question in (field('Work authorization'),field('Expected salary'),field('Skills',type='select',options=['Python'])):
            draft=self.draft([question])
            with self.assertRaisesRegex(ValueError,'No eligible'):self.request(draft)
        draft=self.draft()
        with self.assertRaisesRegex(ValueError,'revision'):self.bridge.request(draft['id'],2,True)
        for revision in (True,'1'):
            with self.assertRaisesRegex(ValueError,'integer'):self.bridge.request(draft['id'],revision,True)

    def test_fact_recipe_is_grounded_grouped_and_requires_approval_before_reuse(self):
        draft=self.draft();task=self.request(draft)
        selected=['profile:full_time_months','profile:skill:0','profile:skill:1']
        result=self.bridge.respond(task['id'],1,[plan(fact_ids=selected)])
        self.assertEqual(result['status'],'completed');self.assertEqual(result['revision'],2)
        self.assertEqual(result['draft_revision'],2)
        updated=self.answers.get(draft['id']);item=updated['answers'][0]
        self.assertEqual(item['answer'],'I have 6 months of full-time experience. My listed technical skills include Python, RAG.')
        self.assertEqual(item['fact_ids'],selected);self.assertEqual(item['state'],'proposed')
        self.assertTrue(item['review_required']);self.assertNotIn('approval_source',item)
        self.assertEqual(item['engine'],ENGINE);self.assertFalse(item['generated_prose'])
        self.assertEqual(updated['external_model_calls'],0);self.assertFalse(updated['submission_enabled'])
        self.assert_no_rules()
        self.assertEqual(self.draft(reuse_approved=True)['answers'][0]['state'],'missing')
        self.answers.approve(draft['id'],2,'fixture',None,True)
        self.assertEqual(self.draft(reuse_approved=True)['answers'][0]['state'],'approved')

    def test_project_rendering_uses_existing_letter_semantics(self):
        inventory=self.documents.seed(0)
        inventory=self.documents.add_fact(inventory['revision'],'project','Public fixture','Built a retrieval evaluation service.')
        identifier=inventory['facts'][-1]['id'];self.documents.confirm(inventory['revision'],[identifier])
        draft=self.draft();task=self.request(draft)
        self.bridge.respond(task['id'],1,[plan(fact_ids=['inventory:'+identifier])])
        self.assertEqual(self.answers.get(draft['id'])['answers'][0]['answer'],'I built a retrieval evaluation service.')

    def test_job_evidence_references_are_not_rendered_as_candidate_claims(self):
        draft=self.draft(job_id='fixture-job',binding_confirmed=True);task=self.request(draft)
        packet=self.bridge.packet(task['id']);self.assertTrue(packet['job_evidence'])
        evidence=[packet['job_evidence'][0]['id']]
        self.bridge.respond(task['id'],1,[plan(job_evidence_ids=evidence)])
        item=self.answers.get(draft['id'])['answers'][0]
        self.assertEqual(item['job_evidence_ids'],evidence)
        self.assertEqual(item['answer'],'My listed technical skills include Python.')
        self.assertNotIn('Must have',item['answer'])

    def test_unbound_evidence_cannot_be_selected(self):
        task=self.request();self.assertEqual(self.bridge.packet(task['id'])['job_evidence'],[])
        with self.assertRaisesRegex(ValueError,'job_evidence_ids'):self.bridge.respond(task['id'],1,[plan(job_evidence_ids=['job:0'])])

    def test_ask_user_question_is_generated_server_side_and_not_an_answer(self):
        draft=self.draft();task=self.request(draft)
        self.bridge.respond(task['id'],1,[plan(action='ask_user',fact_ids=[])])
        item=self.answers.get(draft['id'])['answers'][0]
        self.assertEqual(item['state'],'missing');self.assertIsNone(item['answer'])
        self.assertEqual(item['question'],'Please provide your truthful answer to: What motivates you?')
        self.assertEqual(item['fact_ids'],[]);self.assertTrue(item['review_required']);self.assert_no_rules()

    def test_malformed_unknown_duplicate_and_private_prose_plans_are_atomic(self):
        draft=self.draft();task=self.request(draft)
        invalid=[[],[dict(plan(),answer='I am an expert')],[dict(plan(),api_key='private')],[plan(field_id='unknown')],[plan(fact_ids=[])],[plan(fact_ids=['profile:skill:0','profile:skill:0'])],[plan(fact_ids=['profile:current_ctc_inr'])],[plan(fact_ids=['profile:work_authorization.authorized_to_work'])],[plan(fact_ids=['unknown'])],[plan(action='prose')],[plan(action='ask_user')],[plan(action='ask_user',fact_ids=[],job_evidence_ids=['job:0'])],[plan(job_evidence_ids=['unknown'])],[plan(fact_ids='profile:skill:0')],[plan(),plan()]]
        for plans in invalid:
            with self.subTest(plans=plans):
                with self.assertRaises(ValueError):self.bridge.respond(task['id'],1,plans)
                self.assertEqual(self.answers.get(draft['id']),draft)
                self.assertEqual(self.bridge.status(task['id']),task)
                self.assert_no_rules()

    def test_all_eligible_fields_must_be_covered_once_before_any_write(self):
        draft=self.draft([field(id='one'),field(id='two')]);task=self.request(draft)
        for plans in ([plan(field_id='one')],[plan(field_id='one'),plan(field_id='one')],[plan(field_id='one'),plan(field_id='two',fact_ids=['bad'])]):
            with self.subTest(plans=plans):
                with self.assertRaises(ValueError):self.bridge.respond(task['id'],1,plans)
                self.assertEqual(self.answers.get(draft['id']),draft)
        self.bridge.respond(task['id'],1,[plan(field_id='two',action='ask_user',fact_ids=[]),plan(field_id='one')])
        updated=self.answers.get(draft['id'])
        self.assertEqual(updated['revision'],2)
        self.assertEqual([item['state'] for item in updated['answers']],['proposed','missing'])

    def test_max_length_is_not_truncated_and_other_fields_are_unchanged(self):
        draft=self.draft([field(id='short',max_length=5),field('Expected salary',id='manual')]);task=self.request(draft)
        with self.assertRaises(ValueError):self.bridge.respond(task['id'],1,[plan(field_id='short')])
        self.assertEqual(self.answers.get(draft['id']),draft)
        self.bridge.respond(task['id'],1,[plan(field_id='short',action='ask_user',fact_ids=[])])
        self.assertEqual(self.answers.get(draft['id'])['answers'][1],draft['answers'][1])

    def test_already_approved_and_fresh_review_answers_are_preserved_exactly(self):
        draft=self.draft([field(),field('Other question',id='approved'),field('Current CTC LPA',id='salary',type='number'),field('Are you authorized to work in India?',id='auth')],include_compensation=True,include_work_authorization=True)
        draft=self.answers.approve(draft['id'],1,'approved','Candidate-approved text.',True)
        task=self.request(draft)
        self.bridge.respond(task['id'],1,[plan()])
        self.assertEqual(self.answers.get(draft['id'])['answers'][1:],draft['answers'][1:])

    def test_expiry_during_recipe_validation_prevents_late_write(self):
        draft=self.draft();task=self.request(draft);clock=[task['expires_at']-1]
        def render(plans,packet):
            result=render_plans(plans,packet);clock[0]=task['expires_at'];return result
        with patch('engine.answer_bridge.time.time',side_effect=lambda:clock[0]),patch('engine.answer_bridge.render_plans',side_effect=render):
            with self.assertRaisesRegex(ValueError,'expired'):self.bridge.respond(task['id'],1,[plan()])
        self.assertEqual(self.answers.get(draft['id']),draft)
        self.assertEqual(self.bridge.status(task['id'])['status'],'expired')

    def test_profile_change_during_validation_prevents_stale_write(self):
        draft=self.draft();task=self.request(draft)
        def render(plans,packet):
            result=render_plans(plans,packet)
            self.profile['skills_and_experience']['full_time_months']=7
            return result
        with patch('engine.answer_bridge.render_plans',side_effect=render):
            with self.assertRaisesRegex(ValueError,'stale'):self.bridge.respond(task['id'],1,[plan()])
        with self.store.connect() as connection:
            stored=json.loads(connection.execute('SELECT data FROM form_answer_drafts WHERE id=?',(draft['id'],)).fetchone()[0])
        self.assertEqual(stored,draft)

    def test_profile_changes_stale_task_and_reject_packet_or_response(self):
        draft=self.draft();task=self.request(draft)
        self.profile['skills_and_experience']['skills'].append('SQL')
        with self.assertRaisesRegex(ValueError,'stale'):self.bridge.respond(task['id'],1,[plan()])
        self.assertEqual(self.bridge.status(task['id'])['status'],'stale')
        with self.assertRaisesRegex(ValueError,'stale'):self.bridge.packet(task['id'])
        self.assertEqual(self.bridge.pending(),dict(tasks=[]));self.assert_no_rules()

    def test_draft_approval_and_job_changes_stale_tasks(self):
        draft=self.draft();task=self.request(draft)
        self.answers.approve(draft['id'],1,'fixture','Candidate correction',True)
        with self.assertRaisesRegex(ValueError,'stale'):self.bridge.respond(task['id'],1,[plan()])
        self.assertEqual(self.answers.get(draft['id'])['answers'][0]['answer'],'Candidate correction')
        draft=self.draft(job_id='fixture-job',binding_confirmed=True);task=self.request(draft)
        self.job['description']='Responsibilities: Different work.'
        self.assertEqual(self.bridge.status(task['id'])['status'],'stale')

    def test_forget_cannot_be_undone_by_late_response(self):
        draft=self.draft();task=self.request(draft);self.answers.forget(URL)
        with self.assertRaisesRegex(ValueError,'Unknown assistant task'):self.bridge.respond(task['id'],1,[plan()])
        with self.assertRaises(ValueError):self.answers.get(draft['id'])

    def test_forget_physically_removes_pending_and_completed_packets_only_for_scope(self):
        pending=self.request();completed=self.request()
        self.bridge.respond(completed['id'],1,[plan()])
        other_draft=self.answers.create(URL+'/other',[field()])
        other=self.request(other_draft)
        self.answers.forget(URL)
        for task in (pending,completed):
            with self.subTest(task=task):
                with self.assertRaisesRegex(ValueError,'Unknown assistant task'):self.bridge.packet(task['id'])
                with self.assertRaisesRegex(ValueError,'Unknown assistant task'):self.bridge.status(task['id'])
                with self.store.connect() as connection:
                    self.assertIsNone(connection.execute('SELECT data FROM answer_bridge_tasks WHERE id=?',(task['id'],)).fetchone())
                    self.assertIsNone(connection.execute('SELECT data FROM form_answer_drafts WHERE id=?',(task['draft_id'],)).fetchone())
        self.assertEqual(self.bridge.status(other['id']),other)
        self.assertTrue(self.bridge.packet(other['id'])['fields'])

    def test_cancel_and_expiry_are_durable_and_prevent_replay(self):
        draft=self.draft();task=self.request(draft)
        cancelled=self.bridge.cancel(task['id'],1)
        self.assertEqual(cancelled['status'],'cancelled');self.assertEqual(cancelled['revision'],2)
        self.assertEqual(self.request(draft),cancelled)
        with self.assertRaisesRegex(ValueError,'cancelled'):self.bridge.respond(task['id'],1,[plan()])
        task=self.request()
        with patch('engine.answer_bridge.time.time',return_value=task['expires_at']):
            with self.assertRaisesRegex(ValueError,'expired'):self.bridge.respond(task['id'],1,[plan()])
        self.assertEqual(self.bridge.status(task['id'])['status'],'expired')

    def test_expiry_is_capped_by_existing_scan_age(self):
        draft=self.draft();draft['created']-=250;self.answers.save(draft)
        task=self.request(draft);self.assertLessEqual(task['expires_at'],time.time()+50)
        draft=self.draft();draft['created']-=301;self.answers.save(draft)
        with self.assertRaisesRegex(ValueError,'scan has expired'):self.request(draft)

    def test_completed_replay_and_wrong_task_revisions_do_not_write(self):
        draft=self.draft();task=self.request(draft)
        for revision in (2,True,'1'):
            with self.assertRaisesRegex(ValueError,'revision'):self.bridge.respond(task['id'],revision,[plan()])
            with self.assertRaisesRegex(ValueError,'revision'):self.bridge.cancel(task['id'],revision)
        completed=self.bridge.respond(task['id'],1,[plan()]);updated=self.answers.get(draft['id'])
        self.assertEqual(self.request(draft),completed)
        with self.assertRaisesRegex(ValueError,'completed'):self.bridge.respond(task['id'],1,[plan()])
        self.assertEqual(self.answers.get(draft['id']),updated)

    def test_pending_limit_and_concurrent_idempotent_requests(self):
        draft=self.draft()
        with ThreadPoolExecutor(max_workers=4) as pool:
            tasks=list(pool.map(lambda _:self.request(draft),range(4)))
        self.assertEqual(len({task['id'] for task in tasks}),1)
        for unused in range(9):self.request()
        with self.assertRaisesRegex(ValueError,'10 pending'):self.request()
        self.bridge.cancel(tasks[0]['id'],1);self.request()
        self.assertEqual(len(self.bridge.pending()['tasks']),10)

    def test_concurrent_responses_apply_exactly_once(self):
        draft=self.draft();task=self.request(draft)
        def respond(unused):
            try:return self.bridge.respond(task['id'],1,[plan()])['status']
            except ValueError:return 'rejected'
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(respond,range(2)))
        self.assertCountEqual(results,['completed','rejected'])
        self.assertEqual(self.answers.get(draft['id'])['revision'],2);self.assert_no_rules()

    def test_task_write_failure_rolls_back_draft_atomically(self):
        draft=self.draft();task=self.request(draft)
        with self.store.connect() as connection:
            connection.execute("CREATE TRIGGER reject_bridge_completion BEFORE UPDATE ON answer_bridge_tasks BEGIN SELECT RAISE(ABORT,'fixture write failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.bridge.respond(task['id'],1,[plan()])
        self.assertEqual(self.answers.get(draft['id']),draft)
        self.assertEqual(self.bridge.status(task['id']),task)

    def test_private_api_access_and_strict_models_without_network_calls(self):
        app=FastAPI();pairing=ProfileSync(self.store)
        app.include_router(form_answers_router(lambda:self.answers,lambda:pairing))
        draft=self.draft();base='/api/agent/answers/assistant'
        with TestClient(app) as client,patch.object(socket,'create_connection',side_effect=AssertionError('No provider/network calls')):
            headers={'Origin':'http://testserver'};body=dict(draft_id=draft['id'],revision=1,approved=True)
            for request_headers in ({},{'Origin':'https://evil.invalid'}):
                self.assertEqual(client.post(base+'/request',headers=request_headers,json=body).status_code,403)
            for invalid in (dict(body,approved='true'),dict(body,approved=1),dict(body,revision=True),dict(body,api_key='private')):
                self.assertEqual(client.post(base+'/request',headers=headers,json=invalid).status_code,422)
            self.assertEqual(client.post(base+'/request',headers=headers,json=dict(body,approved=False)).status_code,409)
            response=client.post(base+'/request',headers=headers,json=body)
            self.assertEqual(response.status_code,200,response.text);task=response.json()
            for suffix in ('/pending','/task/'+task['id'],'/packet/'+task['id']):
                self.assertEqual(client.get(base+suffix).status_code,403)
                self.assertEqual(client.get(base+suffix,headers=headers).status_code,200)
            payload=dict(task_id=task['id'],revision=1,plans=[dict(plan(),answer='Invented prose')])
            self.assertEqual(client.post(base+'/respond',headers=headers,json=payload).status_code,422)
            payload['plans']=[plan()]
            response=client.post(base+'/respond',headers=headers,json=payload)
            self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'completed')
            self.assertEqual(client.post(base+'/respond',headers=headers,json=payload).status_code,409)

    def test_actual_server_middleware_supports_paired_request_poll_and_cancel_only(self):
        import api.server as server
        pairing=ProfileSync(self.store);origin='chrome-extension://'+'a'*32
        token=pairing.pair(origin,pairing.challenge()['code'])['token']
        draft=self.draft();base='/api/agent/answers/assistant'
        body=dict(draft_id=draft['id'],revision=draft['revision'],approved=True)
        headers={'Origin':origin,'Authorization':'Bearer '+token}
        with patch.object(server,'discovery',self.store),patch.object(server,'load_profile',return_value=self.profile),TestClient(server.app) as client:
            self.assertEqual(client.post(base+'/request',headers={'Origin':origin},json=body).status_code,403)
            response=client.post(base+'/request',headers=headers,json=body)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.headers['Access-Control-Allow-Origin'],origin)
            task=response.json()
            response=client.get(base+'/task/'+task['id'],headers=headers)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.headers['Access-Control-Allow-Origin'],origin)
            preflight={'Origin':origin,'Access-Control-Request-Method':'GET','Access-Control-Request-Headers':'Authorization'}
            self.assertEqual(client.options(base+'/task/'+task['id'],headers=preflight).status_code,204)
            self.assertNotEqual(client.options(base+'/task/not-a-valid-id',headers=preflight).status_code,204)
            for path in ('/pending','/packet/'+task['id']):
                self.assertNotIn('Access-Control-Allow-Origin',client.get(base+path,headers=headers).headers)
            self.assertEqual(client.post(base+'/request',headers={**headers,'Origin':'https://evil.invalid'},json=body).status_code,403)
            response=client.post(base+'/cancel',headers=headers,json=dict(task_id=task['id'],revision=task['revision']))
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['status'],'cancelled')
            self.assertEqual(response.headers['Access-Control-Allow-Origin'],origin)
            pairing.revoke()
            self.assertEqual(client.post(base+'/request',headers=headers,json=body).status_code,403)

    def test_paired_extension_and_optional_bridge_factory(self):
        app=FastAPI();pairing=ProfileSync(self.store);origin='chrome-extension://'+'a'*32
        token=pairing.pair(origin,pairing.challenge()['code'])['token']
        app.include_router(form_answers_router(lambda:self.answers,lambda:pairing,lambda:self.bridge))
        draft=self.draft();body=dict(draft_id=draft['id'],revision=1,approved=True)
        with TestClient(app) as client:
            self.assertEqual(client.post('/api/agent/answers/assistant/request',headers={'Origin':origin},json=body).status_code,403)
            response=client.post('/api/agent/answers/assistant/request',headers={'Origin':origin,'Authorization':'Bearer '+token},json=body)
            self.assertEqual(response.status_code,200,response.text)
            task=response.json()
            response=client.post('/api/agent/answers/assistant/cancel',headers={'Origin':origin,'Authorization':'Bearer '+token},json=dict(task_id=task['id'],revision=1))
            self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'cancelled')
