"""Combined extension journey on an isolated employer fixture; never live submission."""
import argparse
import hashlib
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE = Path(__file__).resolve().parent.parent
URL = 'https://application.example.invalid/job/early-career'
FILES = {'resume': ('resume.pdf', b'%PDF-1.4\nFixture resume\n%%EOF'),
         'cover_letter': ('cover.pdf', b'%PDF-1.4\nFixture cover letter\n%%EOF')}
PROFILE = {'schema_version': 1, 'fields': {'first_name': 'Fixture', 'email': 'fixture@example.invalid',
                                        'full_time_years': '0.5'}}
FORM = '''<!doctype html><title>Application fixture</title><form method="post" action="/receive">
<label>First name<input id="first" name="first_name" required></label>
<label>Email<input id="email" type="email" required></label>
<label>Years of full-time experience<input id="years" type="number" step="0.5" required></label>
<label>Resume PDF<input id="resume" type="file" accept=".pdf" required></label>
<label>Cover letter PDF<input id="cover_letter" type="file" accept=".pdf"></label>
<label>I confirm my answers are accurate<input id="consent" type="checkbox" required></label>
<button type="submit">Submit application</button></form><script>
window.submissions=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submissions++;};
</script>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    receipt = {'schema_version': 1, 'approval_id': 'fixture-approved-pair', 'job_url': URL,
               'files': {key: {'filename': name, 'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)}
                         for key, (name, content) in FILES.items()}}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        context = browser.new_context(service_workers='block')
        unexpected = []

        def intercept(route):
            if route.request.url == URL and route.request.is_navigation_request():
                route.fulfill(status=200, content_type='text/html', body=FORM)
            else:
                unexpected.append(route.request.url)
                route.abort()

        context.route('**/*', intercept)
        page = context.new_page()
        page.goto(URL)
        for filename in ('rules.js', 'controls.js', 'autofill.js', 'submission.js', 'attachment.js'):
            page.add_script_tag(content=(BASE / 'extension' / filename).read_text())
        plan = page.evaluate('profile=>WranglerApply.preview(profile)', PROFILE)
        assert {field['key'] for field in plan['fields']} == {'first_name', 'email', 'full_time_years'}
        filled = page.evaluate('request=>WranglerApply.fill(request)', {
            'token': plan['token'], 'approved': True, 'ids': [field['id'] for field in plan['fields']]})
        assert len(filled['filled']) == 3, filled
        assert page.locator('#years').input_value() == '0.5'
        assert page.evaluate('window.submissions') == 0
        assert not page.locator('#consent').is_checked()
        assert page.evaluate('RoleAtlasSubmission.preview()')['status'] == 'handoff'
        for variant, (filename, content) in FILES.items():
            scan = page.evaluate('RoleAtlasAttachment.scan()')
            field = next(field for field in scan['fields'] if variant.replace('_', ' ') in field['label'].lower())
            preview = page.evaluate('request=>RoleAtlasAttachment.preview(request)', {
                'field_id': field['id'], 'filename': filename, 'bytes': list(content), 'receipt': receipt})
            assert preview['status'] == 'preview', preview
            approval = {'valid': True, **{key: preview[key] for key in ('approval_id', 'variant', 'job_url', 'sha256', 'filename')}}
            attached = page.evaluate('request=>RoleAtlasAttachment.attach(request)', {
                'token': preview['token'], 'approved': True, 'approval': approval})
            assert attached['status'] == 'attached_unconfirmed', attached
            assert page.locator('#' + variant).evaluate('field=>field.files[0].name') == filename
        assert page.evaluate('window.submissions') == 0
        assert page.evaluate('RoleAtlasSubmission.preview()')['status'] == 'handoff'
        page.locator('#consent').check()
        preview = page.evaluate('RoleAtlasSubmission.preview()')
        assert preview['status'] == 'preview', preview
        page.locator('#first').fill('Changed after approval')
        assert page.evaluate('request=>RoleAtlasSubmission.submit(request)', {
            'token': preview['token'], 'approved': True})['status'] == 'handoff'
        assert page.evaluate('window.submissions') == 0
        preview = page.evaluate('RoleAtlasSubmission.preview()')
        request = {'token': preview['token'], 'approved': True}
        result = page.evaluate('request=>RoleAtlasSubmission.submit(request)', request)
        assert result['status'] == 'submission_attempted_unconfirmed', result
        assert page.evaluate('window.submissions') == 1
        assert page.evaluate('request=>RoleAtlasSubmission.submit(request)', request)['status'] == 'handoff'
        assert page.evaluate('window.submissions') == 1
        assert not unexpected, unexpected
        browser.close()
    print('PASS: combined fill, two approved attachments, manual consent, stale-approval rejection and one approved fixture submission; no live traffic')


if __name__ == '__main__':
    main()
