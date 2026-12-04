"""Private bridge API + real popup assets; Chrome field transport is mocked."""
import argparse
import json
import tempfile
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from api.form_answers import form_answers_router
from engine.answer_bridge import AnswerBridge
from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers
from engine.profile_sync import ProfileSync


BASE=Path(__file__).resolve().parent.parent
PROFILE=dict(personal=dict(full_name='Fixture Candidate',email='private@example.invalid'),education=dict(degree='B.Tech',field_of_study='ECE'),skills_and_experience=dict(full_time_months=6,skills=['Python','RAG']))
QUALITY='What practical work demonstrates your ability to measure retrieval quality?'
SHIFT='What is your availability for a weekly overnight shift?'
HEADERS={'Origin':'http://testserver'}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory,sync_playwright() as runtime:
        root=Path(directory);store=DiscoveryStore(root/'fixture.db');documents=ApplicationDocuments(root,store,lambda:PROFILE)
        inventory=documents.seed(0);inventory=documents.add_fact(inventory['revision'],'project','Retrieval evaluation','Built a retrieval-quality evaluation service with Python and RAG.')
        documents.confirm(inventory['revision'],[inventory['facts'][-1]['id']])
        answers=FormAnswers(store,lambda:PROFILE,documents);bridge=AnswerBridge(store,answers)
        app=FastAPI();app.include_router(form_answers_router(lambda:answers,lambda:ProfileSync(store),lambda:bridge))
        with TestClient(app) as client:
            browser=runtime.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
            page=browser.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
            def route(request):
                path=request.request.url.split('8011')[-1]
                if '/api/agent/answers/' in path:
                    response=client.request(request.request.method,path,content=request.request.post_data,headers={**HEADERS,'Content-Type':'application/json'})
                    request.fulfill(status=response.status_code,content_type='application/json',body=response.content)
                elif path.endswith('.css'):request.fulfill(content_type='text/css',body='')
                else:request.fulfill(content_type='text/html',body='<title>Private bridge fixture</title><div id="question-slot"></div>')
            page.route('**/*',route);page.goto('http://127.0.0.1:8011/fixture')
            fields=[dict(id=identifier,label=label,context='',type='textarea',required=True,options=[],max_length=2000) for identifier,label in [('quality',QUALITY),('shift',SHIFT)]]
            page.evaluate('''fields=>{
              window.filling=false;window.finalBusy=false;window.fills=[];
              window.activeTab=async()=>({id:42,url:'https://employer.example.invalid/apply/fixture'});
              window.clearFinalApproval=()=>{};window.clearAttachmentApproval=()=>{};window.invalidate=()=>{};
              window.RoleAtlasProfileSync={connected:()=>true,check:async()=>false,headers:()=>({})};
              window.chrome={scripting:{executeScript:async request=>{
                if(request.files)return [];
                const [action,argument]=request.args;
                if(action==='scan')return [{result:{status:'scanned',token:crypto.randomUUID(),expires_at:Date.now()+300000,url:'https://employer.example.invalid/apply/fixture',fields}}];
                if(action==='fill'){window.fills.push(argument);return [{result:{filled:fields.map(item=>item.label),skipped:[],message:'No submission.'}}];}
                return [{result:{}}];
              }}};
            }''',fields)
            for name in ('assistant-bridge.js','answer-drafts.js'):page.add_script_tag(content=(BASE/'extension'/name).read_text())
            page.locator('#answer-drafts').evaluate('node=>node.open=true')
            page.locator('#active-assistant').evaluate('node=>node.open=true')
            def start():
                page.locator('#answer-scan').click();page.get_by_label('Draft answer: '+QUALITY).wait_for()
                page.locator('#assistant-bridge-consent').check();page.locator('#assistant-bridge-request').click()
                page.wait_for_function("document.getElementById('assistant-bridge-status').textContent.startsWith('Waiting for')")
                tasks=client.get('/api/agent/answers/assistant/pending',headers=HEADERS).json()['tasks']
                assert len(tasks)==1,tasks
                return tasks[0]
            task=start()
            assert page.get_by_label('Draft answer: '+QUALITY).is_disabled() and page.locator('#answer-fill').is_disabled()
            packet=client.get('/api/agent/answers/assistant/packet/'+task['id'],headers=HEADERS).json()
            assert 'private@example.invalid' not in json.dumps(packet)
            fact=next(item for item in packet['facts'] if 'retrieval-quality' in item['text'])
            plans=[dict(field_id=item['id'],action='facts' if item['id']=='quality' else 'ask_user',fact_ids=[fact['id']] if item['id']=='quality' else [],job_evidence_ids=[]) for item in packet['fields']]
            response=client.post('/api/agent/answers/assistant/respond',headers=HEADERS,json=dict(task_id=task['id'],revision=task['revision'],plans=plans))
            assert response.status_code==200,response.text
            page.wait_for_function("document.getElementById('assistant-bridge-status').textContent.startsWith('Assistant proposals are ready')")
            assert 'retrieval-quality' in page.get_by_label('Draft answer: '+QUALITY).input_value()
            assert page.get_by_label('Draft answer: '+SHIFT).input_value()==''
            assert 'truthful' in page.get_by_label('Draft answer: '+SHIFT).get_attribute('placeholder')
            assert not page.locator('#answer-fill-approve').is_checked() and page.locator('#answer-fill').is_disabled()
            assert page.evaluate('window.fills.length')==0
            for label,value in [(QUALITY,None),(SHIFT,'I am not available for overnight work in this synthetic fixture.')]:
                card=page.locator('#answer-cards .manual-field').filter(has=page.get_by_label('Draft answer: '+label))
                if value:page.get_by_label('Draft answer: '+label).fill(value)
                card.locator('input[type=checkbox]').check();card.get_by_role('button',name='Approve this answer').click()
                page.wait_for_function("document.getElementById('answer-status').textContent.startsWith('Answer approved')")
            page.locator('#answer-fill-approve').check();page.locator('#answer-fill').click()
            page.wait_for_function('window.fills.length===1')
            assert page.evaluate("window.fills[0].draft.answers.every(item=>item.state==='approved'&&!item.review_required)&&!('context' in window.fills[0].draft)")
            task=start();page.locator('#assistant-bridge-cancel').click()
            page.wait_for_function("document.getElementById('answer-cards').children.length===0")
            page.wait_for_timeout(100)
            assert client.get('/api/agent/answers/assistant/task/'+task['id'],headers=HEADERS).json()['status']=='cancelled'
            page.locator('#answer-scan').click();page.get_by_label('Draft answer: '+QUALITY).fill('My unsaved explicit fixture answer.')
            page.locator('#assistant-bridge-consent').check();page.locator('#assistant-bridge-request').click()
            assert 'current edits' in page.locator('#assistant-bridge-status').inner_text()
            assert page.get_by_label('Draft answer: '+QUALITY).input_value()=='My unsaved explicit fixture answer.'
            page.locator('#answer-scan').click();page.get_by_label('Draft answer: '+QUALITY).wait_for()
            page.evaluate('''()=>{
              const original=window.fetch;
              window.holdBridgeCreate=true;window.bridgeResponseHeld=false;
              window.fetch=async(...parameters)=>{const response=await original(...parameters);if(String(parameters[0]).endsWith('/assistant/request')&&window.holdBridgeCreate){window.bridgeResponseHeld=true;await new Promise(resolve=>window.releaseBridgeCreate=resolve);}return response;};
            }''')
            page.locator('#assistant-bridge-consent').check();page.locator('#assistant-bridge-request').click()
            page.wait_for_function('window.bridgeResponseHeld===true')
            pending=client.get('/api/agent/answers/assistant/pending',headers=HEADERS).json()['tasks'];assert len(pending)==1
            page.locator('#answer-include-compensation').check();page.evaluate('window.releaseBridgeCreate()')
            page.wait_for_function("async identifier=>(await(await fetch('http://127.0.0.1:8011/api/agent/answers/assistant/task/'+identifier)).json()).status==='cancelled'",arg=pending[0]['id'])
            assert page.locator('#answer-cards').inner_text()=='' and page.evaluate('window.fills.length')==1
            assert not errors,errors
            browser.close()
    print('PASS: real private active-assistant API and popup consent, grounded proposal/unknown-question flow, separate approval/fill, cancellation and unsaved-edit protection; Chrome transport mocked, no model calls')


if __name__=='__main__':main()
