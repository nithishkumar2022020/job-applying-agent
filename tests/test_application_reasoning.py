import copy
import json
import os
import socket
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

import httpx

from engine.answer_bridge import packet_for
from engine.application_reasoning import ApplicationReasoner, ENGINE, MAX_BYTES


def field(identifier='motivation', label='Describe relevant technical experience', **extra):
    result = dict(id=identifier, label=label, context='', type='textarea',
                  required=True, max_length=2000, options=[])
    result.update(extra)
    return result


def draft():
    return dict(id='synthetic-draft', revision=1, url='https://private.example.invalid/apply',
                profile=dict(email='private@example.invalid', phone='+919999999999'),
                pdf='PRIVATE PDF BYTES', context_hash='private-hash',
                job_id='fixture-job', binding_confirmed=True,
                answers=[dict(field=field(), state='missing', answer=None),
                         dict(field=field('unavailable', 'Which unlisted project did you lead?'), state='missing'),
                         dict(field=field('salary', 'Current salary'), state='missing'),
                         dict(field=field('approved'), state='approved', answer='Private approved answer'),
                         dict(field=field('manual', type='select', options=['A']), state='manual'),
                         dict(field=field('fresh'), state='missing', requires_fresh_review=True)],
                context=dict(evidence=[dict(id='job:python', text='Build Python services.', heading='Role')],
                             facts=[dict(id='skill:python', kind='skill', text='Python',
                                         source=dict(kind='saved_profile', key='skills', private='DO NOT SEND')),
                                    dict(id='project:service', kind='project', text='Built a Python service.',
                                         source=dict(kind='confirmed_inventory', fact_id='service')),
                                    dict(id='unconfirmed', kind='project', text='UNCONFIRMED SECRET',
                                         source=dict(kind='unconfirmed_inventory')),
                                    dict(id='contact', kind='contact', text='private@example.invalid',
                                         source=dict(kind='saved_profile')),
                                    dict(id='sensitive', kind='experience', text='Current salary is private.',
                                         source=dict(kind='saved_profile'))]))


def recipe(identifier='motivation', action='facts', facts=None, evidence=None):
    return dict(field_id=identifier, action=action,
                fact_ids=['project:service', 'skill:python'] if facts is None else facts,
                job_evidence_ids=['job:python'] if evidence is None else evidence)


def plans():
    return [recipe(), recipe('unavailable', 'ask_user', [], [])]


def response(value=None, **extra):
    result = dict(candidates=[dict(finishReason='STOP', content=dict(
        role='model', parts=[dict(text=json.dumps(plans() if value is None else value))]))])
    result.update(extra)
    return result


class ApplicationReasoningTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {}, clear=True)
        self.environment.start()
        self.network = patch.object(socket.socket, 'connect', side_effect=AssertionError('No network in tests'))
        self.network.start()
        self.addCleanup(self.environment.stop)
        self.addCleanup(self.network.stop)
        self.transport = Mock(return_value=response())

    def reasoner(self, **extra):
        options = dict(enabled=True, api_key='synthetic-key', model='gemini-fixture',
                       professional_fact_sharing_consent=True,
                       billing_disabled_owner_attestation=True, transport=self.transport)
        options.update(extra)
        return ApplicationReasoner(**options)

    def test_default_disabled_even_with_server_configuration(self):
        with patch.dict(os.environ, GEMINI_API_KEY='synthetic-key', GEMINI_MODEL='gemini-fixture'):
            reasoner = ApplicationReasoner(transport=self.transport)
            self.assertEqual(reasoner.propose(None), {})
        self.assertEqual(reasoner.last_status, 'disabled')
        self.assertEqual(reasoner.attempted_calls, 0)
        self.transport.assert_not_called()

    def test_each_gate_requires_literal_true_before_packet_or_network(self):
        for gate in ('enabled', 'professional_fact_sharing_consent', 'billing_disabled_owner_attestation'):
            for value in (False, None, 1, 'true', [], {}):
                with self.subTest(gate=gate, value=value):
                    reasoner = self.reasoner(**{gate: value})
                    self.assertEqual(reasoner.propose(None), {})
                    self.assertEqual(reasoner.attempted_calls, 0)
        self.transport.assert_not_called()

    def test_explicit_server_key_and_model_no_discovery_or_fallback(self):
        for options in (dict(api_key=''), dict(api_key=None), dict(model=None), dict(model=''),
                        dict(model='https://evil.invalid'), dict(model='../gemini'),
                        dict(api_key='secret\nheader'), dict(model='models/gemini-fixture')):
            with self.subTest(options=options):
                reasoner = self.reasoner(**options)
                self.assertEqual(reasoner.propose(draft()), {})
                self.assertEqual(reasoner.last_status, 'not_configured')
                self.assertEqual(reasoner.attempted_calls, 0)
        with patch.dict(os.environ, GOOGLE_API_KEY='not-accepted'):
            self.assertEqual(self.reasoner(api_key=None).propose(draft()), {})
        self.transport.assert_not_called()

    def test_environment_configuration_is_explicit_and_server_only(self):
        with patch.dict(os.environ, GEMINI_API_KEY='synthetic-env-key', GEMINI_MODEL='gemini-env-fixture'):
            reasoner = self.reasoner(api_key=None, model=None)
        self.assertTrue(reasoner.propose(draft()))
        call = self.transport.call_args.kwargs
        self.assertEqual(call['headers']['x-goog-api-key'], 'synthetic-env-key')
        self.assertIn('/models/gemini-env-fixture:generateContent', call['url'])
        self.assertNotIn('synthetic-env-key', call['url'])
        self.assertNotIn('synthetic-env-key', json.dumps(call['payload']))

    def test_long_dotted_authorization_key_is_sent_only_in_the_api_header(self):
        key = 'AQ.'+'synthetic-Auth_Key.'*80
        reasoner = self.reasoner(api_key=key)
        self.assertTrue(reasoner.propose(draft()))
        request = self.transport.call_args.kwargs
        self.assertEqual(request['headers']['x-goog-api-key'], key)
        self.assertNotIn(key, request['url'])
        self.assertNotIn(key, json.dumps(request['payload']))

    def test_dotted_key_still_rejects_header_injection(self):
        reasoner = self.reasoner(api_key='AQ.'+'synthetic-authorization-key_'*3+'\r\nInjected: header')
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.last_status, 'not_configured')
        self.transport.assert_not_called()

    def test_packet_only_no_private_profile_pdf_contacts_or_approved_answers(self):
        original = draft()
        snapshot = copy.deepcopy(original)
        reasoner = self.reasoner()
        self.assertTrue(reasoner.propose(original))
        payload = self.transport.call_args.kwargs['payload']
        sent = json.loads(payload['contents'][0]['parts'][0]['text'])
        self.assertEqual(sent, packet_for(original))
        self.assertEqual(original, snapshot)
        encoded = json.dumps(payload)
        for private in ('private@example.invalid', '+919999999999', 'PRIVATE PDF BYTES',
                        'private-hash', 'private.example.invalid', 'Private approved answer',
                        'UNCONFIRMED SECRET', 'DO NOT SEND', 'Current salary is private'):
            self.assertNotIn(private, encoded)
        self.assertEqual({item['id'] for item in sent['fields']}, {'motivation', 'unavailable'})
        self.assertEqual({item['id'] for item in sent['facts']}, {'skill:python', 'project:service'})
        self.assertNotIn('tools', payload)
        self.assertNotIn('cachedContent', payload)
        self.assertEqual(payload['generationConfig']['candidateCount'], 1)
        self.assertEqual(payload['generationConfig']['responseMimeType'], 'application/json')
        self.assertIn('actual question', payload['systemInstruction']['parts'][0]['text'])

    def test_success_is_grounded_proposed_map_and_missing_question_not_approval(self):
        result = self.reasoner().propose(draft())
        self.assertEqual(set(result), {'motivation', 'unavailable'})
        proposed = result['motivation']
        self.assertEqual(proposed['answer'], 'I built a Python service. My listed technical skills include Python.')
        self.assertEqual(proposed['state'], 'proposed')
        self.assertEqual(proposed['job_evidence_ids'], ['job:python'])
        self.assertNotIn('Build Python services.', proposed['answer'])
        missing = result['unavailable']
        self.assertEqual(missing['state'], 'missing')
        self.assertIsNone(missing['answer'])
        self.assertIn('Which unlisted project', missing['question'])
        for proposal in result.values():
            self.assertTrue(proposal['review_required'])
            self.assertFalse(proposal['generated_prose'])
            self.assertEqual(proposal['engine'], ENGINE)
            self.assertEqual(proposal['external_model_calls'], 1)
            self.assertNotIn('approval_source', proposal)
            self.assertNotIn('learned', proposal)
        self.assertEqual(json.loads(json.dumps(result)), result)

    def test_opaque_signature_metadata_is_not_treated_as_answer_or_returned(self):
        value = response()
        value['candidates'][0]['content']['parts'][0].update(thoughtSignature='opaque-signature-never-returned', thought=False)
        self.transport.return_value = value
        reasoner = self.reasoner()
        result = reasoner.propose(draft())
        self.assertTrue(result)
        self.assertIsNone(reasoner.last_error_code)
        self.assertNotIn('opaque-signature', json.dumps(result))

    def test_provider_error_codes_are_actionable_without_response_body_or_retry(self):
        requests = []
        def handler(request):
            requests.append(request)
            return httpx.Response(429, content=b'PRIVATE PROVIDER BODY')
        client = httpx.Client(transport=httpx.MockTransport(handler))
        with patch('engine.application_reasoning.httpx.Client', return_value=client):
            reasoner = self.reasoner(transport=None)
            self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.last_error_code, 'http_429')
        self.assertEqual(len(requests), 1)
        self.assertNotIn('PRIVATE', reasoner.last_error_code)

    def test_envelope_and_fact_recipe_failures_are_distinct(self):
        self.transport.return_value = response()
        self.transport.return_value['candidates'][0]['content']['parts'][0]['thought'] = True
        reasoner = self.reasoner()
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.last_error_code, 'invalid_response_envelope')
        self.transport.return_value = response([recipe(facts=['invented']), recipe('unavailable', 'ask_user', [], [])])
        reasoner = self.reasoner()
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.last_error_code, 'invalid_fact_recipe')

    def test_no_eligible_fields_or_empty_facts(self):
        value = draft()
        value['answers'] = [dict(field=field('contact', 'Email address'), state='approved')]
        reasoner = self.reasoner()
        self.assertEqual(reasoner.propose(value), {})
        self.assertEqual(reasoner.last_status, 'no_eligible_fields')
        self.transport.assert_not_called()
        value = draft()
        value['context']['facts'] = []
        self.transport.return_value = response([recipe('motivation', 'ask_user', [], []), plans()[1]])
        result = self.reasoner().propose(value)
        self.assertTrue(all(proposal['state'] == 'missing' for proposal in result.values()))

    def test_invalid_fabricated_or_executable_plans_fail_atomically(self):
        bad = [[], {}, 'prose', [recipe()], [recipe(), recipe()],
               [recipe('unknown'), plans()[1]],
               [recipe(facts=['fabricated']), plans()[1]],
               [recipe(facts=['unconfirmed']), plans()[1]],
               [recipe(facts=['skill:python', 'skill:python']), plans()[1]],
               [recipe(evidence=['fake-job']), plans()[1]],
               [recipe(action='submit'), plans()[1]],
               [recipe(action='ask_user'), plans()[1]],
               [recipe(facts=[]), plans()[1]],
               [recipe(facts='skill:python'), plans()[1]],
               [dict(recipe(), answer='Invented expertise'), plans()[1]],
               [dict(recipe(), code='print(1)'), plans()[1]],
               [dict(recipe(), url='https://evil.invalid'), plans()[1]]]
        for value in bad:
            with self.subTest(value=value):
                self.transport.return_value = response(value)
                reasoner = self.reasoner()
                self.assertEqual(reasoner.propose(draft()), {})
                self.assertEqual(reasoner.last_status, 'invalid_response')
                self.assertEqual(reasoner.attempted_calls, 1)

    def test_invalid_provider_envelopes_never_return_partial_proposals(self):
        variants = [None, {}, dict(candidates=[]), dict(candidates=[{}, {}]),
                    response(promptFeedback=dict(blockReason='SAFETY'))]
        for finish in ('MAX_TOKENS', 'SAFETY', 'OTHER', None):
            value = response()
            value['candidates'][0]['finishReason'] = finish
            variants.append(value)
        for content in ([dict(functionCall=dict(name='submit'))], [dict(text='[]', thought=True)],
                        [dict(text='[]'), dict(text='[]')], [], [dict(text='```json\n[]\n```')],
                        [dict(text='[NaN]')], [dict(text='x' * (MAX_BYTES+1))],
                        [dict(text='[{"field_id":"motivation","field_id":"unavailable"}]')]):
            value = response()
            value['candidates'][0]['content']['parts'] = content
            variants.append(value)
        for key, extra in (('groundingMetadata', {}), ('urlContextMetadata', {}),
                           ('citationMetadata', {}), ('safetyRatings', [dict(blocked=True)])):
            value = response()
            value['candidates'][0][key] = extra
            variants.append(value)
        for value in variants:
            with self.subTest(value=str(value)[:100]):
                self.transport.return_value = value
                self.assertEqual(self.reasoner().propose(draft()), {})

    def test_quota_reserved_before_transport_even_on_errors_or_reentrancy(self):
        reasoner = self.reasoner()
        def failure(**request):
            self.assertEqual(reasoner.attempted_calls, 1)
            self.assertEqual(reasoner.propose(draft()), {})
            raise TimeoutError('SECRET PROVIDER ERROR synthetic-key')
        self.transport.side_effect = failure
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.last_status, 'provider_error')
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.last_status, 'quota_exhausted')
        self.transport.assert_called_once()

    def test_errors_invalid_answers_and_success_each_consume_one_attempt_no_retry(self):
        self.transport.side_effect = [RuntimeError('private'), response([]), response()]
        reasoner = self.reasoner(max_calls=3)
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertTrue(reasoner.propose(draft()))
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.attempted_calls, 3)
        self.assertEqual(self.transport.call_count, 3)

    def test_concurrent_calls_cannot_overspend_budget(self):
        entered, release = threading.Event(), threading.Event()
        def delayed(**request):
            entered.set()
            self.assertTrue(release.wait(5))
            return response()
        self.transport.side_effect = delayed
        reasoner = self.reasoner()
        with ThreadPoolExecutor(max_workers=5) as executor:
            first = executor.submit(reasoner.propose, draft())
            self.assertTrue(entered.wait(5))
            try:
                others = list(executor.map(reasoner.propose, [draft() for index in range(4)]))
                self.assertEqual(others, [{}, {}, {}, {}])
                self.assertEqual(reasoner.attempted_calls, 1)
            finally:
                release.set()
            self.assertTrue(first.result())
        self.transport.assert_called_once()

    def test_zero_budget_and_configuration_bounds(self):
        reasoner = self.reasoner(max_calls=0)
        self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.last_status, 'quota_exhausted')
        self.transport.assert_not_called()
        for value in (-1, 101, True, 1.5, '1'):
            with self.assertRaises(ValueError):
                self.reasoner(max_calls=value)
        for value in (0, -1, 31, True, '10', float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                self.reasoner(timeout=value)

    def test_late_response_is_discarded_without_retry(self):
        reasoner = self.reasoner(timeout=2)
        with patch('engine.application_reasoning.time.monotonic', side_effect=[10, 13]):
            self.assertEqual(reasoner.propose(draft()), {})
        self.assertEqual(reasoner.last_status, 'provider_error')
        self.assertEqual(reasoner.attempted_calls, 1)
        self.assertEqual(self.transport.call_args.kwargs['timeout'], 2)
        self.transport.assert_called_once()

    def test_unsafe_packet_contact_text_oversize_or_duplicate_ids_never_sent(self):
        for text in ('email me at contact@example.invalid', '+91 99999 99999',
                     'https://private.invalid/resume.pdf', 'Home address: private', 'x' * MAX_BYTES):
            with self.subTest(text=text[:70]):
                value = draft()
                value['context']['facts'][0]['text'] = text
                reasoner = self.reasoner()
                self.assertEqual(reasoner.propose(value), {})
                self.assertEqual(reasoner.last_status, 'unsafe_packet')
                self.assertEqual(reasoner.attempted_calls, 0)
        value = draft()
        value['context']['facts'].append(copy.deepcopy(value['context']['facts'][0]))
        self.assertEqual(self.reasoner().propose(value), {})
        self.assertEqual(self.reasoner().propose(None), {})
        self.transport.assert_not_called()

    def test_numeric_uuid_segments_are_not_phone_numbers(self):
        value = draft()
        identifier = '12345678-1234-4123-8123-123456789012'
        value['answers'][0]['field']['id'] = identifier
        project = next(item for item in value['context']['facts'] if item['id'] == 'project:service')
        project['id'] = 'inventory:'+identifier
        project['source']['fact_id'] = identifier
        self.transport.return_value = response([recipe(identifier, facts=[project['id'], 'skill:python']), recipe('unavailable', 'ask_user', [], [])])
        reasoner = self.reasoner()
        result = reasoner.propose(value)
        self.assertIn(identifier, result)
        self.assertEqual(reasoner.attempted_calls, 1)
        self.assertEqual(result[identifier]['fact_ids'], [project['id'], 'skill:python'])

    def test_valid_dates_are_professional_evidence_but_actual_phone_metadata_is_blocked(self):
        value = draft()
        value['context']['facts'][0]['text'] = 'Built Python APIs from 2026-03-01 to 2026-08-31.'
        self.assertTrue(self.reasoner().propose(value))
        for identifier in ('+91 99999 99999', '12345678-1234-4123-8123-123456789012 +91 99999 99999'):
            with self.subTest(identifier=identifier):
                value = draft()
                value['context']['facts'][0]['source']['record_id'] = identifier
                reasoner = self.reasoner()
                self.assertEqual(reasoner.propose(value), {})
                self.assertEqual(reasoner.last_status, 'unsafe_packet')
                self.assertEqual(reasoner.attempted_calls, 0)

    def test_normalized_evidence_sequences_are_privacy_checked_before_transport(self):
        value = draft()
        value['context']['evidence'] = (dict(id='job:python', text='Contact private@example.invalid', heading='Requirements'),)
        reasoner = self.reasoner()
        self.assertEqual(reasoner.propose(value), {})
        self.assertEqual(reasoner.last_status, 'unsafe_packet')
        self.transport.assert_not_called()

    def test_field_limit_and_bound_evidence_validation(self):
        value = draft()
        value['answers'][0]['field']['max_length'] = 5
        self.assertEqual(self.reasoner().propose(value), {})
        value = draft()
        value['binding_confirmed'] = False
        self.assertEqual(self.reasoner().propose(value), {})
        sent = json.loads(self.transport.call_args.kwargs['payload']['contents'][0]['parts'][0]['text'])
        self.assertEqual(sent['job_evidence'], [])

    def test_default_transport_documented_rest_contract_without_network(self):
        requests = []
        def handler(request):
            requests.append(request)
            self.assertEqual(request.method, 'POST')
            self.assertEqual(request.headers['x-goog-api-key'], 'synthetic-key')
            self.assertIn('responseJsonSchema', json.loads(request.content)['generationConfig'])
            return httpx.Response(200, json=response())
        client = httpx.Client(transport=httpx.MockTransport(handler))
        with patch('engine.application_reasoning.httpx.Client', return_value=client) as factory:
            reasoner = self.reasoner(transport=None, timeout=2.5)
            self.assertTrue(reasoner.propose(draft()))
            factory.assert_called_once_with(timeout=2.5, follow_redirects=False, trust_env=False)
        self.assertEqual(len(requests), 1)

    def test_default_transport_redirect_quota_errors_timeout_and_oversize_no_retry(self):
        outcomes = [(302, b'', {'Location': 'https://evil.invalid'}),
                    (429, b'PRIVATE ERROR', {}), (500, b'PRIVATE ERROR', {}),
                    (200, b'not JSON', {}), (200, b'x' * (MAX_BYTES+1), {}),
                    (200, b'{"candidates":[],"candidates":[]}', {}),
                    (200, b'{}', {})]
        for status, body, headers in outcomes:
            requests = []
            def handler(request):
                requests.append(request)
                if body == b'{}':
                    raise httpx.ReadTimeout('private provider detail')
                return httpx.Response(status, content=body, headers=headers)
            client = httpx.Client(transport=httpx.MockTransport(handler))
            with self.subTest(status=status, body=body[:20]), patch(
                    'engine.application_reasoning.httpx.Client', return_value=client):
                reasoner = self.reasoner(transport=None)
                self.assertEqual(reasoner.propose(draft()), {})
                self.assertEqual(reasoner.last_status, 'provider_error')
                self.assertEqual(reasoner.attempted_calls, 1)
                self.assertEqual(len(requests), 1)


if __name__ == '__main__':
    unittest.main()
