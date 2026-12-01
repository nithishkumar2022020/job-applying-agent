import copy
import json
import tempfile
import unittest
import uuid
from pathlib import Path

from engine.discovery import DiscoveryStore
from engine.research_workspace import QUERY_STATUSES, RESULT_STATUSES, RUN_STATUSES, ResearchWorkspace


PROFILE = {
    'personal': {'full_name': 'Private Candidate', 'email': 'secret@example.invalid',
                 'address': '123 Private Street'},
    'resume': 'PRIVATE RESUME CONTENT',
    'career_details': {'preferred_work_types': ['Hybrid', 'Onsite'], 'preferred_locations': ['India'],
                       'excluded_states': ['Telangana', 'Andhra Pradesh'], 'minimum_ctc_inr': 500000,
                       'maximum_required_years': 1},
    'skills_and_experience': {'skills': ['Python', 'RAG', 'FastAPI', 'private-custom-skill'],
                              'total_years_experience': 0.5, 'internship_months_minimum': 6},
    'education': {'graduation_year': 2025, 'institution': 'Private College'},
}


class ResearchWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / 'discovery.sqlite3'
        self.workspace = ResearchWorkspace(DiscoveryStore(self.path))

    def item(self, run, index=0, **updates):
        item = dict(query_id=run['queries'][index]['id'], url='https://example.invalid/jobs/1',
                    title='AI Engineer', company='Example', discovery_note='Search result, not verified')
        item.update(updates)
        return item

    def candidate(self, run):
        return self.workspace.import_results(run['id'], [self.item(run)])['candidates'][0]

    def complete_queries(self, run):
        for query in run['queries']:
            if query['status'] == 'pending':
                run = self.workspace.complete_query(run['id'], query['id'])
        return run

    def result(self, status='verified_review', reason='Role evidence requires human review'):
        return dict(status=status, reason=reason, evidence=[dict(field='experience', value=0.5,
                    excerpt='Six months full-time', source_url='https://example.invalid/jobs/1', origin='role_text')])

    def test_approved_labels_are_frozen(self):
        self.assertEqual(RESULT_STATUSES, {'verified_review', 'excluded', 'needs_review', 'access_blocked', 'duplicate', 'closed'})
        self.assertEqual(QUERY_STATUSES, {'pending', 'complete', 'failed', 'deferred'})
        self.assertEqual(RUN_STATUSES, {'awaiting_search', 'awaiting_verification', 'round_complete', 'completed'})

    def test_query_variety_privacy_and_initial_state(self):
        self.assertIsNone(self.workspace.latest_run())
        run = self.workspace.create_run(PROFILE)
        self.assertEqual(run['status'], 'awaiting_search')
        self.assertEqual(run['round'], 1)
        self.assertEqual(run['candidates'], [])
        self.assertEqual(run['counts']['queries_pending'], 4)
        queries = ' '.join(query['query'] for query in run['queries'])
        for word in ('Generative AI Engineer', 'Python', 'API', 'RAG', 'FastAPI',
                     'TCS', 'Infosys', 'Wipro', 'HCL', 'Tech Mahindra', 'Accenture', 'Qualcomm',
                     'Amazon', 'India', 'Noida', 'Gurugram'):
            self.assertIn(word, queries)
        for word in ('2025', 'Private', 'secret@example.invalid', 'RESUME', 'private-custom-skill',
                     '-support', '"1 year experience"'):
            self.assertNotIn(word, json.dumps(run))
        for identifier in [run['id']] + [query['id'] for query in run['queries']]:
            self.assertEqual(str(uuid.UUID(identifier)), identifier)
        self.assertTrue(all(query['status'] == 'pending' for query in run['queries']))
        with self.workspace.store.connect() as connection:
            persisted = connection.execute('SELECT data FROM research_runs').fetchone()[0]
        self.assertNotIn('personal', persisted)
        self.assertNotIn('Private College', persisted)
        self.assertEqual(len(run['profile_fingerprint']), 64)

    def test_query_tracks_are_broad_and_employer_sources_official(self):
        run = self.workspace.create_run(PROFILE)
        north, python, witch, product = [query['query'] for query in run['queries']]
        self.assertIn('Noida OR Gurugram', north)
        self.assertIn('Python', python)
        self.assertIn('API', python)
        for query in (python, witch, product):
            self.assertIn('India', query)
            self.assertNotIn('Noida', query)
            self.assertNotIn('Gurugram', query)
        for domain in ('tcs.com', 'infosys.com', 'careers.wipro.com', 'hcltech.com', 'careers.techmahindra.com'):
            self.assertIn('site:' + domain, witch)
        for domain in ('accenture.com', 'careers.qualcomm.com', 'amazon.jobs'):
            self.assertIn('site:' + domain, product)
        for query in (north, python, witch, product):
            for term in ('full time', 'hybrid', 'on-site', 'Telangana', 'Andhra Pradesh',
                         '"Generative AI Engineer"', '"software engineer"', '"graduate engineer"'):
                self.assertNotIn(term, query)

    def test_canonical_dedup_merges_provenance_without_resetting_result(self):
        run = self.workspace.create_run(PROFILE)
        run = self.workspace.import_results(run['id'], [self.item(run, url='https://EXAMPLE.invalid/jobs/1/?utm_source=x#top')])
        candidate = run['candidates'][0]
        self.workspace.record_result(run['id'], candidate['id'], self.result())
        run = self.workspace.import_results(run['id'], [self.item(run, 1), self.item(run, 1)])
        self.assertEqual(len(run['candidates']), 1)
        candidate = run['candidates'][0]
        self.assertEqual(candidate['url'], 'https://example.invalid/jobs/1')
        self.assertEqual(candidate['status'], 'verified_review')
        self.assertEqual(candidate['query_ids'], [query['id'] for query in run['queries'][:2]])
        self.assertEqual(run['counts']['queries_complete'], 2)
        self.assertEqual(run['counts']['queries_pending'], 2)
        self.assertEqual(run['counts']['verified_review'], 1)
        self.assertEqual(run['status'], 'awaiting_search')

    def test_unknown_query_atomic_import_and_empty_import_no_progress(self):
        run = self.workspace.create_run(PROFILE)
        self.assertEqual(self.workspace.import_results(run['id'], []), run)
        with self.assertRaises(ValueError):
            self.workspace.import_results(run['id'], [self.item(run), self.item(run, query_id='unknown')])
        self.assertEqual(self.workspace.get_run(run['id']), run)

    def test_complete_zero_result_query_is_scoped_idempotent_and_durable(self):
        run = self.workspace.create_run(PROFILE)
        other = self.workspace.create_run(PROFILE)
        for query_id in ('unknown', other['queries'][0]['id'], "' OR 1=1 --"):
            with self.assertRaises(ValueError):
                self.workspace.complete_query(run['id'], query_id)
            self.assertEqual(self.workspace.get_run(run['id']), run)
        with self.assertRaises(ValueError):
            self.workspace.complete_query('unknown', run['queries'][0]['id'])
        run = self.workspace.complete_query(run['id'], run['queries'][0]['id'])
        self.assertEqual(run['counts']['queries_complete'], 1)
        self.assertEqual(run['counts']['queries_pending'], 3)
        self.assertEqual(run['candidates'], [])
        self.assertEqual(run['status'], 'awaiting_search')
        self.assertEqual(self.workspace.complete_query(run['id'], run['queries'][0]['id']), run)
        reopened = ResearchWorkspace(DiscoveryStore(self.path))
        self.assertEqual(reopened.get_run(run['id']), run)
        run = self.complete_queries(run)
        self.assertEqual(run['status'], 'round_complete')
        self.assertEqual(run['counts']['queries_complete'], 4)
        self.assertEqual(run['counts']['candidates'], 0)

    def test_next_round_requires_search_and_verification_completion(self):
        run = self.workspace.create_run(PROFILE)
        with self.assertRaisesRegex(ValueError, 'pending queries'):
            self.workspace.next_round(run['id'], PROFILE)
        self.assertEqual(self.workspace.get_run(run['id']), run)
        candidate = self.candidate(run)
        run = self.complete_queries(self.workspace.get_run(run['id']))
        self.assertEqual(run['status'], 'awaiting_verification')
        with self.assertRaisesRegex(ValueError, 'pending candidates'):
            self.workspace.next_round(run['id'], PROFILE)
        self.assertEqual(self.workspace.get_run(run['id']), run)
        self.workspace.record_result(run['id'], candidate['id'], self.result())
        run = self.workspace.next_round(run['id'], PROFILE)
        self.assertEqual(run['round'], 2)
        self.assertEqual(run['counts']['queries_complete'], 4)
        self.assertEqual(run['counts']['queries_pending'], 4)

    def test_all_empty_rounds_complete_without_candidates(self):
        run = self.workspace.create_run(PROFILE)
        for round_number in range(1, 4):
            run = self.complete_queries(run)
            self.assertEqual(run['round'], round_number)
            self.assertEqual(run['counts']['queries_complete'], round_number * 4)
            self.assertEqual(run['counts']['queries_pending'], 0)
            self.assertEqual(run['counts']['candidates'], 0)
            self.assertEqual(run['counts']['pending'], 0)
            self.assertEqual(run['status'], 'completed' if round_number == 3 else 'round_complete')
            if round_number < 3:
                run = self.workspace.next_round(run['id'], PROFILE)
        with self.assertRaisesRegex(ValueError, 'budget exhausted'):
            self.workspace.next_round(run['id'], PROFILE)
        self.assertEqual(self.workspace.get_run(run['id']), run)

    def test_cross_run_ids_and_sql_parameters(self):
        first = self.workspace.create_run(PROFILE)
        second = self.workspace.create_run(PROFILE)
        candidate = self.candidate(first)
        with self.assertRaises(ValueError):
            self.workspace.import_results(second['id'], [self.item(first)])
        with self.assertRaises(ValueError):
            self.workspace.record_result(second['id'], candidate['id'], self.result())
        with self.assertRaises(ValueError):
            self.workspace.get_run("' OR 1=1 --")
        self.assertEqual(self.workspace.get_run(second['id']), second)
        self.assertEqual(self.workspace.latest_run(), second)

    def test_verifier_status_counts_and_durable_transitions(self):
        for status in sorted(RESULT_STATUSES):
            with self.subTest(status=status):
                run = self.workspace.create_run(PROFILE)
                run = self.workspace.import_results(run['id'], [self.item(run, index) for index in range(4)])
                self.assertEqual(run['status'], 'awaiting_verification')
                candidate = run['candidates'][0]
                result = self.result(status)
                result.update(job_id='job-1', profile_fingerprint=run['profile_fingerprint'])
                run = self.workspace.record_result(run['id'], candidate['id'], result)
                self.assertEqual(run['counts'][status], 1)
                self.assertEqual(run['counts']['pending'], 0)
                self.assertEqual(run['status'], 'round_complete')
                reopened = ResearchWorkspace(DiscoveryStore(self.path))
                self.assertEqual(reopened.get_run(run['id']), run)
                self.assertEqual(reopened.latest_run(), run)
                self.assertEqual(run['candidates'][0]['result'], result)

    def test_round_budgets_distinct_queries_no_invented_completion(self):
        run = self.workspace.create_run(PROFILE)
        for unused in range(2):
            run = self.complete_queries(run)
            run = self.workspace.next_round(run['id'], PROFILE)
        self.assertEqual(run['round'], 3)
        self.assertEqual(len(run['queries']), 12)
        self.assertEqual(len({query['query'] for query in run['queries']}), 12)
        self.assertEqual(run['counts']['queries_complete'], 8)
        self.assertEqual(run['counts']['queries_pending'], 4)
        self.assertEqual(run['status'], 'awaiting_search')
        with self.assertRaises(ValueError):
            self.workspace.next_round(run['id'], PROFILE)
        self.assertEqual(self.workspace.get_run(run['id']), run)
        run = self.workspace.import_results(run['id'], [self.item(run, index) for index in range(12)])
        run = self.workspace.record_result(run['id'], run['candidates'][0]['id'], self.result('excluded'))
        self.assertEqual(run['status'], 'completed')
        self.assertEqual(run['counts']['excluded'], 1)
        self.assertEqual(run['counts']['queries_complete'], 12)

    def test_followups_adapt_by_failure_without_broad_domain_exclusions(self):
        cases = [('excluded', 'Senior role requires 5 years experience', '"entry level"'),
                 ('excluded', 'Customer support rather than engineering', '-"technical support engineer"'),
                 ('excluded', 'Indian job location not confirmed', '"job location"'),
                 ('access_blocked', 'HTTP 403', 'site:linkedin.com/jobs')]
        for status, reason, expected in cases:
            with self.subTest(reason=reason):
                run = self.workspace.create_run(PROFILE)
                candidate = self.candidate(run)
                self.workspace.record_result(run['id'], candidate['id'], self.result(status, reason))
                self.complete_queries(self.workspace.get_run(run['id']))
                run = self.workspace.next_round(run['id'], PROFILE)
                queries = ' '.join(query['query'] for query in run['queries'][4:])
                self.assertIn(expected, queries)
                for forbidden in ('-support', '-product', 'bypass', 'proxy', 'captcha', '2025'):
                    self.assertNotIn(forbidden, queries)
                if status == 'access_blocked':
                    self.complete_queries(run)
                    run = self.workspace.next_round(run['id'], PROFILE)
                    self.assertTrue(all('site:indeed.com/viewjob' in query['query'] for query in run['queries'][8:]))

    def test_preferences_preserved_and_changed_profile_rejected(self):
        profile = copy.deepcopy(PROFILE)
        profile['career_details'].update(preferred_locations=['Noida'], preferred_work_types=['Hybrid'])
        run = self.workspace.create_run(profile)
        for unused in range(2):
            self.complete_queries(run)
            run = self.workspace.next_round(run['id'], profile)
        for index, query in enumerate(run['queries']):
            self.assertEqual('"Noida"' in query['query'], index % 4 == 0)
            self.assertNotIn('hybrid', query['query'])
            self.assertNotIn('on-site', query['query'])
        self.assertEqual(run['profile_fingerprint'], self.workspace.create_run(profile)['profile_fingerprint'])
        changed = copy.deepcopy(PROFILE)
        changed['skills_and_experience']['total_years_experience'] = 1
        original = self.workspace.create_run(PROFILE)
        with self.assertRaises(ValueError):
            self.workspace.next_round(original['id'], changed)
        self.assertEqual(self.workspace.get_run(original['id']), original)
        changed = copy.deepcopy(PROFILE)
        changed['career_details']['excluded_states'] = []
        with self.assertRaises(ValueError):
            self.workspace.next_round(original['id'], changed)
        profile['career_details']['preferred_locations'] = ['private-address']
        with self.assertRaises(ValueError):
            self.workspace.create_run(profile)

    def test_bounded_schemas_no_custom_states_or_secrets(self):
        run = self.workspace.create_run(PROFILE)
        candidate = self.candidate(run)
        before = self.workspace.get_run(run['id'])
        bad_items = [[self.item(run)] * 31, [self.item(run, status='verified_review')],
                     [self.item(run, url='https://example.invalid/?token=secret')],
                     [self.item(run, url='https://user:password@example.invalid/job')],
                     [self.item(run, discovery_note='api_key=private')],
                     [self.item(run, title='x' * 1001)], [self.item(run, url='javascript:alert(1)')]]
        for items in bad_items:
            with self.assertRaises(ValueError):
                self.workspace.import_results(run['id'], items)
        bad_results = [self.result('applied'), dict(self.result(), resume='private'),
                       dict(self.result(), evidence=[{'secret': 'private'}]),
                       dict(self.result(), evidence=['x'] * 31), dict(self.result(), reason='token=private'),
                       dict(self.result(), profile_fingerprint='different')]
        for result in bad_results:
            with self.assertRaises(ValueError):
                self.workspace.record_result(run['id'], candidate['id'], result)
        self.assertEqual(self.workspace.get_run(run['id']), before)


if __name__ == '__main__':
    unittest.main()
