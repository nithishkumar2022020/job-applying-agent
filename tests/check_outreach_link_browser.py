"""Actual static RoleAtlas quick-view handoff; no employer or mail requests."""
import argparse
import functools
import json
import shutil
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import unquote

from playwright.sync_api import sync_playwright

from seed_workspace import fixture_store


BASE=Path(__file__).resolve().parent.parent


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*arguments):pass


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');parser.add_argument('--check-local-cold-preview',action='store_true');args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory);web=root/'web';shutil.copytree(BASE/'web',web)
        store,profile=fixture_store(root/'fixture.db');snapshot=store.snapshot(profile)
        for job in snapshot['jobs']:job['apply_url']=job['apply_url'].replace('example.invalid','careers.example.com')
        (web/'data/jobs.json').write_text(json.dumps(snapshot))
        (web/'data/employers.json').write_text(json.dumps(dict(employers=[],counts={})))
        server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(QuietHandler,directory=str(web)))
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as runtime:
                browser=runtime.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
                context=browser.new_context();page=context.new_page();errors=[];external=[];writes=[];origin=f'http://127.0.0.1:{server.server_port}'
                page.on('pageerror',lambda error:errors.append(str(error)))
                def route(request):
                    if request.request.url.startswith(origin+'/'):request.continue_()
                    elif args.check_local_cold_preview and request.request.url.startswith('http://127.0.0.1:8021/'):
                        if request.request.method not in ('GET','HEAD','OPTIONS'):writes.append(request.request.url);request.abort()
                        else:request.continue_()
                    else:external.append(request.request.url);request.abort()
                context.route('**/*',route);page.goto(origin+'/')
                page.locator('#results [data-preview]').first.click()
                link=page.get_by_role('link',name='Draft company outreach');link.wait_for()
                href=link.get_attribute('href');assert href.startswith('http://127.0.0.1:8021/#application-handoff=')
                selected=json.loads(unquote(href.split('#application-handoff=',1)[1]))
                assert set(selected)=={'application_id','job_id','source_revision','company','title','posting_url'}
                assert selected['application_id'].startswith('selection_') and isinstance(selected['source_revision'],int)
                assert selected['company']=='Fixture Software' and selected['posting_url'].startswith('https://careers.example.com/jobs/')
                assert link.get_attribute('target')=='_blank' and link.get_attribute('rel')=='noopener noreferrer'
                assert 'No profile, answers or documents are transferred' in page.locator('#dialogBody').inner_text()
                assert not external,external
                if args.check_local_cold_preview:
                    with page.expect_popup() as opened:link.click()
                    cold=opened.value;cold.on('pageerror',lambda error:errors.append(str(error)))
                    cold.locator('#selectedApplicationImport textarea').wait_for()
                    cold.wait_for_function("document.getElementById('incomingJobStatus').textContent.includes('Incoming job previewed')")
                    assert json.loads(cold.locator('#selectedApplicationImport textarea').input_value())==selected
                    assert not cold.locator('#selectedApplicationImport [name=selected_confirmed]').is_checked()
                    assert not cold.locator('#recruiterResearchForm [name=ownership_confirmed]').is_checked()
                    assert cold.locator('#recruiterResearchResults').inner_text()==''
                    assert '#' not in cold.url and not writes,writes
                    cold.close()
                page.evaluate('async()=>{const job=state.payload.jobs.find(job=>job.id===dialogJobId);job.active=false;await showJob(job.id)}')
                assert page.locator('[data-outreach-slot]').count()==0
                page.evaluate("async()=>{const job=state.payload.jobs.find(job=>job.id===dialogJobId);job.active=true;job.apply_url='https://careers.example.com/jobs/1?token=private';await showJob(job.id)}")
                page.wait_for_function("document.querySelector('[data-outreach-slot]').textContent.includes('private or tracking')")
                assert page.get_by_role('link',name='Draft company outreach').count()==0
                assert not errors and not external and not writes,(errors,external,writes)
                browser.close()
        finally:server.shutdown();server.server_close();thread.join(timeout=5)
    print('PASS: real static job quick view builds reviewed metadata-only local outreach link, archived/private URL refusal'+('; live local cold workspace receives preview only, no import/research/POST' if args.check_local_cold_preview else '')+'; no employer or mail requests')


if __name__=='__main__':main()
