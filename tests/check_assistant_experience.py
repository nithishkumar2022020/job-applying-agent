"""Installed unpacked extension on synthetic HTTPS pages; no live employers or backend."""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
HOST = 'https://careers.fixture.invalid'
FORM = '''<!doctype html><meta charset="utf-8"><title>AI Engineer · Fixture Company</title><style>body{font:16px system-ui;padding:30px;max-width:650px}label{display:block;margin:12px}input{padding:8px}</style>
<h1>AI Engineer</h1><form id="application_form"><h2>Job application</h2>
<label>First name<input id="first" required></label><label>Last name<input id="last" value="Employer answer" required></label>
<label>Email<input id="email" type="email" required></label><label>Months of full-time experience<input id="months" type="number" step="1" required></label>
<label>Years of full-time experience<input id="years" type="number" step="1" required></label>
<label>City<input id="city" required></label><label>Portfolio website<input id="website"></label>
<label>What is your official notice period with your current employer?<input id="notice" required></label>
<label>GPA out of 10<input id="gpa" type="number" min="0" max="10" step="0.1" required></label><label>Resume<input id="resume" type="file" required></label>
<label>I agree to terms<input id="consent" type="checkbox" required></label><button type="submit">Submit application</button></form>
<script>window.submits=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submits++;};</script>'''
PROFILE = {'schema_version': 1, 'fields': {'first_name': 'Fixture', 'last_name': 'Candidate', 'middle_name': 'Middle',
           'full_name': 'Fixture Candidate', 'email': 'fixture@example.invalid', 'full_time_months': '6', 'gpa': '3.2', 'gpa_scale': '4', 'notice_days': '0'}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as runner:
        root = Path(directory)
        shutil.copytree(BASE / 'extension', root / 'extension', ignore=shutil.ignore_patterns('vendor'))
        manifest = json.loads((root / 'extension/manifest.json').read_text())
        manifest['host_permissions'] = [HOST + '/*']
        (root / 'extension/manifest.json').write_text(json.dumps(manifest))
        context = runner.chromium.launch_persistent_context(str(root / 'browser'), headless=True, executable_path=args.executable,
                     args=['--disable-extensions-except=' + str(root / 'extension'), '--load-extension=' + str(root / 'extension')], viewport={'width': 1440, 'height': 1000})
        try:
            context.route(HOST + '/**', lambda route: route.fulfill(content_type='text/html', body=FORM if '/apply' in route.request.url else '<title>Fixture careers</title><h1>Careers</h1>'))
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker')
            worker.evaluate('''async(profile)=>{await chrome.storage.local.set({roleatlasKnownFirst:false});await chrome.storage.session.set({candidate:profile});globalThis.popupCalls=0;chrome.action.openPopup=async()=>{popupCalls++;throw Error('Fixture popup blocked');};await RoleAtlasSiteAccess.reconcile(chrome);}''', PROFILE)
            extension_id = worker.url.split('/')[2]
            page = context.pages[0]
            errors=[]
            page.on('pageerror',lambda error:errors.append(error.stack or str(error)))
            page.goto(HOST + '/careers')
            page.bring_to_front()
            page.wait_for_selector('#roleatlas-form-assistant')
            assert not [frame for frame in page.frames if 'popup.html' in frame.url]
            page.goto(HOST + '/apply')
            page.wait_for_selector('#roleatlas-form-assistant')
            page.wait_for_function('document.querySelector("#first").value === ""')
            for attempt in range(100):
                panels = [frame for frame in page.frames if 'popup.html?panel=' in frame.url]
                if panels and panels[0].locator('#assist-start').count():
                    break
                page.wait_for_timeout(100)
            panel = panels[0]
            panel.wait_for_function('() => !document.getElementById("assist-start").disabled')
            assert not panel.locator('#known-first').is_checked()
            assert not panel.locator('#assistant-settings').evaluate('node=>node.open')
            assert page.input_value('#first') == ''
            panel.locator('#assist-start').click()
            page.wait_for_function('document.querySelector("#first").value === "Fixture" && document.querySelector("#months").value === "6"')
            assert page.input_value('#last') == 'Employer answer'
            assert page.input_value('#gpa') == ''
            assert page.input_value('#years') == ''
            assert page.input_value('#notice') == ''
            assert not page.locator('#consent').is_checked()
            panel.wait_for_function('() => document.getElementById("learning-questions").textContent.includes("City")')
            assert 'Portfolio' not in panel.locator('#learning-questions').inner_text()
            assert 'Portfolio' in panel.locator('#learning-optional').text_content()
            assert 'GPA' in panel.locator('#learning-handoffs').text_content()
            progress=panel.locator('#fill-progress').inner_text()
            assert 'scanned required fields need attention' in progress,progress
            assert 'Documents and final review are separate' in progress,progress
            assert 'required answers missing' not in progress,progress
            assert int(progress.split(' · ')[1].split()[0])>=4,progress
            panel.evaluate('updateProgress({manual:[{required:true,reason_code:"needs_user"}],fields:[]})')
            assert '1 scanned required fields need attention' in panel.locator('#fill-progress').inner_text()
            assert '0 missing answers · 1 required fields to review'==panel.locator('#question-count').inner_text()
            panel.locator('#assist-start').click()
            panel.wait_for_function('() => !document.getElementById("assist-start").disabled')
            before_review=int(panel.locator('#fill-progress').inner_text().split()[0])
            panel.locator('#review-panel').evaluate('node=>node.open=true')
            notice=panel.locator('#fields .field').filter(has_text='What is your official notice period with your current employer?')
            notice.locator('input[type=checkbox]').check()
            panel.locator('#approve').check()
            panel.locator('#fill').click()
            page.wait_for_function('() => document.getElementById("notice").value==="0"')
            panel.wait_for_function('(expected) => document.getElementById("fill-progress").textContent.startsWith(expected+" fields filled")',arg=before_review+1)
            assert page.input_value('#last')=='Employer answer'
            assert page.evaluate('window.submits') == 0
            page.set_viewport_size({'width': 360, 'height': 800})
            assert panel.evaluate('document.documentElement.dataset.roleatlasView') == 'panel'
            assert panel.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
            assert panel.evaluate('document.body.getBoundingClientRect().width <= innerWidth + 1')
            page.set_viewport_size({'width': 1440, 'height': 1000})
            panel.locator('#known-first').check()
            page.wait_for_timeout(500)
            page.screenshot(path='/tmp/roleatlas-assistant-experience.png')
            page.locator('form').evaluate('node=>node.insertAdjacentHTML("beforeend","<label>Middle name<input id=middle required></label>")')
            page.wait_for_function('document.querySelector("#middle").value === "Middle"')
            assert worker.evaluate('popupCalls') == 0
            assert not errors,errors
            assert len([frame for frame in page.frames if 'popup.html?panel=' in frame.url]) == 1
            page.locator('#city').focus()
            page.locator('form').evaluate('node=>node.insertAdjacentHTML("beforeend","<label>Full name<input id=full required></label>")')
            page.wait_for_timeout(1200)
            assert page.input_value('#full') == ''
            assert page.evaluate('document.activeElement.id') == 'city'
            other = context.new_page()
            other.goto(HOST + '/careers')
            other.bring_to_front()
            page.locator('form').evaluate('node=>node.insertAdjacentHTML("beforeend","<label>Given name<input id=background-name></label>")')
            page.wait_for_timeout(700)
            assert page.input_value('#background-name') == ''
            assert page.evaluate('window.submits') == 0
            assert worker.evaluate('popupCalls') == 0
            malicious = context.new_page()
            context.route('https://unapproved.fixture.invalid/**', lambda route: route.fulfill(content_type='text/html', body='<iframe src="chrome-extension://' + extension_id + '/popup.html?panel=forged"></iframe>'))
            malicious.goto('https://unapproved.fixture.invalid/')
            malicious.wait_for_timeout(600)
            frames = [frame for frame in malicious.frames if 'popup.html' in frame.url]
            if frames:
                assert not frames[0].locator('#profile').is_visible()
            print('PASS: actual installed extension on fixtures: careers launcher, iframe fallback, explicit known-first, required/optional/manual separation, units/grading, dynamic fields, no popup/focus theft, background-tab refusal and no submissions')
        finally:
            context.close()


if __name__ == '__main__':
    main()
