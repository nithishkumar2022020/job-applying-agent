"""Real private PDF API → actual popup → actual native upload, synthetic employer only."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from api.documents import document_router
from api.extension_documents import extension_documents_router
from api.profile_sync import profile_sync_router
from engine.application_documents import ApplicationDocuments
from engine.company_feeds import Job
from engine.discovery import DiscoveryStore
from engine.profile_sync import ProfileSync

BASE=Path(__file__).resolve().parent.parent
URL='https://application.example.invalid/apply/fixture'
ORIGIN='chrome-extension://'+'a'*32
PROFILE=dict(personal=dict(first_name='Synthetic',full_name='Synthetic Candidate',email='candidate@example.invalid'),education=dict(degree='B.Tech',field_of_study='ECE',graduation_year=2025),skills_and_experience=dict(full_time_months=6,skills=['Python','RAG']),career_details=dict(preferred_work_types=['Hybrid','Onsite'],excluded_states=['Telangana','Andhra Pradesh'],maximum_required_years=1,minimum_ctc_inr=500000))
FORM='''<title>Synthetic employer</title><form><label>Resume PDF<input type=file accept=.pdf id=resume></label><label>Cover letter PDF<input type=file accept=.pdf id=cover></label><button type=submit>Submit application</button></form><script>window.submissions=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submissions++}</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory,sync_playwright() as runner:
        store=DiscoveryStore(Path(directory)/'fixture.db')
        source=dict(name='Fixture source',company='Fixture Company',category='product',kind='fixture')
        job=Job(source=source['name'],source_kind='fixture',external_id='123',title='Graduate AI Engineer',company=source['company'],location='Noida, India',description='Build Python and RAG software using FastAPI. Full-time and hybrid. 0-1 years experience. Related engineering degree.',apply_url='https://employer.example.invalid/jobs/123',employment_type='FullTime',work_mode='hybrid')
        store.save_source(source,[job],PROFILE);saved=store.snapshot(PROFILE)['jobs'][0]
        documents=ApplicationDocuments(Path(directory),store,lambda:PROFILE);inventory=documents.seed(0);inventory=documents.confirm(inventory['revision'],[fact['id'] for fact in inventory['facts']])
        draft=documents.create(saved['id'],inventory['revision']);draft=documents.approve(draft['id'],draft['revision'],True)
        pairing=ProfileSync(store);token=pairing.pair(ORIGIN,pairing.challenge()['code'])['token']
        app=FastAPI();app.include_router(profile_sync_router(lambda:pairing,lambda:PROFILE));app.include_router(document_router(documents));app.include_router(extension_documents_router(lambda:documents,lambda:pairing))
        with TestClient(app) as client:
            browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
            employer=browser.new_page();unexpected=[]
            employer.route('**/*',lambda route:route.fulfill(content_type='text/html',body=FORM) if route.request.url==URL else (unexpected.append(route.request.url),route.abort())[-1]);employer.goto(URL)
            popup=browser.new_page();errors=[];popup.on('pageerror',lambda error:errors.append(str(error)))
            def route(request):
                path=urlsplit(request.request.url).path
                if path.startswith('/api/'):
                    if request.request.headers.get('authorization')!='Bearer '+token:
                        request.fulfill(status=403,json={'detail':'Pairing required'});return
                    response=client.request(request.request.method,path,content=request.request.post_data,headers={'Origin':ORIGIN,'Authorization':'Bearer '+token,'X-RoleAtlas-Extension':'a'*32,'Content-Type':'application/json'})
                    request.fulfill(status=response.status_code,body=response.content,headers=dict(response.headers));return
                relative=path.lstrip('/');asset=BASE/'extension'/relative
                if relative and '..' not in relative and asset.is_file():request.fulfill(path=asset)
                else:request.fulfill(status=204)
            popup.route('**/*',route)
            def execute(payload):
                if payload.get('files'):
                    for filename in payload['files']:employer.add_script_tag(content=(BASE/'extension'/filename).read_text())
                    return []
                result=employer.evaluate("payload=>{const action=eval('('+payload.source+')');return action(...(payload.args||[]));}",payload)
                return [dict(result=result)]
            popup.expose_function('executeEmployer',execute)
            popup.add_init_script('''window.syntheticConnection=null;window.chrome={runtime:{id:'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',getManifest:()=>({version:'0.8.0'}),sendMessage:async()=>({ok:true})},tabs:{query:async()=>[{id:42,url:'https://application.example.invalid/apply/fixture',title:'Synthetic employer'}],onActivated:{addListener:()=>{}},onUpdated:{addListener:()=>{}}},permissions:{contains:async()=>true,request:async()=>true},storage:{local:{setAccessLevel:async()=>{},get:async()=>({roleatlasConnection:{token:window.syntheticConnection},roleatlasKnownFirst:false}),set:async()=>{},remove:async()=>{}},session:{setAccessLevel:async()=>{},get:async()=>({}),set:async()=>{},remove:async()=>{}}},scripting:{executeScript:request=>window.executeEmployer({files:request.files,args:request.args,source:request.func?.toString()})}};''')
            popup.add_init_script('window.syntheticConnection='+json.dumps(token)+';')
            popup.goto('http://127.0.0.1:8011/popup.html');popup.wait_for_function("document.getElementById('sync-status').textContent.includes('Connected.')")
            popup.locator('#attachment-panel').evaluate('node=>node.open=true')
            popup.locator('#document-sync-find').click();popup.wait_for_function("document.getElementById('document-sync-draft').options.length===2")
            popup.locator('#document-sync-draft').select_option(draft['id'])
            denied=popup.evaluate("()=>RoleAtlasDocumentSync.forWizard().then(()=>null).catch(error=>error.message)")
            assert 'same company and role' in denied
            popup.locator('#document-sync-load').click();assert 'Confirm this is the exact same' in popup.locator('#document-sync-status').inner_text()
            popup.locator('#document-sync-bind').check()
            selection=popup.evaluate('()=>RoleAtlasDocumentSync.forWizard()')
            assert set(selection)=={'approval_id'} and selection['approval_id'].startswith('bound-')
            assert employer.locator('#resume').evaluate('node=>node.files.length')==0
            popup.locator('#document-sync-load').click()
            popup.wait_for_function("document.getElementById('attachment-approve').disabled===false")
            assert employer.locator('#resume').evaluate('node=>node.files.length')==0
            assert popup.locator('#attachment-pdf').evaluate('node=>node.files.length')==1
            popup.locator('#attachment-approve').check();popup.locator('#attachment-send').click()
            employer.wait_for_function("document.getElementById('resume').files.length===1")
            digest=employer.locator('#resume').evaluate("async node=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',await node.files[0].arrayBuffer()))].map(value=>value.toString(16).padStart(2,'0')).join('')")
            assert digest==draft['artifacts']['resume']['sha256']
            popup.wait_for_function('!finalBusy')
            popup.locator('#document-sync-variant').select_option('cover_letter');popup.locator('#document-sync-bind').check();popup.locator('#document-sync-load').click()
            popup.wait_for_function("document.getElementById('attachment-approve').disabled===false")
            documents.revoke(draft['id'])
            popup.locator('#attachment-approve').check();popup.locator('#attachment-send').click();popup.wait_for_function('!finalBusy')
            assert employer.locator('#cover').evaluate('node=>node.files.length')==0
            assert employer.evaluate('window.submissions')==0
            assert not errors,errors
            assert not unexpected,unexpected
            browser.close()
    print('PASS: actual popup/private API/native PDF upload, no file pickers/exports, explicit URL binding and upload approval, byte integrity, revocation blocks second PDF, no submission')


if __name__=='__main__':main()
