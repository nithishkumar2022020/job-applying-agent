"""Optional isolated browser regression: no live employer requests or applications."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright


BASE = Path(__file__).resolve().parent.parent
PROFILE = {'schema_version': 1, 'fields': {'first_name': 'Fixture', 'email': 'fixture@example.invalid',
                                         'full_time_years': '0.5', 'notice_days': '0'}}
FORM = '''<!doctype html><title>Fixture employer application</title><form>
<label>First Name<input name="first_name"></label>
<label>Email<input name="email" type="email"></label>
<label>Years of full-time experience<input name="experience" type="number" step="0.5"></label>
<label>Notice period (days)<input name="notice" type="number"></label>
<label>Manager email<input name="manager" type="email"></label>
<label>Expected salary<input name="salary"></label>
<label>Why join us?<textarea name="essay"></textarea></label>
<label>Agree to terms<input name="consent" type="checkbox"></label>
<input name="resume" type="file"><button type="submit">Submit application</button></form>
<script>window.submissions=0;window.clicks=0;document.querySelector('form').addEventListener('submit',event=>{event.preventDefault();window.submissions++;});document.querySelector('button').onclick=()=>window.clicks++;</script>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        page = browser.new_page()
        page.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html', body=FORM))

        def preview(body=FORM):
            page.goto('https://jobs.lever.co/fixture/job')
            if body != FORM:
                page.set_content(body)
            for filename in ('rules.js', 'autofill.js'):
                page.add_script_tag(content=(BASE / 'extension' / filename).read_text())
            return page.evaluate('profile => WranglerApply.preview(profile)', PROFILE)

        def fill(plan, approved=True):
            return page.evaluate('request => WranglerApply.fill(request)', {'token': plan.get('token'), 'ids': [field['id'] for field in plan['fields']], 'approved': approved})

        plan = preview()
        assert len(plan['fields']) == 4
        assert len(plan['manual']) == 5
        assert fill(plan, False)['status'] == 'handoff'
        assert page.locator('[name=first_name]').input_value() == ''
        result = fill(plan)
        assert result['status'] == 'review_required', result
        assert len(result['filled']) == 4, result
        assert page.locator('[name=experience]').input_value() == '0.5'
        assert page.locator('[name=notice]').input_value() == '0'
        for name in ('manager', 'salary', 'essay'):
            assert page.locator(f'[name={name}]').input_value() == ''
        assert not page.locator('[name=consent]').is_checked()
        assert page.evaluate('window.submissions + window.clicks') == 0
        assert fill(plan)['status'] == 'handoff'

        plan = preview(FORM.replace('step="0.5"', 'step="1"'))
        assert not any(field['key'] == 'full_time_years' for field in plan['fields'])
        plan = preview()
        page.locator('[name=first_name]').fill('Existing')
        result = fill(plan)
        assert page.locator('[name=first_name]').input_value() == 'Existing'
        assert result['skipped']

        for body in ('<p>Verify you are human</p>', '<input type="password">', '<p>Too many requests</p>'):
            assert preview(body)['status'] == 'handoff'

        plan = preview()
        page.evaluate('history.pushState({}, "", "/fixture/different-job")')
        assert fill(plan)['status'] == 'handoff'

        plan = preview()
        request = {'token': plan['token'], 'ids': [field['id'] for field in plan['fields']], 'approved': True}
        page.evaluate('request => {window.filling = WranglerApply.fill(request); return true;}', request)
        page.wait_for_timeout(100)
        page.evaluate('WranglerApply.cancel()')
        assert page.evaluate('window.filling')['status'] == 'handoff'
        assert page.evaluate('window.submissions + window.clicks') == 0

        browser.close()
    print('PASS: fixture-only draft filling, explicit approval, one-shot preview, numeric precision, no submit/click, unknown fields untouched, blocker handoff, URL change, overwrite guard and Stop')


if __name__ == '__main__':
    main()
