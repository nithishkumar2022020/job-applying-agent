import hashlib
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader

from engine.application_documents import ApplicationDocuments, letter_statement, profile_digest, skill_alignment
from engine.discovery import DiscoveryStore
from engine.document_pdf import render_document
from test_discovery import PROFILE, SOURCE, job


class ApplicationDocumentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.store = DiscoveryStore(self.base / 'jobs.db')
        self.profile = json.loads(json.dumps(PROFILE))
        self.profile['personal'] = dict(full_name='Synthetic Candidate', email='candidate@example.invalid')
        self.profile['education'] = dict(degree='BTech', field_of_study='ECE', graduation_year=2025)
        self.profile['skills_and_experience'].update(full_time_months=6, internship_months_minimum=6)
        self.store.save_source(SOURCE, [job(description='Build Python and RAG applications using FastAPI and SQL. Work mode: hybrid. 0-1 years of experience. Full time. Related engineering degree.')], self.profile)
        self.job = self.store.snapshot(self.profile)['jobs'][0]
        self.service = ApplicationDocuments(self.base, self.store, lambda: self.profile)

    def confirmed(self):
        inventory = self.service.seed(0)
        inventory = self.service.add_fact(inventory['revision'], 'project', 'RAG prototype', 'Built a Python RAG prototype with FastAPI; no production user metrics are claimed.')
        return self.service.confirm(inventory['revision'], [fact['id'] for fact in inventory['facts']])

    def prepare(self):
        inventory = self.confirmed()
        return self.service.create(self.job['id'], inventory['revision'])

    def approved(self):
        draft = self.prepare()
        return self.service.approve(draft['id'], draft['revision'], True)

    def pin_resume(self):
        source = self.base / 'data/documents/master.tex'
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text('Candidate-supplied LaTeX master, never executed by the API.')
        content = render_document(dict(name='Synthetic Candidate', contact=[], sections=[dict(heading='Projects', entries=[dict(heading='', subtitle='', bullets=['Source-only candidate-provided project; not an inventory confirmation.'])])]), 'resume')
        pdf = source.with_suffix('.pdf')
        pdf.write_bytes(content)
        settings = dict(resume_mode='preserve_supplied_master', editable_source='data/documents/master.tex',
                        baseline_pdf='data/documents/master.pdf', source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), pdf_sha256=hashlib.sha256(content).hexdigest())
        (Path(self.store.path).parent / 'resume-format.json').write_text(json.dumps(settings))
        renderer = patch('engine.application_documents.render_cover_letter', return_value=(content, b'fixture cover-letter source'))
        renderer.start()
        self.addCleanup(renderer.stop)
        return source, pdf, settings

    def test_pinned_resume_bytes_are_preserved_and_claim_scope_is_honest(self):
        source, pdf, settings = self.pin_resume()
        with patch('engine.document_pdf.render_document', wraps=render_document) as renderer:
            draft = self.prepare()
        self.assertEqual(renderer.call_count, 0)
        self.assertEqual(self.service.file(draft['id'], 'resume')[0], pdf.read_bytes())
        self.assertEqual(draft['resume_source']['source_sha256'], settings['source_sha256'])
        self.assertFalse(draft['resume_source']['tailored'])
        self.assertFalse(draft['resume_source']['facts_reconciled'])
        self.assertEqual(draft['status'], 'draft')
        self.assertNotIn('Source-only', json.dumps(draft['evidence']))
        self.assertIn('supplied resume separately', draft['warnings'][0])
        self.assertIn('Cover-letter', draft['included_fact_scope'])
        self.assertFalse(self.service.review(draft['id'])['stale'])

    def test_latex_pair_is_archived_under_company_without_approval(self):
        source, pdf, settings = self.pin_resume()
        settings['archive_root'] = str(self.base.resolve() / 'job application documents')
        (Path(self.store.path).parent / 'resume-format.json').write_text(json.dumps(settings))
        draft = self.prepare()
        destination = Path(draft['local_archive']['path'])
        self.assertEqual(destination.parent.parent.name, draft['job']['company'])
        self.assertEqual(draft['local_archive']['status'], 'draft')
        self.assertEqual(draft['status'], 'draft')
        manifest = json.loads((destination / 'manifest.json').read_text())
        self.assertEqual((destination / manifest['variants']['resume']['document']['path']).read_bytes(), pdf.read_bytes())
        self.assertEqual((destination / manifest['variants']['resume']['source_tex']['path']).read_bytes(), source.read_bytes())

    def test_fresh_resume_compilation_keeps_source_and_requires_new_review(self):
        source, pdf, settings = self.pin_resume()
        settings['compile_resume'] = True
        (Path(self.store.path).parent / 'resume-format.json').write_text(json.dumps(settings))
        with patch('engine.application_documents.render_resume', return_value=(pdf.read_bytes(), source.read_bytes())) as renderer:
            draft = self.prepare()
        renderer.assert_called_once_with(source.read_bytes())
        self.assertEqual(draft['resume_rendering'], 'fresh_latex_compilation')
        self.assertEqual(draft['status'], 'draft')
        self.assertFalse(draft['resume_source']['tailored'])

    def test_previous_compilation_policy_keeps_preview_but_blocks_upload(self):
        source, pdf, settings = self.pin_resume()
        settings['compile_resume'] = True
        (Path(self.store.path).parent / 'resume-format.json').write_text(json.dumps(settings))
        with patch('engine.application_documents.render_resume', return_value=(pdf.read_bytes(), source.read_bytes())):
            draft = self.approved()
        draft.pop('resume_order_version')
        self.service._save(draft)
        self.assertTrue(self.service.review(draft['id'])['stale'])
        self.assertEqual(self.service.file(draft['id'], 'resume')[0], pdf.read_bytes())
        with self.assertRaisesRegex(ValueError, 'tailoring changed'):
            self.service.receipt(draft['id'])

    def test_playwright_document_binding_requires_exact_job_confirmation(self):
        from engine.playwright_application import approved_documents_for_application
        draft = self.approved()
        target = 'https://application.example.invalid/fixture/123'
        with self.assertRaises(ValueError):
            approved_documents_for_application(self.service, draft['id'], target)
        with self.assertRaises(ValueError):
            approved_documents_for_application(self.service, draft['id'], target, job_id='different-job', binding_confirmed=True)
        receipt = approved_documents_for_application(self.service, draft['id'], target, job_id=self.job['id'], binding_confirmed=True)
        self.assertEqual(receipt['job_url'], target)
        content, metadata = self.service.approved_download(receipt['approval_id'], target, 'resume')
        self.assertTrue(content.startswith(b'%PDF-'))

    def test_in_session_document_review_keeps_pdf_and_upload_approvals_separate(self):
        from engine.playwright_application import review_local_documents
        draft = self.prepare()
        reference = dict(id=draft['id'], revision=draft['revision'])
        skipped = review_local_documents(self.service, reference, draft['job']['url'], ask=lambda prompt:'', show=lambda text:None)
        self.assertIsNone(skipped)
        self.assertEqual(self.service.get(draft['id'])['status'], 'draft')
        choices = iter(['APPROVE DOCUMENTS', ''])
        reviewed = review_local_documents(self.service, reference, draft['job']['url'], ask=lambda prompt:next(choices), show=lambda text:None)
        self.assertEqual(self.service.get(draft['id'])['status'], 'approved')
        self.assertEqual(reviewed['variants'], ())
        choices = iter(['APPROVE DOCUMENTS', 'UPLOAD resume'])
        reviewed = review_local_documents(self.service, reference, draft['job']['url'], ask=lambda prompt:next(choices), show=lambda text:None)
        self.assertEqual(reviewed['variants'], ('resume',))
        self.assertEqual(reviewed['receipt']['job_url'], draft['job']['url'])

    def test_in_session_document_review_rechecks_changes_during_human_review(self):
        from engine.playwright_application import review_local_documents
        draft = self.prepare()
        def approve_after_profile_change(prompt):
            self.profile['personal']['email'] = 'changed@example.invalid'
            return 'APPROVE DOCUMENTS'
        with self.assertRaises(ValueError):
            review_local_documents(self.service, dict(id=draft['id'],revision=draft['revision']), draft['job']['url'], ask=approve_after_profile_change, show=lambda text:None)
        self.assertEqual(self.service.get(draft['id'])['status'], 'draft')

    def test_missing_pdf_cannot_reach_in_session_approval(self):
        from engine.playwright_application import review_local_documents
        draft = self.prepare()
        path = self.service.root / (draft['artifacts']['resume']['sha256']+'.pdf')
        path.unlink()
        def never_approve(prompt):raise AssertionError('Missing artifact was presented for approval')
        with self.assertRaises(OSError):
            review_local_documents(self.service, dict(id=draft['id'],revision=draft['revision']), draft['job']['url'], ask=never_approve, show=lambda text:None)
        self.assertEqual(self.service.get(draft['id'])['status'], 'draft')

    def test_pinned_source_and_pdf_changes_refuse_automatic_delivery(self):
        for target in ('source', 'pdf', 'configuration'):
            with self.subTest(target=target):
                source, pdf, settings = self.pin_resume()
                draft = self.prepare() if self.service.inventory()['revision'] == 0 else self.service.create(self.job['id'], self.service.inventory()['revision'])
                self.service.approve(draft['id'], draft['revision'], True)
                path = source if target == 'source' else pdf if target == 'pdf' else Path(self.store.path).parent / 'resume-format.json'
                path.write_bytes(path.read_bytes() + b' ')
                self.assertTrue(self.service.review(draft['id'])['stale'])
                with self.assertRaises(ValueError):
                    self.service.receipt(draft['id'])

    def test_pinned_resume_configuration_rejects_missing_invalid_and_escaping_paths(self):
        inventory = self.confirmed()
        for mutate in ('missing', 'mode', 'source_hash', 'pdf_hash', 'outside', 'invalid_pdf'):
            with self.subTest(mutate=mutate):
                source, pdf, settings = self.pin_resume()
                if mutate == 'missing': source.unlink()
                elif mutate == 'mode': settings['resume_mode'] = 'unknown'
                elif mutate == 'source_hash': settings['source_sha256'] = '0' * 64
                elif mutate == 'pdf_hash': settings['pdf_sha256'] = '0' * 64
                elif mutate == 'outside': settings['editable_source'] = '../outside.tex'
                elif mutate == 'invalid_pdf':
                    pdf.write_bytes(b'%PDF-invalid')
                    settings['pdf_sha256'] = hashlib.sha256(pdf.read_bytes()).hexdigest()
                (Path(self.store.path).parent / 'resume-format.json').write_text(json.dumps(settings))
                with patch('engine.document_pdf.render_document') as renderer:
                    with self.assertRaisesRegex(ValueError, 'no generic-layout fallback'):
                        self.service.create(self.job['id'], inventory['revision'])
                    renderer.assert_not_called()

    def test_selecting_or_removing_resume_source_stales_older_approvals_without_deleting_files(self):
        legacy = self.approved()
        self.pin_resume()
        self.assertTrue(self.service.review(legacy['id'])['stale'])
        self.assertTrue(self.service.file(legacy['id'], 'resume')[0].startswith(b'%PDF-'))
        current = self.service.create(self.job['id'], self.service.inventory()['revision'])
        self.service.approve(current['id'], current['revision'], True)
        (Path(self.store.path).parent / 'resume-format.json').unlink()
        self.assertTrue(self.service.review(current['id'])['stale'])
        with self.assertRaises(ValueError): self.service.receipt(current['id'])

    def test_matching_dated_education_uses_one_entry_and_retains_omission_evidence(self):
        self.profile['education']['institution']='Fixture College'
        self.profile['application_history']=dict(education=[dict(id='degree',confirmed=True,institution='Fixture College',degree='Bachelor of Technology',field_of_study='Electronics and Communication Engineering',start_month='2021-11',end_month='2025-07')])
        draft=self.prepare();content,_=self.service.file(draft['id'],'resume')
        text=' '.join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)
        self.assertEqual(text.count('Fixture College'),1)
        self.assertIn('2021-11 - 2025-07',' '.join(text.split()))
        self.assertNotIn('Confirmed education history',text)
        self.assertTrue(any('Duplicate education summary' in fact['reason'] for fact in draft['omitted_facts']))

    def test_distinct_graduation_year_does_not_silently_remove_education(self):
        self.profile['education']['institution']='Fixture College'
        self.profile['application_history']=dict(education=[dict(id='other-degree',confirmed=True,institution='Fixture College',degree='BTech',field_of_study='ECE',end_month='2024-07')])
        draft=self.prepare();content,_=self.service.file(draft['id'],'resume')
        text=' '.join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)
        self.assertEqual(text.count('Fixture College'),2)
        self.assertFalse(any('Duplicate education summary' in fact['reason'] for fact in draft['omitted_facts']))

    def test_unconfirmed_facts_cannot_become_documents(self):
        inventory = self.service.seed(0)
        self.assertTrue(all(not fact['confirmed'] for fact in inventory['facts']))
        with self.assertRaises(ValueError):
            self.service.create(self.job['id'], inventory['revision'])

    def test_both_pdfs_are_job_bound_readable_and_fulltime_is_separate(self):
        draft = self.prepare()
        resume, _ = self.service.file(draft['id'], 'resume')
        letter, _ = self.service.file(draft['id'], 'cover_letter')
        resume_text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(resume)).pages)
        letter_text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(letter)).pages)
        self.assertIn('6 months of full-time experience', resume_text)
        self.assertIn('separate from full-time employment', resume_text)
        self.assertNotIn('12 months of full-time', resume_text)
        self.assertIn('RAG prototype', resume_text)
        self.assertIn(self.job['company'], letter_text)
        self.assertIn(self.job['title'], letter_text)
        self.assertNotIn('expert', letter_text.lower())
        self.assertEqual(draft['submission_status'], 'not_submitted')
        self.assertEqual(draft['engine'], 'deterministic-v1')
        self.assertIn('missing', [item['status'] for item in draft['alignment'] if item['skill']=='SQL'])
        self.assertEqual(stat.S_IMODE(self.service.root.stat().st_mode), 0o700)

    def test_receipt_and_download_require_explicit_current_approval(self):
        draft = self.prepare()
        for operation in [lambda: self.service.receipt(draft['id']), lambda: self.service.file(draft['id'], 'resume', True),
                          lambda: self.service.approve(draft['id'], 999, True), lambda: self.service.approve(draft['id'], 1, False)]:
            with self.assertRaises(ValueError):
                operation()
        approved = self.service.approve(draft['id'], 1, True)
        receipt = self.service.receipt(draft['id'])
        self.assertEqual(receipt['approval_id'], approved['approval_id'])
        self.assertEqual(set(receipt['files']), {'resume', 'cover_letter'})
        for metadata in receipt['files'].values():
            self.assertEqual(set(metadata), {'filename','sha256','bytes'})
        self.assertNotIn('candidate@example.invalid', json.dumps(receipt))

    def test_modified_inventory_profile_or_job_invalidates_approval(self):
        approved = self.approved()
        inventory = self.service.inventory()
        self.service.add_fact(inventory['revision'], 'project', 'Another project', 'Built a local tool.')
        with self.assertRaises(ValueError):
            self.service.receipt(approved['id'])
        self.profile['personal']['full_name'] = 'Changed Candidate'
        with self.assertRaises(ValueError):
            self.service.file(approved['id'], 'resume', True)

    def test_receipt_and_check_add_trusted_identity_without_changing_v1_metadata(self):
        approved=self.approved();receipt=self.service.receipt(approved['id'])
        self.assertEqual(receipt['schema_version'],1)
        self.assertEqual(set(receipt),{'schema_version','approval_id','job_url','files','company','title'})
        self.assertEqual(receipt['company'],approved['job']['company'])
        self.assertEqual(receipt['title'],approved['job']['title'])
        self.assertEqual(receipt['approval_id'],approved['approval_id'])
        self.assertEqual(receipt['job_url'],approved['job']['url'])
        for variant,metadata in receipt['files'].items():
            self.assertEqual(set(metadata),{'filename','sha256','bytes'})
            self.assertEqual(metadata,{key:approved['artifacts'][variant][key] for key in metadata})
            checked=self.service.approval_check(receipt['approval_id'],variant,receipt['job_url'],metadata['sha256'],metadata['filename'])
            self.assertTrue(checked['valid'])
            self.assertEqual(checked['company'],approved['job']['company'])
            self.assertEqual(checked['title'],approved['job']['title'])
            self.assertEqual(checked['sha256'],metadata['sha256'])
        self.assertNotIn('candidate@example.invalid',json.dumps(receipt))

    def test_client_receipt_identity_is_not_an_authoritative_input(self):
        approved=self.approved();receipt=self.service.receipt(approved['id'])
        receipt.update(company='Spoofed Company',title='Spoofed Role')
        metadata=receipt['files']['resume']
        checked=self.service.approval_check(receipt['approval_id'],'resume',receipt['job_url'],metadata['sha256'],metadata['filename'])
        self.assertTrue(checked['valid'])
        self.assertEqual(checked['company'],approved['job']['company'])
        self.assertEqual(checked['title'],approved['job']['title'])
        self.assertEqual(self.service.get(approved['id'])['job'],approved['job'])
        legacy={key:value for key,value in receipt.items() if key not in ('company','title')}
        self.assertTrue(self.service.approval_check(legacy['approval_id'],'resume',legacy['job_url'],metadata['sha256'],metadata['filename'])['valid'])

    def test_job_change_invalidates_exact_document_pair(self):
        approved = self.approved()
        self.store.save_source(SOURCE, [job(description='Changed requirements: Build Python and RAG. Requires SQL and FastAPI. Full time. Work mode: hybrid. 0 years of experience.')], self.profile)
        with self.assertRaises(ValueError):
            self.service.receipt(approved['id'])

    def test_revocation_and_saved_history_preserve_bytes_but_block_automatic_use(self):
        approved = self.approved()
        self.assertEqual(self.service.listing()[0]['id'], approved['id'])
        self.assertFalse(self.service.review(approved['id'])['stale'])
        self.service.revoke(approved['id'])
        self.assertTrue(self.service.review(approved['id'])['stale'])
        with self.assertRaises(ValueError):
            self.service.receipt(approved['id'])
        with self.assertRaises(ValueError):
            self.service.approve(approved['id'],2,True)

    def test_backend_attachment_check_rejects_other_jobs_wrong_bytes_and_unknown_approvals(self):
        approved = self.approved()
        metadata = approved['artifacts']['resume']
        values = dict(approval_id=approved['approval_id'], variant='resume', job_url=self.job['apply_url'], sha256=metadata['sha256'], filename=metadata['filename'])
        self.assertTrue(self.service.approval_check(**values)['valid'])
        for updates in [dict(approval_id='unknown'), dict(job_url='https://example.invalid/jobs/other'), dict(sha256='0'*64), dict(filename='other.pdf'), dict(variant='cv')]:
            self.assertFalse(self.service.approval_check(**{**values, **updates})['valid'])

    def test_artifact_tampering_fails_integrity_and_sources_never_enter_public_snapshot(self):
        approved = self.approved()
        metadata = approved['artifacts']['resume']
        path = self.service.root / (metadata['sha256']+'.pdf')
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        path.write_bytes(b'%PDF-tampered')
        with self.assertRaises(ValueError):
            self.service.file(approved['id'], 'resume', True)
        self.assertNotIn('candidate@example.invalid', json.dumps(self.store.snapshot(self.profile)))

    def test_original_pdf_is_immutable_and_imported_facts_remain_unconfirmed(self):
        (self.base / 'resumes').mkdir()
        original = render_document(dict(name='Synthetic Candidate', contact=[], sections=[dict(heading='Projects', entries=[dict(heading='Local RAG project', subtitle='', bullets=['Built Python APIs with retrieval.'])])]), 'resume')
        path = self.base / 'resumes/resume.pdf'
        path.write_bytes(original)
        inventory = self.service.import_original(0)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), hashlib.sha256(original).hexdigest())
        self.assertTrue(inventory['sources'])
        self.assertTrue(all(not fact['confirmed'] for fact in inventory['facts']))
        self.assertTrue(any(fact['source']['kind']=='original_resume' for fact in inventory['facts']))

    def test_changed_original_source_invalidates_approved_documents(self):
        inventory = self.service.seed(0)
        (self.base/'resumes').mkdir()
        content = render_document(dict(name='Synthetic Candidate', contact=[], sections=[dict(heading='Projects',entries=[dict(heading='RAG project',subtitle='',bullets=['Built a Python RAG application.'])])]),'resume')
        original = self.base/'resumes/resume.pdf'
        original.write_bytes(content)
        inventory = self.service.import_original(inventory['revision'])
        inventory = self.service.confirm(inventory['revision'],[fact['id'] for fact in inventory['facts']])
        draft = self.service.create(self.job['id'],inventory['revision'])
        self.service.approve(draft['id'],1,True)
        original.write_bytes(content+b'\n% source revised')
        with self.assertRaises(ValueError):
            self.service.receipt(draft['id'])
        imported = self.service.import_original(inventory['revision'])
        superseded = [fact for fact in imported['facts'] if fact.get('superseded')]
        self.assertTrue(superseded)
        self.assertTrue(all(not fact['confirmed'] for fact in superseded))
        with self.assertRaises(ValueError):
            self.service.confirm(imported['revision'],[fact['id'] for fact in imported['facts']])

    def test_stale_revision_and_changed_profile_require_review(self):
        inventory = self.confirmed()
        with self.assertRaises(ValueError):
            self.service.confirm(0, [])
        self.profile['skills_and_experience']['full_time_months']=7
        with self.assertRaises(ValueError):
            self.service.create(self.job['id'], inventory['revision'])
        updated = self.service.seed(inventory['revision'])
        changed = next(fact for fact in updated['facts'] if fact['id']==hashlib.sha256(b'experience.months').hexdigest()[:24])
        self.assertFalse(changed['confirmed'])
        self.assertEqual(updated['profile_hash'], profile_digest(self.profile))

    def test_excluded_or_missing_jobs_cannot_be_tailored(self):
        inventory = self.confirmed()
        with self.assertRaises(ValueError):
            self.service.create('missing', inventory['revision'])
        self.store.save_source(SOURCE, [job(location='Hyderabad, India')], self.profile)
        with self.assertRaises(ValueError):
            self.service.create(self.job['id'], inventory['revision'])

    def test_edit_retains_provenance_resets_confirmation_and_stales_approval(self):
        approved = self.approved()
        inventory = self.service.inventory()
        fact = next(fact for fact in inventory['facts'] if fact['kind'] == 'project')
        source = dict(fact['source'])
        updated = self.service.edit_fact(inventory['revision'], fact['id'], 'project', 'Corrected project', 'Built a local Python prototype; no deployment is claimed.')
        corrected = next(item for item in updated['facts'] if item['id'] == fact['id'])
        self.assertFalse(corrected['confirmed'])
        self.assertTrue(corrected['edited'])
        self.assertEqual(corrected['source'], source)
        self.assertTrue(all(item['confirmed'] for item in updated['facts'] if item['id'] != fact['id']))
        with self.assertRaises(ValueError):
            self.service.edit_fact(inventory['revision'], fact['id'], 'project', 'Stale edit', 'Different statement.')
        with self.assertRaises(ValueError):
            self.service.receipt(approved['id'])

    def test_profile_corrections_survive_unchanged_reimport_but_source_change_resets(self):
        inventory = self.confirmed()
        fact = next(fact for fact in inventory['facts'] if fact['source'].get('key') == 'education')
        corrected = self.service.edit_fact(inventory['revision'], fact['id'], 'education', 'Education corrected', 'BTech in ECE, 2025; synthetic corrected detail.')
        seeded = self.service.seed(corrected['revision'])
        updated = next(item for item in seeded['facts'] if item['id'] == fact['id'])
        self.assertEqual(updated['text'], 'BTech in ECE, 2025; synthetic corrected detail.')
        self.assertFalse(updated['confirmed'])
        self.profile['education']['graduation_year'] = 2026
        seeded = self.service.seed(seeded['revision'])
        updated = next(item for item in seeded['facts'] if item['id'] == fact['id'])
        self.assertIn('2026', updated['text'])
        self.assertFalse(updated['confirmed'])
        self.assertNotIn('edited', updated)

    def test_edit_validation_and_no_identity_category_reclassification(self):
        inventory = self.service.seed(0)
        name = next(fact for fact in inventory['facts'] if fact['kind'] == 'name')
        for identifier, kind, label, value in [('unknown', 'project', 'Title', 'Text'),
                                                (name['id'], 'project', 'Title', 'Text'),
                                                (name['id'], 'name', '', 'Text'),
                                                (name['id'], 'name', 'Title', 'x'*2001)]:
            with self.assertRaises(ValueError):
                self.service.edit_fact(inventory['revision'], identifier, kind, label, value)
        self.assertEqual(self.service.inventory()['revision'], inventory['revision'])

    def test_explicit_requirement_matrix_and_qualified_evidence(self):
        sections = [dict(heading='Required skills', kind='role', text='Python and SQL.'),
                    dict(heading='Preferred qualifications', kind='preferred', text='Docker. Kubernetes.'),
                    dict(heading='Responsibilities', kind='role', text='Work with FastAPI. AWS is optional.'),
                    dict(heading='About us', kind='company', text='Our clients use Java.')]
        facts = [dict(id='python', kind='skill', text='Basic Python exposure'),
                 dict(id='negative', kind='project', text='No SQL experience.'),
                 dict(id='docker', kind='project', text='Built a Docker container.'),
                 dict(id='note', kind='note', text='The job asks for Kubernetes.')]
        matrix = {item['skill']: item for item in skill_alignment(sections, facts, ['Python','SQL','Docker','Kubernetes','FastAPI','AWS','Java','python'])}
        self.assertEqual(matrix['Python']['requirement'], 'required')
        self.assertEqual(matrix['Python']['status'], 'partial')
        self.assertEqual(matrix['SQL']['status'], 'missing')
        self.assertEqual(matrix['Docker']['requirement'], 'preferred')
        self.assertEqual(matrix['Docker']['status'], 'supported')
        self.assertEqual(matrix['Kubernetes']['status'], 'missing')
        self.assertEqual(matrix['FastAPI']['requirement'], 'mentioned')
        self.assertEqual(matrix['AWS']['requirement'], 'preferred')
        self.assertNotIn('Java', matrix)
        self.assertEqual(len(matrix), 6)

    def test_cover_letter_uses_supplied_facts_without_label_dump_or_marketing(self):
        draft = self.prepare()
        content, _ = self.service.file(draft['id'], 'cover_letter')
        letter = ' '.join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)
        self.assertIn('I built a Python RAG prototype', letter)
        self.assertNotIn('RAG prototype:', letter)
        for unsupported in ('passionate', 'expert', 'perfect fit', 'proven track record', 'production deployment'):
            self.assertNotIn(unsupported, letter.lower())
        self.assertEqual(len(PdfReader(io.BytesIO(content)).pages), 1)
        self.assertEqual(letter_statement(dict(text='Basic Python exposure', kind='skill', source={})), 'Basic Python exposure.')

    def test_history_warning_and_omissions_are_visible_without_shortening(self):
        inventory = self.confirmed()
        for index in range(7):
            inventory = self.service.add_fact(inventory['revision'], 'project', 'Fixture '+str(index), 'Built a synthetic tool number '+str(index)+'.')
        inventory = self.service.confirm(inventory['revision'], [fact['id'] for fact in inventory['facts']])
        draft = self.service.create(self.job['id'], inventory['revision'])
        self.assertTrue(any('Work history is incomplete' in warning for warning in draft['warnings']))
        self.assertTrue(any('confirmed facts were omitted' in warning for warning in draft['warnings']))
        self.assertEqual(set(draft['omitted_fact_ids']), {fact['id'] for fact in draft['omitted_facts']})
        originals = {fact['id']: fact for fact in inventory['facts']}
        for fact in draft['omitted_facts']:
            self.assertEqual(fact['text'], originals[fact['id']]['text'])

    def test_original_section_continues_across_pages_and_edits_keep_original_bytes(self):
        from reportlab.pdfgen.canvas import Canvas
        buffer = io.BytesIO()
        canvas = Canvas(buffer)
        canvas.drawString(40, 800, 'Projects')
        canvas.drawString(40, 780, 'Built a Python prototype.')
        canvas.showPage()
        canvas.drawString(40, 800, 'Added SQL storage to the same prototype.')
        canvas.save()
        (self.base/'resumes').mkdir()
        original = self.base/'resumes/resume.pdf'
        original.write_bytes(buffer.getvalue())
        inventory = self.service.import_original(0)
        continuation = next(fact for fact in inventory['facts'] if fact['source']['page'] == 2)
        self.assertEqual(continuation['kind'], 'project')
        updated = self.service.edit_fact(inventory['revision'], continuation['id'], 'project', 'Storage', 'Added SQLite storage to the prototype.')
        corrected = next(fact for fact in updated['facts'] if fact['id'] == continuation['id'])
        self.assertEqual(corrected['source']['excerpt'], continuation['text'])
        self.assertEqual(original.read_bytes(), buffer.getvalue())
        self.assertEqual((self.service.root/(continuation['source']['id']+'.original.pdf')).read_bytes(), buffer.getvalue())
