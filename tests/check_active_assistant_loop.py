"""Grounded assistant recipes to actual native fields; synthetic candidate only.

Default: scripted fixture planner. --interactive: an active assistant must read
the printed private loopback packet and POST a recipe before the request expires.
Neither mode calls Gemini or any other model endpoint.
"""
import argparse
import json
import socket
import tempfile
import threading
import time
from pathlib import Path

from fastapi import FastAPI
from playwright.sync_api import sync_playwright
import uvicorn

from api.form_answers import form_answers_router
from engine.answer_bridge import AnswerBridge
from engine.application_documents import ApplicationDocuments
from engine.apply_profile import export_apply_profile
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers
from engine.profile_sync import ProfileSync


BASE=Path(__file__).resolve().parent.parent
URL='https://employer.example.invalid/apply/senior-sales-3years'
PROFILE=dict(personal=dict(full_name='Fixture Candidate',email='candidate@example.invalid'),education=dict(degree='B.Tech',field_of_study='ECE'),skills_and_experience=dict(full_time_months=6,skills=['Python','RAG']))
FORM='''<title>Synthetic 3+ year senior sales test — no submission</title><form>
<label>Full name<input id=fullname required></label><label>Email<input id=email type=email required></label>
<label>Years of full-time experience<input id=years type=number step=0.5 required></label>
<label>What practical work demonstrates your ability to measure retrieval quality?<textarea id=quality required></textarea></label>
<label>What is your availability for a weekly overnight shift?<textarea id=shift required></textarea></label>
<label>I certify my answers<input id=consent type=checkbox required></label><button type=submit>Submit application</button></form>
<script>window.submissions=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submissions++};</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');parser.add_argument('--interactive',action='store_true');args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory,sync_playwright() as runtime:
        root=Path(directory);store=DiscoveryStore(root/'fixture.db');documents=ApplicationDocuments(root,store,lambda:PROFILE)
        inventory=documents.seed(0);confirmed=[]
        for title,statement in [('Retrieval evaluator','Built a retrieval-quality evaluation service with Python and RAG.'),('Portfolio','Built a portfolio interface with accessible navigation.')]:
            inventory=documents.add_fact(inventory['revision'],'project',title,statement);confirmed.append(inventory['facts'][-1]['id'])
        documents.confirm(inventory['revision'],confirmed)
        answers=FormAnswers(store,lambda:PROFILE,documents);bridge=AnswerBridge(store,answers)
        app=FastAPI();app.include_router(form_answers_router(lambda:answers,lambda:ProfileSync(store),lambda:bridge))
        server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=0,log_level='error'))
        listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(16)
        address='http://127.0.0.1:'+str(listener.getsockname()[1]);thread=threading.Thread(target=server.run,kwargs=dict(sockets=[listener]),daemon=True);thread.start()
        browser=None
        try:
            for attempt in range(100):
                if server.started:break
                time.sleep(.02)
            assert server.started
            browser=runtime.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
            page=browser.new_page();traffic=[]
            def route(request):
                traffic.append((request.request.method,request.request.url))
                if request.request.url==URL:request.fulfill(content_type='text/html',body=FORM)
                else:request.abort()
            page.route('**/*',route);page.goto(URL)
            for filename in ('rules.js','controls.js','autofill.js','answer-runtime.js','wizard.js'):page.add_script_tag(content=(BASE/'extension'/filename).read_text())
            known=page.evaluate('profile=>WranglerApply.preview(profile)',export_apply_profile(PROFILE))
            page.evaluate('request=>WranglerApply.fill(request)',dict(token=known['token'],ids=[item['id'] for item in known['fields'] if not item['review_required']],approved=True,known_first=True,manual_trigger=True))
            assert page.locator('#years').input_value()=='0.5'
            scan=page.evaluate('RoleAtlasAnswerRuntime.scan()');draft=answers.create(URL,scan['fields'])
            assert len(draft['answers'])==2 and all(item['state']=='missing' for item in draft['answers'])
            task=bridge.request(draft['id'],draft['revision'],True);packet=bridge.packet(task['id'])
            if args.interactive:
                print('ACTIVE_ASSISTANT_FIXTURE '+json.dumps(dict(api_base=address,origin=address,packet=packet)),flush=True)
                deadline=time.monotonic()+180
                while time.monotonic()<deadline:
                    state=bridge.status(task['id'])
                    if state['status']!='pending':break
                    page.wait_for_timeout(100)
                else:raise AssertionError('Active assistant did not respond before fixture timeout')
                assert state['status']=='completed',state
            else:
                fact=next(item for item in packet['facts'] if 'retrieval-quality' in item['text'])
                bridge.respond(task['id'],task['revision'],[dict(field_id=item['id'],action='facts' if 'retrieval quality' in item['label'] else 'ask_user',fact_ids=[fact['id']] if 'retrieval quality' in item['label'] else [],job_evidence_ids=[]) for item in packet['fields']])
            draft=answers.get(draft['id']);quality=next(item for item in draft['answers'] if 'retrieval quality' in item['field']['label']);shift=next(item for item in draft['answers'] if 'overnight shift' in item['field']['label'])
            assert quality['state']=='proposed' and quality['review_required'] and 'retrieval-quality' in quality['answer']
            assert shift['state']=='missing' and shift['answer'] is None and shift['question']
            assert all(item['state']!='approved' for item in draft['answers']) and draft['external_model_calls']==0
            assert page.locator('#quality').input_value()==page.locator('#shift').input_value()==''
            draft=answers.approve(draft['id'],draft['revision'],quality['field']['id'],truth_confirmed=True)
            draft=answers.approve(draft['id'],draft['revision'],shift['field']['id'],'I am not available for overnight work in this synthetic fixture.',True)
            result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=dict(url=draft['url'],answers=draft['answers']),approved=True))
            assert len(result['filled'])==2,result
            assert 'retrieval-quality' in page.locator('#quality').input_value() and 'portfolio' not in page.locator('#quality').input_value().lower()
            assert page.locator('#shift').input_value().startswith('I am not available') and page.locator('#years').input_value()=='0.5'
            final=page.evaluate('RoleAtlasWizard.inspect()');assert final['state']=='final_review' and final['missing'],final
            assert not page.locator('#consent').is_checked() and page.evaluate('window.submissions')==0
            assert traffic==[('GET',URL)],traffic
            print('PASS: '+('active assistant' if args.interactive else 'scripted fixture planner')+' selects confirmed facts, unknown detail asks candidate, separate review fills native fields and leaves consent/Submit untouched; no model API or live employer calls',flush=True)
        finally:
            if browser:browser.close()
            server.should_exit=True;thread.join(timeout=5);listener.close()


if __name__=='__main__':main()
