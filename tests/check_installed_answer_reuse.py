"""Installed extension + real paired private answer API; no real employer traffic."""
import argparse
import hashlib
import json
import shutil
import socket
import tempfile
import threading
import time
from pathlib import Path
from fastapi import FastAPI
from playwright.sync_api import sync_playwright
import uvicorn
from api.form_answers import form_answers_router
from api.documents import document_router
from api.extension_documents import extension_documents_router
from api.profile_sync import profile_sync_router
from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from engine.company_feeds import Job
from engine.form_answers import FormAnswers
from engine.profile_sync import ProfileSync

BASE = Path(__file__).resolve().parent.parent
URL = 'https://employer.example.invalid/apply/senior-sales-5years'
PROFILE = dict(personal=dict(first_name='Fixture', full_name='Fixture Candidate', email='fixture@example.invalid',country='India',phone_country_code='+91'), education=dict(degree='B.Tech', field_of_study='ECE', graduation_year=2025), skills_and_experience=dict(full_time_months=6, skills=['Python', 'RAG']),career_details=dict(preferred_work_types=['Hybrid','Onsite'],excluded_states=['Telangana','Andhra Pradesh'],maximum_required_years=1,minimum_ctc_inr=500000))
PROFILE['application_history']=dict(employment=[
    dict(id='fixture-work',confirmed=True,company='Fixture Employer',title='Software Engineer',employment_type='full_time',start_month='2026-03',end_month='2026-08'),
    dict(id='fixture-intern',confirmed=True,company='Fixture Research Lab',title='AI Intern',employment_type='internship',start_month='2025-03',end_month='2025-06')],
    education=[dict(id='fixture-degree',confirmed=True,institution='Fixture College',degree='B.Tech',field_of_study='ECE',start_month='2021-11',end_month='2025-07')])
HISTORY='''<section data-automation-id=workExperienceSection><h2>Work history</h2>
<div data-automation-id=workExperience-1><h3>Work Experience 1</h3>
<label>Company<input id=work-company-1 value="Fixture Employer" required></label><label>Job title<input id=work-title-1 required></label>
<label>Start date<input id=work-start-1 type=month required></label><label>End date<input id=work-end-1 type=month required></label>
<label>Employment type<select id=work-type-1 required><option value="">Select</option><option>Full-time</option><option>Internship</option></select></label></div>
<div data-automation-id=workExperience-2><h3>Work Experience 2</h3>
<label>Company<input id=work-company-2 required></label><label>Job title<input id=work-title-2 required></label>
<label>Start date<input id=work-start-2 type=month required></label><label>End date<input id=work-end-2 type=month required></label>
<label>Employment type<select id=work-type-2 required><option value="">Select</option><option>Full-time</option><option>Internship</option></select></label></div></section>
<section data-automation-id=educationSection><h2>Education</h2><div data-automation-id=education-1><h3>Education 1</h3>
<label>School<input id=history-school required></label><label>Degree<input id=history-degree required></label><label>Field of study<input id=history-major required></label>
<label>Start date<input id=history-start type=month required></label><label>End date<input id=history-end type=month required></label></div></section>'''
FORM = '''<title>Synthetic senior sales application — 5 years</title><h1>Application</h1><form>
<label>First name<input id=first required></label><label>Email<input id=email type=email required></label>
<label>Describe a project you built<textarea id=project required></textarea></label>
<label>Tell us about yourself<textarea id=introduction required></textarea></label>
<label>Expected salary<input id=salary></label><label>I certify these answers<input id=consent type=checkbox></label>
<button type=submit>Submit application</button></form><script>window.submissions=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submissions++};</script>'''
CHOICES='''<label for=country>Country</label><div class=select__control><div class=select__single-value id=chosen-country hidden></div><input id=country role=combobox aria-expanded=false aria-required=true></div>
<span id=degree-label>Highest qualification</span><button type=button id=degree aria-labelledby=degree-label aria-haspopup=listbox aria-controls=degree-options aria-required=true>Select qualification</button><div id=degree-options role=listbox hidden><div role=option>B.Tech</div><div role=option>MBA</div></div>
<script>
document.getElementById('country').oninput=()=>{const input=document.getElementById('country');input.setAttribute('aria-controls','country-options');input.setAttribute('aria-expanded','true');document.getElementById('country-options')?.remove();const box=document.createElement('div');box.id='country-options';box.setAttribute('role','listbox');box.innerHTML='<div role=option>India +91</div><div role=option>France +33</div>';document.body.append(box);box.querySelectorAll('[role=option]').forEach(option=>option.onclick=()=>{const selected=document.getElementById('chosen-country');selected.textContent=option.textContent;selected.hidden=false;input.value='';input.setAttribute('aria-expanded','false');input.removeAttribute('aria-controls');box.remove()})};
document.getElementById('degree').onclick=()=>document.getElementById('degree-options').hidden=false;
document.querySelectorAll('#degree-options [role=option]').forEach(option=>option.onclick=()=>{const button=document.getElementById('degree');button.textContent=option.textContent;button.setAttribute('aria-valuetext',option.textContent);document.getElementById('degree-options').hidden=true});
</script>'''


