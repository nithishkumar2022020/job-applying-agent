"""Isolated approved radio/custom-dropdown regressions; no employer traffic."""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
FORM = '''<!doctype html><form><fieldset><legend>Country of residence</legend>
<label>India<input type="radio" name="country" value="IN"></label>
<label>United States<input type="radio" name="country" value="US"></label></fieldset>
<label id="degree-label">Highest qualification</label>
<button id="degree" type="button" aria-labelledby="degree-label" aria-haspopup="listbox" aria-controls="degrees">Select qualification</button>
<div id="degrees" role="listbox" hidden><div role="option">B.Tech</div><div role="option">MBA</div></div>
<div id="unrelated" role="listbox"><div role="option">India</div></div>
<fieldset><legend>I agree to terms</legend><label>Yes<input type="radio" name="consent" value="yes"></label><label>No<input type="radio" name="consent" value="no"></label></fieldset>
<label>Expected salary<input name="salary"></label><input aria-label="Resume" type="file">
<button type="submit">Submit application</button></form><script>
window.submissions=0;window.opens=0;
document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submissions++;};
document.querySelector('#degree').onclick=()=>{window.opens++;document.querySelector('#degrees').hidden=false;};
document.querySelectorAll('#degrees [role=option]').forEach(option=>option.onclick=()=>{option.setAttribute('aria-selected','true');document.querySelector('#degree').textContent=option.textContent;});
</script>'''
PROFILE = {'schema_version': 1, 'fields': {'country': 'India', 'degree': 'Bachelor of Technology'}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', required=True)
    args = parser.parse_args()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, executable_path=args.executable)
        page = browser.new_page()
        page.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html', body=FORM))

        def preview(setup=None):
            page.goto('https://jobs.ashbyhq.com/fixture/application')
            for name in ('rules.js', 'controls.js', 'autofill.js'):
                page.add_script_tag(content=(BASE / 'extension' / name).read_text())
            if setup:
                page.evaluate(setup)
            return page.evaluate('profile=>WranglerApply.preview(profile)', PROFILE)

        def fill(plan, approved=True):
            return page.evaluate('request=>WranglerApply.fill(request)', {
                'token': plan['token'], 'approved': approved, 'ids': [field['id'] for field in plan['fields']]})

        plan = preview()
        assert plan['platform'] == 'ashby'
        assert {field['adapter'] for field in plan['fields']} == {'radio', 'dropdown'}, plan
        assert all(field['review_required'] for field in plan['fields'])
        assert any(field['reason_code'] == 'needs_user' for field in plan['manual'])
        assert page.evaluate('window.opens') == 0
        assert fill(plan, False)['status'] == 'handoff'
        assert not page.locator('[name=country]:checked').count()
        result = fill(plan)
        assert len(result['filled']) == 2, result
        assert page.locator('[name=country]:checked').input_value() == 'IN'
        assert page.locator('#degree').inner_text() == 'B.Tech'
        assert not page.locator('[name=consent]:checked').count()
        assert page.locator('[name=salary]').input_value() == ''
        assert page.evaluate('window.submissions') == 0
        assert fill(plan)['status'] == 'handoff'

        for competing in (False, True):
            setup_menu = """() => {
                const button=document.querySelector('#degree'), menu=document.querySelector('#degrees');
                const wrapper=document.createElement('div');wrapper.dataset.automationId='formField-degree';
                button.before(wrapper);wrapper.append(button);menu.remove();button.removeAttribute('aria-controls');
                button.onclick=()=>{window.opens++;button.after(menu);menu.hidden=false;COMPETING};
            }"""
            plan = preview(setup_menu.replace('COMPETING', "document.body.append(menu.cloneNode(true))" if competing else ''))
            assert page.evaluate('window.opens') == 0
            fill(plan)
            assert page.locator('#degree').inner_text() == ('Select qualification' if competing else 'B.Tech')
            assert page.evaluate('window.submissions') == 0

        plan = preview("document.querySelector('[value=US]').checked=true")
        assert all(field['adapter'] != 'radio' for field in plan['fields'])
        plan = preview()
        page.locator('#degree').evaluate("element=>element.setAttribute('aria-controls','unrelated')")
        result = fill(plan)
        assert page.locator('#degree').inner_text() == 'Select qualification'
        assert any('changed' in reason for reason in result['skipped'])

        plan = preview("document.querySelector('#degrees').insertAdjacentHTML('beforeend','<div role=option>B.Tech</div>')")
        result = fill(plan)
        assert page.locator('#degree').inner_text() == 'Select qualification'
        assert any('no unique' in reason for reason in result['skipped'])
        assert page.evaluate('window.submissions') == 0

        plan = preview()
        page.locator('[value=IN]').evaluate("element=>element.setAttribute('aria-label','Different choice')")
        result = fill(plan)
        assert not page.locator('[name=country]:checked').count()
        assert page.evaluate('window.submissions') == 0

        plan = preview("document.querySelector('form').insertAdjacentHTML('beforeend','<fieldset><legend>Previous country</legend><label>US<input type=radio name=country value=old checked></label></fieldset>')")
        assert all(field['adapter'] != 'radio' for field in plan['fields'])
        fill(plan)
        assert page.locator('[name=country]:checked').input_value() == 'old'
        browser.close()
    print('PASS: reviewed native radios and linked custom menus, consent/pay exclusions, no preview clicks, stale/duplicate choices, no overwrite or submission')


if __name__ == '__main__':
    main()
