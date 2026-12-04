"""Isolated synthetic UI check; local API only, no parent wiring or employer calls."""
import argparse
import json
import os
import socket
import sys
import tempfile
import time
from pathlib import Path
from threading import Thread
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

from api.application_workspace import application_workspace_router
from engine.application_workspace import ApplicationWorkspace
from engine.discovery import DiscoveryStore
from test_discovery import PROFILE, SOURCE, job


def integrated_check(executable):
    from seed_workspace import fixture_store
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        store, profile = fixture_store(root / 'jobs.db')
        profile['personal'] = {'full_name': 'Synthetic Candidate', 'email': 'candidate@example.invalid'}
        profile['career_details']['current_notice_period_days'] = 0
        profile['skills_and_experience']['internship_months_minimum'] = 6
        extension_origin = 'chrome-extension://' + 'a'*32
        environment = dict(ROLEATLAS_DISCOVERY_DB=str(store.path), ROLEATLAS_APPLICATIONS_DB=str(root / 'applications.db'),
                           ROLEATLAS_BACKGROUND='0', ROLEATLAS_AGENT_EXTENSION_ID='a'*32)
        with patch.dict(os.environ, environment):
            from api import server
            original = server.load_config
            listener = socket.socket(); listener.bind(('127.0.0.1', 0))
            url = 'http://127.0.0.1:' + str(listener.getsockname()[1])
            service = uvicorn.Server(uvicorn.Config(server.app, log_level='error'))
            with patch.object(server, 'load_config', side_effect=lambda name: profile if name == 'profile' else original(name)):
                thread = Thread(target=service.run, kwargs={'sockets': [listener]}, daemon=True)
                thread.start()
                try:
                    for attempt in range(100):
                        if service.started:
                            break
                        time.sleep(.05)
                    with sync_playwright() as runner:
                        browser = runner.chromium.launch(headless=True, executable_path=executable)
                        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                        errors = []
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url + '/') else route.abort())
                        page.goto(url); page.wait_for_selector('#results article.job')
                        page.locator('#results article.job').first.click(position={'x': 6, 'y': 8})
                        page.locator('[data-open-application]').click()
                        page.wait_for_selector('#workspacePrepareDocuments')
                        page.wait_for_function('!document.getElementById("workspacePrepareDocuments").disabled')
                        workspaces = page.request.get(url + '/api/workspace/applications').json()
                        assert len(workspaces) == 1
                        workspace = workspaces[0]
                        assert workspace['revision'] == 0 and workspace['status'] == 'preparing'
                        page.click('#workspacePrepareDocuments')
                        page.wait_for_function('state.tab === "assistant" && !document.getElementById("documentsSeed").disabled')
                        assert page.input_value('#documentJob') == workspace['job']['id']
                        page.click('#documentsSeed')
                        page.wait_for_selector('[data-document-fact]', state='attached')
                        page.locator('.document-workspace > details > summary').click()
                        assert not page.locator('[data-document-fact]:checked').count()
                        for checkbox in page.locator('[data-document-fact]').all():
                            checkbox.check()
                        page.check('#documentTruth'); page.click('#documentsConfirm')
                        page.wait_for_function('!document.getElementById("documentsPrepare").disabled')
                        page.click('#documentsPrepare'); page.wait_for_selector('#documentReviewed')
                        assert page.locator('#documentsApprove').is_disabled()
                        for link in page.locator('#documentDraft a[href$=".pdf"]').all():
                            preview = page.request.get(link.get_attribute('href'))
                            assert preview.ok and preview.body().startswith(b'%PDF-')
                        assert page.locator('#documentDraft a[href$=".pdf"]').count() == 2
                        page.check('#documentReviewed'); page.click('#documentsApprove')
                        page.wait_for_selector('[data-doc-download]')
                        assert 'Not submitted' in page.locator('#documentDraft').inner_text()
                        page.evaluate('showTab("applications")'); page.click('#workspaceRefresh')
                        page.wait_for_function('document.getElementById("workspaceDetail").textContent.includes("Documents: approved")')
                        endpoint = url + '/api/workspace/observations'
                        payload = dict(job_url=workspace['job']['apply_url'], event='fields_filled_unconfirmed', idempotency_key='integrated-fields')
                        assert page.request.post(endpoint, data=payload, headers={'Origin': 'https://untrusted.invalid'}).status == 403
                        headers = {'Origin': extension_origin}
                        for index, event in enumerate(('fields_filled_unconfirmed', 'attachment_attempted_unconfirmed', 'submission_attempted_unconfirmed')):
                            observation = {**payload, 'event': event, 'idempotency_key': 'integrated-'+str(index)}
                            response = page.request.post(endpoint, data=observation, headers=headers)
                            assert response.ok, response.text()
                            assert response.headers.get('access-control-allow-origin') == extension_origin
                            assert response.json()['recorded']
                            assert page.request.post(endpoint, data=observation, headers=headers).json() == response.json()
                        for key in ('token', 'email', 'api_key', 'session', 'auth', 'signature', 'utm_auth'):
                            response = page.request.post(endpoint, data={**payload, 'job_url': payload['job_url']+'?'+key+'=PRIVATE'}, headers=headers)
                            assert response.status == 422 and 'PRIVATE' not in response.text()
                        unknown = page.request.post(endpoint, data={**payload, 'job_url': 'https://unknown.invalid/job', 'idempotency_key': 'integrated-unknown'}, headers=headers)
                        assert unknown.json()['recorded'] is False
                        page.click('#workspaceRefresh')
                        page.wait_for_function('document.querySelectorAll("#workspaceObservations p b").length === 3')
                        current = page.request.get(url + '/api/workspace/applications/' + workspace['id']).json()
                        assert current['revision'] == 0 and not any(current['checklist'].values())
                        assert current['status'] == 'preparing' and not current['submission_verified']
                        assert 'Extension-reported observations — unconfirmed' in page.locator('#workspaceObservations').inner_text()
                        page.select_option('#workspaceEvent', 'user_confirmed_submitted')
                        assert page.locator('#workspaceRecord').is_disabled()
                        page.fill('#workspaceNote', 'Synthetic human attestation only; no actual portal application was submitted.')
                        assert page.locator('#workspaceRecord').is_disabled()
                        page.check('#workspaceConfirmed'); page.click('#workspaceRecord')
                        page.wait_for_function('document.getElementById("workspaceDetail").textContent.includes("user attested submitted")')
                        current = page.request.get(url + '/api/workspace/applications/' + workspace['id']).json()
                        assert current['revision'] == 1 and current['outcome_source'] == 'user_attestation'
                        assert not current['submission_verified'] and len(current['observations']) == 3
                        page.wait_for_function('(id)=>appliedJobs.has(state.payload.jobs.find(job=>job.id===id))', arg=workspace['job']['id'])
                        assert page.evaluate('(id)=>!filteredJobs().some(job=>job.id===id)', workspace['job']['id'])
                        page.reload(); page.wait_for_selector('[data-workspace-id]'); page.click('[data-workspace-id]')
                        page.wait_for_selector('#workspaceForm')
                        assert page.evaluate('(id)=>!filteredJobs().some(job=>job.id===id)', workspace['job']['id'])
                        page.evaluate('showTab("jobs")')
                        page.check('#showAppliedJobs')
                        assert page.locator('#results article[data-job="' + workspace['job']['id'] + '"]').count() == 1
                        page.evaluate('showTab("applications")')
                        assert 'user attested submitted' in page.locator('#workspaceDetail').inner_text()
                        assert page.locator('#workspaceObservations p b').count() == 3
                        for theme in ('dark', 'light'):
                            page.evaluate('(theme)=>document.documentElement.dataset.theme=theme', theme)
                            for width in (1440, 768, 390):
                                page.set_viewport_size({'width': width, 'height': 1000})
                                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'), (theme, width)
                        assert 'Synthetic human attestation' not in page.evaluate('JSON.stringify(localStorage)')
                        assert not errors, errors
                        browser.close()
                finally:
                    service.should_exit = True; thread.join(timeout=5); listener.close()
    print('PASS: integrated parent UI/API, job-dialog workspace, Prepare PDFs handoff, explicit document approval, origin-scoped unconfirmed observations, privacy rejection, persistence and mobile; no employer application submitted or verified')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    parser.add_argument('--integrated', action='store_true')
    args = parser.parse_args()
    if args.integrated:
        integrated_check(args.executable)
        return
    with tempfile.TemporaryDirectory() as directory:
        store = DiscoveryStore(Path(directory) / 'synthetic.db')
        store.save_source(SOURCE, [job()], PROFILE)
        jobs = store.snapshot(PROFILE)['jobs']
        service = ApplicationWorkspace(store, lambda: PROFILE)
        app = FastAPI()
        app.include_router(application_workspace_router(service))
        app.mount('/web', StaticFiles(directory=Path(__file__).resolve().parents[1] / 'web'), name='web')

        @app.get('/')
        def home():
            return HTMLResponse('''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{font:16px system-ui;margin:16px}label{display:block}select,textarea{max-width:100%;box-sizing:border-box}p,li{overflow-wrap:anywhere}.application-row{display:flex;flex-wrap:wrap;gap:1rem}</style></head><body><section id="applications"><div class="standard-intro"></div></section><script>
const $=id=>document.getElementById(id);
const backend=location.origin;
const state={live:true,tab:'applications',payload:{jobs:''' + json.dumps(jobs).replace('<', '\\u003c') + '''}};
function esc(value){return String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));}
function safeUrl(value){try{const url=new URL(value);return ['http:','https:'].includes(url.protocol)?url.href:'';}catch{return '';}}
function showTab(tab){state.tab=tab;}
async function api(path,options={}){const response=await fetch(path,options);const result=await response.json();if(!response.ok)throw Error(result.detail);return result;}
</script><script src="/web/application-workspace.js"></script></body></html>''')

        listener = socket.socket(); listener.bind(('127.0.0.1', 0))
        url = 'http://127.0.0.1:' + str(listener.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, log_level='error'))
        thread = Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        try:
            for attempt in range(100):
                if server.started:
                    break
                time.sleep(.05)
            with sync_playwright() as runner:
                browser = runner.chromium.launch(headless=True, executable_path=args.executable)
                page = browser.new_page(viewport={'width': 1200, 'height': 1000})
                errors, external = [], []
                page.on('pageerror', lambda error: errors.append(str(error)))
                def route(request):
                    if request.request.url.startswith(url + '/'):
                        request.continue_()
                    else:
                        external.append(request.request.url); request.abort()
                page.route('**/*', route)
                page.goto(url)
                page.select_option('#workspaceJob', jobs[0]['id'])
                page.click('#workspaceCreate')
                page.wait_for_selector('#workspaceForm')
                for revision, event in enumerate(('opened_link', 'fields_reviewed', 'documents_reviewed', 'attachment_reviewed', 'submission_attempted'), 1):
                    page.select_option('#workspaceEvent', event)
                    page.click('#workspaceRecord')
                    page.wait_for_function('(revision)=>document.querySelectorAll("#workspaceDetail ol li").length===revision', arg=revision)
                    page.wait_for_function('!document.getElementById("workspaceEvent").disabled')
                assert 'attempted unconfirmed' in page.locator('#workspaceDetail').inner_text()
                page.select_option('#workspaceEvent', 'user_confirmed_submitted')
                assert page.locator('#workspaceRecord').is_disabled()
                page.fill('#workspaceNote', 'Synthetic human saw a confirmation screen <script>bad()</script>')
                assert page.locator('#workspaceRecord').is_disabled()
                page.check('#workspaceConfirmed'); page.click('#workspaceRecord')
                page.wait_for_function('document.querySelectorAll("#workspaceDetail ol li").length===6')
                assert 'user attested submitted' in page.locator('#workspaceDetail').inner_text()
                assert not service.listing()[0]['submission_verified']
                page.wait_for_function('!document.getElementById("workspaceEvent").disabled')
                service.record_event(service.listing()[0]['id'], 6, 'response_received', note='Synthetic response personally received', confirmed=True)
                page.select_option('#workspaceEvent', 'withdrawn')
                page.fill('#workspaceNote', 'Keep this note after a stale-revision rejection')
                page.check('#workspaceConfirmed'); page.click('#workspaceRecord')
                page.wait_for_function('document.getElementById("workspaceStatus").textContent.includes("Workspace changed")')
                assert page.input_value('#workspaceNote') == 'Keep this note after a stale-revision rejection'
                assert service.listing()[0]['revision'] == 7
                page.reload(); page.wait_for_selector('[data-workspace-id]')
                page.click('[data-workspace-id]'); page.wait_for_selector('#workspaceForm')
                assert '<script>bad()</script>' in page.locator('#workspaceDetail').inner_text()
                page.evaluate('(jobId)=>document.dispatchEvent(new CustomEvent("roleatlas-open-application",{detail:{jobId}}))', jobs[0]['id'])
                page.wait_for_function('!document.getElementById("workspaceCreate").disabled')
                assert len(service.listing()) == 1
                for width in (1200, 768, 390):
                    page.set_viewport_size({'width': width, 'height': 1000})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'), width
                assert page.evaluate('localStorage.length') == 0
                assert not errors, errors
                assert not external, external
                browser.close()
        finally:
            server.should_exit = True; thread.join(timeout=5); listener.close()
    print('PASS: isolated application UI, checklist, attempt vs attestation, persistent alias hook, escaping, mobile, no storage or external calls')


if __name__ == '__main__':
    main()
