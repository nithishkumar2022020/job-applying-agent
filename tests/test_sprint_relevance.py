import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from engine.discovery import ASSESSMENT_VERSION, DiscoveryStore, assess, scan_sources
from test_discovery import PROFILE, SOURCE, job


class SprintRelevanceTests(unittest.TestCase):
    def evaluate(self, **updates):
        return assess(dict(asdict(job(**updates)), category='mnc'), PROFILE)

    def test_thermal_modelling_is_not_rescued_by_preferred_python(self):
        result = self.evaluate(title='Model Based Development Engineer', description=(
            'Responsibilities: Develop vehicle energy flow and efficiency models. '
            'Support thermal management strategies, refrigeration and heat pump systems. '
            'Requirements: MATLAB/Simulink vehicle simulations. Experience: 1-3 years. '
            'Preferred Skills: Python scripting.'))
        self.assertEqual(result['status'], 'excluded')
        self.assertEqual(result['match_track'], 'unmatched')
        self.assertTrue(any('thermal' in reason.lower() for reason in result['reasons']))

    def test_ece_scripting_is_a_source_backed_alternative_not_stack(self):
        for title, description in [
            ('HiL Test Engineer', 'ECU test scripting and HIL integration. Python. Experience: 1-3 years.'),
            ('Associate Engineer - WLAN Firmware', 'Embedded firmware validation. Python. 0-1 years experience.'),
        ]:
            with self.subTest(title=title):
                result = self.evaluate(title=title, description=description)
                self.assertNotEqual(result['status'], 'excluded')
                self.assertEqual(result['match_track'], 'graduate_technical')
                self.assertIn('not a confirmed GenAI/backend', result['inclusion_reason'])
                self.assertTrue(any(item['field'] == 'role_relevance' and item['source_url'] for item in result['evidence']))

    def test_backend_implementation_remains_stack(self):
        result = self.evaluate(title='Software Engineer', description='Build backend REST APIs in Python and FastAPI. 0-1 years experience.')
        self.assertEqual(result['match_track'], 'genai_stack')
        thermal_software = self.evaluate(title='Backend Software Engineer', description='Build Python APIs for thermal management simulation results. 0-1 years experience.')
        self.assertNotEqual(thermal_software['status'], 'excluded')
        self.assertEqual(self.evaluate(title='Software Engineer', description='Python application development. B.Tech Electronics. 0-1 years experience.')['match_track'], 'genai_stack')

    def test_company_suffix_does_not_supply_role_or_seniority(self):
        result = self.evaluate(title='Graduate Software Engineer, Principal Support Services', company='Principal Support Services',
                               description='0-1 years experience.')
        self.assertNotEqual(result['status'], 'excluded')
        self.assertEqual(result['matched_skills'], [])
        for title in ['Sales Engineer, Principal Support Services', 'Technical Support Engineer, Principal Support Services']:
            self.assertEqual(self.evaluate(title=title, company='Principal Support Services')['status'], 'excluded')

    def test_company_and_preferred_heading_boundaries(self):
        result = self.evaluate(title='Graduate Software Engineer', description=(
            '<h2>Company Description</h2><p>Our Python and GenAI platforms.</p>'
            '<h2>Required Skills</h2><p>0-1 years experience.</p>'
            '<h2>Nice to have</h2><p>3 years experience. MS degree preferred.</p>'))
        self.assertEqual(result['matched_skills'], [])
        self.assertEqual(result['minimum_years'], 0)
        self.assertNotEqual(result['status'], 'excluded')

    def test_inline_preferred_skills_do_not_create_required_years(self):
        result = self.evaluate(description='Required Skills: Python. 0-1 years experience. Preferred Skills: 3 years experience.')
        self.assertEqual(result['minimum_years'], 0)
        for description in ['Python. 1 year experience required, 3 years experience preferred.',
                            'Python. Required: 1 year experience and 3 years experience preferred.']:
            self.assertEqual(self.evaluate(description=description)['minimum_years'], 1)

    def test_preferred_degree_cannot_lower_unrelated_required_years(self):
        result = self.evaluate(description='Requirements: Bachelors degree. 3 years Python experience or 2 years FastAPI experience. Preferred Qualifications: Masters degree and 0 years experience.')
        self.assertEqual(result['minimum_years'], 3)
        self.assertEqual(result['status'], 'excluded')

    def test_preferred_skill_provenance_stays_visible(self):
        result = self.evaluate(title='Graduate Software Engineer', description='Requirements: 0-1 years experience. Preferred Skills: Python.')
        python_fact = next(item for item in result['evidence'] if item['field'] == 'skill')
        self.assertEqual(python_fact['requirement'], 'preferred')

    def test_master_data_is_not_a_postgraduate_requirement(self):
        result = self.evaluate(description='Python. Work on master data APIs. B.Tech ECE. 0-1 years experience.')
        self.assertFalse(any('Postgraduate' in warning for warning in result['warnings']))

    def test_preferred_postgraduate_is_not_a_hard_exclusion(self):
        result = self.evaluate(description='Requirements: Python. B.Tech in ECE. 0-1 years experience. Preferred Qualifications: Educational qualification: MS or MTech.')
        self.assertNotEqual(result['status'], 'excluded')

    def test_conflicting_degrees_and_batch_remain_visible_review(self):
        result = self.evaluate(description='Requirements: Python. B.Tech ECE accepted. 0-1 years experience. Qualifications: Masters degree required. Graduation year: 2024 only.')
        self.assertEqual(result['status'], 'review')
        self.assertTrue(any('degree' in warning.lower() and 'review' in warning.lower() for warning in result['warnings']))
        self.assertTrue(any('graduation' in warning.lower() for warning in result['warnings']))

    def test_graduation_ranges_and_lists_include_candidate_year(self):
        for batch in ['Graduation year: 2024-2026', 'Batches of 2024, 2025 and 2026']:
            result = self.evaluate(description='Python. B.Tech ECE. 0-1 years experience. ' + batch)
            self.assertFalse(any('may not include' in warning for warning in result['warnings']))
            self.assertTrue(any(item['field'] == 'graduation_year' for item in result['evidence']))

    def test_explicit_postgraduate_only_rule_stays_hard(self):
        self.assertEqual(self.evaluate(description='Python. Educational qualification: MS. 0-1 years experience.')['status'], 'excluded')

    def test_missing_facts_are_not_inferred(self):
        result = self.evaluate(description='', work_mode='', employment_type='', salary_text=None)
        self.assertEqual(result['status'], 'review')
        self.assertEqual(result['work_mode'], 'unknown')
        self.assertEqual(result['employment_fit'], 'unknown')
        self.assertIsNone(result['minimum_years'])
        self.assertIsNone(result['annual_salary_inr'])
        self.assertFalse(result['office_experience_confirmed'])

    def test_title_listing_city_conflict_is_not_confirmed_office_fit(self):
        result = self.evaluate(title='Graduate Python Developer, Pune', location='Bengaluru, India')
        self.assertEqual(result['status'], 'review')
        self.assertFalse(result['office_experience_confirmed'])
        self.assertTrue(any('title and listing locations' in warning for warning in result['warnings']))

    def test_six_full_time_months_override_internship_inflated_total(self):
        profile = {**PROFILE, 'skills_and_experience': {**PROFILE['skills_and_experience'],
                   'full_time_months': 6, 'internship_months': 6, 'total_years_experience': 1}}
        result = assess(dict(asdict(job(description='Python. Requires 1 year experience.')), category='mnc'), profile)
        self.assertTrue(any('0.5 full-time' in warning for warning in result['warnings']))
        self.assertFalse(result['office_experience_confirmed'])

    def test_reassessment_preserves_legacy_id_and_policy(self):
        self.assertGreater(ASSESSMENT_VERSION, 16)
        with tempfile.TemporaryDirectory() as directory:
            store = DiscoveryStore(Path(directory) / 'jobs.db')
            store.save_source(SOURCE, [job()], PROFILE)
            original = store.snapshot(PROFILE)['jobs'][0]
            with store.connect() as connection:
                connection.execute("UPDATE jobs SET data=json_set(data, '$.assessment_version', 16, '$.assessment_fingerprint', 'old')")
            refreshed = store.get_job(original['id'], PROFILE)
            self.assertEqual(refreshed['id'], original['id'])
            self.assertEqual(refreshed['assessment_version'], ASSESSMENT_VERSION)
        for location in ['Hyderabad, India', 'Vijayawada, India']:
            self.assertEqual(self.evaluate(location=location)['status'], 'excluded')
        mixed = self.evaluate(location='Bengaluru, Hyderabad, India')
        self.assertEqual(mixed['status'], 'review')
        self.assertFalse(mixed['office_experience_confirmed'])
        self.assertEqual(self.evaluate(description='Python. Requires 2 years experience.')['status'], 'excluded')

    def test_native_official_connector_receives_rotating_detail_context(self):
        with tempfile.TemporaryDirectory() as directory:
            store = DiscoveryStore(Path(directory) / 'jobs.db')
            source = dict(SOURCE, kind='official_embedded_jobs')
            store.save_source(source, [job()], PROFILE)
            with patch.dict('engine.discovery.CONNECTORS', official_embedded_jobs=lambda runtime: self.check_runtime(runtime)):
                scan_sources(directory, store, PROFILE, source_config=[source])

    def test_senior_role_in_body_is_not_hidden_by_generic_title(self):
        for description in ['As a Senior Software Engineer, you will build applications. 1-4 years experience.',
                            'We are seeking a highly capable Full Stack Senior Software Engineer. 1-4 years experience.',
                            'Lead Engineer - Brake application software. 0-1 years experience.']:
            self.assertEqual(self.evaluate(title='Software Engineer', description=description)['status'], 'excluded')
        self.assertNotEqual(self.evaluate(title='Graduate Software Engineer', description='Collaborate with senior software engineers. 0-1 years experience.')['status'], 'excluded')

    def test_cached_sections_cannot_hide_listing_experience_metadata(self):
        for years in ['3 to 6 years', '5-8 years', '6+ Years', '3 to 6 years experience']:
            record = dict(asdict(job(title='Embedded SW Developer', source_kind='smartrecruiters',
                          description='Embedded software. Good to Have: Docker. B.Tech ECE ' + years + ' Experience level: Associate')),
                          category='mnc', source_description_sections=[{'heading':'Role details','kind':'role','text':'Build embedded firmware. B.Tech ECE.'}])
            result = assess(record, PROFILE)
            self.assertEqual(result['status'], 'excluded')
            self.assertGreater(result['minimum_years'], 1)

    def test_unitless_listing_range_is_visible_not_invented_years(self):
        result = self.evaluate(title='Embedded Software Engineer', source_kind='smartrecruiters',
                               description='Build firmware. B.Tech 6-10 Good C++ skills Experience level: Associate')
        self.assertIsNone(result['minimum_years'])
        self.assertEqual(result['status'], 'review')
        self.assertTrue(any('units not confirmed' in warning for warning in result['warnings']))

    def test_experience_after_unspaced_sentence_boundary_is_required(self):
        result = self.evaluate(description='Python. Bachelors degree in a related field.5+ years experience required.')
        self.assertEqual(result['minimum_years'], 5)
        self.assertEqual(result['status'], 'excluded')
        self.assertEqual(self.evaluate(description='Python. 0.5 years experience.')['minimum_years'], 0.5)

    def test_ecu_hardware_word_cannot_rescue_mechanics_or_project_management(self):
        for title in ['ECU Mechanics Designer - ADAS', 'ECU PjM', 'Graduate Manufacturing Engineer']:
            self.assertEqual(self.evaluate(title=title, description='')['status'], 'excluded')

    def test_ai_solutions_needs_real_prompt_or_agent_building_duties(self):
        result = self.evaluate(title='AI Solutions Engineer', description=(
            'Responsibilities: Write, test, and iterate on system prompts for voice agents. '
            'Build conversation flows for customer deployments. Requirements: Hands-on prompting LLMs. '
            'No heavy coding required.'))
        self.assertNotEqual(result['status'], 'excluded')
        self.assertEqual(result['match_track'], 'genai_stack')
        self.assertIsNone(result['minimum_years'])
        self.assertTrue(any('Customer-facing AI solutions' in warning for warning in result['warnings']))
        for title in ['AI Sales Solutions Engineer', 'AI Solutions Support Engineer']:
            self.assertEqual(self.evaluate(title=title, description='Build conversation flows for voice agents.')['status'], 'excluded')
        self.assertEqual(self.evaluate(title='AI Solutions Engineer', description='About us: Deploy voice agents with Python. Responsibilities: Manage accounts and sales demos.')['status'], 'excluded')
        self.assertEqual(self.evaluate(title='GenAI Solutions Engineer', description='Responsibilities: Build conversation flows for voice agents. Meet revenue quotas and close deals.')['status'], 'excluded')
        self.assertEqual(self.evaluate(title='GenAI Solutions Engineer', description='About us: We build GenAI platforms.')['status'], 'excluded')

    def check_runtime(self, runtime):
        self.assertEqual(runtime['_excluded_states'], ['Telangana', 'Andhra Pradesh'])
        self.assertIn('123', runtime['_known_detail_ids'])
        self.assertEqual(runtime['_recent_detail_titles']['123'], job().title)
        return [job()]


if __name__ == '__main__':
    unittest.main()
