import getpass
import io
import json
import logging
import os
import select
import subprocess
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from engine.agent_assistant import AgentConfig
from engine.local_credentials import (
    CredentialError, clear_credentials, credential_status, load_local_credentials,
    read_credentials, save_credentials, setup_credentials,
)
from engine.playwright_application import gemini_application_config


KEY = 'synthetic-gemini-key-not-a-real-secret-12345'
MODEL = 'gemini-fixture'
BASE = Path(__file__).resolve().parent.parent


class LocalCredentialsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.path = self.base/'data/private-credentials/gemini.json'

    def save(self):
        return save_credentials(self.base, KEY, MODEL)

    def test_missing_file_does_not_create_storage_or_change_environment(self):
        environment = {}
        self.assertEqual(load_local_credentials(self.base, environment), dict(loaded=False, error=None))
        self.assertEqual(environment, {})
        self.assertFalse((self.base/'data').exists())

    def test_store_is_private_and_public_results_never_contain_key(self):
        result = self.save()
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(read_credentials(self.base)['gemini_api_key'], KEY)
        self.assertNotIn(KEY, json.dumps(result))
        self.assertNotIn(KEY, json.dumps(credential_status(self.base)))
        self.assertFalse(result['ai_enabled'])

    def test_explicit_environment_values_win_even_when_blank(self):
        self.save()
        environment = dict(GEMINI_API_KEY='explicit', GEMINI_MODEL='gemini-explicit')
        load_local_credentials(self.base, environment)
        self.assertEqual(environment, dict(GEMINI_API_KEY='explicit', GEMINI_MODEL='gemini-explicit'))
        environment = dict(GEMINI_API_KEY='')
        load_local_credentials(self.base, environment)
        self.assertEqual(environment['GEMINI_API_KEY'], '')

    def test_backend_and_runner_configs_reuse_local_model_without_enabling_ai(self):
        self.save()
        environment = {}
        load_local_credentials(self.base, environment)
        for config in (AgentConfig.from_environment({}, env=environment), gemini_application_config({}, environment)):
            self.assertEqual(config.api_key, KEY)
            self.assertEqual(config.model, MODEL)
            self.assertFalse(config.enabled)
            self.assertNotIn(KEY, repr(config))
        self.assertNotIn('ROLEATLAS_AGENT_ENABLED', environment)

    def test_custom_gemini_environment_key_has_priority_and_compatible_key_is_not_reused(self):
        self.save()
        environment = dict(CUSTOM_KEY='explicit-custom')
        load_local_credentials(self.base, environment)
        settings = dict(ai=dict(gemini=dict(api_key_env='CUSTOM_KEY')))
        self.assertEqual(AgentConfig.from_environment(settings, env=environment).api_key, 'explicit-custom')
        environment['ROLEATLAS_AGENT_PROVIDER'] = 'compatible'
        self.assertEqual(AgentConfig.from_environment(settings, env=environment).api_key, '')

    def test_rotation_is_atomic_and_failed_write_preserves_old_key(self):
        self.save()
        with patch('engine.local_credentials.os.replace', side_effect=OSError('synthetic failure')):
            with self.assertRaises(CredentialError):save_credentials(self.base, KEY+'new', MODEL)
        self.assertEqual(read_credentials(self.base)['gemini_api_key'], KEY)
        self.assertEqual([path.name for path in self.path.parent.iterdir()], ['gemini.json'])
        save_credentials(self.base, KEY+'new', MODEL)
        self.assertEqual(read_credentials(self.base)['gemini_api_key'], KEY+'new')

    def test_world_readable_file_and_directory_are_refused_without_key_in_logs(self):
        self.save()
        for target in (self.path, self.path.parent):
            with self.subTest(target=target.name):
                original = target.stat().st_mode & 0o777
                target.chmod(0o644 if target == self.path else 0o755)
                with self.assertRaises(CredentialError):read_credentials(self.base)
                with self.assertLogs('engine.local_credentials', logging.WARNING) as logs:
                    environment = {}
                    result = load_local_credentials(self.base, environment)
                self.assertEqual(environment, {})
                self.assertEqual(result['error'], 'unsafe_local_credentials')
                self.assertNotIn(KEY, str(logs.output))
                target.chmod(original)

    def test_symlink_file_and_hardlink_are_not_read_or_overwritten(self):
        self.save()
        outside = self.base/'outside.json'
        self.path.rename(outside)
        self.path.symlink_to(outside)
        with self.assertRaises(CredentialError):self.save()
        self.path.unlink()
        os.link(outside, self.path)
        with self.assertRaises(CredentialError):read_credentials(self.base)
        self.assertIn(KEY, outside.read_text())

    def test_symlink_directory_is_refused(self):
        data = self.base/'data'
        data.mkdir()
        outside = self.base/'outside'
        outside.mkdir(mode=0o700)
        (data/'private-credentials').symlink_to(outside)
        with self.assertRaises(CredentialError):self.save()
        self.assertEqual(list(outside.iterdir()), [])

    def test_malformed_json_and_invalid_values_are_redacted(self):
        self.save()
        self.path.write_text('invalid '+KEY)
        with self.assertRaises(CredentialError) as error:read_credentials(self.base)
        self.assertNotIn(KEY, str(error.exception))
        for key, model in (('', MODEL), ('key with spaces', MODEL), (KEY, 'http://wrong.invalid')):
            with self.subTest(model=model), self.assertRaises(CredentialError):
                save_credentials(self.base, key, model)

    def test_hidden_setup_requires_matching_keys(self):
        secrets = iter([KEY, KEY])
        output = io.StringIO()
        with patch('sys.stdout', output):
            result = setup_credentials(self.base, MODEL, ask=lambda prompt:'', secret_reader=lambda prompt:next(secrets))
        self.assertTrue(result['saved'])
        self.assertNotIn(KEY, output.getvalue())
        secrets = iter([KEY, KEY+'different'])
        with self.assertRaises(CredentialError):
            setup_credentials(self.base, MODEL, ask=lambda prompt:'', secret_reader=lambda prompt:next(secrets))
        self.assertEqual(read_credentials(self.base)['gemini_api_key'], KEY)

    def test_long_dotted_authorization_key_and_legacy_key_are_preserved(self):
        for key in ('AQ.'+'synthetic_Auth-Key.'*80, 'AIza'+'synthetic-key_'*4):
            with self.subTest(kind=key[:3]):
                save_credentials(self.base, key, MODEL)
                self.assertEqual(read_credentials(self.base)['gemini_api_key'], key)
                self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_hidden_paste_normalizes_whitespace_and_matching_quote_wrappers(self):
        key = 'AQ.'+'synthetic-authorization-key_'*3
        secrets = iter(['  "'+key+'"  ', "'"+key+"'"])
        setup_credentials(self.base, MODEL, ask=lambda prompt:'', secret_reader=lambda prompt:next(secrets))
        self.assertEqual(read_credentials(self.base)['gemini_api_key'], key)

    def test_key_validation_does_not_echo_short_or_unsafe_input(self):
        for key in ('GEMINI_API_KEY', 'AQ.'+'synthetic\r\ninjection'*4, KEY+' internal space', KEY+';command'):
            with self.subTest(kind='invalid'), self.assertRaises(CredentialError) as caught:
                save_credentials(self.base, key, MODEL)
            if key != 'GEMINI_API_KEY':self.assertNotIn(key, str(caught.exception))
        self.assertFalse(self.path.exists())

    def test_non_hidden_getpass_fallback_is_rejected(self):
        def unsafe_reader(prompt):
            warnings.warn('Cannot hide input', getpass.GetPassWarning)
            return KEY
        with self.assertRaisesRegex(CredentialError, 'hidden terminal prompt'):
            setup_credentials(self.base, MODEL, ask=lambda prompt:'', secret_reader=unsafe_reader)
        self.assertFalse(self.path.exists())

    def test_invalid_or_retired_model_is_rejected_before_secret_prompt(self):
        def never_read(prompt):raise AssertionError('Key prompt used before validating model choice')
        for model in ('', 'not-a-model', 'gemini-2.0-flash'):
            with self.subTest(model=model), self.assertRaises(CredentialError):
                setup_credentials(self.base, model, ask=lambda prompt:'', secret_reader=never_read)
        self.assertFalse(self.path.exists())

    @unittest.skipUnless(os.name == 'posix', 'Hidden-terminal integration requires a POSIX PTY')
    def test_real_hidden_terminal_prompts_never_echo_the_key(self):
        import pty
        master, slave = pty.openpty()
        script = "import sys;from engine.local_credentials import setup_credentials;print(setup_credentials(sys.argv[1],'gemini-fixture'))"
        process = subprocess.Popen([os.sys.executable, '-c', script, str(self.base)], cwd=BASE,
                                   stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        captured = bytearray()
        def read_until(marker):
            deadline = time.monotonic()+10
            while marker not in captured:
                if time.monotonic() >= deadline:
                    self.fail('Hidden prompt did not appear before timeout')
                if select.select([master], [], [], .1)[0]:
                    captured.extend(os.read(master, 4096))
        try:
            read_until(b'Exact Gemini model ID')
            os.write(master, b'\n')
            read_until(b'Paste Gemini API key')
            os.write(master, KEY.encode()+b'\n')
            read_until(b'Paste again to confirm')
            os.write(master, KEY.encode()+b'\n')
            process.wait(timeout=10)
            while select.select([master], [], [], .1)[0]:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:break
                captured.extend(chunk)
            self.assertEqual(process.returncode, 0)
            self.assertNotIn(KEY.encode(), captured)
            self.assertEqual(read_credentials(self.base)['gemini_api_key'], KEY)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            os.close(master)

    def test_clear_removes_file_but_does_not_change_explicit_environment(self):
        self.save()
        with patch.dict(os.environ, GEMINI_API_KEY='explicit-value'):
            self.assertTrue(clear_credentials(self.base)['removed'])
            self.assertEqual(os.environ['GEMINI_API_KEY'], 'explicit-value')
        self.assertFalse(self.path.exists())
        self.assertFalse(clear_credentials(self.base)['removed'])

    def test_private_storage_is_git_ignored(self):
        result = subprocess.run(['git','check-ignore','data/private-credentials/gemini.json'], cwd=BASE, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)

    def test_api_startup_autoloads_without_exposing_key_or_enabling_ai(self):
        script = '''
import json,os
from unittest.mock import patch
from fastapi.testclient import TestClient
from engine.local_credentials import read_credentials
value=read_credentials(os.environ['FIXTURE_BASE'])
with patch('engine.local_credentials.read_credentials',return_value=value):
 from api.server import app
 with TestClient(app) as client:
  response=client.get('/api/agent/status')
  assert response.status_code==200
  data=response.json()
  assert data['configured'] and not data['enabled']
  assert data['model']==value['gemini_model']
  assert value['gemini_api_key'] not in response.text
  print('API private autoload passed; AI disabled; no key returned')
'''
        self.save()
        environment = {key:value for key,value in os.environ.items() if not key.startswith(('GEMINI_', 'ROLEATLAS_AGENT_', 'ROLEATLAS_APPLICATION_MODEL'))}
        environment.update(FIXTURE_BASE=str(self.base), ROLEATLAS_BACKGROUND='0', ROLEATLAS_DISCOVERY_DB=str(self.base/'api.db'), ROLEATLAS_APPLICATIONS_DB=str(self.base/'applications.db'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([os.sys.executable, '-c', script], cwd=BASE, env=environment, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(KEY, result.stdout+result.stderr)
