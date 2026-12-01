import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from engine.discovery import DiscoveryStore
from engine.profile_sync import ProfileSync, synced_profile

ORIGIN = 'chrome-extension://' + 'a' * 32
OTHER = 'chrome-extension://' + 'b' * 32


class ProfileSyncTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = DiscoveryStore(Path(self.directory.name) / 'jobs.db')
        self.clock = [1000]
        self.service = ProfileSync(self.store, clock=lambda: self.clock[0])

    def tearDown(self):
        self.directory.cleanup()

    def test_pair_once_hash_at_rest_and_origin_bound_persistent_token(self):
        code = self.service.challenge()['code']
        token = self.service.pair(ORIGIN, code)['token']
        self.assertTrue(self.service.authorised(ORIGIN, 'Bearer ' + token))
        self.assertFalse(self.service.authorised(OTHER, 'Bearer ' + token))
        self.assertFalse(self.service.authorised('https://attacker.invalid', 'Bearer ' + token))
        self.assertTrue(ProfileSync(self.store).authorised(ORIGIN, 'Bearer ' + token))
        with self.assertRaises(ValueError):
            self.service.pair(OTHER, code)
        with self.store.connect() as connection:
            row = connection.execute('SELECT hash FROM extension_clients').fetchone()
            self.assertNotIn(token, str(row))
            self.assertNotIn(code, str(row))
        self.service.revoke()
        self.assertFalse(self.service.authorised(ORIGIN, 'Bearer ' + token))

    def test_expiry_attempt_cap_and_invalid_origin(self):
        code = self.service.challenge()['code']
        for _ in range(10):
            with self.assertRaises(ValueError):
                self.service.pair(ORIGIN, 'x' * 32)
        with self.assertRaises(ValueError):
            self.service.pair(ORIGIN, code)
        code = self.service.challenge()['code']
        self.clock[0] += 301
        with self.assertRaises(ValueError):
            self.service.pair(ORIGIN, code)
        with self.assertRaises(ValueError):
            self.service.pair('https://attacker.invalid', code)

    def test_revision_tracks_allowed_profile_fields_without_sensitive_answers(self):
        profile = dict(personal=dict(first_name='Fixture'),skills_and_experience=dict(full_time_months=6,total_years_experience=2),demographics=dict(gender='private'))
        first = synced_profile(profile)
        self.assertEqual(first['profile']['fields']['full_time_years'], '0.5')
        profile['personal']['first_name'] = 'Updated'
        self.assertNotEqual(first['revision'], synced_profile(profile)['revision'])
        self.assertNotIn('private', str(first))

    def test_real_middleware_pairing_cors_live_updates_and_scope_restriction(self):
        import api.server as server
        profile = dict(personal=dict(first_name='Fixture'))
        original = server.load_config
        with patch.object(server, 'discovery', self.store), patch.object(server, 'load_config', side_effect=lambda name: profile if name == 'profile' else original(name)):
            with TestClient(server.app) as client:
                self.assertEqual(client.post('/api/extension-sync/connection-code', headers={'Origin': 'https://evil.invalid'}).status_code, 403)
                self.assertEqual(client.post('/api/extension-sync/connection-code').status_code, 403)
                code = client.post('/api/extension-sync/connection-code', headers={'Origin': 'http://testserver'}).json()['code']
                preflight = client.options('/api/extension-sync/pair',headers={'Origin': ORIGIN,'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type'})
                self.assertEqual(preflight.status_code, 204)
                response = client.post('/api/extension-sync/pair', headers={'Origin': ORIGIN}, json={'code': code})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers['Access-Control-Allow-Origin'], ORIGIN)
                headers = {'Origin': ORIGIN, 'Authorization': 'Bearer ' + response.json()['token']}
                first = client.get('/api/extension-sync/profile', headers=headers)
                self.assertEqual(first.status_code, 200)
                self.assertEqual(first.headers['Cache-Control'], 'no-store')
                self.assertEqual(client.get('/api/extension-sync/profile', headers={'X-RoleAtlas-Extension': 'a' * 32, 'Authorization': headers['Authorization']}).status_code, 200)
                self.assertEqual(client.get('/api/extension-sync/profile', headers={**headers, 'X-RoleAtlas-Extension': 'b' * 32}).status_code, 403)
                profile['personal']['first_name'] = 'New saved name'
                old_tag=client.get('/api/profile').headers['etag']
                profile['personal']['first_name']='Newer website change'
                self.assertEqual(client.post('/api/profile',headers={'Origin':'http://testserver','If-Match':old_tag},json={'career_details':{},'skills_and_experience':{}}).status_code,409)
                updated = client.get('/api/extension-sync/profile', headers=headers).json()
                self.assertNotEqual(first.json()['revision'], updated['revision'])
                self.assertEqual(updated['profile']['fields']['first_name'], 'Newer website change')
                self.assertEqual(client.get('/api/extension-sync/profile').status_code, 403)
                self.assertEqual(client.get('/api/extension-sync/profile', headers={**headers, 'Origin': OTHER}).status_code, 403)
                self.assertEqual(client.post('/api/config/profile', headers=headers, json={}).status_code, 403)
                self.assertEqual(client.post('/api/extension-sync/revoke', headers=headers).status_code, 403)
                self.assertEqual(client.get('/api/agent/status', headers=headers).headers['Access-Control-Allow-Origin'], ORIGIN)
                client.post('/api/extension-sync/revoke', headers={'Origin': 'http://testserver'})
                self.assertEqual(client.get('/api/extension-sync/profile', headers=headers).status_code, 403)
