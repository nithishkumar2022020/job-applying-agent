"""Exercise real native file inputs with synthetic PDFs and fake approval metadata.

All browser requests are intercepted; no employer/backend is contacted. A successful
attachment means only native files were set, never confirmed employer processing.
Run with .venv/bin/python tests/check_document_bundle_browser.py [--executable CHROME].
"""

import argparse
import copy
import hashlib
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError, sync_playwright


BASE = Path(__file__).resolve().parent.parent
CHROME = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
URL = 'https://fixture.example.invalid/application'
PDF = b'%PDF-1.4\nSynthetic bundle resume only\n%%EOF'
COVER = b'%PDF-1.4\nSynthetic bundle cover letter only\n%%EOF'
SCRIPTS = ['rules.js', 'controls.js', 'autofill.js', 'attachment.js', 'document-runner.js']
APPROVAL_KEYS = ['approval_id', 'variant', 'job_url', 'sha256', 'filename']
FORM = '''<!doctype html><html><head><title>Synthetic application</title></head><body>
<form id="application" action="/receive" method="post">
<label for="name">Full name</label><input id="name" name="name">
<label for="resume">Resume PDF</label><input id="resume" type="file" accept=".pdf">
<label for="cover">Cover letter PDF</label><input id="cover" type="file" accept="application/pdf">
<button type="submit">Submit application</button></form>
<script>
window.audit={clicks:0,submits:0,input:[],change:[]};
document.addEventListener('click',event=>{if(event.target.closest('button'))audit.clicks++;});
document.addEventListener('submit',event=>{event.preventDefault();audit.submits++;});
for(const type of ['input','change'])document.addEventListener(type,event=>{
  if(event.target.type==='file')audit[type].push(event.target.id);
});
</script></body></html>'''


def metadata(filename, content):
    return {'filename': filename, 'bytes': len(content),
            'sha256': hashlib.sha256(content).hexdigest()}


