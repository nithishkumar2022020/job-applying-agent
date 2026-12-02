"""Real private answer API with mocked Chrome transport; actual runtime tested separately."""
import argparse
import json
import tempfile
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from api.form_answers import form_answers_router
from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers
from engine.profile_sync import ProfileSync

BASE=Path(__file__).resolve().parent.parent
PROFILE=dict(education=dict(degree='B.Tech',field_of_study='ECE'),skills_and_experience=dict(full_time_months=6,skills=['Python']))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory,sync_playwright() as runner:
        store=DiscoveryStore(Path(directory)/'fixture.db');documents=ApplicationDocuments(Path(directory),store,lambda:PROFILE)
        answers=FormAnswers(store,lambda:PROFILE,documents)
        app=FastAPI();app.include_router(form_answers_router(lambda:answers,lambda:ProfileSync(store)))
        with TestClient(app) as client:
            browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
            page=browser.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
            def route(request):
                path=request.request.url.split('8011')[-1]
                if '/api/agent/answers/' in path:
                    response=client.request(request.request.method,path,content=request.request.post_data,headers={'Origin':'http://testserver','Content-Type':'application/json'})
                    request.fulfill(status=response.status_code,content_type='application/json',body=response.content)
                elif path.endswith('.css'):request.fulfill(content_type='text/css',body='')
                else:request.fulfill(content_type='text/html',body='<title>Answer fixture</title><div id="question-slot"></div>')
            page.route('**/*',route)
            page.goto('http://127.0.0.1:8011/answer-fixture')
            page.evaluate('''() => {
              window.filling=false;window.finalBusy=false;window.fills=[];
              window.activeTab=async()=>({id:42,url:'https://employer.example.invalid/apply/123'});
              window.clearFinalApproval=()=>{};window.clearAttachmentApproval=()=>{};window.invalidate=()=>{};
              window.RoleAtlasProfileSync={connected:()=>true,check:async()=>false,headers:()=>({})};
              window.chrome={scripting:{executeScript:async request=>{
                if(request.files)return [];
                const [action,argument]=request.args;
                if(action==='scan')return [{result:{status:'scanned',token:'fixture-token',url:'https://employer.example.invalid/apply/123',fields:[{id:'intro',label:'Tell us about yourself',context:'',type:'textarea',required:true,options:[],max_length:2000}]}}];
                if(action==='fill'){window.fills.push(argument);return [{result:{filled:['Tell us about yourself'],skipped:[],message:'Review. No submission.'}}];}
                return [{result:{}}];
              }}};
            }''')
            page.add_script_tag(content=(BASE/'extension/answer-drafts.js').read_text())
            page.locator('#answer-drafts').evaluate('element=>element.open=true')
            page.locator('#answer-scan').click()
            page.get_by_label('Draft answer: Tell us about yourself').wait_for()
            assert page.locator('#answer-fill').is_disabled()
            card=page.locator('#answer-cards .manual-field')
            card.locator('input[type=checkbox]').check();card.get_by_role('button',name='Approve this answer').click()
            page.get_by_role('button',name='Update approved answer').wait_for()
            page.get_by_label('Draft answer: Tell us about yourself').fill('I have 6 months of full-time experience and Python skills.')
            page.locator('#answer-fill-approve').check()
            assert page.locator('#answer-fill').is_disabled()
            card.locator('input[type=checkbox]').check();card.get_by_role('button',name='Update approved answer').click()
            page.wait_for_function("document.getElementById('answer-status').textContent.startsWith('Answer approved')")
            page.locator('#answer-fill-approve').check();page.locator('#answer-fill').click()
            page.wait_for_function('window.fills.length===1')
            assert page.evaluate('window.fills[0].draft.answers[0].answer')=='I have 6 months of full-time experience and Python skills.'
            assert not errors,errors
            browser.close()
    print('PASS: draft UI uses actual private API, per-answer approval, edited-answer invalidation, fresh backend read and separate fill approval; Chrome transport mocked')


if __name__=='__main__':main()