def field(label):
    return dict(id='fixture', label=label, context='', type='textarea', required=True, options=[], max_length=2000)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--executable', required=True); args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as runner:
        root = Path(directory); store = DiscoveryStore(root / 'fixture.db')
        documents = ApplicationDocuments(root, store, lambda: PROFILE)
        answers = FormAnswers(store, lambda: PROFILE, documents); pairing = ProfileSync(store)
        draft = answers.create(URL, [field('Describe a project you built')])
        answers.approve(draft['id'], draft['revision'], 'fixture', 'I built a synthetic RAG evaluation service using fixture data.', True)
        app = FastAPI(); app.include_router(profile_sync_router(lambda: pairing, lambda: PROFILE)); app.include_router(form_answers_router(lambda: answers, lambda: pairing));app.include_router(document_router(documents));app.include_router(extension_documents_router(lambda:documents,lambda:pairing))
        server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=0, log_level='error'))
        listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen(16)
        address = 'http://127.0.0.1:' + str(listener.getsockname()[1])
        thread = threading.Thread(target=server.run, kwargs=dict(sockets=[listener]), daemon=True); thread.start()
        for attempt in range(100):
            if server.started: break
            time.sleep(.02)
        assert server.started
        shutil.copytree(BASE / 'extension', root / 'extension', ignore=shutil.ignore_patterns('vendor'))
        manifest = json.loads((root / 'extension/manifest.json').read_text())
        manifest['host_permissions'] = ['https://employer.example.invalid/*', 'http://127.0.0.1/*']
        (root / 'extension/manifest.json').write_text(json.dumps(manifest))
        context = runner.chromium.launch_persistent_context(str(root / 'browser'), headless=True, executable_path=args.executable,
            args=['--disable-extensions-except=' + str(root / 'extension'), '--load-extension=' + str(root / 'extension'), '--disable-background-networking'])
        unexpected = []; extension_id = None;active_url=dict(value=URL,documents=False);approved_pdf=dict(receipt=None)
        def route(request):
            url = request.request.url
            if extension_id and url.startswith('chrome-extension://' + extension_id + '/'): request.continue_()
            elif url == active_url['value']:
                body=FORM
                if active_url['documents']:
                    body=body.replace('Synthetic senior sales application — 5 years','Synthetic Graduate AI Engineer application').replace('<button type=submit>',CHOICES+HISTORY+'<label>Resume PDF<input id=resume type=file accept=.pdf required></label><label>Cover letter PDF<input id=cover type=file accept=.pdf required></label><button type=submit>')
                if active_url.get('restore_document'):
                    body+='''<script>document.getElementById('introduction').oninput=()=>{const button=document.createElement('button');button.type='button';button.textContent='Remove file';button.id='restored-document';document.querySelector('form').append(button);};</script>'''
                request.fulfill(content_type='text/html', body=body)
            elif url.startswith(address + '/api/'): request.continue_()
            elif url.startswith('http://127.0.0.1:8011/api/'): request.fulfill(status=503, json=dict(detail='Fixture backend is available only through the worker'))
            else: unexpected.append(url); request.abort()
        context.route('**/*', route)
        try:
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker')
            extension_id = worker.url.split('/')[2]
            token = pairing.pair('chrome-extension://' + extension_id, pairing.challenge()['code'])['token']
            worker.evaluate('''async({address,token})=>{
              const nativeFetch=globalThis.fetch;
              globalThis.fetch=(input,settings)=>{
                if(typeof input!=='string'||!input.startsWith('http://127.0.0.1:8011/api/'))throw Error('Unexpected fixture provider request');
                return nativeFetch(address+new URL(input).pathname,settings);
              };
              await chrome.storage.local.set({roleatlasConnection:{token},roleatlasKnownFirst:false});await RoleAtlasSiteAccess.reconcile(chrome);
            }''', dict(address=address, token=token))
            page = context.pages[0]
            def run(reuse,upload=False):
                page.goto(active_url['value']); page.bring_to_front()
                response = worker.evaluate('''async({reuse,approvalId})=>{
                  const [tab]=await chrome.tabs.query({active:true,lastFocusedWindow:true});globalThis.fixtureTab=tab.id;
                  const sender={id:chrome.runtime.id,url:chrome.runtime.getURL('popup.html')};let documentScope={};
                  if(approvalId){
                    const preview=await wizardRunner.handle({type:'roleatlas-wizard-document-preview',tab_id:tab.id,approval_id:approvalId},sender);
                    if(preview.status!=='preview'||preview.fields.length!==2)throw Error(JSON.stringify(preview));
                    const untouched=await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>[...document.querySelectorAll('input[type=file]')].every(field=>!field.files.length)});
                    if(!untouched[0].result)throw Error('Preview uploaded a file without consent');
                    const denied=await wizardRunner.handle({type:'roleatlas-wizard-start',tab_id:tab.id,approved:true,document_plan_token:preview.token,upload_approved:false},sender);
                    if(!denied.error)throw Error('Missing upload consent was accepted');
                    documentScope={document_plan_token:preview.token,upload_approved:true};
                  }
                  return wizardRunner.handle({type:'roleatlas-wizard-start',tab_id:tab.id,approved:true,reuse_approved_answers:reuse,allow_profile_choices:Boolean(approvalId),...documentScope},sender);
                }''', dict(reuse=reuse,approvalId=approved_pdf['receipt']['approval_id'] if upload else None))
                assert response['running'] is True, response
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    page.wait_for_timeout(100)
                    state = worker.evaluate('()=>wizardRunner.read(globalThis.fixtureTab)')
                    if state and state['phase'] in ('finished', 'paused'):
                        return worker.evaluate('()=>wizardRunner.handle({type:"roleatlas-wizard-status",tab_id:fixtureTab},{id:chrome.runtime.id,url:chrome.runtime.getURL("popup.html")})')
                raise AssertionError('Installed answer run did not settle: ' + json.dumps(state))
            status = run(True)
            assert status['phase'] == 'finished' and status['approved_answers_filled'] == 1 and status['filled'] == 3, status
            assert page.input_value('#first') == 'Fixture' and page.input_value('#email') == 'fixture@example.invalid'
            assert page.input_value('#project').startswith('I built a synthetic')
            assert page.input_value('#introduction') == '' and status['ready_for_manual_review'] is False
            assert 'Tell us about yourself' in status['missing']
            draft = answers.create(URL, [field('Tell us about yourself')]); answers.approve(draft['id'], draft['revision'], 'fixture', truth_confirmed=True)
            status = run(True)
            assert status['approved_answers_filled'] == 2 and status['filled'] == 4 and status['ready_for_manual_review'] is True, status
            assert '6 months' in page.input_value('#introduction')
            assert not page.locator('#consent').is_checked() and page.input_value('#salary') == '' and page.evaluate('window.submissions') == 0
            active_url['restore_document']=True
            status=run(True)
            assert status['phase']=='paused' and 'attachment' in status['message'].lower(),status
            assert status['approved_answers_filled']==2 and status['filled']==4,status
            assert page.locator('#restored-document').count()==1
            assert page.input_value('#introduction') and page.evaluate('window.submissions')==0
            active_url['restore_document']=False
            status = run(False)
            assert status['approved_answers_filled'] == 0 and status['filled'] == 2 and status['ready_for_manual_review'] is False, status
            assert page.input_value('#project') == '' and page.input_value('#introduction') == '' and page.evaluate('window.submissions') == 0
            persisted = worker.evaluate('async()=>JSON.stringify(await chrome.storage.session.get("roleatlasWizard"+fixtureTab))')
            assert 'fixture@example.invalid' not in persisted and 'synthetic RAG evaluation' not in persisted
            active_url.update(value='https://employer.example.invalid/apply/graduate-ai',documents=True)
            source=dict(name='Fixture employer',company='Fixture Company',category='product',kind='fixture')
            job=Job(source=source['name'],source_kind='fixture',external_id='graduate-fixture',title='Graduate AI Engineer',company=source['company'],location='Noida, India',description='Full-time hybrid Python and RAG engineering. 0-1 years of experience. Related engineering degree.',apply_url=active_url['value'],employment_type='FullTime',work_mode='hybrid')
            store.save_source(source,[job],PROFILE);saved=store.snapshot(PROFILE)['jobs'][0]
            inventory=documents.seed(0);inventory=documents.confirm(inventory['revision'],[fact['id'] for fact in inventory['facts']])
            document=documents.create(saved['id'],inventory['revision']);document=documents.approve(document['id'],document['revision'],True);approved_pdf['receipt']=documents.receipt(document['id'])
            for label,answer in [('Describe a project you built','I built a synthetic RAG evaluation service using fixture data.'),('Tell us about yourself',None)]:
                drafted=answers.create(active_url['value'],[field(label)]);answers.approve(drafted['id'],drafted['revision'],'fixture',answer,True)
            status=run(True,upload=True)
            assert status['phase']=='finished' and status['ready_for_manual_review'] is True and status['documents_attached']==2 and status['uploads_attempted']==2 and status['approved_answers_filled']==2,status
            assert status['filled']==20 and status['rows_added']==0 and page.locator('#chosen-country').inner_text()=='India +91' and page.locator('#degree').inner_text()=='B.Tech',status
            for selector,expected in {'#work-company-1':'Fixture Employer','#work-title-1':'Software Engineer','#work-start-1':'2026-03','#work-end-1':'2026-08','#work-type-1':'Full-time','#work-company-2':'Fixture Research Lab','#work-title-2':'AI Intern','#work-start-2':'2025-03','#work-end-2':'2025-06','#work-type-2':'Internship','#history-school':'Fixture College','#history-degree':'B.Tech','#history-major':'ECE','#history-start':'2021-11','#history-end':'2025-07'}.items():
                assert page.locator(selector).input_value()==expected,selector
            for variant,selector in [('resume','#resume'),('cover_letter','#cover')]:
                received=bytes(page.locator(selector).evaluate('async field=>Array.from(new Uint8Array(await field.files[0].arrayBuffer()))'))
                assert received.startswith(b'%PDF-') and hashlib.sha256(received).hexdigest()==approved_pdf['receipt']['files'][variant]['sha256']
            assert page.evaluate('window.submissions')==0 and not page.locator('#consent').is_checked()
            original_check=documents.approval_check
            def revoke_cover(approval_id,variant,*arguments):
                if variant=='cover_letter':documents.revoke(document['id'])
                return original_check(approval_id,variant,*arguments)
            documents.approval_check=revoke_cover
            status=run(True,upload=True)
            assert status['phase']=='paused' and status['documents_attached']==1 and status['uploads_attempted']==1,status
            assert status['missing']==['Cover letter PDF'],status
            assert page.locator('#resume').evaluate('field=>field.files.length')==1 and page.locator('#cover').evaluate('field=>field.files.length')==0
            assert page.evaluate('window.submissions')==0
            persisted=worker.evaluate('async()=>JSON.stringify(await chrome.storage.session.get("roleatlasWizard"+fixtureTab))')
            assert approved_pdf['receipt']['approval_id'] not in persisted and approved_pdf['receipt']['files']['resume']['filename'] not in persisted
            assert not unexpected, unexpected
            print('PASS: installed worker + private profile/answer/document APIs; 20 fills across work/internship/education/month dates/custom choices/approved essays, two genuine fixture PDFs to manual review; restored attachment pauses the worker, revocation blocks the second PDF; no consent/submit, live employer or external model calls')
        finally:
            context.close(); server.should_exit = True; thread.join(timeout=5); listener.close()


if __name__ == '__main__':
    main()
