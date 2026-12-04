import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.documents import document_router
from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from test_discovery import PROFILE, SOURCE, job


class DocumentApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.store=DiscoveryStore(self.base/'jobs.db')
        self.profile={**PROFILE, 'personal': {'full_name':'Synthetic Candidate','email':'private@example.invalid'}}
        self.store.save_source(SOURCE,[job(description='Develop Python and RAG applications. Full time, related engineering degree. 0 years experience. Work mode: hybrid.')],self.profile)
        self.job=self.store.snapshot(self.profile)['jobs'][0]
        self.service=ApplicationDocuments(self.base,self.store,lambda:self.profile)
        app=FastAPI()
        app.include_router(document_router(self.service))
        self.client=TestClient(app)

    def test_review_pdf_approval_download_and_backend_attachment_check(self):
        root='/api/documents'
        inventory=self.client.post(root+'/inventory/seed',json={'revision':0}).json()
        self.assertEqual(self.client.post(root+'/drafts',json={'job_id':self.job['id'],'revision':inventory['revision']}).status_code,409)
        selected=[fact['id'] for fact in inventory['facts']]
        self.assertEqual(self.client.post(root+'/inventory/confirm',json={'revision':inventory['revision'],'confirmed_ids':selected,'truth_confirmed':False}).status_code,409)
        inventory=self.client.post(root+'/inventory/confirm',json={'revision':inventory['revision'],'confirmed_ids':selected,'truth_confirmed':True}).json()
        response=self.client.post(root+'/drafts',json={'job_id':self.job['id'],'revision':inventory['revision']})
        self.assertEqual(response.status_code,200,response.text)
        draft=response.json();prefix=root+'/drafts/'+draft['id']
        preview=self.client.get(prefix+'/resume.pdf')
        self.assertEqual(preview.headers['content-type'],'application/pdf')
        self.assertEqual(preview.headers['cache-control'],'no-store')
        self.assertTrue(preview.content.startswith(b'%PDF-'))
        self.assertEqual(self.client.get(prefix+'/resume.pdf?download=true').status_code,409)
        self.assertEqual(self.client.post(prefix+'/approve',json={'revision':1,'reviewed':False}).status_code,409)
        self.assertEqual(self.client.post(prefix+'/approve',json={'revision':1,'reviewed':True}).status_code,200)
        receipt=self.client.get(prefix+'/receipt').json()
        for variant in ('resume','cover_letter'):
            response=self.client.get(prefix+'/'+variant+'.pdf?download=true')
            self.assertEqual(response.status_code,200)
            self.assertEqual(hashlib.sha256(response.content).hexdigest(),receipt['files'][variant]['sha256'])
            metadata=receipt['files'][variant]
            checked=self.client.post(root+'/approval-check',json=dict(approval_id=receipt['approval_id'],variant=variant,job_url=receipt['job_url'],sha256=metadata['sha256'],filename=metadata['filename'])).json()
            self.assertTrue(checked['valid'])
        self.assertNotIn('private@example.invalid',json.dumps(receipt))

    def test_strict_schemas_revisions_and_no_arbitrary_file_paths(self):
        root='/api/documents'
        for path,payload in [('/inventory/seed',{'revision':True}),('/inventory/seed',{'revision':0,'api_key':'not-accepted'}),
                             ('/inventory/import-original',{'revision':0,'path':'/etc/passwd'}),
                             ('/approval-check',{'pdf':'not-accepted'}),('/drafts',{'job_id':[],'revision':0})]:
            self.assertEqual(self.client.post(root+path,json=payload).status_code,422)
        self.assertEqual(self.client.get(root+'/drafts/unknown/resume.pdf').status_code,409)
        self.assertEqual(self.client.post(root+'/inventory/facts',json={'revision':0,'kind':'project','label':'Source','text':'x'*2001}).status_code,409)

    def test_source_aware_edit_is_revision_bound_and_cannot_change_source(self):
        root='/api/documents'
        inventory=self.client.post(root+'/inventory/seed',json={'revision':0}).json()
        fact=inventory['facts'][0]
        prefix=root+'/inventory/facts/'+fact['id']+'/edit'
        payload=dict(revision=inventory['revision'],kind=fact['kind'],label=fact['label'],text='Synthetic Corrected Candidate')
        self.assertEqual(self.client.post(prefix,json={**payload,'source':{'kind':'profile'}}).status_code,422)
        self.assertEqual(self.client.post(prefix,json={**payload,'revision':True}).status_code,422)
        response=self.client.post(prefix,json=payload)
        self.assertEqual(response.status_code,200,response.text)
        updated=next(item for item in response.json()['facts'] if item['id']==fact['id'])
        self.assertEqual(updated['source'],fact['source'])
        self.assertFalse(updated['confirmed'])
        self.assertEqual(self.client.post(prefix,json=payload).status_code,409)

    def test_receipt_and_approval_check_add_trusted_role_metadata(self):
        inventory=self.service.seed(0)
        inventory=self.service.confirm(inventory['revision'],[fact['id'] for fact in inventory['facts']])
        draft=self.service.create(self.job['id'],inventory['revision'])
        approved=self.service.approve(draft['id'],1,True)
        receipt=self.client.get('/api/documents/drafts/'+draft['id']+'/receipt').json()
        self.assertEqual(set(receipt),{'schema_version','approval_id','job_url','files','company','title'})
        self.assertEqual(receipt['company'],self.job['company'])
        self.assertEqual(receipt['title'],self.job['title'])
        metadata=receipt['files']['resume']
        values=dict(approval_id=approved['approval_id'],variant='resume',job_url=receipt['job_url'],sha256=metadata['sha256'],filename=metadata['filename'])
        response=self.client.post('/api/documents/approval-check',json=values).json()
        self.assertEqual(set(response),{'valid',*values,'company','title'})
        self.assertEqual(response['company'],receipt['company'])
        self.assertEqual(response['title'],receipt['title'])
        self.service.revoke(draft['id'])
        response=self.client.post('/api/documents/approval-check',json=values).json()
        self.assertEqual(set(response),{'valid','message'})
        self.assertFalse(response['valid'])
