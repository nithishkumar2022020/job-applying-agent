import unittest

from engine.playwright_application import RunApproval, gemini_application_config


class PlaywrightConfigurationTests(unittest.TestCase):
    def test_existing_key_name_and_model_are_reused_without_enabling_calls(self):
        settings = dict(ai=dict(gemini=dict(model='gemini-configured', api_key_env='PRIVATE_GEMINI_KEY')))
        config = gemini_application_config(settings, dict(PRIVATE_GEMINI_KEY='synthetic-key'))
        self.assertEqual(config.model, 'gemini-configured')
        self.assertEqual(config.api_key, 'synthetic-key')
        self.assertFalse(config.enabled)
        self.assertNotIn('synthetic-key', repr(config))

    def test_non_gemini_provider_credentials_are_never_reused_for_google(self):
        config = gemini_application_config({}, dict(ROLEATLAS_AGENT_PROVIDER='compatible', ROLEATLAS_AGENT_API_KEY='other-provider-secret'))
        self.assertEqual(config.api_key, '')
        self.assertEqual(config.provider, 'gemini')

    def test_explicit_application_model_override_precedes_existing_agent_model(self):
        config = gemini_application_config({}, dict(ROLEATLAS_APPLICATION_MODEL='gemini-application', GEMINI_MODEL='gemini-other', ROLEATLAS_AGENT_MODEL='gemini-agent'))
        self.assertEqual(config.model, 'gemini-application')

    def test_only_exact_same_origin_step_urls_can_be_approved(self):
        for target in ('http://example.invalid/review', 'https://other.invalid/review', 'https://user@example.invalid/review', 'https://example.invalid/review#fragment'):
            with self.subTest(target=target), self.assertRaises(ValueError):
                RunApproval('https://example.invalid/apply', enter_saved_facts=True, step_urls=(target,)).validate()
        RunApproval('https://example.invalid/apply', enter_saved_facts=True, step_urls=('https://example.invalid/review',)).validate()

    def test_application_entry_needs_a_boolean_approval(self):
        for value in ('true', 1, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                RunApproval('https://example.invalid/apply', enter_saved_facts=True, open_application=value).validate()
