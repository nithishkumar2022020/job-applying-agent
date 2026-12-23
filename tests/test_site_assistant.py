import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api.site_assistant import site_assistant_router
from engine.discovery import DiscoveryStore
from engine.job_feedback import JobFeedback
from engine.site_assistant import SiteAssistant, profile_revision
from test_discovery import PROFILE, SOURCE, job


class SiteAssistantTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = DiscoveryStore(Path(temporary.name) / 'jobs.db')
        self.profile = copy.deepcopy(PROFILE)
        self.profile['skills_and_experience']['skills'] += ['Angular']
        self.store.save_source(SOURCE, [job(title='Angular Developer', external_id='one', apply_url='https://example.invalid/jobs/one'),
                                       job(title='Junior Angular Developer', external_id='two', apply_url='https://example.invalid/jobs/two'),
                                       job(title='Python Backend Engineer', external_id='three', apply_url='https://example.invalid/jobs/three')], self.profile)
        self.jobs = self.store.snapshot(self.profile)['jobs']
        self.target = next(item for item in self.jobs if item['title'] == 'Angular Developer')
        self.other = next(item for item in self.jobs if item['title'] == 'Junior Angular Developer')
        self.service = SiteAssistant(self.store, lambda: self.profile)

        async def update(value, expected_revision):
            if expected_revision != profile_revision(self.profile):
                raise HTTPException(409, 'Profile changed')
            self.profile = value

        app = FastAPI()
        app.include_router(site_assistant_router(self.store, lambda: self.profile, update))
        self.client = TestClient(app)

    def request(self, text, job_id=None):
        response = self.client.post('/api/site-assistant/plan', json=dict(message=text, job_id=job_id))
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def execute(self, plan):
        return self.client.post('/api/site-assistant/execute', json=dict(plan_id=plan['id'], confirmed=True))

    def test_stack_preview_and_execution_preserve_every_other_profile_field(self):
        before = copy.deepcopy(self.profile)
        proposal = self.request('add Kubernetes to my tech stack')
        self.assertEqual(self.profile, before)
        self.assertEqual(proposal['action']['after'][-1], 'Kubernetes')
        self.assertEqual(self.execute(proposal).status_code, 200)
        expected = copy.deepcopy(before)
        expected['skills_and_experience']['skills'].append('Kubernetes')
        self.assertEqual(self.profile, expected)
        self.assertEqual(self.execute(proposal).status_code, 409)

    def test_stack_edit_variations_and_missing_values(self):
        for text, expected in [('remove Python from my tech stack', 'remove'),
                               ('set my tech stack to Python, RAG', 'replace'),
                               ('update skills: Python, FastAPI', 'replace')]:
            with self.subTest(text=text):
                proposal = self.request(text)
                self.assertEqual(proposal['action']['action'], 'skills')
                values = proposal['action']['after']
                if expected == 'remove':
                    self.assertNotIn('Python', values)
                else:
                    self.assertEqual(values[0], 'Python')
        self.assertEqual(self.request('update my tech stack')['status'], 'clarification')

    def test_irrelevance_learns_similar_roles_and_restore_is_narrow(self):
        result = self.execute(self.request('mark this job irrelevant', self.target['id']))
        self.assertEqual(result.status_code, 200, result.text)
        feedback = JobFeedback(self.store)
        snapshot = self.store.snapshot(self.profile)
        visible = feedback.snapshot(snapshot)
        self.assertEqual(len(visible['jobs']), 1)
        self.assertEqual(len(snapshot['jobs']), 3)
        self.assertNotIn('user_feedback', snapshot['jobs'][0])
        self.assertTrue(feedback.effect(self.other, feedback.state())['hidden'])
        restored = self.execute(self.request('restore this listing', self.other['id']))
        self.assertEqual(restored.status_code, 200)
        self.assertFalse(feedback.effect(self.other, feedback.state())['hidden'])
        self.assertTrue(feedback.effect(self.target, feedback.state())['hidden'])
        rule = result.json()['result']['rule']
        self.assertEqual(self.client.post('/api/site-assistant/rules/disable', json={'rule_id': rule['id']}).status_code, 200)

    def test_hide_does_not_learn_and_history_survives_reinitialization(self):
        self.assertEqual(self.execute(self.request('hide this listing', self.target['id'])).status_code, 200)
        feedback = JobFeedback(self.store)
        self.assertFalse(feedback.state()['rules'])
        self.assertTrue(feedback.effect(self.target, feedback.state())['hidden'])
        self.assertFalse(feedback.effect(self.other, feedback.state())['hidden'])

    def test_hidden_search_does_not_restore_current_context(self):
        self.execute(self.request('hide this listing', self.target['id']))
        plan = self.request('retrieve hidden jobs', self.other['id'])
        self.assertEqual(plan['action']['action'], 'search')
        result = self.execute(plan).json()['result']
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['jobs'][0]['id'], self.target['id'])

    def test_generic_title_feedback_is_employer_scoped(self):
        feedback = JobFeedback(self.store)
        general = {**self.target, 'title': 'Software Engineer', 'company': 'One', 'apply_url': 'https://one.example/jobs/1'}
        feedback.record(general, 'irrelevant')
        different = {**general, 'company': 'Other', 'apply_url': 'https://other.example/jobs/1'}
        self.assertFalse(feedback.effect(different, feedback.state())['hidden'])

    def test_changed_profile_rejects_old_preview(self):
        plan = self.request('add Kubernetes to my tech stack')
        self.profile['skills_and_experience']['skills'].append('SQL')
        response = self.execute(plan)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn('Kubernetes', self.profile['skills_and_experience']['skills'])

    def test_invalid_and_unsupported_commands_cannot_execute_arbitrary_actions(self):
        for text in ['run shell rm -rf /', 'submit every application', 'send emails', 'update my tech stack', 'update location to Delhi']:
            self.assertEqual(self.request(text)['status'], 'clarification')
        proposal = self.request('search Python')
        response = self.client.post('/api/site-assistant/execute', json={'plan_id':proposal['id'], 'confirmed':False})
        self.assertEqual(response.status_code, 422)

    def test_private_feedback_suppresses_new_alerts_and_already_queued_delivery(self):
        from datetime import datetime, timedelta, timezone
        from engine.alerts import AlertStore
        clock = datetime(2026, 12, 4, 9, tzinfo=timezone.utc)
        alert = AlertStore(self.store)
        def notification_job(job):
            return {**job, 'office_experience_confirmed':True, 'freshness':{'status':'verified'}, 'warnings':['Salary unconfirmed']}
        alert.observe({'jobs':[], 'sources':{SOURCE['name']:{'status':'ok'}}}, clock)
        target = notification_job(self.target)
        alert.observe({'jobs':[target], 'sources':{SOURCE['name']:{'status':'ok'}}}, clock)
        self.service.feedback.record(target, 'irrelevant')
        self.assertFalse(alert.claim([target], clock+timedelta(minutes=6))['items'])
        other = notification_job(self.other)
        before = len(alert.listing()['items'])
        alert.observe({'jobs':[other], 'sources':{SOURCE['name']:{'status':'ok'}}}, clock)
        self.assertEqual(len(alert.listing()['items']), before)

    def test_duplicate_keys_rejected_and_history_records_outcomes(self):
        response = self.client.post('/api/site-assistant/plan', content='{"message":"search Python","message":"hide this job"}', headers={'Content-Type':'application/json'})
        self.assertEqual(response.status_code, 422)
        proposal = self.request('add Kubernetes to my tech stack')
        self.execute(proposal)
        history = self.client.get('/api/site-assistant/history').json()
        self.assertEqual(history[0]['status'], 'completed')
        self.assertEqual(history[0]['action']['action'], 'skills')

    def test_typed_control_plans_do_not_claim_completion_before_browser_receipt(self):
        plan = self.request('set experience filter to 0')
        self.assertEqual(plan['action']['action'], 'site_control')
        self.assertEqual(plan['action']['target'], 'experienceFilter')
        result = self.execute(plan).json()
        self.assertEqual(result['status'], 'awaiting_client')
        receipt = dict(plan_id=result['id'], token=result['receipt_token'], state='ui_applied')
        response = self.client.post('/api/site-assistant/receipt', json=receipt)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['status'], 'ui_applied')
        self.assertEqual(self.client.post('/api/site-assistant/receipt', json=receipt).status_code, 409)
        self.assertEqual(self.client.get('/api/site-assistant/history').json()[0]['status'], 'ui_applied')

    def test_button_handoff_and_invalid_receipt(self):
        plan = self.request('click apply filters')
        self.assertEqual(plan['action']['target'], 'applyFilters')
        result = self.execute(plan).json()
        invalid = self.client.post('/api/site-assistant/receipt', json=dict(plan_id=result['id'], token='wrong', state='ui_applied'))
        self.assertEqual(invalid.status_code, 409)
        unsafe = self.request('click javascript:alert(1)')
        self.assertEqual(unsafe['status'], 'clarification')
        self.assertEqual(self.request('mark this job irrelevant')['status'], 'clarification')
        response = self.client.post('/api/site-assistant/plan', json={'message':'search Python','url':'https://evil.invalid'})
        self.assertEqual(response.status_code, 422)

    def test_details_use_stored_evidence_without_network_or_private_profile(self):
        with patch('socket.socket.connect', side_effect=AssertionError('No network')):
            result = self.execute(self.request('get more info about this job', self.target['id']))
        self.assertEqual(result.status_code, 200, result.text)
        value = result.json()['result']
        self.assertEqual(value['job']['id'], self.target['id'])
        self.assertNotIn('personal', value)


if __name__ == '__main__':
    unittest.main()
