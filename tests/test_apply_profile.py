import io
import json
import unittest
import tempfile
import struct
import re
import zipfile
from pathlib import Path
from unittest.mock import patch

from engine.apply_profile import export_apply_profile, extension_archive, EXTENSION_FILES
from engine.discovery import DiscoveryStore


class ApplyProfileTests(unittest.TestCase):
    def test_only_known_fields_and_fractional_experience_are_exported(self):
        profile = {'personal': {'first_name': 'Fixture', 'email': 'fixture@example.invalid', 'address_line1': 'Fixture address'},
                   'career_details': {'current_notice_period_days': 0, 'minimum_ctc_inr': 500000, 'expected_ctc_inr': None},
                   'skills_and_experience': {'total_years_experience': 0.5, 'internship_months_minimum': 6},
                   'education': {'graduation_year': 2025}, 'demographics': {'gender': 'private'}}
        result = export_apply_profile(profile)
        self.assertEqual(result['fields']['notice_days'], '0')
        self.assertEqual(result['fields']['full_time_years'], '0.5')
        self.assertEqual(result['fields']['address_line1'], 'Fixture address')
        self.assertNotIn('salary', json.dumps(result))
        self.assertNotIn('internship', json.dumps(result))
        self.assertNotIn('private', json.dumps(result))

    def test_zip_has_extension_code_only_and_minimal_permissions(self):
        archive = extension_archive(Path(__file__).resolve().parent.parent)
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            self.assertEqual(set(zipped.namelist()), {'review-and-fill/' + filename for filename in EXTENSION_FILES})
            self.assertIn('review-and-fill/reviewed-choice.js',zipped.namelist())
            self.assertIn('review-and-fill/assistant-bridge.js',zipped.namelist())
            self.assertIn(b'CareerAgent contributors', zipped.read('review-and-fill/CAREER_AGENT_LICENSE.txt'))
            self.assertIn(b'1d5f668', zipped.read('review-and-fill/THIRD_PARTY_NOTICES.txt'))
            manifest = json.loads(zipped.read('review-and-fill/manifest.json'))
            html = zipped.read('review-and-fill/popup.html').decode()
            for resource in re.findall(r'<script[^>]+src="([^"]+)"|<link[^>]+href="([^"]+)"', html):
                self.assertIn('review-and-fill/' + next(value for value in resource if value), zipped.namelist())
            for resource in re.findall(r"importScripts\('([^']+)'\)", zipped.read('review-and-fill/background.js').decode()):
                self.assertIn('review-and-fill/' + resource, zipped.namelist())
            for size, filename in manifest['icons'].items():
                content = zipped.read('review-and-fill/' + filename)
                self.assertEqual(content[:8], b'\x89PNG\r\n\x1a\n')
                self.assertEqual(struct.unpack('>II', content[16:24]), (int(size), int(size)))
        self.assertEqual(set(manifest['permissions']), {'activeTab', 'scripting', 'storage'})
        self.assertNotIn('host_permissions', manifest)
        self.assertNotIn('content_scripts', manifest)
        self.assertEqual(manifest['background'], {'service_worker':'background.js'})
        self.assertIn('https://*/*', manifest['optional_host_permissions'])

    def test_download_endpoints_are_private_and_do_not_enable_submission(self):
        from fastapi.testclient import TestClient
        import api.server as server
        with tempfile.TemporaryDirectory() as directory, patch.object(server, 'discovery', DiscoveryStore(Path(directory) / 'jobs.db')), patch.object(server, 'load_profile', return_value={'personal': {'first_name': 'Fixture'}}):
            with TestClient(server.app) as client:
                response = client.get('/api/apply-assistant/profile')
                self.assertEqual(response.json()['fields']['first_name'], 'Fixture')
                self.assertEqual(response.headers['cache-control'], 'no-store')
                self.assertIn('attachment', response.headers['content-disposition'])
                self.assertEqual(client.get('/api/apply-assistant/extension').headers['content-type'], 'application/zip')
                self.assertEqual(client.post('/api/run/copilot').status_code, 409)


if __name__ == '__main__':
    unittest.main()
