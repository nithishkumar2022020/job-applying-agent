"""Wizard controller UI approval, per-step refresh and bounded execution contracts."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE=Path(__file__).resolve().parent.parent


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with sync_playwright() as runner:
        browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        page=browser.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.route('**/*',lambda route:route.fulfill(content_type='text/html',body='<title>Fixture</title><div id=action-slot></div>'))
        page.goto('https://extension-fixture.invalid/popup')
        page.evaluate('''() => {
          window.filling=false;window.finalBusy=false;window.profile={schema_version:1,fields:{first_name:'Fixture'}};window.calls=[];window.refreshes=[];window.profileChanged=false;
          window.activeTab=async()=>({id:42,url:'https://employer.example.invalid/apply/1'});window.syncProfile=async strict=>{window.refreshes.push(strict===true);return !(strict&&window.profileChanged)};window.invalidate=()=>{};window.showProfile=()=>{};
          window.chrome={scripting:{executeScript:async request=>{
            if(request.files)return [];
            if(!request.args)return [{result:{}}];
            window.calls.push(request.args[0]);
            return [{result:window.calls.length%2?{state:'step_advanced',message:'Step advanced',filled:2,steps:1,rows_added:window.reportRows?3:0}:{state:'final_review',message:'Final review; submit yourself',filled:3,steps:0,rows_added:0}}];
          }}};
        }''')
        page.add_script_tag(content=(BASE/'extension/wizard-assistant.js').read_text());page.locator('#wizard-assistant').evaluate('node=>node.open=true')
        page.locator('#wizard-run').click();assert page.evaluate('window.calls.length')==0
        page.locator('#wizard-approve').check();page.locator('#wizard-run').click()
        page.wait_for_function("!document.getElementById('wizard-run').disabled")
        assert page.evaluate('window.calls.length')==2
        assert page.evaluate('window.refreshes')==[False,True,True]
        assert all(item['single_step'] is True and item['max_steps']==1 for item in page.evaluate('window.calls'))
        assert all(item['allow_history_rows'] is False for item in page.evaluate('window.calls'))
        assert '5 fields filled' in page.locator('#wizard-status').inner_text()
        assert 'submit yourself' in page.locator('#wizard-status').inner_text()
        page.evaluate('window.calls=[];window.refreshes=[];window.reportRows=true')
        page.locator('#wizard-approve').check();page.locator('#wizard-add-history').check();page.locator('#wizard-profile-choices').check();page.locator('#wizard-run').click()
        page.wait_for_function("!document.getElementById('wizard-run').disabled")
        assert all(item['allow_history_rows'] is True for item in page.evaluate('window.calls'))
        assert all(item['allow_profile_choices'] is True for item in page.evaluate('window.calls'))
        assert [item['max_history_rows'] for item in page.evaluate('window.calls')]==[5,2]
        assert '3 history rows added' in page.locator('#wizard-status').inner_text()
        assert not page.locator('#wizard-add-history').is_checked()
        assert not page.locator('#wizard-profile-choices').is_checked()
        page.evaluate('window.profileChanged=true;window.calls=[];window.refreshes=[]')
        page.locator('#wizard-approve').check();page.locator('#wizard-run').click()
        page.wait_for_function("!document.getElementById('wizard-run').disabled")
        assert page.evaluate('window.calls.length')==0
        assert 'profile changed' in page.locator('#wizard-status').inner_text()
        page.evaluate('''()=>{
          window.profileChanged=false;window.workerCalls=[];
          chrome.runtime={sendMessage:async message=>{
            window.workerCalls.push(message);
            if(message.type==='roleatlas-wizard-document-preview')return {status:'preview',token:'fixture-bundle',expires_at:Date.now()+120000,company:'Fixture',title:'Fixture role',fields:[{filename:'resume.pdf',label:'Resume PDF',bytes:20,sha256:'a'.repeat(64)}]};
            return {phase:message.type==='roleatlas-wizard-start'?'executing':'paused',running:message.type==='roleatlas-wizard-start',filled:2,steps:1,rows_added:0,message:'Background run status',missing:['Describe a project']};
          }};
        }''')
        page.locator('#wizard-approve').check();page.locator('#wizard-reuse-answers').check();page.locator('#wizard-run').click()
        page.wait_for_function("window.workerCalls.some(message=>message.type==='roleatlas-wizard-start')")
        assert page.locator('#wizard-run').is_disabled()
        assert not page.locator('#wizard-reloads').is_checked()
        assert not page.locator('#wizard-reuse-answers').is_checked()
        assert page.evaluate("window.workerCalls.find(message=>message.type==='roleatlas-wizard-start').reuse_approved_answers") is True
        page.locator('#wizard-stop').click();page.wait_for_function("!document.getElementById('wizard-run').disabled")
        assert page.evaluate("window.workerCalls.some(message=>message.type==='roleatlas-wizard-stop')")
        page.evaluate('''()=>{
          window.questionScans=0;const target=document.createElement('details');target.id='answer-drafts';
          const button=document.createElement('button');button.id='answer-scan';button.onclick=()=>window.questionScans++;target.append(button);document.body.append(target);
        }''')
        page.locator('#wizard-open-questions').click()
        assert page.locator('#answer-drafts').evaluate('node=>node.open')
        assert page.evaluate('window.questionScans')==1
        page.evaluate("window.RoleAtlasDocumentSync={forWizard:async()=>({approval_id:'fixture-approved'})}")
        page.locator('#wizard-preview-documents').click();page.wait_for_function("!document.getElementById('wizard-upload-approve').disabled")
        assert not page.locator('#wizard-upload-approve').is_checked()
        assert 'resume.pdf' in page.locator('#wizard-document-preview').inner_text()
        page.locator('#wizard-upload-approve').check();page.evaluate("document.dispatchEvent(new Event('roleatlas-documents-changed'))")
        assert page.locator('#wizard-upload-approve').is_disabled() and not page.locator('#wizard-upload-approve').is_checked()
        page.locator('#wizard-preview-documents').click();page.wait_for_function("!document.getElementById('wizard-upload-approve').disabled")
        page.locator('#wizard-approve').check();page.locator('#wizard-upload-approve').check();page.locator('#wizard-run').click()
        page.wait_for_function("window.workerCalls.some(message=>message.document_plan_token==='fixture-bundle')")
        assert page.evaluate("window.workerCalls.find(message=>message.document_plan_token==='fixture-bundle').upload_approved") is True
        assert not page.locator('#wizard-upload-approve').is_checked()
        page.locator('#wizard-stop').click();page.wait_for_function("!document.getElementById('wizard-run').disabled")
        assert not errors,errors
        browser.close()
    print('PASS: explicit wizard approval, one-step execution, refresh before every step, final-review handoff and changed-profile pause; Chrome transport mocked')


if __name__=='__main__':main()
