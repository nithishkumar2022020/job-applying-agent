import copy
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.site_assistant import site_assistant_router
from engine.continuous import DiscoveryLease
from engine.discovery import DiscoveryStore
from engine.job_investigation import JobInvestigation
from engine.site_assistant import SiteAssistant
from test_discovery import PROFILE, SOURCE, job


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'config').mkdir()
        (self.root / 'config/employers.json').write_text(json.dumps({'employers':[{'id':'fixture','name':'Fixture'}]}))
        self.store = DiscoveryStore(self.root / 'jobs.db')
        self.profile = copy.deepcopy(PROFILE)
        self.store.save_source(SOURCE, [job(company='Fixture')], self.profile)
        self.job = self.store.snapshot(self.profile)['jobs'][0]
        self.verifier = Mock()
        self.verifier.verify.return_value = dict(status='access_blocked', reason='Robots restriction; existing evidence retained', evidence=[])

    def test_known_candidate_uses_existing_verifier_under_shared_lease(self):
        result = JobInvestigation(self.root, self.store, self.verifier).run(self.job, self.profile)
        self.assertEqual(result['status'], 'access_blocked')
        self.assertEqual(self.verifier.verify.call_args.args[0]['employer_id'], 'fixture')
        lease = DiscoveryLease(self.store.path)
        self.assertTrue(lease.acquire())
        lease.release()
        self.assertTrue(self.store.get_job(self.job['id'], self.profile)['active'])

    def test_unknown_employer_never_fetches(self):
        result = JobInvestigation(self.root, self.store, self.verifier).run({**self.job, 'company':'Unknown'}, self.profile)
        self.assertEqual(result['status'], 'needs_review')
        self.verifier.verify.assert_not_called()

    def test_private_url_rejected_before_verification(self):
        for url in ['https://user:secret@example.invalid/jobs/1', 'https://example.invalid/jobs/1?token=private']:
            with self.assertRaises(ValueError):
                JobInvestigation(self.root, self.store, self.verifier).run({**self.job,'apply_url':url}, self.profile)
        self.verifier.verify.assert_not_called()

    def test_busy_discovery_defers_without_duplicating_work(self):
        with DiscoveryLease(self.store.path):
            result = JobInvestigation(self.root, self.store, self.verifier).run(self.job, self.profile)
        self.assertEqual(result['status'], 'deferred')
        self.verifier.verify.assert_not_called()

    def test_background_action_has_pollable_outcome_and_no_automatic_replay(self):
        async def update(*args, **kwargs):
            raise AssertionError('No profile update')
        app = FastAPI()
        app.include_router(site_assistant_router(self.store, lambda:self.profile, update, self.root, JobInvestigation(self.root,self.store,self.verifier)))
        with TestClient(app) as client:
            proposal = client.post('/api/site-assistant/plan',json=dict(message='verify this listing',job_id=self.job['id'])).json()
            response = client.post('/api/site-assistant/execute',json=dict(plan_id=proposal['id'],confirmed=True))
            self.assertEqual(response.status_code, 200, response.text)
            for attempt in range(100):
                current = client.get('/api/site-assistant/actions/'+proposal['id']).json()
                if current['status'] != 'running':
                    break
                time.sleep(.01)
            self.assertEqual(current['status'], 'completed')
            self.assertEqual(current['result']['verification']['status'], 'access_blocked')
            self.assertEqual(client.post('/api/site-assistant/execute',json=dict(plan_id=proposal['id'],confirmed=True)).status_code,409)
            self.verifier.verify.assert_called_once()

    def test_worker_restart_marks_unfinished_action_interrupted(self):
        assistant = SiteAssistant(self.store,lambda:self.profile)
        plan = assistant.plan('verify this listing',self.job['id'])
        claimed = assistant.claim(plan['id'])
        claimed['worker_pid'] = -1
        with self.store.connect() as connection:
            connection.execute('UPDATE site_assistant_plans SET data=? WHERE id=?',(json.dumps(claimed),plan['id']))
        self.assertEqual(assistant.get(plan['id'])['status'],'interrupted')
        self.assertEqual(assistant.history()[0]['status'],'interrupted')
        self.verifier.verify.assert_not_called()


if __name__ == '__main__':
    unittest.main()
