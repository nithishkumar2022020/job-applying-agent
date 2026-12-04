import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.extension_documents import extension_documents_router
from api.documents import document_router
from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from engine.profile_sync import ProfileSync
from test_discovery import PROFILE,SOURCE,job


class ExtensionDocumentTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.base=Path(self.temporary.name)
        self.store=DiscoveryStore(self.base/'fixture.db');self.profile=json.loads(json.dumps(PROFILE))
        self.profile['personal']=dict(full_name='Synthetic Candidate',email='candidate@example.invalid')
        self.profile['skills_and_experience']['full_time_months']=6
        self.store.save_source(SOURCE,[job(description='Build Python and RAG applications with FastAPI. Full time, hybrid. 0-1 years experience. Related engineering degree.')],self.profile)
        self.job=self.store.snapshot(self.profile)['jobs'][0];self.documents=ApplicationDocuments(self.base,self.store,lambda:self.profile)
        inventory=self.documents.seed(0);inventory=self.documents.confirm(inventory['revision'],[fact['id'] for fact in inventory['facts']])
        draft=self.documents.create(self.job['id'],inventory['revision']);self.draft=self.documents.approve(draft['id'],draft['revision'],True)
        self.form_url='https://application.example.invalid/apply/fixture'

    def tearDown(self):self.temporary.cleanup()

    def test_direct_matching_and_cross_url_binding_are_distinct(self):
        direct=self.documents.for_application(self.draft['job']['url'])['documents'][0]
        self.assertFalse(direct['needs_binding']);self.assertIsNotNone(direct['receipt'])
        cross=self.documents.for_application(self.form_url)['documents'][0]
        self.assertTrue(cross['needs_binding']);self.assertIsNone(cross['receipt'])
        with self.assertRaises(ValueError):self.documents.bind_application(self.draft['id'],self.form_url,False)
        receipt=self.documents.bind_application(self.draft['id'],self.form_url,True)['receipt']
        self.assertNotEqual(receipt['approval_id'],self.draft['approval_id'])
        self.assertEqual(receipt['job_url'],self.form_url)
        cached=self.documents.for_application(self.form_url)['documents'][0]
        self.assertFalse(cached['needs_binding']);self.assertEqual(cached['binding'],'candidate_confirmed')
        self.assertEqual(cached['receipt']['approval_id'],receipt['approval_id'])
        content,metadata=self.documents.approved_download(receipt['approval_id'],self.form_url,'resume')
        self.assertTrue(content.startswith(b'%PDF-'));self.assertEqual(metadata['sha256'],receipt['files']['resume']['sha256'])
        check=self.documents.approval_check(receipt['approval_id'],'resume',self.form_url,metadata['sha256'],metadata['filename'])
        self.assertTrue(check['valid'])
        self.assertFalse(self.documents.approval_check(receipt['approval_id'],'resume',self.form_url+'/other',metadata['sha256'],metadata['filename'])['valid'])

    def test_original_approval_never_grants_arbitrary_form_access(self):
        with self.assertRaises(ValueError):self.documents.approved_download(self.draft['approval_id'],self.form_url,'resume')
        self.assertFalse(self.documents.approval_check(self.draft['approval_id'],'resume',self.form_url,'0'*64,'resume.pdf')['valid'])

    def test_bound_receipts_and_checks_keep_immutable_source_role_identity(self):
        original=self.documents.receipt(self.draft['id'])
        binding=self.documents.bind_application(self.draft['id'],self.form_url,True)
        receipt=binding['receipt']
        self.assertEqual(binding['source_url'],self.draft['job']['url'])
        self.assertEqual(receipt['job_url'],self.form_url)
        self.assertEqual(receipt['files'],original['files'])
        self.assertEqual(receipt['schema_version'],1)
        for key in ('company','title'):
            self.assertEqual(receipt[key],self.draft['job'][key])
            self.assertEqual(binding[key],self.draft['job'][key])
        receipt.update(company='Spoofed Company',title='Spoofed Role')
        for variant,metadata in receipt['files'].items():
            checked=self.documents.approval_check(receipt['approval_id'],variant,self.form_url,metadata['sha256'],metadata['filename'])
            self.assertTrue(checked['valid'])
            self.assertEqual(checked['job_url'],self.form_url)
            self.assertEqual(checked['company'],self.draft['job']['company'])
            self.assertEqual(checked['title'],self.draft['job']['title'])
        cached=self.documents.for_application(self.form_url)['documents'][0]
        self.assertEqual(cached['receipt']['company'],self.draft['job']['company'])
        self.assertEqual(cached['receipt']['title'],self.draft['job']['title'])
        self.assertEqual(self.documents.receipt(self.draft['id']),original)
        self.assertEqual(self.documents.get(self.draft['id'])['job'],self.draft['job'])

    def test_api_checks_derive_identity_and_reject_client_identity_overrides(self):
        app=FastAPI();app.include_router(document_router(self.documents))
        with TestClient(app) as client:
            receipt=client.get('/api/documents/drafts/'+self.draft['id']+'/receipt').json()
            self.assertEqual(receipt['title'],self.draft['job']['title'])
            for approval in (receipt,self.documents.bind_application(self.draft['id'],self.form_url,True)['receipt']):
                metadata=approval['files']['resume']
                values=dict(approval_id=approval['approval_id'],variant='resume',job_url=approval['job_url'],sha256=metadata['sha256'],filename=metadata['filename'])
                response=client.post('/api/documents/approval-check',json=values)
                self.assertEqual(response.status_code,200,response.text)
                self.assertTrue(response.json()['valid'])
                self.assertEqual(response.json()['company'],self.draft['job']['company'])
                self.assertEqual(response.json()['title'],self.draft['job']['title'])
                spoof=client.post('/api/documents/approval-check',json=dict(values,company='Spoofed Company',title='Spoofed Role'))
                self.assertEqual(spoof.status_code,422)
                self.assertEqual(self.documents.get(self.draft['id'])['job'],self.draft['job'])

    def test_multiple_roles_bound_to_one_career_url_retain_distinct_source_identity(self):
        source=dict(SOURCE,name='Second fixture feed')
        self.store.save_source(source,[job(source=source['name'],external_id='456',title='Junior Python Engineer',apply_url='https://example.invalid/jobs/456',description='Build Python applications. Full time, hybrid. 0-1 years experience. Related engineering degree.')],self.profile)
        second_job=next(item for item in self.store.snapshot(self.profile)['jobs'] if item['apply_url']=='https://example.invalid/jobs/456')
        second=self.documents.create(second_job['id'],self.documents.inventory()['revision'])
        second=self.documents.approve(second['id'],second['revision'],True)
        receipts=[]
        for draft in (self.draft,second):
            receipt=self.documents.bind_application(draft['id'],self.form_url,True)['receipt'];receipts.append(receipt)
            metadata=receipt['files']['resume']
            checked=self.documents.approval_check(receipt['approval_id'],'resume',self.form_url,metadata['sha256'],metadata['filename'])
            self.assertTrue(checked['valid'])
            self.assertEqual(checked['title'],draft['job']['title'])
            self.assertEqual(checked['company'],draft['job']['company'])
            self.assertEqual(receipt['title'],draft['job']['title'])
        self.assertEqual(receipts[0]['job_url'],receipts[1]['job_url'])
        self.assertNotEqual(receipts[0]['title'],receipts[1]['title'])
        self.assertNotEqual(receipts[0]['approval_id'],receipts[1]['approval_id'])

    def test_history_seeding_preserves_separate_internship_and_requires_fact_review(self):
        self.profile['application_history']=dict(employment=[dict(id='internship',company='Fixture Research',title='Intern',employment_type='internship',confirmed=True,start_month='2024-01',end_month='2024-07'),dict(id='unconfirmed',company='Unconfirmed',title='Engineer',confirmed=False)],education=[dict(id='college',institution='Fixture School',degree='B.Tech',confirmed=True)])
        inventory=self.documents.seed(self.documents.inventory()['revision'])
        history=[fact for fact in inventory['facts'] if fact['source'].get('key','').startswith('history.')]
        self.assertEqual(len(history),2)
        self.assertEqual(history[0]['kind'],'internship')
        self.assertTrue(all(not fact['confirmed'] for fact in history))
        self.assertTrue(any(fact['text']=='6 months of full-time experience' for fact in inventory['facts']))

    def test_revocation_expiry_source_changes_and_integrity_are_enforced(self):
        receipt=self.documents.bind_application(self.draft['id'],self.form_url,True)['receipt']
        with patch('engine.application_documents.time.time',return_value=10**12):
            with self.assertRaises(ValueError):self.documents.approved_download(receipt['approval_id'],self.form_url,'resume')
        self.profile['application_history']=dict(employment=[])
        with self.assertRaises(ValueError):self.documents.approved_download(receipt['approval_id'],self.form_url,'resume')
        self.profile.pop('application_history')
        self.documents.revoke(self.draft['id'])
        with self.assertRaises(ValueError):self.documents.approved_download(receipt['approval_id'],self.form_url,'resume')

    def test_sensitive_urls_unapproved_documents_and_unknown_variants_rejected(self):
        with self.assertRaises(ValueError):self.documents.bind_application(self.draft['id'],self.form_url+'?token=private',True)
        with self.assertRaises(ValueError):self.documents.approved_download(self.draft['approval_id'],self.draft['job']['url'],'source_resume')
        self.documents.revoke(self.draft['id'])
        self.assertEqual(self.documents.for_application(self.draft['job']['url'])['documents'],[])

    def test_tampered_pdf_and_closed_job_cannot_be_streamed(self):
        receipt=self.documents.bind_application(self.draft['id'],self.form_url,True)['receipt']
        path=self.documents.root/(receipt['files']['resume']['sha256']+'.pdf')
        original=path.read_bytes();path.write_bytes(original+b'tampered')
        with self.assertRaises(ValueError):self.documents.approved_download(receipt['approval_id'],self.form_url,'resume')
        path.write_bytes(original)
        with self.store.connect() as connection:
            row=connection.execute('SELECT id,data FROM jobs LIMIT 1').fetchone();data=json.loads(row[1]);data['active']=False
            connection.execute('UPDATE jobs SET data=? WHERE id=?',(json.dumps(data),row[0]))
        with self.assertRaises(ValueError):self.documents.approved_download(receipt['approval_id'],self.form_url,'resume')

    def test_live_middleware_pairing_and_pdf_cors(self):
        import api.server as server
        pairing=ProfileSync(self.store);origin='chrome-extension://'+'a'*32;token=pairing.pair(origin,pairing.challenge()['code'])['token']
        with patch.object(server,'discovery',self.store),patch.object(server,'load_profile',return_value=self.profile):
            with TestClient(server.app) as client:
                headers={'Origin':origin,'Authorization':'Bearer '+token}
                self.assertEqual(client.post('/api/extension-documents/catalogue',headers={'Origin':origin},json=dict(form_url=self.form_url)).status_code,403)
                bound=client.post('/api/extension-documents/bind',headers=headers,json=dict(form_url=self.form_url,draft_id=self.draft['id'],approved=True))
                self.assertEqual(bound.status_code,200,bound.text)
                response=client.post('/api/extension-documents/file',headers=headers,json=dict(form_url=self.form_url,approval_id=bound.json()['receipt']['approval_id'],variant='resume'))
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.headers['Access-Control-Allow-Origin'],origin)
                self.assertEqual(response.headers['Cache-Control'],'no-store')
                self.assertTrue(response.content.startswith(b'%PDF-'))

    def test_private_api_requires_pairing_and_returns_exact_pdf_bytes(self):
        app=FastAPI();pairing=ProfileSync(self.store);origin='chrome-extension://'+'a'*32
        token=pairing.pair(origin,pairing.challenge()['code'])['token']
        app.include_router(extension_documents_router(lambda:self.documents,lambda:pairing))
        with TestClient(app) as client:
            self.assertEqual(client.post('/api/extension-documents/catalogue',json=dict(form_url=self.form_url)).status_code,403)
            headers={'Origin':origin,'Authorization':'Bearer '+token}
            bound=client.post('/api/extension-documents/bind',headers=headers,json=dict(draft_id=self.draft['id'],form_url=self.form_url,approved=True))
            self.assertEqual(bound.status_code,200,bound.text)
            receipt=bound.json()['receipt']
            response=client.post('/api/extension-documents/file',headers=headers,json=dict(approval_id=receipt['approval_id'],form_url=self.form_url,variant='resume'))
            self.assertEqual(response.status_code,200,response.text[:100])
            self.assertEqual(response.headers['Content-Type'],'application/pdf')
            self.assertEqual(response.headers['Cache-Control'],'no-store')
            self.assertEqual(response.content,self.documents.file(self.draft['id'],'resume',approved=True)[0])
