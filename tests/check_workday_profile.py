"""Synthetic profile Save/sync and native Workday-style fields; no employer traffic."""
import argparse
import os
import shutil
import socket
import tempfile
import time
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import uvicorn
import yaml
from playwright.sync_api import sync_playwright
from seed_workspace import fixture_store

BASE = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        store, profile = fixture_store(root / 'jobs.db')
        profile.update(personal=dict(first_name='Fixture',last_name='Candidate',full_name='Fixture Candidate'),socials={},education=dict(graduation_year=2025))
        profile['career_details']['current_notice_period_days'] = 0
        (root / 'config').mkdir()
        (root / 'extension').mkdir()
        shutil.copyfile(BASE / 'extension/manifest.json', root / 'extension/manifest.json')
        for name in ('settings.yaml', 'discovery_sources.json', 'employers.json'):
            shutil.copyfile(BASE / 'config' / name, root / 'config' / name)
        (root / 'config/profile.yaml').write_text(yaml.safe_dump(profile))
        with patch.dict(os.environ, ROLEATLAS_BACKGROUND='0', ROLEATLAS_DISCOVERY_DB=str(store.path), ROLEATLAS_APPLICATIONS_DB=str(root / 'applications.db')):
            from api import server
            with patch.object(server, 'base_dir', root):
                listener = socket.socket();listener.bind(('127.0.0.1', 0))
                url = 'http://127.0.0.1:' + str(listener.getsockname()[1])
                service = uvicorn.Server(uvicorn.Config(server.app, log_level='error'))
                thread = Thread(target=service.run, kwargs={'sockets':[listener]}, daemon=True);thread.start()
                try:
                    for _ in range(100):
                        if service.started:break
                        time.sleep(.05)
                    with sync_playwright() as runner:
                        browser = runner.chromium.launch(headless=True, executable_path=args.executable)
                        page = browser.new_page()
                        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url + '/') else route.abort())
                        page.goto(url + '/#profile');page.wait_for_function('!document.getElementById("saveProfile").disabled')
                        values = dict(profMiddle='Middle',profAddress1='Fixture road',profAddress2='Block B',profCity='Noida',profState='Uttar Pradesh',profCountry='India',profPostal='201301',profPhoneCode='+91',profLanguages='English, Hindi',profPortfolio='https://portfolio.example.invalid',profInstitution='Fixture University',profQualification='Bachelor of Technology',profDegree='Electronics and Communication Engineering',profGpa='8.4',profGpaScale='10',profAvailable='2026-12-10',profEmployer='Fixture Company',profJobTitle='AI Engineer')
                        for identifier, value in values.items():page.fill('#' + identifier, value)
                        page.select_option('#profEmploymentStatus', 'employed');page.click('#saveProfile')
                        page.wait_for_function('document.getElementById("profileStatus").textContent.startsWith("Profile saved")')
                        page.reload();page.wait_for_function('!document.getElementById("saveProfile").disabled')
                        for identifier, value in values.items():assert page.input_value('#' + identifier) == value, identifier
                        code = page.request.post(url + '/api/extension-sync/connection-code', headers={'Origin':url}).json()['code']
                        extension = 'chrome-extension://' + 'a' * 32
                        token = page.request.post(url + '/api/extension-sync/pair', headers={'Origin':extension}, data={'code':code}).json()['token']
                        synced = page.request.get(url + '/api/extension-sync/profile', headers={'Origin':extension,'Authorization':'Bearer '+token}).json()['profile']
                        assert synced['fields']['portfolio'] == values['profPortfolio']
                        assert synced['fields']['current_employer'] == 'Fixture Company'
                        form = browser.new_page()
                        markup = '''<form><label>Portfolio URL<input id="portfolio" type="url"></label><label>Address Line 2<input id="address"></label><label>School or University<input id="school"></label><label>CGPA (out of 10)<input id="gpa" type="number" step="any" max="10"></label><label>Earliest available start date<input id="available" type="date"></label><label>Current employer<input id="company"></label><label>Current job title<input id="title"></label><label>Expected salary<input id="pay"></label><label>Work authorization<input id="auth"></label><button type="submit">Submit application</button></form><script>window.submits=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submits++;};</script>'''
                        form.route('**/*', lambda route: route.fulfill(status=200,content_type='text/html',body=markup))
                        form.goto('https://workday.example.invalid/application')
                        for name in ('rules.js','controls.js','autofill.js'):form.add_script_tag(content=(BASE / 'extension' / name).read_text())
                        plan = form.evaluate('profile=>WranglerApply.preview(profile)', synced)
                        result = form.evaluate('request=>WranglerApply.fill(request)', dict(token=plan['token'],approved=True,ids=[field['id'] for field in plan['fields']]))
                        assert len(result['filled']) == 7, result
                        assert form.input_value('#gpa') == '8.4'
                        assert form.input_value('#available') == '2026-12-10'
                        assert form.input_value('#pay') == form.input_value('#auth') == ''
                        assert form.evaluate('window.submits') == 0
                        form.reload()
                        for name in ('rules.js','controls.js','autofill.js'):form.add_script_tag(content=(BASE / 'extension' / name).read_text())
                        form.locator('#gpa').evaluate("field=>field.max='4'")
                        plan = form.evaluate('profile=>WranglerApply.preview(profile)', synced)
                        assert not any(field['key'] == 'gpa' for field in plan['fields'])
                        page.fill('#profGpaScale', '4');page.click('#saveProfile')
                        page.wait_for_function('document.getElementById("profileStatus").textContent.includes("GPA cannot exceed")')
                        page.set_viewport_size({'width':390,'height':844})
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                        browser.close()
                finally:
                    service.should_exit=True;thread.join(timeout=10);listener.close()
    print('PASS: added profile fields save/reload/sync, portfolio, native reviewed fields/date, scale mismatch and sensitive questions left manual, mobile reflow; synthetic only')


if __name__ == '__main__':main()
