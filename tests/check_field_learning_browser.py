"""Actual guarded runtime plus a synthetic popup/local-learning service; no live sites."""
import argparse
import tempfile
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

BASE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(BASE))
from engine.discovery import DiscoveryStore
from engine.field_learning import FieldLearning
from engine.profile_sync import ProfileSync
from api.field_learning import learning_router
from api.profile_sync import profile_sync_router

FORM='''<form><h2>Job application</h2><label>Candidate contact<input id="contact"></label><label>School or University<input id="school"></label><label>Years of Python experience<input id="python" type="number" step="0.5"></label><label>Expected salary<input id="salary"></label><button type="submit">Submit application</button></form><script>window.submits=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submits++;};</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable',required=True);args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        store=DiscoveryStore(Path(directory)/'jobs.db');learning=FieldLearning(store);pairing=ProfileSync(store)
        extension='chrome-extension://'+'a'*32;token=pairing.pair(extension,pairing.challenge()['code'])['token']
        profile=dict(personal=dict(email='fixture@example.invalid',full_name='Fixture Candidate'),education={},career_details={},skills_and_experience={})
        async def save(updated):profile.clear();profile.update(updated)
        app=FastAPI();app.include_router(learning_router(lambda:learning,lambda:pairing,lambda:profile,save));app.include_router(profile_sync_router(lambda:pairing,lambda:profile))
        with TestClient(app) as client,sync_playwright() as runner:
            browser=runner.chromium.launch(headless=True,executable_path=args.executable)
            form=browser.new_page();form.route('**/*',lambda route:route.fulfill(status=200,content_type='text/html',body=FORM));form.goto('https://employer.example.invalid/apply')
            for name in ('rules.js','controls.js','autofill.js'):form.add_script_tag(content=(BASE/'extension'/name).read_text())
            plan=form.evaluate('profile=>WranglerApply.preview(profile)',{'schema_version':1,'fields':{'email':'fixture@example.invalid'}})
            metadata=form.evaluate('token=>WranglerApply.describeLearning({token})',plan['token'])['fields']
            questions=learning.observe('https://employer.example.invalid/apply',metadata)
            contact=next(q for q in questions if next(f for f in metadata if f['id']==q['field_id'])['label']=='Candidate contact')
            python=next(q for q in questions if next(f for f in metadata if f['id']==q['field_id'])['label']=='Years of Python experience')
            rules=[dict(field_id=contact['field_id'],**learning.approve(contact['question_id'],1,'mapping','email')),dict(field_id=python['field_id'],**learning.approve(python['question_id'],1,'answer','0.5'))]
            plan=form.evaluate('request=>WranglerApply.applyLearning(request)',dict(token=plan['token'],rules=rules))
            assert len(plan['fields'])==2 and all(field['review_required'] for field in plan['fields'])
            assert form.input_value('#contact')==form.input_value('#python')==''
            request=dict(token=plan['token'],ids=[field['id'] for field in plan['fields']],approved=False)
            assert form.evaluate('request=>WranglerApply.fill(request)',request)['status']=='handoff'
            result=form.evaluate('request=>WranglerApply.fill(request)',{**request,'approved':True})
            assert len(result['filled'])==2 and form.input_value('#python')=='0.5'
            assert form.input_value('#salary')=='' and form.evaluate('window.submits')==0

            popup=browser.new_page();errors=[];popup.on('pageerror',lambda error:errors.append(str(error)))
            popup.add_init_script('''
              window.fills=0;window.currentProfile=null;window.rules=[];
              window.chrome={runtime:{id:'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',getManifest:()=>({version:'0.7.0'})},permissions:{request:async()=>true},tabs:{query:async()=>[{id:42,url:'https://employer.example.invalid/new-role',title:'Fixture'}],onActivated:{addListener:()=>{}},onUpdated:{addListener:()=>{}}},
                storage:{local:{get:async()=>({roleatlasConnection:{token:TOKEN}}),set:async()=>{},setAccessLevel:async()=>{}},session:{get:async()=>({}),remove:async()=>{},set:async()=>{}}},scripting:{executeScript:async request=>{
                  if(request.files)return [];const [action,value]=request.args;
                  const snapshot=()=>({status:'preview',token:'fixture-plan',url:'https://employer.example.invalid/new-role',fields:[],manual:window.currentProfile.fields.institution?[]:[{id:'school',label:'School or University',reason:'No verified profile value for Institution',reason_code:'missing_profile_value',canMap:true}],message:'Fixture scan'});
                  if(action==='preview'){window.currentProfile=value;return [{result:snapshot()}];}
                  if(action==='describeLearning')return [{result:{status:'unresolved',fields:[{id:'school',label:'School or University',context:'Education',type:'text',role:'',adapter:'input',options:[],constraints:[],suggested_key:'institution',reason_code:'missing_profile_value'}]}}];
                  if(action==='applyLearning')return [{result:snapshot()}];
                  if(action==='fill'){window.fills++;return [{result:{filled:[]}}];}return [{result:{status:'cancelled'}}];
                }}};
            '''.replace('TOKEN',repr(token)))
            def route(route):
                request=route.request
                if request.url.startswith('http://127.0.0.1:8011/api/'):
                    headers={'Access-Control-Allow-Origin':'https://extension-fixture.invalid','Access-Control-Allow-Headers':'Authorization,Content-Type,X-RoleAtlas-Extension','Access-Control-Allow-Methods':'GET,POST'}
                    if request.method=='OPTIONS':route.fulfill(status=204,headers=headers);return
                    path='/api/'+request.url.split('/api/',1)[1]
                    response=client.request(request.method,path,content=request.post_data,headers={**{key:value for key,value in request.headers.items() if key in ('authorization','content-type','x-roleatlas-extension')},'Origin':extension})
                    route.fulfill(status=response.status_code,body=response.content,content_type='application/json',headers=headers)
                else:
                    name=request.url.rsplit('/',1)[-1]
                    if name in ('popup.html','popup.css','popup.js','popup-layout.js','rules.js','profile-sync.js','field-learning.js','automatic-sites.js'):route.fulfill(path=BASE/'extension'/name)
                    else:route.fulfill(status=204)
            popup.route('**/*',route);popup.goto('https://extension-fixture.invalid/popup.html')
            popup.wait_for_function('!document.getElementById("preview").disabled');popup.click('#preview')
            popup.locator('#optional-questions').evaluate('node=>node.open=true')
            button=popup.get_by_role('button',name='Save missing detail to my website profile');button.wait_for()
            box=button.locator('..');box.locator('input[type=text]').fill('Fixture University')
            button.click();assert not profile['education'].get('institution')
            box.locator('input[type=checkbox]').check();button.click()
            popup.wait_for_function("window.currentProfile.fields.institution==='Fixture University'")
            assert profile['education']['institution']=='Fixture University'
            assert popup.evaluate('window.fills')==0
            form.set_content('''<form><div data-automation-id="workExperience-1"><h3>Work experience 1</h3><label>Job title<input id="past-title" required></label><label>Company<input id="past-company" required></label></div><div data-automation-id="education-1"><h3>Education 1</h3><label>School<input id="past-school" required></label></div><button type="submit">Submit application</button></form>''')
            history=form.evaluate('''()=>{
              const preview=WranglerApply.preview({schema_version:1,fields:{current_job_title:'Current fixture role',institution:'Current fixture university'}});
              return {preview,described:WranglerApply.describeLearning({token:preview.token}).fields};
            }''')
            assert len(history['preview']['fields'])==0
            assert all(field['reason_code']=='history_review' and not field['canMap'] for field in history['preview']['manual'])
            assert {field['history_scope']['kind'] for field in history['described']}=={'employment','education'}
            history_questions=learning.observe('https://employer.example.invalid/apply',history['described'])
            assert all(question['needs_history'] and not question['can_map'] and not question['can_answer'] for question in history_questions)
            for enabled in (False,True):
                popup.evaluate('''async ({history,enabled})=>{
                  const snapshot={...history.preview,token:'fixture-plan',url:'https://employer.example.invalid/new-role'};
                  document.getElementById('learning-enable').checked=enabled;
                  chrome.scripting.executeScript=async request=>{
                    if(request.files)return [];
                    const [action]=request.args;
                    if(action==='describeLearning')return [{result:{status:'unresolved',fields:history.described}}];
                    throw Error('Unexpected history operation: '+action);
                  };
                  await RoleAtlasLearning.inspect(snapshot);
                }''',dict(history=history,enabled=enabled))
                questions=popup.locator('#learning-questions')
                assert questions.locator('.manual-field').count()==2
                assert 'Work history entry 1' in questions.inner_text() and 'Education history entry 1' in questions.inner_text()
                assert 'Job title' in questions.inner_text() and 'Company' in questions.inner_text() and 'School' in questions.inner_text()
                assert questions.locator('a[href="http://127.0.0.1:8011/#profile"]').count()==2
                assert questions.locator('input,select,button').count()==0
                assert popup.evaluate('window.fills')==0
            assert form.input_value('#past-title')==form.input_value('#past-company')==form.input_value('#past-school')==''
            assert not errors,errors
            browser.close()
    print('PASS: explicit missing-info prompt/save/rescan, grouped numbered-history questions with learning on/off, no global history mapping, guarded learned answers, no automatic fills/submissions')


if __name__=='__main__':main()
