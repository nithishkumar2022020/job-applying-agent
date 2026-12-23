"""Freshteam-style unassociated captions, synthetic local responses only."""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    fields = {'first_name': 'Test', 'last_name': 'Candidate', 'email': 'trial@example.invalid', 'phone': '9000000000'}
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=args.executable)
        page = browser.new_page()
        markup = '<div id="applicant-form"><form>' + ''.join(
            f'<div class="form-group"><label>{caption}*</label><input type="text" id="applicant_lead_attributes[{key}]" name="applicant[lead_attributes[{key}]]"></div>'
            for key, caption in [('first_name', 'First Name'), ('last_name', 'Last Name'), ('email', 'Email'), ('mobile', 'Mobile')]
        ) + '''<div class="form-group"><label>Relocate to Mumbai?*</label><select><option value="">--Choose--</option><option>Yes</option></select></div>
        <div class="form-group"><label>Gender*</label><select><option value="">--Choose--</option><option>Prefer not to say</option></select></div>
        <div class="resume-upload">Apply With Resume *<input hidden type="file"></div>
        <label><input required type="checkbox">Privacy consent</label><button type="submit">Submit application</button></form></div>'''
        page.route('**/*', lambda route: route.fulfill(body=markup, content_type='text/html'))
        for conflict in (False, True):
            page.goto('https://fixture.example.invalid/application')
            if conflict:
                page.locator('label').first.evaluate("node=>node.textContent='Reference name'")
            for name in ('rules', 'controls', 'autofill', 'wizard'):
                page.add_script_tag(content=(Path(__file__).resolve().parents[1] / 'extension' / (name+'.js')).read_text())
            page.locator('form').evaluate("form=>form.insertAdjacentHTML('beforebegin','<p id=fixture-challenge>Verify you are a human</p>')")
            assert page.evaluate('WranglerApply.preflight().status') == 'handoff'
            page.locator('#fixture-challenge').evaluate('fixture=>fixture.remove()')
            assert page.evaluate('WranglerApply.preflight().status') == 'ready'
            plan = page.evaluate('profile=>WranglerApply.preview(profile)', dict(schema_version=1, fields=fields))
            eligible = [item['id'] for item in plan['fields'] if item['key'] in fields and not item['review_required']]
            result = page.evaluate('req=>WranglerApply.fill(req)', dict(token=plan['token'], ids=eligible, approved=True, known_first=True, manual_trigger=True))
            assert len(result['filled']) == (3 if conflict else 4), result['status']
            findings = page.evaluate('profile=>WranglerApply.readback(profile)', dict(schema_version=1, fields=fields))
            assert {item['key'] for item in findings if item['status'] == 'verified'} == (set(fields)-{'first_name'} if conflict else set(fields)), findings
            page.locator('input[type=text]').last.evaluate("node=>node.value='changed after autofill'")
            assert any(item['key'] == 'phone' and item['status'] == 'not_verified' for item in page.evaluate('profile=>WranglerApply.readback(profile)', dict(schema_version=1, fields=fields)))
            page.locator('input[type=text]').last.evaluate('(node,value)=>node.value=value', fields['phone'])
            assert page.locator('input[type=text]').evaluate_all('nodes=>nodes.map(node=>node.value)') == [
                '' if conflict else fields['first_name'], fields['last_name'], fields['email'], fields['phone']]
            checklist = page.evaluate('RoleAtlasWizard.checklist()')
            assert not checklist['ready'], checklist
            missing = {item['label'] for item in checklist['fields'] if item['status'] == 'needs_action'}
            assert {'Relocate to Mumbai?*', 'Gender*', 'Apply With Resume *', 'Privacy consent'} <= missing, checklist
        browser.close()
    print('PASS: four contact values verified; conflicting caption left blank.')


if __name__ == '__main__':
    main()
