"""Actual POST document navigation with the background runner and native forms."""
import argparse
import json
import time
from pathlib import Path
from urllib.parse import parse_qs
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
ORIGIN = 'https://employer.example.invalid'
EXTENSION = 'a' * 32
PROFILE = dict(schema_version=1, fields=dict(first_name='Fixture', email='fixture@example.invalid'), records=dict(
    employment=[dict(id='work', confirmed=True, company='Fixture Employer', title='AI Engineer')]))


def document(step, wrong_step=False):
    names = ['Contact', 'Experience', 'Review']
    title = 'Unrelated page' if wrong_step else names[step]
    progress = '<ol>' + ''.join('<li ' + ('aria-current=step' if index == step else '') + '>' + (title if index == step else name) + '</li>' for index, name in enumerate(names)) + '</ol>'
    bodies = [
        '<label>First name<input required id=first></label><label>Email<input required type=email id=email></label>',
        '<div data-automation-id=workExperience-1><h3>Work Experience 1</h3><label>Company<input required id=company name=company></label><label>Job title<input required id=title name=title></label></div>',
        '<label>I certify these answers<input required type=checkbox id=consent></label>',
    ]
    bodies[0] = bodies[0].replace('id=first', 'id=first name=first').replace('id=email', 'id=email name=email')
    button = '<button type=submit>Next</button>' if step < 2 else '<button type=submit>Submit application</button>'
    return '<title>Synthetic senior sales — 5 years required</title>' + progress + '<form method=post action="' + ORIGIN + '/application/req-senior/step' + str(step + 2) + '"><h1>' + title + '</h1>' + bodies[step] + button + '</form>'


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--executable'); args = parser.parse_args()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        context = browser.new_context(); employer = context.new_page(); controller = context.new_page()
        traffic = []; posts = []; errors = []; tab = dict(id=42, windowId=3, status='complete', url=ORIGIN + '/application/req-senior/step1')
        def route(request):
            url = request.request.url; traffic.append(url)
            if url == 'https://controller.example.invalid/':
                request.fulfill(content_type='text/html', body='<title>Background test controller</title>'); return
            if not url.startswith(ORIGIN + '/application/req-senior/step'):
                request.abort(); raise AssertionError('Unexpected traffic: ' + url)
            number = int(url.rsplit('step', 1)[1]); tab.update(url=url, status='loading')
            if request.request.method == 'POST':
                posts.append(dict(url=url, answers=parse_qs(request.request.post_data or '')))
            request.fulfill(content_type='text/html', body=document(number - 1, wrong_step=bool(tab.get('wrong_step') and number == 2)))
        context.route('**/*', route)
        employer.on('load', lambda: tab.update(url=employer.url, status='complete'))
        controller.on('pageerror', lambda error: errors.append(str(error)))
        controller.goto('https://controller.example.invalid/')
        def execute(request):
            if 'files' in request:
                for name in request['files']:
                    employer.add_script_tag(content=(BASE / 'extension' / name).read_text())
                return []
            if request.get('args'):
                result = employer.evaluate('''async request=>{
                  window.chrome={runtime:{sendMessage:message=>window.checkpoint(message)}};
                  return RoleAtlasWizard.run(request);
                }''', request['args'][0])
            else:
                result = employer.evaluate('RoleAtlasWizard.navigationContext()')
            return [dict(result=result)]
        controller.expose_function('executeEmployer', execute)
        controller.expose_function('readTab', lambda: dict(tab))
        employer.expose_function('checkpoint', lambda message: controller.evaluate('''message=>window.background.handle(message,{id:window.extension,frameId:0,url:window.liveUrl,tab:{id:42}})''', message))
        controller.expose_function('currentUrl', lambda: employer.url)
        controller.evaluate('''({profile,extension})=>{
          window.extension=extension;window.saved={};window.profile=profile;
          window.api={runtime:{id:extension,getURL:path=>'chrome-extension://'+extension+'/'+path},
            storage:{session:{get:async key=>({[key]:structuredClone(window.saved[key])}),set:async value=>Object.assign(window.saved,structuredClone(value)),remove:async key=>delete window.saved[key]},local:{get:async()=>({})}},
            permissions:{contains:async()=>true},tabs:{query:async()=>[await window.readTab()]},windows:{get:async()=>({focused:true})},
            scripting:{executeScript:async request=>{window.liveUrl=await window.currentUrl();return window.executeEmployer({...(request.files?{files:request.files}:{}),...(request.args?{args:request.args}:{})})}}};
          window.sender={id:extension,url:api.runtime.getURL('popup.html')};
        }''', dict(profile=PROFILE, extension=EXTENSION))
        controller.add_script_tag(content=(BASE / 'extension/wizard-runner.js').read_text())
        def start():
            employer.goto(ORIGIN + '/application/req-senior/step1')
            controller.evaluate('''()=>{window.background=RoleAtlasWizardRunner.create(api,{profile:async()=>({profile:structuredClone(window.profile),revision:'f'.repeat(64)})});return background.handle({type:'roleatlas-wizard-start',tab_id:42,approved:true},sender)}''')
        def finish():
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                employer.wait_for_timeout(50)
                if tab['status'] == 'complete':
                    controller.evaluate('()=>{void background.updated(42,{status:"complete"})}')
                state = controller.evaluate('()=>background.read(42)')
                if state and state['phase'] in ('finished', 'paused'):
                    return state
            raise AssertionError('Background navigation did not settle: ' + json.dumps(controller.evaluate('()=>background.read(42)')))
        start(); result = finish()
        assert result['phase'] == 'finished' and result['clicks'] == 2, result
        assert result['filled'] == 4 and len(posts) == 2, (result, posts)
        assert posts[0]['answers'] == dict(first=['Fixture'], email=['fixture@example.invalid']), posts
        assert posts[1]['answers'] == dict(company=['Fixture Employer'], title=['AI Engineer']), posts
        assert employer.url.endswith('/step3') and not employer.locator('#consent').is_checked()
        assert employer.locator('button').inner_text() == 'Submit application'
        stored = controller.evaluate('JSON.stringify(window.saved)')
        assert 'fixture@example.invalid' not in stored and '/application/req-senior/' not in stored
        tab['wrong_step'] = True; posts.clear(); start(); result = finish()
        assert result['phase'] == 'paused' and result['clicks'] == 1, result
        assert 'expected application step' in result['message'] and len(posts) == 1, result
        assert employer.locator('#company').input_value() == ''
        assert not errors, errors
        browser.close()
    print('PASS: native POST/reloaded-document recovery to final review, exact step/URL checkpoint, profile refresh, no replay, wrong-step refusal, no private answers stored, no final submit; Chrome transport bridged, all traffic synthetic')


if __name__ == '__main__':
    main()
