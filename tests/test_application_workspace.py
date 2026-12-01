import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.application_workspace import application_workspace_router
from engine.application_workspace import ApplicationWorkspace, CHECKS, WorkspaceConflict
from engine.discovery import DiscoveryStore
from test_discovery import PROFILE, SOURCE, job


class ApplicationWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = DiscoveryStore(Path(self.temp.name) / 'discovery.db')
        self.profile = json.loads(json.dumps(PROFILE))
        self.store.save_source(SOURCE, [job(), job(external_id='456', apply_url='https://example.invalid/jobs/456')], self.profile)
        self.jobs = sorted(self.store.snapshot(self.profile)['jobs'], key=lambda item: item['apply_url'])
        self.service = ApplicationWorkspace(self.store, lambda: self.profile)
        app = FastAPI()
        app.include_router(application_workspace_router(self.service))
        self.client = TestClient(app)
        self.root = '/api/workspace/applications'

    def create(self, index=0):
        response = self.client.post(self.root, json={'job_id': self.jobs[index]['id']})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def post_event(self, value, event, **kwargs):
        return self.client.post(self.root+'/'+value['id']+'/events', json=dict(revision=value['revision'], event=event, **kwargs))

    def mutate_job(self, **changes):
        with self.store.connect() as connection:
            row = connection.execute('SELECT id,data FROM jobs WHERE id=?', (self.jobs[0]['id'],)).fetchone()
            record = json.loads(row[1]); record.update(changes)
            connection.execute('UPDATE jobs SET data=? WHERE id=?', (json.dumps(record), row[0]))

    def test_persistent_create_get_and_no_private_profile_echo(self):
        with patch('socket.socket.connect', side_effect=AssertionError('No network allowed')):
            value = self.service.create(self.jobs[0]['id'])
            self.assertEqual(self.service.create(self.jobs[0]['id'])['id'], value['id'])
            reloaded = ApplicationWorkspace(self.store, lambda: self.profile)
            self.assertEqual(reloaded.get(value['id']), value)
            self.assertEqual(len(reloaded.listing()), 1)
        self.assertEqual(value['status'], 'preparing')
        self.assertFalse(value['submission_verified'])
        self.assertNotIn('private@example.invalid', json.dumps(value))
        self.assertNotIn('personal', json.dumps(value))
        self.assertEqual(self.client.get(self.root).headers['cache-control'], 'no-store')

    def test_aliases_share_history_without_resetting_discovery(self):
        first = self.create()
        alternate = dict(SOURCE, name='Alternate origin')
        self.store.save_source(alternate, [job(source=alternate['name'])], self.profile)
        canonical = self.store.get_job(self.jobs[0]['id'], self.profile)
        alias = next(alias for alias in canonical['aliases'] if alias != self.jobs[0]['id'])
        self.post_event(first, 'opened_link')
        same = self.service.create(alias)
        self.assertEqual(same['id'], first['id'])
        self.assertEqual(same['revision'], 1)
        self.assertIn(alias, same['aliases'])
        self.assertEqual(len(self.store.snapshot(self.profile)['jobs']), 2)

    def test_cross_job_isolation_and_latest_document_metadata_only(self):
        first, second = self.create(), self.create(1)
        with self.store.connect() as connection:
            connection.execute('CREATE TABLE document_drafts (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            for draft_id, job_id, created, status in [('old', self.jobs[0]['id'], '2020', 'approved'), ('new', self.jobs[0]['id'], '2021', 'draft'), ('other', self.jobs[1]['id'], '2030', 'approved')]:
                connection.execute('INSERT INTO document_drafts VALUES (?,?)', (draft_id, json.dumps(dict(id=draft_id, job={'id': job_id}, created_at=created, status=status, evidence='SECRET DOCUMENT CONTENT', artifacts={'path':'/private/file'}))))
            before = connection.execute('SELECT * FROM document_drafts ORDER BY id').fetchall()
        result = self.service.get(first['id'])
        self.assertEqual(result['documents']['draft_id'], 'new')
        self.assertEqual(result['documents']['status'], 'draft')
        self.assertNotIn('SECRET', json.dumps(result))
        self.assertNotIn('/private/file', json.dumps(result))
        self.assertEqual(self.service.get(second['id'])['documents']['draft_id'], 'other')
        self.post_event(first, 'opened_link')
        self.assertEqual(self.service.get(second['id'])['events'], [])
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT * FROM document_drafts ORDER BY id').fetchall(), before)

    def test_alias_collision_preserves_both_immutable_histories(self):
        first, second = self.create(), self.create(1)
        self.post_event(first, 'opened_link')
        merged = dict(self.jobs[0], aliases=[self.jobs[0]['id'], self.jobs[1]['id']])
        with patch.object(self.store, 'get_job', return_value=merged):
            with self.assertRaises(WorkspaceConflict):
                self.service.create(self.jobs[0]['id'])
        self.assertEqual(self.service.get(first['id'])['revision'], 1)
        self.assertEqual(self.service.get(second['id'])['revision'], 0)

    def test_documents_resolve_current_alias_without_writing_other_tables(self):
        first = self.create()
        alternate = dict(SOURCE, name='Document origin')
        self.store.save_source(alternate, [job(source=alternate['name'])], self.profile)
        current = self.store.get_job(self.jobs[0]['id'], self.profile)
        alias = next(alias for alias in current['aliases'] if alias != self.jobs[0]['id'])
        with self.store.connect() as connection:
            connection.execute('CREATE TABLE document_drafts (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            connection.execute('INSERT INTO document_drafts VALUES (?,?)', ('alias-pair', json.dumps(dict(id='alias-pair', job={'id': alias}, created_at='2026', status='revoked'))))
        self.assertEqual(self.service.get(first['id'])['documents']['draft_id'], 'alias-pair')
        self.assertEqual(self.service.get(first['id'])['documents']['status'], 'revoked')

    def test_archive_exclusion_and_missing_jobs_remain_readable(self):
        value = self.create()
        self.post_event(value, 'opened_link', idempotency_key='saved-action')
        self.mutate_job(active=False)
        self.assertEqual(self.client.post(self.root, json={'job_id': self.jobs[0]['id']}).status_code, 409)
        saved = self.service.get(value['id'])
        self.assertFalse(saved['available']); self.assertTrue(saved['warnings'])
        self.assertEqual(self.post_event(value, 'opened_link', idempotency_key='saved-action').status_code, 200)
        self.assertEqual(self.post_event(saved, 'fields_reviewed').status_code, 409)
        self.assertEqual(self.post_event(saved, 'user_confirmed_submitted', note='Historical confirmation I personally saw', confirmed=True).status_code, 200)
        with self.store.connect() as connection:
            connection.execute('DELETE FROM jobs WHERE id=?', (self.jobs[0]['id'],))
        self.assertEqual(self.service.get(value['id'])['job'], value['job'])
        self.assertFalse(self.service.get(value['id'])['available'])
        self.profile['career_details']['excluded_states'] = ['Uttar Pradesh']
        self.assertEqual(self.client.post(self.root, json={'job_id': self.jobs[1]['id']}).status_code, 409)

    def test_stale_revisions_idempotency_and_atomic_append(self):
        value = self.create()
        first = self.post_event(value, 'opened_link', idempotency_key='unique-1')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(self.post_event(value, 'opened_link', idempotency_key='unique-1').json()['revision'], 1)
        self.assertEqual(self.post_event(value, 'fields_reviewed', idempotency_key='unique-1').status_code, 409)
        self.assertEqual(self.post_event(value, 'fields_reviewed').status_code, 409)
        def append(event):
            try:
                self.service.record_event(value['id'], 1, event)
                return True
            except WorkspaceConflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sum(executor.map(append, ('fields_reviewed', 'documents_reviewed'))), 1)
        saved = self.service.get(value['id'])
        self.assertEqual([event['revision'] for event in saved['events']], [1, 2])

    def test_attempt_is_not_submission_and_review_is_not_approval(self):
        value = self.create()
        self.assertEqual(self.post_event(value, 'submission_attempted').status_code, 409)
        for event in CHECKS:
            value = self.post_event(value, event).json()
            self.assertEqual(value['status'], 'preparing')
        value = self.post_event(value, 'submission_attempted').json()
        self.assertEqual(value['status'], 'attempted_unconfirmed')
        self.assertFalse(value['submission_verified'])
        self.assertEqual(value['outcome_source'], 'none')
        self.assertNotIn('approved', value['checklist'])

    def test_explicit_outcome_attestations_need_note_and_true_boolean(self):
        value = self.create()
        for event in ('user_confirmed_submitted', 'response_received', 'withdrawn'):
            for args in ({}, {'note': 'Observed'}, {'note': 'Observed', 'confirmed': False}, {'note': ' ', 'confirmed': True}):
                self.assertEqual(self.post_event(value, event, **args).status_code, 409)
        self.assertEqual(self.post_event(value, 'user_confirmed_submitted', note='Observed', confirmed=1).status_code, 422)
        value = self.post_event(value, 'user_confirmed_submitted', note='I saw the portal thank-you screen', confirmed=True).json()
        self.assertEqual(value['status'], 'user_attested_submitted')
        self.assertEqual(value['outcome_source'], 'user_attestation')
        self.assertFalse(value['submission_verified'])
        self.assertEqual(self.post_event(value, 'opened_link').status_code, 409)
        value = self.post_event(value, 'response_received', note='I received an interview invitation', confirmed=True).json()
        self.assertEqual(value['status'], 'response_received')
        value = self.post_event(value, 'withdrawn', note='I withdrew in the portal', confirmed=True).json()
        self.assertEqual(value['status'], 'withdrawn')
        self.assertEqual(self.post_event(value, 'opened_link').status_code, 409)

    def test_strict_bounded_schemas_and_no_submission_endpoint(self):
        value = self.create()
        for payload in ({'revision': True, 'event': 'opened_link'}, {'revision': 0, 'event': []},
                        {'revision': 0, 'event': 'submit'}, {'revision': 0, 'event': 'opened_link', 'note': 'x'*2001},
                        {'revision': 0, 'event': 'opened_link', 'note': '\x00'},
                        {'revision': 0, 'event': 'opened_link', 'note': None},
                        {'revision': 0, 'event': 'opened_link', 'confirmed': None},
                        {'revision': 0, 'event': 'opened_link', 'pdf': 'PRIVATE'},
                        {'revision': 0, 'event': 'opened_link', 'idempotency_key': '../bad'}):
            self.assertEqual(self.client.post(self.root+'/'+value['id']+'/events', json=payload).status_code, 422)
        for payload in ({}, {'job_id': []}, {'job_id': 'x'*201}, {'job_id': self.jobs[0]['id'], 'profile': 'SECRET'}):
            self.assertEqual(self.client.post(self.root, json=payload).status_code, 422)
        self.assertEqual(self.client.post(self.root, content='{"job_id":"a","job_id":"b"}').status_code, 422)
        self.assertEqual(self.client.post(self.root, content='x'*12001).status_code, 413)
        self.assertEqual(self.client.post(self.root+'/'+value['id']+'/submit', json={}).status_code, 404)
        self.assertEqual(self.client.get(self.root+'/unknown').status_code, 404)
        self.assertEqual(self.service.get(value['id'])['revision'], 0)

    def test_observations_do_not_complete_checks_or_change_human_revisions(self):
        value = self.create()
        for index, event in enumerate(('fields_filled_unconfirmed', 'attachment_attempted_unconfirmed', 'submission_attempted_unconfirmed')):
            payload = dict(job_url=value['job']['apply_url'], event=event, idempotency_key='extension-'+str(index), approval_id='approval-unverified')
            response = self.client.post('/api/workspace/observations', json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.json()['recorded'])
            self.assertEqual(response.headers['cache-control'], 'no-store')
            saved = self.service.get(value['id'])
            self.assertEqual(saved['revision'], 0)
            self.assertEqual(saved['events'], [])
            self.assertFalse(any(saved['checklist'].values()))
            self.assertEqual(saved['status'], 'preparing')
            self.assertEqual(saved['outcome_source'], 'none')
            self.assertFalse(saved['submission_verified'])
            self.assertEqual(saved['next_action'], value['next_action'])
        restored = ApplicationWorkspace(self.store, lambda: self.profile).get(value['id'])
        self.assertEqual(len(restored['observations']), 3)
        for observation in restored['observations']:
            self.assertEqual(observation['source'], 'extension_reported')
            self.assertFalse(observation['confirmed'])
            self.assertFalse(observation['submission_verified'])
        attested = self.post_event(value, 'user_confirmed_submitted', confirmed=True, note='Personally saw confirmation').json()
        self.assertEqual(attested['revision'], 1)
        self.service.record_observation(value['job']['apply_url'], 'submission_attempted_unconfirmed', 'extension-after-attestation')
        saved = self.service.get(value['id'])
        self.assertEqual(saved['status'], 'user_attested_submitted')
        self.assertEqual(saved['revision'], 1)
        self.assertFalse(saved['submission_verified'])

    def test_observation_replay_wrong_job_and_payload_are_rejected(self):
        first, second = self.create(), self.create(1)
        payload = dict(job_url=first['job']['apply_url'], event='fields_filled_unconfirmed', idempotency_key='extension-global-key')
        response = self.client.post('/api/workspace/observations', json=payload).json()
        retry = self.client.post('/api/workspace/observations', json={**payload, 'job_url': payload['job_url']+'/?utm_source=extension#form'})
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json(), response)
        for changes in ({'job_url': second['job']['apply_url']}, {'event': 'submission_attempted_unconfirmed'}, {'approval_id': 'changed-approval'}):
            self.assertEqual(self.client.post('/api/workspace/observations', json={**payload, **changes}).status_code, 409)
        self.assertEqual(len(self.service.get(first['id'])['observations']), 1)
        self.assertEqual(self.service.get(second['id'])['observations'], [])
        response = self.client.post('/api/workspace/observations', json={**payload, 'job_url': second['job']['apply_url'], 'idempotency_key': 'other-job-key'})
        self.assertEqual(response.json()['application_id'], second['id'])

    def test_observation_unknown_url_never_creates_jobs_or_fetches(self):
        url = self.jobs[0]['apply_url']
        with patch.object(self.store, 'get_job', side_effect=AssertionError('No discovery lookup')), patch('socket.socket.connect', side_effect=AssertionError('No network')):
            result = self.service.record_observation(url, 'fields_filled_unconfirmed', 'not-yet-created')
        self.assertFalse(result['recorded'])
        self.assertTrue(result['message'].startswith('Create workspace'))
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM workspace_observations').fetchone()[0], 0)
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM workspace_applications').fetchone()[0], 0)
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM jobs').fetchone()[0], 2)
        value = self.create()
        with patch.object(self.store, 'get_job', side_effect=AssertionError('No discovery lookup')):
            self.assertTrue(self.service.record_observation(url, 'fields_filled_unconfirmed', 'not-yet-created')['recorded'])
            unknown = self.service.record_observation('https://unknown.invalid/not-a-job', 'submission_attempted_unconfirmed', 'unknown-url')
            self.assertFalse(unknown['recorded'])
        self.assertEqual(self.service.get(value['id'])['revision'], 0)

    def test_observation_private_fields_and_invalid_metadata_rejected(self):
        value = self.create()
        payload = dict(job_url=value['job']['apply_url'], event='fields_filled_unconfirmed', idempotency_key='private-test')
        changes = [{'event': event} for event in ('fields_reviewed', 'user_confirmed_submitted', 'submit', [], None)]
        changes += [{'job_url': url} for url in (None, 'javascript:alert(1)', 'file:///etc/passwd', 'https://user:password@example.invalid/jobs/123', 'https://example.invalid/jobs/123\n', 'https://example.invalid:bad/job', 'x'*2049)]
        changes += [{'idempotency_key': key} for key in (None, '', 'x'*101, '../replay')]
        changes += [{'approval_id': approval} for approval in (None, [], 'x'*201, 'private@example.invalid')]
        changes += [{key: 'PRIVATE'} for key in ('pdf', 'profile', 'fields', 'note', 'confirmed', 'revision', 'application_id', 'resume_bytes')]
        for change in changes:
            response = self.client.post('/api/workspace/observations', json={**payload, **change})
            self.assertEqual(response.status_code, 422, (change, response.text))
            self.assertNotIn('PRIVATE', response.text)
        self.assertEqual(self.client.post('/api/workspace/observations', json={}).status_code, 422)
        self.assertEqual(self.service.get(value['id'])['observations'], [])

    def test_observation_sensitive_url_query_keys_rejected_before_replay_or_storage(self):
        value = self.create()
        payload = dict(job_url=value['job']['apply_url'], event='fields_filled_unconfirmed', idempotency_key='query-privacy')
        self.assertEqual(self.client.post('/api/workspace/observations', json=payload).status_code, 200)
        keys = ('token', 'secret', 'password', 'email', 'api_key', 'session', 'auth', 'signature',
                'ACCESS_TOKEN', 'clientSecret', 'user[email]', 'api-key', 'session_id', 'Authorization',
                'X-Amz-Signature', '%74oken', '%2574oken', 'utm_auth', 'resume', 'pdf', 'answers', 'profile')
        with self.store.connect() as connection:
            before = connection.execute('SELECT * FROM workspace_observations').fetchall()
        for index, key in enumerate(keys):
            for suffix in ('=PRIVATE_URL_VALUE', '='):
                payload['job_url'] = value['job']['apply_url']+'?id=123&'+key+suffix
                payload['idempotency_key'] = 'query-privacy' if suffix == '=' else 'private-key-'+str(index)
                response = self.client.post('/api/workspace/observations', json=payload)
                self.assertEqual(response.status_code, 422, (key, response.text))
                self.assertNotIn('PRIVATE_URL_VALUE', response.text)
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT * FROM workspace_observations').fetchall(), before)
        self.assertEqual(self.service.get(value['id'])['revision'], 0)

    def test_observation_public_requisition_query_parameters_preserved(self):
        url = 'https://example.invalid/jobs/123?id=123&gh_jid=456&title=Authentication+Engineer'
        self.mutate_job(apply_url=url)
        value = self.create()
        payload = dict(job_url=url+'&utm_source=popup', event='fields_filled_unconfirmed', idempotency_key='public-query')
        response = self.client.post('/api/workspace/observations', json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()['recorded'])
        self.assertEqual(response.json()['observation']['job_url'], value['job']['apply_url'])
        self.assertIn('id=123', response.json()['observation']['job_url'])
        self.assertIn('gh_jid=456', response.json()['observation']['job_url'])
        self.assertIn('title=Authentication+Engineer', response.json()['observation']['job_url'])


if __name__ == '__main__':
    unittest.main()
