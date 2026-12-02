import json
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.upstream_catalogue import upstream_router
from engine.discovery import DiscoveryStore
from engine.upstream_catalogue import UpstreamCatalogue, fetch_upstream_provider
from engine.upstream_source import BASE, source_root
from engine.company_feeds import Job, SourceResult
from engine.job_identity import job_identity


class UpstreamCatalogueTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory()
        self.store=DiscoveryStore(Path(self.temporary.name)/'fixture.db')
        self.catalogue=UpstreamCatalogue(self.store)

    def tearDown(self):
        self.temporary.cleanup()

    def seed(self,company='Accenture'):
        with self.store.connect() as connection:
            connection.execute('INSERT INTO upstream_candidates VALUES (?,?,?,?,?,?,?,?,?)',('fixture',company,'greenhouse','curated',json.dumps(dict(api='https://boards-api.greenhouse.io/v1/boards/fixture/jobs')),json.dumps([dict(commit='fixture')]),1,'unverified',None))

    def test_archive_import_retains_all_original_provenance_without_activation(self):
        result=self.catalogue.import_catalogue()
        self.assertEqual(sum(result['input_counts'].values()),62908)
        self.assertGreater(result['source_candidates'],58000)
        self.assertNotIn('active',result['states'])
        row=self.catalogue.listing()[0]
        self.assertTrue(all(item['licence']=='AGPL-3.0' and len(item['commit'])==40 for item in row['provenance']))
        self.assertEqual(self.catalogue.import_catalogue(),result)
        self.assertTrue((source_root()/'seeder/LICENSE').is_file())

    def test_existing_employer_category_preserves_salary_exception(self):
        self.seed()
        source=self.catalogue.source('fixture')
        self.assertEqual(source['category'],'mnc')
        self.assertFalse(source['enabled'])
        self.assertEqual(source['activation_status'],'unverified')
        self.assertIn('boards-api.greenhouse.io',source['allowed_hosts'])
        self.assertEqual(source['provenance']['licence'],'AGPL-3.0')

    def test_india_only_metadata_unknowns_partial_and_distinct_requisitions(self):
        self.seed()
        jobs=[dict(id=str(index),title='AI Engineer',location=location,url=url) for index,(location,url) in enumerate([
            ('Noida, India','https://example.invalid/jobs/1'),('Noida, India','https://example.invalid/jobs/2'),
            ('London, UK','https://example.invalid/jobs/3'),('India','https://user:secret@example.invalid/jobs/4')])]
        payload=dict(jobs=jobs,coverage=dict(complete=False,raw_count=100,errors=['budget']))
        with patch('engine.upstream_catalogue.subprocess.run',return_value=CompletedProcess([],0,json.dumps(payload),'')):
            result=fetch_upstream_provider(self.catalogue.source('fixture'))
        self.assertEqual(len(result.jobs),2)
        self.assertEqual(result.deferred_count,2)
        self.assertEqual(result.discovered_count,100)
        self.assertFalse(result.listings_complete)
        self.assertTrue(all(not job.work_mode and not job.employment_type and not job.posted_at for job in result.jobs))

    def test_timeouts_and_invalid_envelopes_are_not_empty_successes(self):
        self.seed()
        with patch('engine.upstream_catalogue.subprocess.run',return_value=CompletedProcess([],0,'not-json','')):
            with self.assertRaisesRegex(ValueError,'valid source envelope'):fetch_upstream_provider(self.catalogue.source('fixture'))

    def test_partial_upstream_scan_does_not_close_cached_records(self):
        self.seed();source=self.catalogue.source('fixture')
        job=Job(source=source['name'],source_kind='career_agent_provider',external_id='123',title='Graduate Python Engineer',company='Accenture',location='Noida, India',description='Python. Full-time. On-site. 0-1 years experience.',apply_url='https://boards.greenhouse.io/fixture/jobs/123')
        self.store.save_source(source,SourceResult([job],coverage_scope='upstream_india'),{})
        self.store.save_source(source,SourceResult([],listings_complete=False,coverage_scope='upstream_india',errors=['access restriction']),{})
        self.assertTrue(self.store._records()[0]['active'])
        self.assertEqual(job_identity(dict(source_kind='career_agent_provider',company='Accenture',external_id='url',apply_url=job.apply_url)),job_identity(dict(source_kind='greenhouse',company='Accenture',external_id='123',apply_url=job.apply_url)))

    def test_structured_sections_preserve_boilerplate_boundaries(self):
        self.seed()
        payload=dict(jobs=[dict(title='Graduate Engineer',location='Noida, India',url='https://example.invalid/123',description='<h2>About us</h2><p>We build GenAI products.</p><h2>Responsibilities</h2><p>Write Python tests.</p>')],coverage=dict(complete=True))
        with patch('engine.upstream_catalogue.subprocess.run',return_value=CompletedProcess([],0,json.dumps(payload),'')):
            result=fetch_upstream_provider(self.catalogue.source('fixture'))
        self.assertTrue(any(section['kind']=='company' and 'GenAI' in section['text'] for section in result.jobs[0].description_sections))
        self.assertTrue(any(section['kind']=='role' and 'Python' in section['text'] for section in result.jobs[0].description_sections))

    def test_api_requires_local_origin_and_successful_probe_before_activation(self):
        self.seed()
        app=FastAPI();app.include_router(upstream_router(BASE,self.store))
        with TestClient(app) as client:
            for headers in ({},{'Origin':'https://evil.invalid'},{'Origin':'http://testserver','X-RoleAtlas-Extension':'fixture'}):
                self.assertEqual(client.post('/api/source-catalogue/probe/fixture',headers=headers).status_code,403)
            response=client.post('/api/source-catalogue/activate/fixture',headers={'Origin':'http://testserver'},json={'approved':True,'ownership_confirmed':True})
            self.assertEqual(response.status_code,409)
            self.assertEqual(client.post('/api/source-catalogue/probe/absent',headers={'Origin':'http://testserver'}).status_code,404)
