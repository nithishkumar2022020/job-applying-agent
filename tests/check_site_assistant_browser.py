"""Real assistant tools on a synthetic local dashboard; no employer/model traffic."""
import argparse
import copy
import json
import socket
import sys
import tempfile
import time
from datetime import datetime,timezone
from unittest.mock import patch
from pathlib import Path
from threading import Thread,Event

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api.site_assistant import site_assistant_router
from api.assistant_chat import assistant_chat_router
from engine.company_feeds import Job
from engine.discovery import DiscoveryStore
from engine.job_feedback import JobFeedback
from engine.site_assistant import profile_revision
from seed_workspace import fixture_store


def check(executable):
    with tempfile.TemporaryDirectory() as directory:
        store, initial = fixture_store(Path(directory) / 'jobs.db')
        profile = copy.deepcopy(initial)
        profile['skills_and_experience']['skills'].append('Angular')
        source = dict(name='Specialist fixture', category='product')
        store.save_source(source, [Job(source=source['name'], source_kind='fixture', external_id=str(index),
                                      title=title, company='Fixture Web', location='Noida, India',
                                      description='Angular development. 0-1 years experience. Full time.',
                                      apply_url=f'https://example.invalid/web/{index}', work_mode='hybrid')
                                  for index, title in enumerate(['Angular Developer', 'Junior Angular Developer'], 1)], profile)
        app = FastAPI()

        async def update(value, expected_revision):
            nonlocal profile
            if expected_revision != profile_revision(profile):
                raise HTTPException(409, 'Profile changed')
            profile = value
            return {'status':'ok'}

        class FixtureInvestigation:
            def run(self, job, profile):
                return dict(status='access_blocked', reason='Synthetic access restriction; no request made', evidence=[])
        app.include_router(site_assistant_router(store, lambda: profile, update, investigation=FixtureInvestigation()))
        class FixtureConversation:
            def __init__(self):
                self.packets=[]
                self.entered=Event();self.release=Event()
            def generate(self,model,packet):
                self.packets.append(packet)
                if 'Stop fixture' in packet['request']:
                    self.entered.set();self.release.wait(5)
                    return dict(reply='I will read saved profile facts.',needs_clarification=False,calls=[dict(tool='profile_summary',arguments_json='{}')])
                if 'Explain my saved skills' in packet['request']:
                    if not packet.get('observations'):
                        return dict(reply='I will inspect the saved career facts.',needs_clarification=False,calls=[dict(tool='profile_summary',arguments_json='{}')])
                    assert 'MCP' in packet['observations'][-1]['saved_profile_facts']['skills']
                    return dict(reply='The saved career record includes Python; this came from the local profile tool.',needs_clarification=False,calls=[])
                if 'Bookmark this selected listing' in packet['request']:
                    return dict(reply='I can bookmark the selected listing after review.',needs_clarification=False,calls=[dict(tool='bookmark_listing',arguments_json=json.dumps(dict(job_id=packet['selected_job']['id'],saved=True)))])
                if 'Stop excluding Angular' in packet['request']:
                    if not packet.get('observations'):
                        return dict(reply='I will inspect the learned rules.',needs_clarification=False,calls=[dict(tool='list_rules',arguments_json='{}')])
                    rule=next(item for item in packet['observations'][-1]['rules'] if item['active'] and item['value']=='Angular')
                    return dict(reply='I can disable the learned Angular rule after review.',needs_clarification=False,calls=[dict(tool='disable_relevance_rule',arguments_json=json.dumps(dict(rule_id=rule['id'])))])
                if 'MCP' in packet['request']:
                    return dict(reply='I can propose adding MCP; nothing is saved yet.',needs_clarification=False,
                                calls=[dict(tool='change_skills',arguments_json='{"mode":"add","skills":["MCP"]}')])
                return dict(reply='A concise synthetic note, written without changing your profile.',needs_clarification=False,calls=[])
        conversation_provider=FixtureConversation()
        app.include_router(assistant_chat_router(store,lambda:profile,conversation_provider,lambda:datetime(2026,12,5,10,tzinfo=timezone.utc)))
        model_environment=patch.dict('os.environ',{'GEMINI_API_KEY':'fixture-only-key','GEMINI_MODEL':'gemini-3.5-flash-lite'})
        model_environment.start()

        @app.get('/api/status')
        def status():
            return dict(is_running=False, current_mode='idle')

        @app.get('/api/jobs')
        def jobs(include_excluded: bool = False):
            return JobFeedback(store).snapshot(store.snapshot(profile, include_excluded))

        @app.get('/api/profile')
        def get_profile():
            return profile

        @app.get('/api/discovery/sources')
        def sources():
            return {'sources':[]}

        @app.get('/api/employers')
        def employers():
            return {'employers':[], 'counts':{}}

        @app.get('/api/coverage')
        def coverage():
            return {'status':'idle'}

        @app.get('/api/applications')
        @app.get('/api/workspace/applications')
        def applications():
            return []

        app.mount('/', StaticFiles(directory=Path(__file__).resolve().parents[1] / 'web', html=True))
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        url = 'http://127.0.0.1:' + str(listener.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, log_level='error'))
        thread = Thread(target=server.run, kwargs={'sockets':[listener]}, daemon=True)
        thread.start()
        try:
            for attempt in range(100):
                if server.started:
                    break
                time.sleep(.05)
            with sync_playwright() as runner:
                browser = runner.chromium.launch(executable_path=executable, headless=True)
                page = browser.new_page(viewport={'width':1440, 'height':1000})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url + '/') else route.abort())
                page.goto(url)
                page.wait_for_function('state.filters !== null && state.live')
                assert page.locator('#results article.job').count() == 5
                target = page.locator('#results article.job').filter(has_text='Fixture Web').first
                target.locator('[data-irrelevant-job]').click()
                page.wait_for_function('document.querySelectorAll("#results article.job").length === 3')
                assert page.locator('#siteAssistant').is_visible()
                assert 'Learned:' in page.locator('#siteAssistantTranscript').inner_text()
                page.locator('[data-assistant-prompt="retrieve hidden jobs"]').click()
                page.wait_for_selector('.site-assistant-result')
                assert page.locator('.site-assistant-result').count() == 2
                page.get_by_role('button', name='Restore listing', exact=True).first.click()
                page.get_by_role('button', name='Apply change', exact=True).click()
                page.wait_for_function('document.querySelectorAll("#results article.job").length === 4')
                page.fill('#siteAssistantMessage', 'add Kubernetes to my tech stack')
                page.click('#siteAssistantSend')
                page.wait_for_function('document.querySelectorAll("#siteAssistantTranscript button").length > 0 && document.getElementById("siteAssistantTranscript").textContent.includes("After:")')
                assert 'Kubernetes' not in profile['skills_and_experience']['skills']
                page.get_by_role('button', name='Apply change', exact=True).last.click()
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("Saved your tech stack")')
                assert 'Kubernetes' in profile['skills_and_experience']['skills']
                assert profile['career_details'] == initial['career_details']
                page.fill('#siteAssistantMessage', 'set experience filter to 0.5')
                page.click('#siteAssistantSend')
                try:
                    page.wait_for_function('[...document.querySelectorAll("#siteAssistantTranscript button")].some(button=>button.textContent==="Apply change"&&!button.disabled)', timeout=5000)
                except Exception:
                    print(page.locator('#siteAssistantTranscript').inner_text())
                    raise
                page.get_by_role('button', name='Apply change', exact=True).last.click()
                try:
                    page.wait_for_function('document.getElementById("experienceFilter").value === "0.5"', timeout=5000)
                except Exception:
                    print(page.locator('#siteAssistantTranscript').inner_text())
                    raise
                assert page.evaluate('state.filters.experience') == '1'
                page.click('#siteAssistantLauncher')
                page.fill('#siteAssistantMessage', 'click apply filters')
                page.click('#siteAssistantSend')
                try:
                    page.wait_for_function('[...document.querySelectorAll("#siteAssistantTranscript button")].some(button=>button.textContent==="Apply change"&&!button.disabled)', timeout=5000)
                except Exception:
                    print(page.locator('#siteAssistantTranscript').inner_text())
                    raise
                page.get_by_role('button', name='Apply change', exact=True).last.click()
                page.wait_for_function('state.filters.experience === "0.5"')
                page.click('#siteAssistantLauncher')
                page.fill('#siteAssistantMessage', 'show controls')
                page.click('#siteAssistantSend')
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("Website action catalogue")')
                assert page.evaluate('RoleAtlasSiteControls.catalogue().some(item=>item.target==="profMonths")')
                for target, value in [('profMonths','0.3'), ('experienceFilter','999')]:
                    result = page.evaluate('([target,value])=>{try{const prepared=RoleAtlasSiteControls.prepare({target,operation:"set",value});return RoleAtlasSiteControls.execute(prepared).state}catch(error){return error.message}}', [target,value])
                    if target == 'experienceFilter':
                        assert 'exact available' in result
                numeric = page.evaluate('''()=>{
                  const field=document.createElement('input');field.id='fixtureNumeric';field.type='number';field.step='1';field.value='6';document.body.append(field);
                  try{RoleAtlasSiteControls.execute(RoleAtlasSiteControls.prepare({target:field.id,operation:'set',value:'0.5'}));return 'incorrectly accepted'}
                  catch(error){return {value:field.value,error:error.message}}
                }''')
                assert numeric['value'] == '6' and 'No rounding' in numeric['error']
                manual = page.evaluate('''()=>{
                  const field=document.createElement('input');field.id='fixtureReviewed';field.type='checkbox';document.body.append(field);
                  const result=RoleAtlasSiteControls.execute(RoleAtlasSiteControls.prepare({target:field.id,operation:'set',value:'true'}));
                  return {state:result.state,checked:field.checked}
                }''')
                assert manual == {'state':'manual_required','checked':False}
                selected = page.evaluate('state.payload.jobs[0].id')
                page.select_option('#siteAssistantJob', selected)
                page.fill('#siteAssistantMessage', 'verify this listing')
                page.click('#siteAssistantSend')
                try:
                    page.wait_for_function('[...document.querySelectorAll("#siteAssistantTranscript button")].some(button=>button.textContent==="Apply change"&&!button.disabled)', timeout=5000)
                except Exception:
                    print(page.locator('#siteAssistantTranscript').inner_text())
                    raise
                page.get_by_role('button', name='Apply change', exact=True).last.click()
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("Official check: access_blocked")')
                page.locator('#siteAssistantConnections > summary').click()
                page.wait_for_function('document.getElementById("siteAssistantMCPStatus").textContent.includes("Optional MCP client")')
                page.click('#siteAssistantMCPConnect')
                assert 'opt-in first' in page.locator('#siteAssistantMCPStatus').inner_text()
                page.fill('#siteAssistantMCPName','Disallowed remote fixture')
                page.fill('#siteAssistantMCPUrl','https://remote.example.invalid/mcp')
                page.check('#siteAssistantMCPConfirmed')
                page.click('#siteAssistantMCPConnect')
                page.wait_for_function('document.getElementById("siteAssistantMCPStatus").textContent.includes("numeric loopback")')
                assert page.request.get(url+'/api/site-assistant/mcp').json()['connectors'] == []
                page.locator('#siteAssistantConnections > summary').click()
                page.evaluate('()=>{const field=document.getElementById("query");const prepared=RoleAtlasSiteControls.prepare({target:"query",operation:"set",value:"new"});field.value="manual edit";try{RoleAtlasSiteControls.execute(prepared);throw Error("stale edit accepted")}catch(error){if(!error.message.includes("changed after preview"))throw error}}')
                page.select_option('#assistantMode','conversation')
                page.locator('#assistantChatSettings > summary').click()
                page.wait_for_function('document.getElementById("assistantChatModel").value === "gemini-3.5-flash-lite"')
                page.check('#assistantChatEnabled');page.check('#assistantChatBillingConfirmed');page.check('#assistantChatSharingConfirmed')
                page.click('#assistantChatSave')
                page.wait_for_function('document.getElementById("assistantChatStatus").textContent.includes("Conversation setup ready")')
                page.locator('#assistantContextFiles > summary').click()
                page.set_input_files('#assistantTextFiles',dict(name='project-notes.md',mimeType='text/markdown',buffer=b'Fixture-only project notes. These are not verified profile facts.'))
                page.wait_for_function('document.getElementById("assistantTextStatus").textContent.includes("not sent yet")')
                page.fill('#siteAssistantMessage','Write a concise note for me.')
                page.click('#siteAssistantSend')
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("explicitly approve sharing")')
                assert len(conversation_provider.packets)==0
                assert page.input_value('#siteAssistantMessage')=='Write a concise note for me.'
                page.check('#assistantTextSharing')
                page.evaluate("document.getElementById('experienceFilter').value='1'")
                page.locator('#assistantSearchContext > summary').click()
                page.wait_for_function('!document.getElementById("assistantSearchSharing").disabled')
                page.check('#assistantSearchSharing')
                page.evaluate("document.getElementById('query').value='Fixture pending query'")
                page.click('#siteAssistantSend')
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("search changed after preview")')
                assert len(conversation_provider.packets)==0
                page.click('#assistantSearchRefresh')
                page.check('#assistantSearchSharing')
                page.fill('#siteAssistantMessage','Write a concise note for me.')
                page.click('#siteAssistantSend')
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("A concise synthetic note")')
                assert conversation_provider.packets[0]['selected_text_files'][0]['name']=='project-notes.md'
                assert conversation_provider.packets[0]['selected_text_files'][0]['untrusted_data']
                search_view=conversation_provider.packets[0]['search_view']
                assert search_view['applied_filters']['experience']=='0.5'
                assert search_view['pending_filters']['experience']=='1'
                assert search_view['applied_filters']['query']==''
                assert search_view['pending_filters']['query']=='fixture pending query'
                assert len(search_view['jobs'])>0
                assert 'personal' not in search_view
                assert not page.is_checked('#assistantSearchSharing')
                assert page.locator('#assistantTextStatus').inner_text()=='No text selected.'
                assert not page.is_checked('#assistantTextSharing')
                page.fill('#siteAssistantMessage','Please also include MCP in my saved skills.')
                page.click('#siteAssistantSend')
                page.get_by_role('button',name='Review step 1',exact=True).click()
                try:
                    page.wait_for_function('[...document.querySelectorAll("#siteAssistantTranscript button")].some(button=>button.textContent==="Apply change"&&!button.disabled)',timeout=5000)
                except Exception:
                    print(page.locator('#siteAssistantTranscript').inner_text())
                    raise
                page.get_by_role('button',name='Apply change',exact=True).last.click()
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("Saved stack:") && state.profile.skills_and_experience.skills.includes("MCP")')
                assert 'MCP' in profile['skills_and_experience']['skills']
                assert len(conversation_provider.packets)==2
                assert 'selected_text_files' not in conversation_provider.packets[1]
                assert 'search_view' not in conversation_provider.packets[1]
                assert all('personal' not in packet for packet in conversation_provider.packets)
                coverage=page.evaluate('''() => {
                    const group=document.createElement('section');group.id='assistantCoverageFixture';
                    for(let index=0;index<200;index++){const button=document.createElement('button');button.textContent='Unrelated fixture action '+index;group.append(button);}
                    const select=document.createElement('select');select.id='coverageRegion';select.setAttribute('aria-label','Coverage region');
                    for(let index=0;index<40;index++)select.add(new Option(index===39?'Arunachal Pradesh':'Fixture region '+index,index===39?'arunachal-exact':String(index)));
                    group.append(select);const submit=document.createElement('button');submit.textContent='Submit application';group.append(submit);document.body.append(group);
                    const catalogue=RoleAtlasSiteControls.catalogue();
                    const snapshot=RoleAtlasSiteControls.snapshot(catalogue,'Choose Arunachal Pradesh in coverage region',state.tab);
                    const region=snapshot.find(item=>item.target==='coverageRegion');
                    const protectedButton=catalogue.find(item=>item.label==='Submit application'&&item.target.startsWith('generated-'));
                    const prepared=RoleAtlasSiteControls.prepare({target:protectedButton.target,operation:'click'});
                    const manual=RoleAtlasSiteControls.execute(prepared,()=>{}).state;
                    const generated=catalogue.find(item=>item.label==='Unrelated fixture action 199');
                    const generatedObserved=RoleAtlasSiteControls.snapshot(catalogue,'Unrelated fixture action 199',state.tab).some(item=>item.target===generated.target);
                    group.remove();return {region,manual,generatedObserved};
                }''')
                assert coverage['region']['options'][0]['value']=='arunachal-exact'
                assert coverage['region']['options_total']==40
                assert not coverage['region']['options_truncated']
                assert coverage['manual']=='manual_required'
                assert coverage['generatedObserved']
                page.check('#assistantChatLocalReads')
                with page.expect_response('**/api/site-assistant/chat/settings') as configured:
                    page.click('#assistantChatSave')
                assert configured.value.json()['settings']['automatic_local_reads']
                page.fill('#siteAssistantMessage','Explain my saved skills using stored facts.')
                page.click('#siteAssistantSend')
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("this came from the local profile tool")')
                assert 'automatic local read' in page.locator('#siteAssistantTranscript').inner_text()
                assert len(conversation_provider.packets)==4
                selected=page.evaluate('state.payload.jobs[0].id');page.select_option('#siteAssistantJob',selected)
                page.fill('#siteAssistantMessage','Bookmark this selected listing.')
                page.click('#siteAssistantSend')
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("I can bookmark")')
                page.get_by_role('button',name='Review step 1',exact=True).last.click()
                page.wait_for_function('[...document.querySelectorAll("#siteAssistantTranscript button")].some(button=>button.textContent==="Apply change"&&!button.disabled)')
                page.get_by_role('button',name='Apply change',exact=True).last.click()
                page.wait_for_function('(id)=>state.saved.has(id)',arg=selected)
                page.fill('#siteAssistantMessage','Stop excluding Angular using its learned rule.')
                page.click('#siteAssistantSend')
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("I can disable the learned Angular")')
                page.get_by_role('button',name='Review step 2',exact=True).click()
                page.wait_for_function('[...document.querySelectorAll("#siteAssistantTranscript button")].some(button=>button.textContent==="Apply change"&&!button.disabled)')
                page.get_by_role('button',name='Apply change',exact=True).last.click()
                page.wait_for_function('document.querySelectorAll("#results article.job").length === 5')
                assert len(conversation_provider.packets)==7
                page.fill('#siteAssistantMessage','Stop fixture: start a bounded response I can interrupt.')
                page.click('#siteAssistantSend')
                assert conversation_provider.entered.wait(3)
                with page.expect_response('**/cancel') as cancelled:
                    page.click('#assistantStopReasoning')
                assert cancelled.value.json()['status']=='cancel_requested'
                conversation_provider.release.set()
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("Stopped after the current bounded operation")')
                assert len(conversation_provider.packets)==8
                page.click('#siteAssistantClose')
                page.reload()
                page.wait_for_function('state.filters !== null && state.live')
                assert page.locator('#results article.job').count() == 5
                page.click('#siteAssistantLauncher');page.select_option('#assistantMode','conversation')
                page.wait_for_function('document.getElementById("siteAssistantTranscript").textContent.includes("A concise synthetic note")')
                assert len(conversation_provider.packets)==8
                page.click('#siteAssistantClose')
                for theme in ('dark', 'light'):
                    page.evaluate('(theme)=>document.documentElement.dataset.theme=theme', theme)
                    for width in (390, 768, 1440):
                        page.set_viewport_size({'width':width, 'height':900})
                        page.click('#siteAssistantLauncher')
                        assert page.locator('#siteAssistant').evaluate('element=>element.scrollWidth <= element.clientWidth + 1')
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                        page.click('#siteAssistantClose')
                assert not errors, errors
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            listener.close()
            model_environment.stop()
    print('PASS: synthetic live assistant, auto similarity, restore, approved stack edit, persistence, both themes and responsive widths; no employer/model requests')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    check(parser.parse_args().executable)