RECEIPT = {'schema_version': 1, 'approval_id': 'synthetic-bundle-approval', 'job_url': URL,
           'files': {'resume': metadata('resume.pdf', PDF),
                     'cover_letter': metadata('cover.pdf', COVER)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executable', default=str(CHROME) if CHROME.exists() else None)
    args = parser.parse_args()
    failures = []
    checks = 0
    with sync_playwright() as runner:
        options = {'executable_path': args.executable} if args.executable else {}
        browser = runner.chromium.launch(headless=True, **options)
        context = browser.new_context(service_workers='block')
        unexpected = []
        page_errors = []
        body = FORM

        def intercept(route):
            if (route.request.url == URL and route.request.is_navigation_request()
                    and route.request.method == 'GET'):
                route.fulfill(status=200, content_type='text/html', body=body)
            else:
                unexpected.append(f'{route.request.method} {route.request.url}')
                route.abort()

        context.route('**/*', intercept)
        page = context.new_page()
        page.on('pageerror', lambda error: page_errors.append(str(error)))

        def load(html=FORM, setup=None):
            nonlocal body
            body = html
            page.goto(URL)
            if setup:
                page.evaluate(setup)
            for filename in SCRIPTS:
                page.add_script_tag(content=(BASE / 'extension' / filename).read_text())
            assert page.evaluate('document.visibilityState') == 'visible'
            assert page.evaluate('WranglerApply.status().busy') is False

        def preview(receipt=None):
            return page.evaluate('receipt=>RoleAtlasDocumentRun.preview(receipt)',
                                 RECEIPT if receipt is None else receipt)

        def prepare(bundle, variant='resume', content=None, receipt=None):
            if content is None:
                content = PDF if variant == 'resume' else COVER
            return page.evaluate('request=>RoleAtlasDocumentRun.prepare(request)', {
                'token': bundle.get('token'), 'variant': variant,
                'receipt': RECEIPT if receipt is None else receipt, 'bytes': list(content)})

        def approval_for(document):
            return {'valid': True, **{key: document.get(key) for key in APPROVAL_KEYS}}

        def attach(bundle, document, variant='resume', **overrides):
            request = {'token': bundle.get('token'), 'variant': variant,
                       'attachment_token': document.get('token'), 'approved': True,
                       'approval': approval_for(document)}
            request.update(overrides)
            return page.evaluate('request=>RoleAtlasDocumentRun.attach(request)', request)

        def expect_status(result, expected):
            assert result.get('status') == expected, result
            return result

        def bundle_preview(variants=('resume', 'cover_letter')):
            result = expect_status(preview(), 'preview')
            assert isinstance(result.get('token'), str) and result['token']
            assert page.evaluate('Date.now()') < result['expires_at'] <= page.evaluate('Date.now()') + 120000
            assert [field['variant'] for field in result['fields']] == list(variants), result
            for field in result['fields']:
                assert field['label']
                for key, value in RECEIPT['files'][field['variant']].items():
                    assert field[key] == value, (key, field)
                assert isinstance(field['bytes'], int), 'Preview must contain byte count, not PDF bytes'
            assert 'Synthetic bundle' not in str(result)
            assert all(isinstance(value, (str, int, float, bool, type(None)))
                       for field in result['fields'] for value in field.values()), result
            return result

        def document_preview(bundle, variant='resume'):
            result = expect_status(prepare(bundle, variant), 'preview')
            expected = RECEIPT['files'][variant]
            assert {key: result[key] for key in APPROVAL_KEYS} == {
                'approval_id': RECEIPT['approval_id'], 'variant': variant, 'job_url': URL,
                'sha256': expected['sha256'], 'filename': expected['filename']}
            assert result['token'] != bundle['token']
            return result

        def files():
            return page.evaluate('''async()=>{
              const result={};
              for(const field of document.querySelectorAll('input[type=file]')){
                result[field.id]=await Promise.all([...field.files].map(async file=>({
                  name:file.name,type:file.type,bytes:[...new Uint8Array(await file.arrayBuffer())]
                })));
              }
              return result;
            }''')

        def no_uploads():
            assert all(not selected for selected in files().values()), files()
            assert page.evaluate('[audit.input,audit.change]') == [[], []]

        def native_attached(field, content, filename):
            assert files()[field] == [{'name': filename, 'type': 'application/pdf', 'bytes': list(content)}]

        def check(name, action):
            nonlocal checks
            checks += 1
            try:
                action()
                assert page.evaluate('[audit.clicks,audit.submits]') == [0, 0], 'No submit click is allowed'
                print(f'PASS: {name}', flush=True)
            except (AssertionError, PlaywrightError, KeyError, TypeError) as error:
                failures.append(f'{name}: {error}')
                print(f'FAIL: {name}: {error}', flush=True)

        def sequential():
            load()
            bundle = bundle_preview()
            no_uploads()
            document = document_preview(bundle)
            no_uploads()
            expect_status(attach(bundle, document), 'attached_unconfirmed')
            native_attached('resume', PDF, 'resume.pdf')
            page.evaluate('''()=>{
              const field=document.getElementById('name');
              field.value='Synthetic Approved Applicant';
              field.setAttribute('value',field.value);
              field.dispatchEvent(new Event('input',{bubbles:true}));
            }''')
            document = document_preview(bundle, 'cover_letter')
            expect_status(attach(bundle, document, 'cover_letter'), 'attached_unconfirmed')
            native_attached('resume', PDF, 'resume.pdf')
            native_attached('cover', COVER, 'cover.pdf')
            assert page.locator('#name').input_value() == 'Synthetic Approved Applicant'
            assert page.evaluate('[audit.input,audit.change]') == [['resume', 'cover'], ['resume', 'cover']]
            expect_status(prepare(bundle), 'handoff')
            expect_status(attach(bundle, document, 'cover_letter'), 'handoff')

        check('sequential native PDFs, fresh scans, preserved known values, no signature overhang', sequential)

        def resume_only():
            load(FORM.replace('<label for="cover">Cover letter PDF</label><input id="cover" type="file" accept="application/pdf">', ''))
            bundle = bundle_preview(('resume',))
            expect_status(prepare(bundle, 'cover_letter'), 'handoff')
            document = document_preview(bundle)
            expect_status(attach(bundle, document), 'attached_unconfirmed')
            native_attached('resume', PDF, 'resume.pdf')

        check('absent cover field does not block resume-only bundle', resume_only)

        def occupied():
            load()
            page.locator('#resume').set_input_files({'name': 'existing.pdf', 'mimeType': 'application/pdf', 'buffer': PDF})
            before = files()
            bundle = bundle_preview(('cover_letter',))
            expect_status(prepare(bundle), 'handoff')
            document = document_preview(bundle, 'cover_letter')
            expect_status(attach(bundle, document, 'cover_letter'), 'attached_unconfirmed')
            assert files()['resume'] == before['resume']

        check('occupied native resume excluded, never replaced', occupied)

        refused_fixtures = {
            'duplicate resume labels': FORM.replace('</form>', '<label for="other">Resume PDF</label><input id="other" type="file"></form>'),
            'combined resume and cover label': FORM.replace('Resume PDF', 'Resume or cover letter PDF').replace('Cover letter PDF', 'Additional document'),
            'different forms': FORM.replace('<label for="cover">', '</form><form id="other-form" action="/other"><label for="cover">'),
            'missing resume DOM ID': FORM.replace('for="resume">Resume PDF</label><input id="resume"', '>Resume PDF<input').replace('type="file" accept=".pdf">', 'type="file" accept=".pdf"></label>'),
            'duplicate DOM IDs': FORM.replace('</form>', '<input id="resume" type="file" aria-label="Resume PDF"></form>').replace('Cover letter PDF', 'Other document'),
            'external form target': FORM.replace('method="post"', 'method="post" target="_blank"'),
        }
        for name, html in refused_fixtures.items():
            def refusal(html=html):
                load(html)
                expect_status(preview(), 'handoff')
                no_uploads()
            check(name + ' refuses bundle', refusal)

        mutations = {
            'page title': "document.title='Different employer application'",
            'page heading': "document.body.insertAdjacentHTML('afterbegin','<h1>Different job application</h1>')",
            'field attribute': "document.getElementById('resume').accept='image/png'",
            'visible label': "document.querySelector('label[for=resume]').textContent='Different document'",
            'aria label': "document.getElementById('resume').setAttribute('aria-label','Different document')",
            'form action': "document.getElementById('application').action='/different-employer-endpoint'",
            'form method': "document.getElementById('application').method='get'",
            'element identity': "document.getElementById('resume').replaceWith(document.getElementById('resume').cloneNode(true))",
            'element disconnected': "document.getElementById('resume').remove()",
            'field disabled': "document.getElementById('resume').disabled=true",
            'field moved to another form': "document.body.appendChild(document.createElement('form')).appendChild(document.getElementById('resume'))",
        }
        for stage in ['before prepare', 'before attach']:
            for name, mutation in mutations.items():
                def stale(stage=stage, mutation=mutation):
                    load()
                    bundle = bundle_preview()
                    document = document_preview(bundle) if stage == 'before attach' else None
                    page.evaluate(mutation)
                    result = attach(bundle, document) if document else prepare(bundle)
                    expect_status(result, 'handoff')
                    no_uploads()
                check(f'stale {name} {stage}', stale)

        for stage in ['before prepare', 'before attach']:
            for reason in ['expiry', 'URL change', 'cancel', 'superseded preview']:
                def invalidated(stage=stage, reason=reason):
                    load()
                    bundle = bundle_preview()
                    document = document_preview(bundle) if stage == 'before attach' else None
                    try:
                        if reason == 'expiry':
                            page.evaluate('''()=>{window.originalDateNow=Date.now;
                              const expired=Date.now()+120001;Date.now=()=>expired;}''')
                        elif reason == 'URL change':
                            page.evaluate("history.replaceState({},'', '?another-job')")
                        elif reason == 'cancel':
                            page.evaluate('RoleAtlasDocumentRun.cancel()')
                        else:
                            expect_status(preview(), 'preview')
                        expect_status(attach(bundle, document) if document else prepare(bundle), 'handoff')
                        no_uploads()
                    finally:
                        page.evaluate('''()=>{if(window.originalDateNow){Date.now=window.originalDateNow;
                          delete window.originalDateNow;}}''')
                check(f'{reason} {stage}', invalidated)

        for mode in ['missing bundle approval', 'missing underlying approval', 'backend denial'] + APPROVAL_KEYS:
            def denied(mode=mode):
                load()
                bundle = bundle_preview()
                document = document_preview(bundle)
                if mode == 'missing bundle approval':
                    overrides = {'approved': False}
                elif mode == 'missing underlying approval':
                    overrides = {'approval': None}
                else:
                    approval = approval_for(document)
                    approval['valid' if mode == 'backend denial' else mode] = False if mode == 'backend denial' else 'tampered'
                    overrides = {'approval': approval}
                expect_status(attach(bundle, document, **overrides), 'handoff')
                no_uploads()
            check(mode + ' cannot attach', denied)

        def wrong_bundle_token():
            load()
            bundle = bundle_preview()
            document = document_preview(bundle)
            expect_status(attach(bundle, document, token=document['token']), 'handoff')
            no_uploads()

        check('underlying token is not bundle approval token', wrong_bundle_token)

        def wrong_attachment_token():
            load()
            bundle = bundle_preview()
            document = document_preview(bundle)
            expect_status(attach(bundle, document, attachment_token=bundle['token']), 'handoff')
            no_uploads()

        check('bundle token is not underlying attachment token', wrong_attachment_token)

        def swapped_variant():
            load()
            bundle = bundle_preview()
            document = document_preview(bundle, 'cover_letter')
            expect_status(attach(bundle, document, 'resume'), 'handoff')
            no_uploads()

        check('cross-variant underlying token cannot upload wrong PDF', swapped_variant)

        def superseded_attachment():
            load()
            bundle = bundle_preview()
            resume = document_preview(bundle)
            document_preview(bundle, 'cover_letter')
            expect_status(attach(bundle, resume), 'handoff')
            no_uploads()

        check('fresh scan invalidates older underlying attachment token', superseded_attachment)

        for mode in ['PDF bytes', 'non-PDF', 'receipt approval', 'receipt hash', 'receipt URL']:
            def tampered(mode=mode):
                load()
                bundle = bundle_preview()
                receipt = copy.deepcopy(RECEIPT)
                content = PDF
                if mode == 'PDF bytes':
                    content += b'tampered'
                elif mode == 'non-PDF':
                    content = b'not a PDF'
                elif mode == 'receipt approval':
                    receipt['approval_id'] = 'another-approval'
                elif mode == 'receipt hash':
                    receipt['files']['resume']['sha256'] = '0' * 64
                else:
                    receipt['job_url'] += '?different-job'
                expect_status(prepare(bundle, content=content, receipt=receipt), 'handoff')
                no_uploads()
            check('tampered ' + mode + ' refuses preparation', tampered)

        def caller_bytes_mutated():
            load()
            bundle = bundle_preview()
            document = page.evaluate('''async request=>{
              const result=await RoleAtlasDocumentRun.prepare(request);
              request.bytes.fill(0);return result;
            }''', {'token': bundle['token'], 'variant': 'resume', 'receipt': RECEIPT, 'bytes': list(PDF)})
            expect_status(document, 'preview')
            expect_status(attach(bundle, document), 'attached_unconfirmed')
            native_attached('resume', PDF, 'resume.pdf')

        check('prepared bytes are isolated from caller array mutation', caller_bytes_mutated)

        def linked_native():
            load(setup="document.getElementById('resume').style.display='none';document.getElementById('cover').style.display='none'")
            scan = page.evaluate('RoleAtlasAttachment.scan()')
            assert [field['adapter'] for field in scan['fields']] == ['linked_native_file', 'linked_native_file']
            bundle = bundle_preview()
            for variant, field, content, filename in [('resume', 'resume', PDF, 'resume.pdf'),
                                                       ('cover_letter', 'cover', COVER, 'cover.pdf')]:
                document = document_preview(bundle, variant)
                expect_status(attach(bundle, document, variant), 'attached_unconfirmed')
                native_attached(field, content, filename)

        check('CSS-hidden native fields with visible associated labels supported', linked_native)

        for marker in ['<p>Verify you are human</p>', '<input type="password">',
                       '<div class="g-recaptcha"></div>', '<p>Access denied</p>',
                       '<p>Sign in to apply</p>']:
            for stage in ['before preview', 'before prepare', 'before attach']:
                def challenge(marker=marker, stage=stage):
                    load()
                    bundle = bundle_preview() if stage != 'before preview' else None
                    document = document_preview(bundle) if stage == 'before attach' else None
                    page.evaluate('marker=>document.body.insertAdjacentHTML("beforeend",marker)', marker)
                    if document:
                        result = attach(bundle, document)
                    elif bundle:
                        result = prepare(bundle)
                    else:
                        result = preview()
                    expect_status(result, 'handoff')
                    no_uploads()
                    assert page.locator('body').inner_html().find(marker) >= 0
                check(f'challenge {marker} {stage} hands off without bypass', challenge)

        if unexpected:
            failures.append(f'Unexpected requests (all aborted): {unexpected}')
        if page_errors:
            failures.append(f'Browser page errors: {page_errors}')
        context.close()
        browser.close()
    if failures:
        raise SystemExit(f'FAIL: {len(failures)} failures across {checks} synthetic checks:\n' + '\n'.join(failures))
    print(f'PASS: {checks} synthetic document-bundle checks; native attachment only, '
          'employer processing unconfirmed; no live traffic or submission clicks.')


if __name__ == '__main__':
    main()
