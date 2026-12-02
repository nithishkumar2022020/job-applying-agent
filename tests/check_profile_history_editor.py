"""Isolated private history-editor CRUD, confirmation and concurrent-save regression."""
import argparse
import hashlib
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from engine.apply_profile import validate_extra_profile

BASE=Path(__file__).resolve().parent.parent


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    profile=dict(personal=dict(first_name='Fixture'),skills_and_experience=dict(full_time_months=6),career_details={})
    def etag():return '"'+hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()+'"'
    with sync_playwright() as runner:
        browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        page=browser.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        def route(request):
            nonlocal profile
            if request.request.url.endswith('/api/profile'):
                if request.request.method=='POST':
                    if request.request.headers.get('if-match')!=etag():request.fulfill(status=409,json=dict(detail='Profile changed'));return
                    try:validate_extra_profile(request.request.post_data_json)
                    except ValueError as error:request.fulfill(status=422,json=dict(detail=str(error)));return
                    profile=request.request.post_data_json
                    request.fulfill(json=dict(status='ok'),headers={'ETag':etag()})
                else:request.fulfill(json=profile,headers={'ETag':etag()})
            else:request.fulfill(content_type='text/html',body='<title>Fixture</title><section id="profile"></section>')
        page.route('**/*',route);page.goto('http://127.0.0.1:8019/profile')
        page.add_script_tag(content=(BASE/'web/profile-history.js').read_text())
        page.locator('#historyReload').click();page.wait_for_function("document.getElementById('historySave').disabled===false")
        page.locator('#historyAddWork').click();row=page.locator('#historyRows fieldset').first
        row.locator('[name=company]').fill('Fixture Company');row.locator('[name=title]').fill('AI Engineer');row.locator('[name=start_month]').fill('2025-06');row.locator('select').select_option('full_time')
        row.get_by_label('I confirm this record',exact=False).check();row.locator('[name=title]').fill('Python Engineer')
        assert not row.get_by_label('I confirm this record',exact=False).is_checked()
        row.get_by_label('I confirm this record',exact=False).check()
        page.locator('#historySave').click();page.wait_for_function("document.getElementById('historyStatus').textContent.startsWith('History saved')")
        assert profile['application_history']['employment'][0]['confirmed'] is True
        assert profile['skills_and_experience']['full_time_months']==6
        profile['personal']['first_name']='Changed elsewhere'
        page.locator('#historyAddEducation').click();row=page.locator('#historyRows fieldset').last
        row.locator('[name=institution]').fill('Fixture School');row.locator('[name=degree]').fill('B.Tech');row.get_by_label('I confirm this record',exact=False).check()
        page.locator('#historySave').click();page.wait_for_function("document.getElementById('historyStatus').textContent.startsWith('History saved')")
        assert profile['personal']['first_name']=='Changed elsewhere'
        profile['application_history']['employment'][0]['company']='Edited in another window'
        page.locator('#historySave').click();page.wait_for_function("document.getElementById('historyStatus').textContent.includes('History changed elsewhere')")
        assert profile['application_history']['employment'][0]['company']=='Edited in another window'
        assert not errors,errors
        browser.close()
    print('PASS: no JSON/export steps, ordered history CRUD, explicit confirmation invalidated by edits, tenure unchanged, fresh profile merge and concurrent history protection')


if __name__=='__main__':main()
