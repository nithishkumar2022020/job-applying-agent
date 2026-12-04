import unittest
from dataclasses import asdict

from engine.discovery import assess
from engine.job_evidence import skill_evidence, role_sections
from test_discovery import PROFILE, job


class RoleRelevanceTests(unittest.TestCase):
    def test_recruiting_team_suffix_is_not_the_engineering_role(self):
        result = self.evaluate('Software Dev Engineer I, Amazon University Talent Acquisition', 'Python. Graduates welcome.')
        self.assertNotEqual(result['status'], 'excluded')
        self.assertEqual(self.evaluate('Sales Engineer, Software', 'Python.')['status'], 'excluded')

    def test_explicit_mandatory_ai_skill_is_role_evidence(self):
        result = self.evaluate('Developer L1', 'Job Description: Assist in coding and unit testing. Mandatory Skills: AI Native Agentic Commerce.')
        self.assertNotEqual(result['status'], 'excluded')
        self.assertEqual(self.evaluate('Developer L1', 'About us: AI Native commerce company.')['status'], 'excluded')

    def evaluate(self, title, description='Python and RAG. Fresh graduates are encouraged to apply.'):
        return assess(dict(asdict(job(title=title, description=description)), category='mnc'), PROFILE)

    def test_support_and_commercial_titles_cannot_be_rescued_by_stack_keywords(self):
        for title in ['Associate Technical Support Engineer', 'Tech Support Engineer', 'IT Product Support',
                      'Associate Product Support Specialist', 'Sales Engineer', 'Presales AI Engineer',
                      'Business Development Engineer', 'Customer Success Engineer', 'Trainee, Global IT Technical Support',
                      'Associate - Financial Analyst', 'Business Analyst - Finance_MPIN', 'CST - Executive/Associate - Paytm Travel (Flights)']:
            with self.subTest(title=title):
                result = self.evaluate(title)
                self.assertEqual(result['status'], 'excluded')
                self.assertEqual(result['match_track'], 'unmatched')

    def test_unrelated_graduate_titles_are_not_mnc_exceptions(self):
        for title in ['Graduate Engineer Trainee,Order Management', 'Junior Engineer - CAD',
                      'Associate Research Scientist - DMPK', 'Associate Research Scientist - Large Molecule Bioanalysis']:
            self.assertEqual(self.evaluate(title)['status'], 'excluded')

    def test_software_and_ece_graduates_remain_without_stack_evidence(self):
        for title, description in [('Graduate Software Engineer', '0-1 years experience.'),
                                   ('Data Engineer', 'AWS and SQL. 0-1 years experience.'),
                                   ('Associate Engineer', 'Software engineering: design and develop embedded software. 0-1 years experience.')]:
            result = self.evaluate(title, description)
            self.assertNotEqual(result['status'], 'excluded')
            self.assertEqual(result['match_track'], 'graduate_technical')

    def test_specialist_titles_do_not_use_large_employer_fresher_exception(self):
        for title in ['Dot Net Developer (With Angular)', 'Fullstack Developer (.Net+Angular)',
                      'Fullstack Engineer (.NET)', 'Angular Developer', 'Java Developer',
                      'Frontend Developer', 'WAN Engineer', 'Associate Engineer - WLAN Firmware']:
            with self.subTest(title=title):
                result = self.evaluate(title, 'Python scripting. 0-1 years experience.')
                self.assertEqual(result['status'], 'excluded')
                self.assertEqual(result['match_track'], 'unmatched')
                self.assertTrue(any('Specialist stack mismatch' in reason for reason in result['reasons']))

    def test_required_specialist_stack_excluded_but_optional_mentions_are_not(self):
        for description in ['Required Skills: .NET Core and Angular.',
                            'Must have hands-on Angular experience. Python scripting.',
                            'Requirements: Java is mandatory. Python is used for tooling.']:
            with self.subTest(description=description):
                self.assertEqual(self.evaluate('Graduate Software Engineer', description)['status'], 'excluded')
        for description in ['Responsibilities: Build Python APIs. Preferred Skills: Angular.',
                            'About us: We use .NET, Angular and WAN. Responsibilities: Build Python APIs.',
                            'Python APIs. Angular is optional.', 'Required Skills: Python or Java.',
                            'Must be fluent with any one of Python, R, Java. Knowledge of Python libraries.',
                            'Required Skills: a programming language such as Python, Java.',
                            'Python. Angular is not required.', 'Python. Integrate with Angular front-end teams.']:
            with self.subTest(description=description):
                self.assertNotEqual(self.evaluate('Python Backend Engineer', description)['status'], 'excluded')

    def test_saved_specialisation_is_respected_without_changing_profile(self):
        profile = {**PROFILE, 'skills_and_experience': {**PROFILE['skills_and_experience'], 'skills': ['Angular', '.NET']}}
        record = dict(asdict(job(title='Junior .NET Angular Developer', description='0-1 years experience.')), category='mnc')
        self.assertNotEqual(assess(record, profile)['status'], 'excluded')

    def test_software_generalists_and_ai_network_products_are_not_blanket_excluded(self):
        for title, description in [('Graduate Software Engineer', '0-1 years experience.'),
                                   ('Python Backend Engineer', 'Python APIs with JavaScript clients.'),
                                   ('GenAI Engineer', 'Build Python RAG agents for network engineering teams.')]:
            self.assertNotEqual(self.evaluate(title, description)['status'], 'excluded')

    def test_generic_engineer_is_not_automatically_software(self):
        self.assertEqual(self.evaluate('Associate Engineer', 'Maintain production machinery. 0-1 years experience.')['status'], 'excluded')

    def test_ai_engineering_can_build_support_products(self):
        self.assertNotEqual(self.evaluate('GenAI Engineer', 'Build RAG agents for customer support teams. Python. 0-1 years experience.')['status'], 'excluded')

    def test_explicit_profile_ai_roles_do_not_require_engineer_word(self):
        profile = {**PROFILE, 'career_details': {**PROFILE['career_details'], 'role_keywords': ['applied ai', 'prompt engineer']}}
        for title in ['Applied AI Researcher', 'Prompt Engineer']:
            record = dict(asdict(job(title=title, description='0-1 years experience.')), category='mnc')
            result = assess(record, profile)
            self.assertNotEqual(result['status'], 'excluded')
            self.assertEqual(result['match_track'], 'genai_stack')

    def test_cloud_tools_alone_do_not_become_genai_stack_matches(self):
        profile = {**PROFILE, 'skills_and_experience': {**PROFILE['skills_and_experience'], 'skills': ['AWS', 'Docker']}}
        record = dict(asdict(job(title='Graduate Software Engineer', description='AWS and Docker. 0-1 years experience.')), category='mnc')
        self.assertEqual(assess(record, profile)['match_track'], 'graduate_technical')

    def test_skills_are_whole_terms_and_rag_requires_ai_context(self):
        record = dict(asdict(job(title='Test Engineer', description='Exploratory testing, collaboration and RAG status reporting. LoRa wireless radio.')))
        self.assertEqual(skill_evidence(record, role_sections(record), ['LoRA', 'RAG']), [])
        record['description'] = 'Low-rank fine-tuning with LoRA. Retrieval augmented generation (RAG).'
        self.assertEqual([item['value'] for item in skill_evidence(record, role_sections(record), ['LoRA', 'RAG'])], ['LoRA', 'RAG'])

    def test_numbered_senior_engineering_levels_are_not_fresher_roles(self):
        for title in ['Software Development Engineer 3', 'QA Engineer 3']:
            self.assertEqual(self.evaluate(title)['status'], 'excluded')


if __name__ == '__main__':
    unittest.main()
