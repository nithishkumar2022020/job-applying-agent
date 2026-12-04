import copy
import tempfile
import unittest
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.candidate_knowledge import knowledge_router
from engine.candidate_knowledge import CandidateKnowledge
from engine.discovery import DiscoveryStore
from engine.profile_sync import ProfileSync


PROFILE=dict(personal=dict(full_name='Fixture Candidate',email='private@example.invalid',city='Noida',country='India'),
    education=dict(institution='Fixture College',degree='B.Tech'),
    skills_and_experience=dict(full_time_months=6,skills=['Python','RAG']),
    career_details=dict(current_notice_period_days=0,current_ctc_inr=300000,expected_compensation=dict(preference='negotiable_then_range',currency='INR',period='year',fallback_min_inr=300000,fallback_max_inr=600000,single_amount_policy='ask_candidate')),
    work_authorization=dict(authorized_to_work=True,authorized_countries=['India'],requires_sponsorship_now=False,requires_sponsorship_future=False,sponsorship_scope_countries=['India']),
    application_history=dict(employment=[dict(id='work',company='Fixture Employer',title='Engineer',confirmed=True,employment_type='full_time',start_month='2026-03',end_month='2026-08'),dict(id='intern-one',company='Intern A',title='ML Intern',confirmed=True,employment_type='internship',start_month='2025-03',end_month='2025-06'),dict(id='intern-two',company='Intern B',title='ML Intern',confirmed=True,employment_type='internship',start_month='2025-03',end_month='2025-06')],education=[dict(id='college',institution='Fixture College',degree='B.Tech',confirmed=True,end_month='2025-07')]))


class CandidateKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.profile=copy.deepcopy(PROFILE)
        self.inventory=dict(revision=1,facts=[dict(id='project',kind='project',text='Built a Python RAG evaluation service.',confirmed=True,source=dict(kind='resume')),dict(id='pending',kind='project',text='UNVERIFIED EXPERTISE',confirmed=False,source=dict(kind='resume'))])
        self.knowledge=CandidateKnowledge(lambda:self.profile,lambda:self.inventory)

    def test_graph_links_records_organisations_skills_and_confirmed_projects(self):
        graph=self.knowledge.graph()
        self.assertTrue(any(edge['predicate']=='held_role' for edge in graph['edges']))
        self.assertTrue(any(edge['predicate']=='mentions_skill' for edge in graph['edges']))
        identifiers={node['id'] for node in graph['nodes']}
        self.assertEqual(len(identifiers),len(graph['nodes']))
        self.assertTrue(all(edge['subject'] in identifiers and edge['object'] in identifiers for edge in graph['edges']))
        self.assertEqual(graph['pending_inventory_count'],1)
        self.assertNotIn('UNVERIFIED EXPERTISE',str(graph))

    def test_private_and_screening_values_require_explicit_scope(self):
        graph=self.knowledge.graph()
        self.assertNotIn('private@example.invalid',str(graph))
        self.assertNotIn('current_ctc_inr',[item['predicate'] for item in graph['assertions']])
        self.assertEqual(self.knowledge.query(key='email')['state'],'withheld')
        self.assertEqual(self.knowledge.query(key='current_ctc_inr')['state'],'withheld')
        self.assertEqual(self.knowledge.query(key='email',include_private=True)['answer'],'private@example.invalid')

    def test_tenure_uses_saved_fulltime_not_overlapping_internships(self):
        self.assertEqual(self.knowledge.query(key='full_time_months')['answer'],6)
        self.assertEqual(self.knowledge.query(key='full_time_years')['answer'],0.5)
        self.assertIsNone(self.knowledge.query(key='years_of_python')['answer'])

    def test_absence_is_not_negative_employment_evidence(self):
        self.assertTrue(self.knowledge.query(key='worked_at',employer='Fixture Employer')['answer'])
        result=self.knowledge.query(key='worked_at',employer='Neo4j')
        self.assertEqual(result['state'],'unknown');self.assertIsNone(result['answer'])

    def test_missing_dates_and_single_expected_salary_are_not_invented(self):
        self.assertIsNone(self.knowledge.query(key='start_month',record_id='college')['answer'])
        result=self.knowledge.query(key='expected_compensation',include_private=True)
        self.assertEqual(result['answer']['fallback_max_inr'],600000)
        self.assertTrue(result['requires_review'])
        self.assertIsNone(self.knowledge.query(key='expected_ctc_inr',include_private=True)['answer'])

    def test_authorization_stays_country_scoped_and_reviewed(self):
        for country in (None,'United States'):
            self.assertIsNone(self.knowledge.query(key='authorized_to_work',country=country,include_private=True)['answer'])
        result=self.knowledge.query(key='authorized_to_work',country='India',include_private=True)
        self.assertTrue(result['answer']);self.assertTrue(result['requires_review'])

    def test_conflicts_require_record_selection(self):
        self.profile['application_history']['education'][0]['institution']='Other College'
        self.assertEqual(self.knowledge.query(key='institution')['state'],'needs_clarification')
        self.assertEqual(self.knowledge.query(key='institution',record_id='college')['answer'],'Other College')

    def test_current_location_does_not_mix_past_work_locations(self):
        self.profile['application_history']['employment'][0].update(city='Other City',country='United States')
        self.assertEqual(self.knowledge.query(key='city')['answer'],'Noida')
        self.assertEqual(self.knowledge.query(key='country')['answer'],'India')
        self.assertEqual(self.knowledge.query(key='city',record_id='work')['answer'],'Other City')

    def test_changes_invalidate_revision_without_writing_profile(self):
        original=copy.deepcopy(self.profile);first=self.knowledge.graph()['revision']
        self.assertEqual(self.profile,original)
        self.profile['personal']['email']='changed@example.invalid'
        self.assertNotEqual(self.knowledge.graph()['revision'],first)
        self.inventory['revision']+=1
        self.assertNotEqual(self.knowledge.graph()['revision'],first)

    def test_unknown_question_returns_context_not_fabricated_answer(self):
        result=self.knowledge.query(question='How many years have you used Python?')
        self.assertIsNone(result['answer']);self.assertEqual(result['state'],'unknown')
        self.assertTrue(result['supporting_facts'])
        self.assertEqual(self.knowledge.query(question='Location (City)*')['answer'],'Noida')

    def test_unconfirmed_history_is_not_used(self):
        self.profile['application_history']['employment'][0]['confirmed']=False
        self.assertIsNone(self.knowledge.query(key='worked_at',employer='Fixture Employer')['answer'])

    def test_same_history_id_in_different_categories_does_not_collide(self):
        self.profile['application_history']['education'][0]['id']='work'
        graph=self.knowledge.graph()
        self.assertEqual(len(graph['nodes']),len({node['id'] for node in graph['nodes']}))
        self.assertEqual(self.knowledge.query(key='start_month',record_id='work')['state'],'needs_clarification')
        self.assertEqual(self.knowledge.query(key='start_month',record_id='record:employment:work')['answer'],'2026-03')
        self.assertIsNone(self.knowledge.query(key='start_month',record_id='record:education:work')['answer'])

    def test_private_api_requires_origin_or_valid_pairing_and_never_approves(self):
        with tempfile.TemporaryDirectory() as directory:
            pairing=ProfileSync(DiscoveryStore(Path(directory)/'test.db'))
            origin='chrome-extension://'+'a'*32;token=pairing.pair(origin,pairing.challenge()['code'])['token']
            app=FastAPI();app.include_router(knowledge_router(lambda:self.knowledge,lambda:pairing))
            with TestClient(app) as client:
                self.assertEqual(client.get('/api/knowledge/graph').status_code,403)
                self.assertEqual(client.get('/api/knowledge/graph',headers={'Origin':'https://hostile.invalid'}).status_code,403)
                self.assertEqual(client.get('/api/knowledge/graph',headers={'Sec-Fetch-Site':'same-origin'}).status_code,200)
                self.assertEqual(client.get('/api/knowledge/graph',headers={'Sec-Fetch-Site':'cross-site'}).status_code,403)
                self.assertEqual(client.get('/api/knowledge/graph',headers={'Origin':'https://hostile.invalid','Sec-Fetch-Site':'same-origin'}).status_code,403)
                headers={'Origin':origin,'Authorization':'Bearer '+token}
                response=client.get('/api/knowledge/graph',headers=headers)
                self.assertEqual(response.status_code,200);self.assertEqual(response.headers['cache-control'],'no-store')
                result=client.post('/api/knowledge/query',headers=headers,json=dict(key='city')).json()
                self.assertEqual(result['answer'],'Noida');self.assertTrue(result['requires_review'])
                self.assertEqual(client.post('/api/knowledge/query',headers=headers,json=dict(key='city',approved=True)).status_code,422)
                self.assertEqual(client.post('/api/knowledge/query',headers=headers,json=dict(question='x'*501)).status_code,422)
                pairing.revoke()
                self.assertEqual(client.get('/api/knowledge/graph',headers=headers).status_code,403)
