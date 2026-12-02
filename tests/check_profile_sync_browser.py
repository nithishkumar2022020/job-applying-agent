"""Synthetic extension runtime and local sync responses, no user data or employers."""
import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine.profile_sync import synced_profile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    args = parser.parse_args()
    profile = {'personal': {'first_name': 'Fixture', 'full_name': 'Fixture Candidate'}}
    token = 'c' * 43
    calls, errors = [], []
    revoked = [False]
    offline = [False]
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, executable_path=args.executable)
        page = browser.new_page()
        page.clock.install()
        page.add_init_script('''
          window.localData=JSON.parse(localStorage.getItem('fixtureLocal')||'{}');window.previews=[];window.fills=0;
          window.chrome={runtime:{id:'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',getManifest:()=>({version:'0.6.0'})},
            permissions:{request:async()=>true},tabs:{query:async()=>[{id:42,url:'https://employer.example.invalid/application',title:'Fixture'}],onActivated:{addListener:()=>{}},onUpdated:{addListener:()=>{}}},
            storage:{local:{get:async()=>window.localData,setAccessLevel:async()=>{},set:async values=>{Object.assign(window.localData,values);localStorage.setItem('fixtureLocal',JSON.stringify(window.localData));},remove:async key=>{delete window.localData[key];localStorage.setItem('fixtureLocal',JSON.stringify(window.localData));}},session:{get:async()=>({}),set:async()=>{},remove:async()=>{}}},
            scripting:{executeScript:async request=>{
              if(request.files)return [];
              const [action,args]=request.args;
              if(action==='preview'){window.previews.push(args);return [{result:{status:'preview',token:crypto.randomUUID(),fields:[{id:'first',key:'first_name',label:'First name',value:args.fields.first_name,confidence:1,reason:'Fixture',review_required:false}],manual:[],message:'Fixture preview'}}];}
              if(action==='fill'){window.fills++;return [{result:{status:'review_required',filled:['First name'],skipped:[],message:'Fixture fill'}}];}
              return [{result:{status:'cancelled'}}];
            }}};
        ''')

        def route(request_route):
            request = request_route.request
            if request.url.startswith('http://127.0.0.1:8011/api/extension-sync/'):
                if offline[0] and request.url.endswith('/profile'):
                    request_route.abort()
                    return
                calls.append(dict(url=request.url, body=request.post_data, authorization=request.headers.get('authorization')))
                headers = {'Access-Control-Allow-Origin': 'https://extension-fixture.invalid', 'Access-Control-Allow-Headers': 'Authorization, Content-Type, X-RoleAtlas-Extension', 'Access-Control-Allow-Methods': 'GET,POST'}
                if request.method == 'OPTIONS':
                    request_route.fulfill(status=204, headers=headers)
                elif request.url.endswith('/pair'):
                    request_route.fulfill(json={'token': token}, headers=headers)
                elif revoked[0]:
                    request_route.fulfill(status=403, json={'detail': 'Revoked'}, headers=headers)
                else:
                    assert request.headers.get('authorization') == 'Bearer ' + token
                    request_route.fulfill(json=synced_profile(profile), headers=headers)
            else:
                filename = request.url.rsplit('/', 1)[-1]
                if filename in ('popup.html', 'popup.js', 'popup-layout.js', 'popup.css', 'profile-sync.js', 'rules.js'):
                    request_route.fulfill(path=BASE / 'extension' / filename)
                else:
                    request_route.fulfill(status=204)

        page.route('**/*', route)
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto('https://extension-fixture.invalid/popup.html')
        page.locator('#assistant-settings').evaluate('node=>node.open=true')
        page.fill('#sync-code', 'fixture-code-one-time')
        page.click('#sync-connect')
        page.wait_for_function("document.getElementById('profile').textContent.includes('Synced from your website')")
        assert page.locator('#sync-code').input_value() == ''
        assert page.evaluate('Object.keys(window.localData)') == ['roleatlasConnection']
        assert 'Fixture' not in page.evaluate("localStorage.getItem('fixtureLocal')")
        page.click('#preview')
        page.wait_for_selector('#fields input')
        assert page.evaluate('window.previews.at(-1).fields.first_name') == 'Fixture'
        page.check('#approve')
        profile['personal']['first_name'] = 'Saved change'
        page.click('#fill')
        page.wait_for_function("document.getElementById('status').textContent.includes('Website profile changed')")
        assert page.evaluate('window.fills') == 0
        assert page.locator('#fill').is_disabled()
        page.click('#preview'); page.wait_for_selector('#fields input'); page.check('#approve'); page.click('#fill')
        page.wait_for_function('window.fills===1')
        assert page.evaluate('window.previews.at(-1).fields.first_name') == 'Saved change'
        profile['personal']['full_name'] = 'Automatically refreshed'
        page.clock.fast_forward(10001)
        page.wait_for_function("document.getElementById('profile').textContent.includes('Automatically refreshed')")
        page.reload()
        page.wait_for_function("document.getElementById('profile').textContent.includes('Automatically refreshed')")
        assert len([call for call in calls if call['url'].endswith('/pair') and call['body']]) == 1
        offline[0] = True
        page.evaluate('RoleAtlasProfileSync.check().catch(()=>{})')
        assert page.locator('#preview').is_disabled()
        assert page.locator('#fill').is_disabled()
        offline[0] = False
        page.evaluate('RoleAtlasProfileSync.check()')
        page.wait_for_function("document.getElementById('profile').textContent.includes('Automatically refreshed')")
        revoked[0] = True
        page.evaluate('RoleAtlasProfileSync.check().catch(()=>{})')
        page.wait_for_function("document.getElementById('sync-status').textContent.includes('revoked')")
        assert page.locator('#preview').is_disabled()
        assert page.locator('#fill').is_disabled()
        page.locator('#assistant-settings').evaluate('node=>node.open=true')
        page.click('#sync-disconnect')
        assert page.evaluate('Object.keys(window.localData)') == []
        assert not errors, errors
        browser.close()
    print('PASS: one-time connection, automatic save refresh/popup restore, stale-fill rejection, no profile persisted or exported, revocation/offline handoff; mocked extension runtime')


if __name__ == '__main__':
    main()
