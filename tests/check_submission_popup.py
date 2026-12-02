"""Exercise explicit final approval UI with synthetic Chrome APIs; no submission."""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        page = browser.new_page()
        page.route('**/*', lambda route: route.fulfill(path=BASE / 'extension' / route.request.url.rsplit('/', 1)[-1]) if route.request.url.rsplit('/', 1)[-1] in ('popup.html', 'popup.js', 'popup-layout.js', 'popup.css', 'rules.js') else route.fulfill(status=204))
        page.add_init_script('''
          window.submitCalls=[];window.activeUrl='https://careers.example.invalid/application';window.sessionData=JSON.parse(localStorage.getItem('mockSession')||'{}');
          window.chrome={runtime:{id:'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',getManifest:()=>({version:'0.3.0'})},
            tabs:{query:async()=>[{id:42,url:window.activeUrl,title:'Fixture application'}],
              onActivated:{addListener:listener=>window.tabChanged=listener},onUpdated:{addListener:listener=>window.tabUpdated=listener}},
            permissions:{request:async()=>false},storage:{session:{get:async()=>window.sessionData,set:async values=>{Object.assign(window.sessionData,values);localStorage.setItem('mockSession',JSON.stringify(window.sessionData));},remove:async()=>{}}},
            scripting:{executeScript:async request=>{
              if(request.files)return [];
              const [action,args]=request.args;
              if(action==='preview')return [{result:window.handoff?{status:'handoff',message:'Submit manually'}:
                {status:'preview',token:'fixture-token',expires_in_seconds:60,button_label:'Submit application',form_action:window.activeUrl,control_count:8,message:'Review all details'}}];
              if(action==='submit'){window.submitCalls.push(args);return [{result:{status:'submission_attempted_unconfirmed',message:'One approved click attempted. No confirmation inferred.'}}];}
              return [{result:{status:'cancelled'}}];
            }}};
        ''')
        errors = []
        page.on('pageerror', lambda error: errors.append(error.stack or str(error)))
        page.goto('https://extension-fixture.invalid/popup.html')
        page.locator('summary').filter(has_text='Final submission').click()
        assert page.locator('#submission-send').is_disabled()
        assert page.locator('#submission-approve').is_disabled()
        page.locator('#submission-preview').click()
        page.wait_for_function('!finalBusy')
        assert page.locator('#submission-send').is_disabled()
        assert 'Fixture application' in page.locator('#submission-status').inner_text()
        assert page.evaluate('window.submitCalls.length') == 0
        page.locator('#submission-approve').check()
        page.locator('#submission-send').click()
        page.wait_for_function('!finalBusy')
        assert page.evaluate('window.submitCalls') == [{'token': 'fixture-token', 'approved': True}]
        assert page.locator('#submission-send').is_disabled()
        assert page.locator('#submission-approve').is_disabled()
        assert 'No confirmation inferred' in page.locator('#submission-status').inner_text()
        assert 'click attempted; confirmation unknown' in page.locator('#submission-history').inner_text()
        activity = page.evaluate('window.sessionData.lastSubmission')
        assert set(activity) == {'at', 'site', 'state'}
        assert activity['site'] == 'https://careers.example.invalid'

        page.locator('#submission-preview').click()
        page.wait_for_function('!finalBusy')
        page.locator('#submission-approve').check()
        page.locator('#submission-cancel').click()
        assert page.locator('#submission-send').is_disabled()
        assert page.evaluate('window.submitCalls.length') == 1

        page.locator('#submission-preview').click()
        page.wait_for_function('!finalBusy')
        page.locator('#submission-approve').check()
        page.evaluate('window.tabUpdated(42,{url:"https://careers.example.invalid/other"})')
        assert page.locator('#submission-send').is_disabled()

        page.evaluate('window.handoff=true')
        page.locator('#submission-preview').click()
        page.wait_for_function('!finalBusy')
        assert page.locator('#submission-approve').is_disabled()
        assert 'Submit manually' in page.locator('#submission-status').inner_text()
        assert not errors, errors
        page.evaluate('''() => {
          window.observationCalls=[];
          window.fetch=async(url,options)=>{window.observationCalls.push({url,body:JSON.parse(options.body)});return {ok:true,json:async()=>({recorded:true})};};
        }''')
        page.evaluate("recordObservation({url:'https://careers.example.invalid/application'},'fields_filled_unconfirmed')")
        assert page.evaluate('observationCalls.length') == 0
        page.evaluate("chrome.permissions.request=async()=>true")
        page.locator('#assistant-settings').evaluate('node=>node.open=true')
        page.locator('#workspace-activity').evaluate("control=>control.closest('details').open=true")
        page.locator('#workspace-activity').check()
        page.wait_for_function("document.getElementById('workspace-activity-status').textContent.startsWith('On for')")
        page.evaluate("recordObservation({url:'https://careers.example.invalid/application#private'},'fields_filled_unconfirmed')")
        reports = page.evaluate('observationCalls')
        assert len(reports) == 1
        assert reports[0]['url'] == 'http://127.0.0.1:8011/api/workspace/observations'
        assert set(reports[0]['body']) == {'job_url', 'event', 'idempotency_key'}
        assert reports[0]['body']['job_url'] == 'https://careers.example.invalid/application'
        page.evaluate("recordObservation({url:'https://careers.example.invalid/application?token=private'},'fields_filled_unconfirmed')")
        assert page.evaluate('observationCalls.length') == 1
        page.evaluate("()=>{window.fetch=async()=>{throw Error('Local API unavailable')};}")
        page.evaluate("recordObservation({url:'https://careers.example.invalid/application'},'fields_filled_unconfirmed')")
        assert 'No retry' in page.locator('#workspace-activity-status').inner_text()
        assert page.evaluate('window.submitCalls.length') == 1
        page.reload()
        page.wait_for_function("document.getElementById('submission-history').textContent.includes('click attempted; confirmation unknown')")
        browser.close()
    print('PASS: separate final-preview/approval UI, single requested click, cancel/navigation invalidation, manual fallback and unconfirmed outcome; mock runtime only')


if __name__ == '__main__':
    main()
