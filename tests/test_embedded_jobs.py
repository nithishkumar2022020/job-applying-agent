import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.embedded_jobs import embedded_items, fetch_embedded_jobs
from engine.discovery import DiscoveryStore
from test_discovery import PROFILE


class EmbeddedJobsTests(unittest.TestCase):
    def setUp(self):
        self.url='https://www.fixture.invalid/careers/jobs'
        self.source=dict(name='Fixture native page',company='Fixture',kind='official_embedded_jobs',target=self.url,
                         allowed_hosts=['www.fixture.invalid'],list_variable='greenhouse_list',detail_limit=0,category='product')
        self.items=[dict(job_id='123',title='Graduate AI Engineer',hiring_type='Full Time',remote_position='No',location='Noida, India',country='India',excerpt='Unverified 50 LPA. Python expert. 10 years.'),
                    dict(job_id='456',title='AI Engineer',hiring_type='Full Time',remote_position='Yes',location='London',country='United Kingdom')]

    def html(self):
        return '<script>const greenhouse_list = '+json.dumps(self.items)+';</script><a href="/careers/jobs/123">Job</a><a href="/careers/jobs/456">Other job</a>'

    def test_native_india_metadata_without_snippet_evidence_or_office_guessing(self):
        with patch('engine.embedded_jobs.read_structured_page',return_value=(self.html(),self.url)):
            result=fetch_embedded_jobs(self.source)
        self.assertEqual(len(result.jobs),1)
        job=result.jobs[0]
        self.assertEqual(job.employment_type,'Full Time')
        self.assertEqual(job.work_mode,'')
        self.assertEqual(job.description,'')
        self.assertEqual(job.details_status,'deferred')
        self.assertFalse(result.listings_complete)
        self.assertEqual(result.coverage_scope,'embedded_page')
        self.assertEqual(job.apply_url,'https://www.fixture.invalid/careers/jobs/123')

    def test_explicit_remote_and_nonfulltime_native_fields_survive(self):
        self.items[0].update(remote_position='Yes',hiring_type='Contract')
        with patch('engine.embedded_jobs.read_structured_page',return_value=(self.html(),self.url)):
            job=fetch_embedded_jobs(self.source).jobs[0]
        self.assertEqual(job.work_mode,'remote')
        self.assertEqual(job.employment_type,'Contract')

    def test_no_eval_multiple_catalogues_missing_application_links_fail_honestly(self):
        for html in ['const greenhouse_list = fetch("/jobs");',self.html()+self.html(),'<p>No jobs</p>']:
            with self.assertRaises(ValueError):embedded_items(html,'greenhouse_list')
        with self.assertRaises(ValueError):embedded_items(self.html(),'x);alert(1)')
        with patch('engine.embedded_jobs.read_structured_page',return_value=(self.html().replace('/careers/jobs/123','/unreviewed/123'),self.url)):
            result=fetch_embedded_jobs(self.source)
        self.assertFalse(result.jobs)
        self.assertTrue(result.errors)

    def test_partial_page_cannot_retire_cached_requisitions(self):
        with tempfile.TemporaryDirectory() as directory:
            store=DiscoveryStore(Path(directory)/'test.db')
            with patch('engine.embedded_jobs.read_structured_page',return_value=(self.html(),self.url)):
                first=fetch_embedded_jobs(self.source)
            store.save_source(self.source,first,PROFILE)
            self.items=[]
            with patch('engine.embedded_jobs.read_structured_page',return_value=(self.html(),self.url)):
                second=fetch_embedded_jobs(self.source)
            store.save_source(self.source,second,PROFILE)
            self.assertEqual(store.snapshot(PROFILE)['counts']['found'],1)

    def test_detail_error_keeps_verified_native_metadata(self):
        self.source['detail_limit']=1
        with patch('engine.embedded_jobs.read_structured_page',side_effect=[(self.html(),self.url),ValueError('robots restriction')]):
            result=fetch_embedded_jobs(self.source)
        self.assertEqual(len(result.jobs),1)
        self.assertEqual(result.deferred_count,1)
        self.assertTrue(result.errors)
