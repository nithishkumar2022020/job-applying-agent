"""Synthetic HTTPS-only submission regression; all requests intercepted, no employers."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE = Path(__file__).resolve().parent.parent
CHROME = (Path.home() / 'Library/Caches/ms-playwright/chromium-1223/chrome-mac-arm64'
          / 'Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
URL = 'https://fixture.example.invalid/application'
FORM = '''<!doctype html><title>Synthetic application</title>
<form action="/receive" method="post"><fieldset>
<label>Name<input name="candidate" required value="Private Fixture"></label>
<label>Email<input name="email" type="email" value="fixture@example.invalid"></label>
<label>Answer<textarea name="answer">Private answer</textarea></label>
<label>Country<select name="country"><option value="in">India</option><option value="us">USA</option></select></label>
<label>Consent<input name="consent" type="checkbox"></label>
<label>Attachment<input name="attachment" type="file"></label>
<button type="submit">Submit application</button></fieldset></form>
<script>
window.clicks=0;window.submissions=0;
document.addEventListener('click',event=>{if(event.target.matches('button,input[type=submit]'))window.clicks++;},true);
document.addEventListener('submit',event=>{event.preventDefault();window.submissions++;},true);
</script>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', default=str(CHROME) if CHROME.exists() else None)
    args = parser.parse_args()
    script = (BASE / 'extension/submission.js').read_text()
    checks = 0
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        context = browser.new_context(service_workers='block')
        body = FORM
        unexpected = []

        def intercept(route):
            if route.request.url == URL and route.request.is_navigation_request():
                route.fulfill(status=200, content_type='text/html', body=body)
            else:
                unexpected.append(route.request.url)
                route.abort()

        context.route('**/*', intercept)
        page = context.new_page()
        page.clock.install()

        def load(html=FORM, setup=None):
            nonlocal body
            body = html
            page.goto(URL)
            if setup:
                page.evaluate(setup)
            page.add_script_tag(content=script)
            return page.evaluate('RoleAtlasSubmission.preview()')

        def submit(plan, approved=True):
            return page.evaluate('request=>RoleAtlasSubmission.submit(request)',
                                 {'token': plan.get('token'), 'approved': approved})

        def untouched():
            assert page.evaluate('[window.clicks,window.submissions]') == [0, 0]
            assert not page.locator('[name=consent]').is_checked()

        def rejected(plan):
            nonlocal checks
            assert submit(plan)['status'] == 'handoff'
            untouched()
            checks += 1

        plan = load()
        assert page.evaluate('RoleAtlasSubmission.api_version') == 3
        assert plan['status'] == 'preview' and plan['control_count'] == 8, plan
        assert plan['expires_in_seconds'] == 60 and plan['button_label'] == 'Submit application'
        assert plan['form_action'] == 'https://fixture.example.invalid/receive'
        assert all(word in plan['message'] for word in ['every field', 'attachment', 'consent', 'autosave'])
        assert 'Private' not in json.dumps(plan) and 'fixture@example.invalid' not in json.dumps(plan)
        untouched()
        page.evaluate(script)
        result = submit(plan)
        assert result['status'] == 'submission_attempted_unconfirmed', result
        assert 'No confirmation is inferred' in result['message']
        assert page.evaluate('[window.clicks,window.submissions]') == [1, 1]
        assert not page.locator('[name=consent]').is_checked()
        assert submit(plan)['status'] == 'handoff'
        assert page.evaluate('[window.clicks,window.submissions]') == [1, 1]
        checks += 1

        for approved in [False, None, 'true', 1, {}, []]:
            plan = load()
            assert submit(plan, approved)['status'] == 'handoff'
            rejected(plan)
        plan = load()
        assert page.evaluate('token=>RoleAtlasSubmission.submit({token})', plan['token'])['status'] == 'handoff'
        rejected(plan)
        plan = load()
        assert submit({'token': 'wrong'})['status'] == 'handoff'
        rejected(plan)
        plan = load()
        page.evaluate('RoleAtlasSubmission.cancel()')
        rejected(plan)
        plan = load()
        newer = page.evaluate('RoleAtlasSubmission.preview()')
        assert newer['token'] != plan['token']
        rejected(plan)

        mutations = [
            "document.querySelector('form').action='/different'",
            "document.querySelector('form').action='https://other.example.invalid/receive'",
            "document.querySelector('form').method='get'",
            "document.querySelector('[name=candidate]').value='Changed'",
            "document.querySelector('[name=answer]').value='Changed'",
            "document.querySelector('[name=country]').selectedIndex=1",
            "document.querySelector('[name=consent]').checked=true",
            "document.querySelector('[name=candidate]').disabled=true",
            "document.querySelector('button').setAttribute('formaction','/other')",
            "document.querySelector('button').setAttribute('formmethod','get')",
            "document.querySelector('button').textContent='Send application'",
            "document.querySelector('button').replaceWith(document.querySelector('button').cloneNode(true))",
            "document.querySelector('form').innerHTML=document.querySelector('form').innerHTML",
            "document.querySelector('fieldset').disabled=true",
            "document.querySelector('fieldset').hidden=true",
            "document.querySelector('button').setAttribute('aria-disabled','true')",
            "document.querySelector('form').action='/stale';document.querySelector('form').action='/receive'",
            "history.pushState({},'', '/changed')",
            "document.querySelector('[name=candidate]').setCustomValidity('Manual problem')",
            "document.body.insertAdjacentHTML('beforeend','<p>Complete the CAPTCHA</p>')",
            "window.WranglerApply={status:()=>({busy:true})}",
        ]
        for mutation in mutations:
            plan = load()
            page.evaluate(mutation)
            if 'checked=true' in mutation:
                assert submit(plan)['status'] == 'handoff'
                assert page.evaluate('[window.clicks,window.submissions]') == [0, 0]
                assert page.locator('[name=consent]').is_checked()
                checks += 1
            else:
                rejected(plan)

        plan = load()
        page.locator('[name=attachment]').set_input_files(
            {'name': 'resume.txt', 'mimeType': 'text/plain', 'buffer': b'Synthetic resume'})
        rejected(plan)
        plan = load(setup="""() => {
          const files=new DataTransfer();files.items.add(new File(['a'],'resume.txt',{type:'text/plain',lastModified:1}));
          document.querySelector('[name=attachment]').files=files.files;
        }""")
        page.evaluate("""() => {
          const files=new DataTransfer();files.items.add(new File(['bb'],'changed.txt',{type:'text/plain',lastModified:2}));
          document.querySelector('[name=attachment]').files=files.files;
        }""")
        rejected(plan)
        for replacement in ['b','a']:
            plan = load(setup="""() => {
              const files=new DataTransfer();files.items.add(new File(['a'],'resume.pdf',{type:'application/pdf',lastModified:123}));
              document.querySelector('[name=attachment]').files=files.files;
            }""")
            page.evaluate("""content => {
              const files=new DataTransfer();files.items.add(new File([content],'resume.pdf',{type:'application/pdf',lastModified:123}));
              document.querySelector('[name=attachment]').files=files.files;
            }""",replacement)
            rejected(plan)
        plan = load(setup="""() => {
          const files=new DataTransfer();files.items.add(new File(['a'],'resume.pdf',{type:'application/pdf',lastModified:123}));
          document.querySelector('[name=attachment]').files=files.files;
        }""")
        assert submit(plan)['status']=='submission_attempted_unconfirmed'
        assert page.evaluate('[window.clicks,window.submissions]')==[1,1]
        assert not page.locator('[name=consent]').is_checked()
        checks+=1
        plan = load(FORM.replace('<button type="submit">','<input type="file" name="secondAttachment"><button type="submit">'),setup="""() => {
          for(const [index,node] of [...document.querySelectorAll('input[type=file]')].entries()){
            const files=new DataTransfer();files.items.add(new File([String(index)],'document.pdf',{type:'application/pdf',lastModified:123}));node.files=files.files;
          }
        }""")
        page.evaluate("""() => {
          const nodes=[...document.querySelectorAll('input[type=file]')],first=nodes[0].files,second=nodes[1].files;
          nodes[0].files=second;nodes[1].files=first;
        }""")
        rejected(plan)
        plan = load()
        page.clock.fast_forward(60000)
        rejected(plan)
        plan = load()
        page.locator('[name=candidate]').fill('Changed')
        page.locator('[name=candidate]').fill('Private Fixture')
        rejected(plan)
        plan = load()
        page.evaluate("document.querySelector('button').insertAdjacentHTML('afterend','<button>Send application</button>')")
        rejected(plan)

        unsupported = [
            FORM.replace('Submit application', label) for label in
            ['Apply', 'Next', 'Continue', 'Submit', 'Submit application now']
        ] + [
            FORM.replace('</fieldset>', '<button>Send application</button></fieldset>'),
            FORM.replace('<button type="submit">', '<button type="button">'),
            FORM.replace('<button type="submit">', '<button type="reset">'),
            FORM.replace('<button type="submit">Submit application</button>', '<input type="button" value="Submit application">'),
            FORM.replace('<fieldset>', '<fieldset hidden>'),
            FORM.replace('<fieldset>', '<fieldset disabled>'),
            FORM.replace('<fieldset>', '<fieldset aria-disabled="true">'),
            FORM.replace('<fieldset>', '<fieldset inert>'),
            FORM.replace('<fieldset>', '<fieldset style="opacity:0">'),
            FORM.replace('<fieldset>', '<fieldset style="visibility:hidden">'),
            FORM.replace('<fieldset>', '<fieldset style="display:none">'),
            FORM.replace('value="Private Fixture"', 'value=""'),
            FORM.replace('fixture@example.invalid', 'invalid-email'),
            FORM.replace('<form action', '<form novalidate action'),
            FORM.replace('<button type="submit">', '<button type="submit" formnovalidate>'),
            FORM.replace('method="post"', 'method="dialog"'),
            FORM.replace('<button type="submit">', '<button type="submit" formmethod="dialog">'),
            FORM.replace('/receive', 'http://fixture.example.invalid/insecure'),
            FORM.replace('/receive', 'https://other.example.invalid/receive'),
            FORM.replace('<button type="submit">', '<button type="submit" formaction="https://other.example.invalid/receive">'),
            FORM.replace('<button type="submit">', '<button type="submit" aria-label="Apply">'),
            FORM.replace('</fieldset>', '<div role="combobox">Custom</div></fieldset>'),
            FORM.replace('</fieldset>', '<div contenteditable="true">Custom</div></fieldset>'),
            FORM.replace('</fieldset>', '<custom-widget></custom-widget></fieldset>'),
            FORM.replace('</fieldset>', '<iframe src="about:blank"></iframe></fieldset>'),
            FORM.replace('</fieldset>', '<input type="password"></fieldset>'),
            FORM.replace('</fieldset>', '<p>Sign in to continue</p></fieldset>'),
            FORM.replace('</fieldset>', '<p>Too many requests</p></fieldset>'),
            FORM.replace('</fieldset>', '<p>Checking your browser</p></fieldset>'),
            FORM.replace('</fieldset>', '<input name="g-recaptcha-response" type="hidden" value="solved"></fieldset>'),
            FORM.replace('<form action="/receive" method="post">', '<div>').replace('</form>', '</div>'),
        ]
        for html in unsupported:
            plan = load(html)
            assert plan['status'] == 'handoff', html
            rejected(plan)
        for setup in [
            "window.WranglerApply={status:()=>({busy:true})}",
            "window.WranglerApply={}",
            "document.body.appendChild(document.createElement('div')).attachShadow({mode:'open'})",
        ]:
            plan = load(setup=setup)
            assert plan['status'] == 'handoff', setup
            rejected(plan)

        for label in ['Submit application', 'Submit my application', 'Send application', 'Submit Application', 'SUBMIT APPLICATION', 'submit application', '  Submit   application  ']:
            for button in [f'<button type="submit">{label}</button>', f'<input type="submit" value="{label}">']:
                plan = load(FORM.replace('<button type="submit">Submit application</button>', button),
                            setup='window.WranglerApply={status:()=>({busy:false})}')
                assert plan['status'] == 'preview', plan
                assert submit(plan)['status'] == 'submission_attempted_unconfirmed'
                assert page.evaluate('[window.clicks,window.submissions]') == [1, 1]
                checks += 1
        plan = load(FORM.replace('<button type="submit">', '<button type="submit" formaction="/approved-target">'))
        assert plan['form_action'] == 'https://fixture.example.invalid/approved-target'
        assert submit(plan)['status'] == 'submission_attempted_unconfirmed'
        assert page.evaluate('[window.clicks,window.submissions]') == [1, 1]
        checks += 1
        page.goto('about:blank')
        page.set_content(FORM)
        page.add_script_tag(content=script)
        assert page.evaluate('RoleAtlasSubmission.preview().status') == 'handoff'
        untouched()
        checks += 1
        plan = load()
        page.evaluate('''token=>document.querySelector('button').addEventListener('click',()=>{
          window.reentrant=RoleAtlasSubmission.submit({token,approved:true});
        })''', plan['token'])
        assert submit(plan)['status'] == 'submission_attempted_unconfirmed'
        assert page.evaluate('window.reentrant.status') == 'handoff'
        assert page.evaluate('[window.clicks,window.submissions]') == [1, 1]
        checks += 1
        assert not unexpected, unexpected
        browser.close()
    print(f'PASS: {checks} synthetic submission checks; no unmocked requests or live submissions.')


if __name__ == '__main__':
    main()
