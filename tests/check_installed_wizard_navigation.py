"""Installed MV3 worker, real Chrome messages/events, intercepted employer POSTs."""
import argparse
import json
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs
from playwright.sync_api import sync_playwright
from check_wizard_navigation_browser import PROFILE, document, ORIGIN

BASE = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--executable', required=True); args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as runner:
        root = Path(directory); shutil.copytree(BASE / 'extension', root / 'extension', ignore=shutil.ignore_patterns('vendor'))
        manifest = json.loads((root / 'extension/manifest.json').read_text())
        manifest['host_permissions'] = [ORIGIN + '/*', 'http://127.0.0.1:8011/*']
        (root / 'extension/manifest.json').write_text(json.dumps(manifest))
        context = runner.chromium.launch_persistent_context(str(root / 'browser'), headless=True, executable_path=args.executable,
            args=['--disable-extensions-except=' + str(root / 'extension'), '--load-extension=' + str(root / 'extension'), '--disable-background-networking'])
        posts = []; unexpected = []; wrong = dict(enabled=False); extension_id = None
        def route(request):
            url = request.request.url
            if extension_id and url.startswith('chrome-extension://' + extension_id + '/'):
                request.continue_(); return
            if url == 'http://127.0.0.1:8011/api/extension-sync/profile':
                request.fulfill(json=dict(profile=PROFILE, revision='f' * 64)); return
            if url.startswith(ORIGIN + '/application/req-senior/step'):
                number = int(url.rsplit('step', 1)[1])
                if request.request.method == 'POST':
                    posts.append(dict(url=url, answers=parse_qs(request.request.post_data or '')))
                request.fulfill(content_type='text/html', body=document(number - 1, wrong_step=wrong['enabled'] and number == 2)); return
            unexpected.append(url); request.abort()
        context.route('**/*', route)
        try:
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker')
            extension_id = worker.url.split('/')[2]
            worker.evaluate('''async profile=>{
              globalThis.fetch=async(input,settings)=>{
                if(input!=='http://127.0.0.1:8011/api/extension-sync/profile'||settings.headers.Authorization!=='Bearer synthetic-fixture-token')throw Error('Unexpected fixture provider request');
                return new Response(JSON.stringify({profile,revision:'f'.repeat(64)}),{status:200,headers:{'Content-Type':'application/json'}});
              };
              await chrome.storage.local.set({roleatlasConnection:{token:'synthetic-fixture-token'},roleatlasKnownFirst:false});
              await RoleAtlasSiteAccess.reconcile(chrome);
            }''', PROFILE)
            page = context.pages[0]
            def start():
                page.goto(ORIGIN + '/application/req-senior/step1'); page.bring_to_front()
                return worker.evaluate('''async()=>{
                  const [tab]=await chrome.tabs.query({active:true,lastFocusedWindow:true});globalThis.fixtureTab=tab.id;
                  return wizardRunner.handle({type:'roleatlas-wizard-start',tab_id:tab.id,approved:true},{id:chrome.runtime.id,url:chrome.runtime.getURL('popup.html')});
                }''')
            def finish():
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    page.wait_for_timeout(100)
                    state = worker.evaluate('()=>wizardRunner.read(globalThis.fixtureTab)')
                    if state and state['phase'] in ('finished', 'paused'):
                        return state
                raise AssertionError('Installed worker did not finish: ' + json.dumps(state))
            assert start()['running'] is True
            result = finish()
            assert result['phase'] == 'finished' and result['clicks'] == 2 and result['filled'] == 4, result
            assert len(posts) == 2 and posts[0]['answers']['first'] == ['Fixture'] and posts[1]['answers']['company'] == ['Fixture Employer'], posts
            assert page.url.endswith('/step3') and not page.locator('#consent').is_checked()
            assert page.locator('button[type=submit]').inner_text() == 'Submit application'
            wrong['enabled'] = True; posts.clear(); assert start()['running'] is True
            result = finish()
            assert result['phase'] == 'paused' and result['clicks'] == 1 and len(posts) == 1, result
            assert page.locator('#company').input_value() == '' and not unexpected, unexpected
            print('PASS: installed MV3 background worker, real Chrome runtime checkpoints/tab lifecycle, two native POST reloads to untouched final Submit, wrong-step pause; synthetic permissions/profile/API/employer only')
        finally:
            context.close()


if __name__ == '__main__':
    main()
