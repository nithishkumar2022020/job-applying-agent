import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.extension_documents import extension_documents_router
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
