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
            return [{result:window.calls.length%2?{state:'step_advanced',message:'Step advanced',filled:2,steps:1}:{state:'final_review',message:'Final review; submit yourself',filled:3,steps:0}}];
          }}};
        }''')
        page.add_script_tag(content=(BASE/'extension/wizard-assistant.js').read_text());page.locator('#wizard-assistant').evaluate('node=>node.open=true')
        page.locator('#wizard-run').click();assert page.evaluate('window.calls.length')==0
        page.locator('#wizard-approve').check();page.locator('#wizard-run').click()
        page.wait_for_function("!document.getElementById('wizard-run').disabled")
        assert page.evaluate('window.calls.length')==2
        assert page.evaluate('window.refreshes')==[False,True,True]
        assert all(item['single_step'] is True and item['max_steps']==1 for item in page.evaluate('window.calls'))
        assert '5 fields filled' in page.locator('#wizard-status').inner_text()
        assert 'submit yourself' in page.locator('#wizard-status').inner_text()
        page.evaluate('window.profileChanged=true;window.calls=[];window.refreshes=[]')
        page.locator('#wizard-approve').check();page.locator('#wizard-run').click()
        page.wait_for_function("!document.getElementById('wizard-run').disabled")
        assert page.evaluate('window.calls.length')==0
        assert 'profile changed' in page.locator('#wizard-status').inner_text()
        assert not errors,errors
        browser.close()
    print('PASS: explicit wizard approval, one-step execution, refresh before every step, final-review handoff and changed-profile pause; Chrome transport mocked')


if __name__=='__main__':main()
