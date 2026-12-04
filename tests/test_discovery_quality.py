import tempfile
import unittest
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from engine.company_feeds import SourceResult
from engine.discovery import DiscoveryStore, assess
from engine.job_evidence import annual_compensation, description_sections, parse_date, role_sections
from engine.job_identity import canonical_url, decorate
from test_discovery import PROFILE, SOURCE, job


class EvidenceTests(unittest.TestCase):
    def test_generic_preserved_paragraph_recovers_explicit_postgraduate_heading(self):
        statement='MS/MTech, PhD in Electronics and Communication Engineering.'
        data=dict(asdict(job(description='Responsibilities: Build Python systems. Educational qualification: '+statement+' Mandatory Skills: Python.')),category='product')
        data['source_description_sections']=[dict(heading='Role details',kind='role',text=statement),dict(heading='Role details',kind='role',text='Python.')]
        result=assess(data,PROFILE)
        self.assertEqual(result['status'],'excluded')
        self.assertTrue(any('Postgraduate qualification specified' in reason for reason in result['reasons']))
        self.assertEqual(data['source_description_sections'][0]['heading'],'Role details')

    def test_heading_recovery_preserves_preferred_and_ambiguous_context(self):
        statement='MS/MTech, PhD in Electronics and Communication Engineering.'
        source=[dict(heading='Role details',kind='role',text=statement)]
        data=dict(source_description_sections=source,description='Responsibilities: Python. Preferred Qualifications: Educational qualification: '+statement)
        self.assertEqual(role_sections(data)[0]['kind'],'preferred')
        data['description']='Required Qualifications: '+statement+' Preferred Qualifications: '+statement
        self.assertEqual(role_sections(data)[0]['heading'],'Role details')
        data['source_description_sections']=[dict(heading='Employer supplied preference',kind='preferred',text=statement)]
        data['description']='Educational qualification: '+statement
        self.assertEqual(role_sections(data)[0]['kind'],'preferred')
        data=dict(source_description_sections=[dict(heading='Role details',kind='role',text='MS')],description='About us: We build systems. Responsibilities: Python.')
        self.assertEqual(role_sections(data)[0]['heading'],'Role details')

    def test_heading_recovery_does_not_match_company_boilerplate_as_role_skills(self):
        statement='Our company builds Python and RAG tools.'
        data=dict(asdict(job(title='Office Assistant',description='About us: '+statement+' Responsibilities: Manage office supplies.')),category='product')
        data['source_description_sections']=[dict(heading='Role details',kind='role',text=statement),dict(heading='Role details',kind='role',text='Manage office supplies.')]
        result=assess(data,PROFILE)
        self.assertEqual(result['matched_skills'],[])
        self.assertEqual(result['status'],'excluded')

    def test_placeholder_dates_are_not_expiry_or_publication_evidence(self):
        self.assertIsNone(parse_date('0001-01-01T00:00:00'))
        self.assertIsNone(parse_date('0'))

    def evaluate(self, **updates):
        return assess(dict(asdict(job(**updates)), category='product'), PROFILE)

    def test_company_and_benefits_do_not_match_skills(self):
        result = self.evaluate(title='Office Assistant', description='<h2>About us</h2><p>We build Python RAG platforms.</p><h2>Responsibilities</h2><p>Manage office supplies.</p><h2>Benefits</h2><p>FastAPI training.</p>')
        self.assertEqual(result['matched_skills'], [])
        self.assertEqual(result['status'], 'excluded')

    def test_required_and_preferred_experience_are_separate(self):
        result = self.evaluate(description='<h2>Requirements</h2><p>Python. 0–2 years experience.</p><h2>Preferred qualifications</h2><p>3 years experience in RAG.</p>')
        self.assertEqual(result['minimum_years'], 0)
        self.assertIn('RAG', result['matched_skills'])
        self.assertTrue(result['office_experience_confirmed'])

    def test_mandatory_highest_requirement_wins(self):
        result = self.evaluate(description='Python. Requires 0–2 years experience. Minimum 3 years with RAG required.')
        self.assertEqual(result['minimum_years'], 3)
        self.assertEqual(result['status'], 'excluded')

    def test_preferred_inline_years_do_not_reject(self):
        result = self.evaluate(description='Python. 3 years experience preferred.')
        self.assertIsNone(result['minimum_years'])
        self.assertFalse(result['office_experience_confirmed'])

    def test_conflicting_workplace_needs_review(self):
        result = self.evaluate(description='Python. 0–2 years experience. This is a remote role.')
        self.assertEqual(result['work_mode'], 'unknown')
        self.assertFalse(result['office_experience_confirmed'])

    def test_explicit_title_arrangement_is_not_hybrid_cloud_keyword(self):
        self.assertEqual(self.evaluate(title='Voice AI Engineer (Hybrid)', work_mode='')['work_mode'], 'hybrid')
        self.assertEqual(self.evaluate(title='Python Engineer - Remote', work_mode='')['status'], 'excluded')
        self.assertEqual(self.evaluate(title='Hybrid Cloud Engineer', work_mode='')['work_mode'], 'unknown')

    def test_unknown_pay_is_not_guaranteed_by_office_filter(self):
        result = self.evaluate(salary_text=None)
        self.assertEqual(result['status'], 'review')
        self.assertTrue(result['office_experience_confirmed'])
        self.assertIsNone(result['annual_salary_inr'])

    def test_alternative_degree_paths_require_review(self):
        result = self.evaluate(description='Python. Bachelor degree and 2 years experience or Master degree and 0 years experience.')
        self.assertTrue(any('Alternative degree' in warning for warning in result['warnings']))
        self.assertFalse(result['office_experience_confirmed'])

    def test_missing_description_keeps_unknown_facts(self):
        result = self.evaluate(description='', work_mode='', salary_text=None)
        self.assertEqual(result['status'], 'review')
        self.assertIsNone(result['minimum_years'])
        self.assertFalse(result['office_experience_confirmed'])

    def test_structured_salary_requires_currency_period_and_scope(self):
        base = dict(location='Noida, India', apply_url='https://example.invalid', compensation=dict(scope='listing', location='Noida, India', currency='INR', interval='monthly', minimum=50000))
        self.assertEqual(annual_compensation(base)[0], 600000)
        for key, value in [('currency', 'USD'), ('location', 'US'), ('interval', None), ('scope', 'company'), ('minimum', float('nan'))]:
            altered = dict(base, compensation=dict(base['compensation'], **{key: value}))
            self.assertIsNone(annual_compensation(altered)[0])

    def test_sections_preserve_qualifications(self):
        sections = description_sections('<h2>Qualifications</h2><ul><li>Python</li><li>ECE degree</li></ul>')
        self.assertEqual([section['text'] for section in sections], ['Python', 'ECE degree'])
        self.assertTrue(all(section['kind'] == 'role' for section in sections))

    def test_inline_years_of_experience_is_not_a_heading(self):
        result = self.evaluate(description='About the Role We build Python APIs. Qualifications 2–5 years of experience in software engineering.')
        self.assertEqual(result['minimum_years'], 2)
        self.assertEqual(result['status'], 'excluded')

    def test_about_the_role_is_not_company_boilerplate(self):
        result = self.evaluate(description='About the Role Python and RAG. 0–2 years of experience.')
        self.assertIn('RAG', result['matched_skills'])
        self.assertEqual(result['minimum_years'], 0)

    def test_cached_lever_lists_restore_named_role_sections(self):
        result = self.evaluate(description='About Fixture We build Python platforms. [{"text":"Requirements","content":"<li>RAG. 0–2 years experience.</li>"},{"text":"What We Offer","content":"<li>FastAPI training</li>"}]')
        self.assertEqual(result['matched_skills'], ['RAG'])
        self.assertEqual(result['minimum_years'], 0)

    def test_role_heading_after_company_intro_restores_role_content(self):
        result = self.evaluate(description='About us We offer benefits found in large companies. What you’ll be doing Python. Required Skills 3 years experience.')
        self.assertIn('Python', result['matched_skills'])
        self.assertEqual(result['minimum_years'], 3)


class CompletenessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = DiscoveryStore(Path(self.temp.name) / 'jobs.db')

    def save(self, result, source=SOURCE):
        self.store.save_source(source, result, PROFILE)

    def test_partial_empty_preserves_active_then_complete_retires(self):
        self.save([job()])
        record = self.store.snapshot(PROFILE)['jobs'][0]
        self.save(SourceResult([], listings_complete=False, errors=['timeout']))
        self.assertEqual(self.store.snapshot(PROFILE)['counts']['found'], 1)
        self.save([])
        self.assertEqual(self.store.snapshot(PROFILE)['counts']['found'], 0)
        self.assertFalse(self.store.get_job(record['id'], PROFILE)['active'])

    def test_changed_scope_does_not_retire_previous_scope(self):
        self.save([job()])
        self.save([], dict(SOURCE, query='different scope'))
        self.assertEqual(self.store.snapshot(PROFILE)['counts']['found'], 1)

    def test_detail_budget_retains_metadata_and_cached_description(self):
        self.save([job()])
        previous = self.store.snapshot(PROFILE)['jobs'][0]
        self.save(SourceResult([job(description='', details_status='deferred')], details_complete=False, deferred_count=1))
        record = self.store.snapshot(PROFILE)['jobs'][0]
        self.assertEqual(record['description'], previous['description'])
        self.assertEqual(record['first_seen_at'], previous['first_seen_at'])
        self.assertEqual(record['last_verified_at'], previous['last_verified_at'])
        self.assertEqual(record['freshness']['status'], 'cached')
        self.assertFalse(record['office_experience_confirmed'])

    def test_canonical_alias_resolves_archived_requisition(self):
        source = dict(SOURCE, kind='lever')
        self.save([job(source_kind='lever', apply_url='https://jobs.lever.co/fixture/123?utm_source=test')], source)
        original = self.store.snapshot(PROFILE)['jobs'][0]['id']
        second = dict(source, name='Second source')
        self.save([job(source='Second source', source_kind='lever', apply_url='https://jobs.lever.co/fixture/123/apply')], second)
        record = self.store.snapshot(PROFILE)['jobs'][0]
        self.assertEqual(record['id'], original)
        self.assertEqual(len(record['aliases']), 2)
        self.save([], source)
        self.save([], second)
        for alias in record['aliases']:
            archived = self.store.get_job(alias, PROFILE)
            self.assertEqual(archived['id'], original)
            self.assertEqual(archived['freshness']['status'], 'closed')

    def test_identical_titles_distinct_requisitions(self):
        self.save([job(), job(external_id='456', apply_url='https://example.invalid/jobs/456')])
        self.assertEqual(self.store.snapshot(PROFILE)['counts']['found'], 2)

    def test_explicit_expiry_not_failed_check_closes(self):
        self.save([job(valid_through='2001-01-01T00:00:00Z')])
        self.assertEqual(self.store.snapshot(PROFILE)['counts']['found'], 0)
        self.save([job(valid_through=None)])
        self.store.meta('sources', {SOURCE['name']: dict(status='error', error='HTTP 429')})
        record = self.store.snapshot(PROFILE)['jobs'][0]
        self.assertTrue(record['active'])
        self.assertEqual(record['freshness']['status'], 'cached')

    def test_stale_not_new_or_closed(self):
        record = dict(source='fixture', active=True, details_status='available', last_verified_at=(datetime.now(timezone.utc)-timedelta(days=8)).isoformat(), office_experience_confirmed=True)
        decorate(record, {})
        self.assertEqual(record['freshness']['status'], 'stale')
        self.assertIsNone(record['freshness']['published_at'])
        self.assertFalse(record['office_experience_confirmed'])

    def test_partial_scan_labels_unobserved_cache_not_fresh_details(self):
        record = dict(source='fixture', active=True, details_status='available', last_verified_at=datetime.now(timezone.utc).isoformat(), last_seen_at='old', office_experience_confirmed=True)
        checks = {'fixture': dict(status='partial', last_observed_at='new')}
        self.assertEqual(decorate(dict(record), checks)['freshness']['status'], 'cached')
        current = dict(record, last_seen_at='new')
        self.assertEqual(decorate(current, checks)['freshness']['status'], 'verified')

    def test_detail_api_resolves_archived_and_returns_honest_missing(self):
        from fastapi.testclient import TestClient
        import api.server as server
        self.save([job()])
        record = self.store.snapshot(PROFILE)['jobs'][0]
        self.save([])
        with patch.object(server, 'discovery', self.store), patch.object(server, 'load_profile', return_value=PROFILE):
            with TestClient(server.app) as client:
                self.assertFalse(client.get('/api/jobs/' + record['id']).json()['active'])
                self.assertEqual(client.get('/api/jobs/not-known').status_code, 404)

    def test_tracking_removed_requisition_preserved(self):
        self.assertEqual(canonical_url('https://example.invalid/job?id=123&utm_source=board'), 'https://example.invalid/job?id=123')
        self.assertNotEqual(canonical_url('https://example.invalid/job?id=123'), canonical_url('https://example.invalid/job?id=456'))
