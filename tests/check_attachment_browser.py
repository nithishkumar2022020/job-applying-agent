"""Synthetic PDF attachment and mocked local approval checks; no live traffic."""
import argparse
import hashlib
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
CHROME = (Path.home() / 'Library/Caches/ms-playwright/chromium-1223/chrome-mac-arm64'
          / 'Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
URL = 'https://fixture.example.invalid/application'
PDF = b'%PDF-1.4\nSynthetic resume\n%%EOF'
COVER = b'%PDF-1.4\nSynthetic cover letter\n%%EOF'
FORM = '''<!doctype html><form action="/receive" method="post">
<label>Resume PDF<input id="resume" type="file" accept=".pdf"></label>
<input id="cover" aria-label="Cover letter PDF" type="file" accept="application/pdf">
<button type="submit">Submit application</button></form>
<script>window.clicks=0;window.submissions=0;
document.addEventListener('click',event=>{if(event.target.matches('button'))window.clicks++;});
document.addEventListener('submit',event=>{event.preventDefault();window.submissions++;});</script>'''


def metadata(filename, content):
    return {'filename': filename, 'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)}


RECEIPT = {'schema_version': 1, 'approval_id': 'synthetic-approval', 'job_url': URL,
           'files': {'resume': metadata('resume.pdf', PDF), 'cover_letter': metadata('cover.pdf', COVER)}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable', default=str(CHROME) if CHROME.exists() else None)
    args = parser.parse_args()
    checks = 0
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        context = browser.new_context(service_workers='block')
        unexpected = []
        body = FORM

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
            for filename in ['rules.js', 'controls.js', 'submission.js', 'attachment.js']:
                page.add_script_tag(content=(BASE / 'extension' / filename).read_text())
            return page.evaluate('RoleAtlasAttachment.scan()')

        def preview(scan, content=PDF, filename='resume.pdf', receipt=None, field=0):
            return page.evaluate('request=>RoleAtlasAttachment.preview(request)', {
                'field_id': scan['fields'][field]['id'], 'filename': filename,
                'bytes': list(content), 'receipt': receipt or RECEIPT})

        def attach(plan, approval=None, approved=True):
            return page.evaluate('request=>RoleAtlasAttachment.attach(request)', {
                'token': plan.get('token'), 'approved': approved,
                'approval': approval if approval is not None else {
                    'valid': True, **{key: plan.get(key) for key in ['approval_id', 'variant', 'job_url', 'sha256', 'filename']}}})

        def untouched():
            assert page.evaluate('[window.clicks,window.submissions]') == [0, 0]
            assert page.locator('#resume').evaluate_all('fields=>fields.length>0&&fields.every(field=>field.files.length===0)')

        custom = '<meta charset="utf-8"><form><button type="button">Upload your résumé</button><button type="button" hidden>Add cover letter</button></form><button type="button">Attach cover letter</button>'
        scan = load(custom)
        assert scan['status'] == 'handoff' and scan['draft_requests'] == ['resume'] and not scan.get('fields'), scan
        assert not load(custom + '<input type="password">').get('draft_requests')
        checks += 2

        for content, filename, receipt in [
            (PDF + b'changed', 'resume.pdf', RECEIPT),
            (PDF, 'renamed.pdf', RECEIPT),
            (PDF, 'resume.pdf', {**RECEIPT, 'job_url': URL + '?other-job'}),
            (b'not a pdf', 'resume.pdf', RECEIPT),
            (PDF, 'resume.pdf', {**RECEIPT, 'schema_version': 2}),
            (PDF, 'resume.pdf', {**RECEIPT, 'files': {'resume': RECEIPT['files']['resume']}}),
        ]:
            assert preview(load(), content, filename, receipt)['status'] == 'handoff'
            untouched()
            checks += 1

        for mutation in [
            "document.getElementById('resume').setAttribute('aria-label','Different upload')",
            "document.getElementById('resume').outerHTML=document.getElementById('resume').outerHTML",
            "history.replaceState({},'', '?different-job')",
            "document.getElementById('resume').disabled=true",
            "document.getElementById('resume').style.display='none'",
            "document.querySelector('form').appendChild(document.createElement('iframe'))",
            "document.querySelector('form').appendChild(document.createElement('div')).attachShadow({mode:'open'})",
        ]:
            plan = preview(load())
            page.evaluate(mutation)
            assert attach(plan)['status'] == 'handoff', mutation
            untouched()
            checks += 1

        plan = preview(load())
        page.clock.fast_forward(120001)
        assert attach(plan)['status'] == 'handoff'
        untouched()
        checks += 1

        plan = preview(load())
        page.locator('#resume').set_input_files({'name': 'existing.pdf', 'mimeType': 'application/pdf', 'buffer': PDF})
        assert attach(plan)['status'] == 'handoff'
        assert page.locator('#resume').evaluate('field=>field.files[0].name') == 'existing.pdf'
        assert not page.evaluate('window.submissions')
        checks += 1

        for approval, approved in [({'valid': False}, True), ({'valid': True}, True), (None, False)]:
            plan = preview(load())
            assert attach(plan, approval, approved)['status'] == 'handoff'
            untouched()
            checks += 1

        for variant, content, filename, field in [('resume', PDF, 'resume.pdf', 0), ('cover_letter', COVER, 'cover.pdf', 1)]:
            scan = load()
            final = page.evaluate('RoleAtlasSubmission.preview()')
            assert final['status'] == 'preview'
            plan = preview(scan, content, filename, field=field)
            assert plan['variant'] == variant
            assert page.evaluate('request=>RoleAtlasSubmission.submit(request)', {'token': final['token'], 'approved': True})['status'] == 'handoff'
            final = page.evaluate('RoleAtlasSubmission.preview()')
            assert attach(plan)['status'] == 'attached_unconfirmed'
            selected = '#resume' if field == 0 else '#cover'
            assert page.locator(selected).evaluate('async field=>Array.from(new Uint8Array(await field.files[0].arrayBuffer()))') == list(content)
            assert page.evaluate('request=>RoleAtlasSubmission.submit(request)', {'token': final['token'], 'approved': True})['status'] == 'handoff'
            assert attach(plan)['status'] == 'handoff'
            assert page.evaluate('[window.clicks,window.submissions]') == [0, 0]
            checks += 1

        for html in [FORM.replace('</form>', '<p>CAPTCHA</p></form>'),
                     FORM.replace('</form>', '<input type="password"></form>'),
                     FORM.replace('</form>', '<p>Sign in to apply</p></form>'),
                     FORM.replace('</form>', '<iframe></iframe></form>'),
                     FORM.replace('</form>', '</form><iframe src="about:blank#recaptcha"></iframe>')]:
            assert load(html)['status'] == 'handoff'
            untouched()
            checks += 1
        for attribute in ['multiple', 'webkitdirectory', 'hidden', 'disabled', 'accept="image/png"']:
            scan = load(FORM.replace('id="resume" type="file" accept=".pdf"', f'id="resume" type="file" {attribute}'))
            assert [field['label'] for field in scan['fields']] == ['Cover letter PDF']
            checks += 1
        for caption in ['Delete file','Remove resume','Delete cover-letter']:
            occupied=FORM.replace('<label>Resume PDF','<section><label>Resume PDF',1).replace('</label>',f'</label><p>saved-resume.pdf</p><button type="button">{caption}</button><button type="button">Replace</button></section>',1)
            scan=load(occupied)
            assert [field['label'] for field in scan['fields']]==['Cover letter PDF']
            untouched();checks+=1
        occupied=FORM.replace('<label>Resume PDF','<section><label>Resume PDF',1).replace('</label>','</label><p>saved-resume.pdf</p><button type="button" title="Delete file"><svg width="16" height="16"></svg></button></section>',1)
        scan=load(occupied)
        assert [field['label'] for field in scan['fields']]==['Cover letter PDF']
        untouched();checks+=1
        plan=preview(load())
        page.evaluate("document.getElementById('resume').closest('label').insertAdjacentHTML('beforeend','<span>restored-resume.pdf</span><button type=button>Delete file</button>')")
        assert attach(plan)['status']=='handoff'
        untouched();checks+=1
        scan=load(FORM.replace('</form>','<button type="button">Remove employment</button></form>'))
        assert len(scan['fields'])==2
        checks+=1
        for setup in ["document.getElementById('resume').style.display='none'", "document.body.appendChild(document.createElement('iframe'))", "document.body.appendChild(document.createElement('div')).attachShadow({mode:'open'})", "const form=document.querySelector('form'),shell=document.createElement('app-shell');form.before(shell);shell.append(form)"]:
            scan=load(setup=setup);plan=preview(scan)
            assert plan['status']=='preview',plan
            assert attach(plan)['status']=='attached_unconfirmed'
            assert page.locator('#resume').evaluate('field=>field.files[0].name')=='resume.pdf'
            assert page.evaluate('[window.clicks,window.submissions]')==[0,0]
            checks+=1
        scan=load(setup="document.getElementById('resume').style.display='none';document.getElementById('resume').closest('label').style.display='none'")
        assert [field['label'] for field in scan['fields']]==['Cover letter PDF'];checks+=1
        panel_form=FORM.replace('<form action="/receive" method="post">','<button id="application-tab" role="tab" aria-controls="application-panel" aria-selected="true">Application</button><div id="application-panel" role="tabpanel" aria-labelledby="application-tab">').replace('</form>','</div>').replace('id="resume" type="file"','id="resume" style="display:none" type="file"')
        plan=preview(load(panel_form))
        assert plan['status']=='preview',plan
        assert attach(plan)['status']=='attached_unconfirmed'
        assert page.locator('#resume').evaluate('field=>field.files[0].name')=='resume.pdf'
        assert page.evaluate('[window.clicks,window.submissions]')==[0,0]
        checks+=1
        for setup in [
            "document.getElementById('application-tab').setAttribute('aria-selected','false')",
            "document.getElementById('application-tab').setAttribute('aria-controls','other-panel')",
            "document.getElementById('application-tab').textContent='References'",
            "document.getElementById('application-tab').style.display='none'",
            "document.getElementById('application-tab').remove()",
            "document.body.append(document.getElementById('application-tab').cloneNode(true))",
            "document.body.append(document.getElementById('application-panel').cloneNode(true))",
        ]:
            assert load(panel_form,setup=setup)['status']=='handoff'
            untouched();checks+=1
            plan=preview(load(panel_form))
            page.evaluate(setup)
            assert attach(plan)['status']=='handoff'
            untouched();checks+=1
        nested_panel=panel_form.replace('<label>Resume PDF','<form><label>Resume PDF',1).replace('</div>','</form></div>',1)
        assert load(nested_panel,setup="document.getElementById('application-tab').setAttribute('aria-selected','false')")['status']=='handoff'
        untouched();checks+=1
        for setup in [
            "const tab=document.getElementById('application-tab');tab.replaceWith(tab.cloneNode(true))",
            "const panel=document.getElementById('application-panel');panel.replaceWith(panel.cloneNode(true))",
        ]:
            plan=preview(load(panel_form))
            page.evaluate(setup)
            assert attach(plan)['status']=='handoff'
            untouched();checks+=1
        load()
        page.goto('about:blank')
        page.set_content(FORM)
        for filename in ['rules.js', 'controls.js', 'attachment.js']:
            page.add_script_tag(content=(BASE / 'extension' / filename).read_text())
        assert page.evaluate('RoleAtlasAttachment.scan().status') == 'handoff'
        checks += 1
        assert not unexpected, unexpected
        for host in ['jobs.lever.co', 'jobs.ashbyhq.com']:
            canonical = f'https://{host}/company/job-id'
            page.route(canonical + '/apply?utm_source=fixture', lambda route: route.fulfill(content_type='text/html', body=FORM))
            page.goto(canonical + '/apply?utm_source=fixture')
            for filename in ['rules.js', 'controls.js', 'submission.js', 'attachment.js']:
                page.add_script_tag(content=(BASE / 'extension' / filename).read_text())
            scan = page.evaluate('RoleAtlasAttachment.scan()')
            plan = preview(scan, receipt={**RECEIPT, 'job_url': canonical})
            assert plan['status'] == 'preview', plan
            assert attach(plan)['status'] == 'attached_unconfirmed'
            assert not page.evaluate('window.submissions')
            checks += 1
        context.close()

        popup = browser.new_page()
        backend_mode = 'valid'
        requests = []

        def popup_route(route):
            if route.request.url == 'http://127.0.0.1:8011/api/documents/approval-check':
                payload = route.request.post_data_json
                requests.append(payload)
                assert set(payload) == {'approval_id', 'variant', 'job_url', 'sha256', 'filename'}
                if backend_mode == 'offline':
                    route.abort()
                elif backend_mode == 'denied':
                    route.fulfill(status=403, body='denied')
                else:
                    response = {'valid': backend_mode != 'invalid', **payload}
                    if backend_mode == 'mismatch':
                        response['job_url'] += '?changed'
                    route.fulfill(json=response, headers={'Access-Control-Allow-Origin': '*'})
            elif route.request.method == 'OPTIONS':
                route.fulfill(status=204, headers={'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Headers': 'content-type', 'Access-Control-Allow-Methods': 'POST'})
            elif route.request.url.startswith('https://extension-fixture.invalid/'):
                file = BASE / 'extension' / route.request.url.split('extension-fixture.invalid/', 1)[1]
                route.fulfill(path=file) if file.is_file() else route.fulfill(status=204)
            else:
                unexpected.append(route.request.url)
                route.abort()

        popup.route('**/*', popup_route)
        popup.add_init_script('''
          window.attaches=[];window.permissionsAllowed=true;window.cancelCount=0;
          window.chrome={runtime:{id:'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',getManifest:()=>({version:'0.4.0'})},
            tabs:{query:async()=>[{id:42,url:'https://fixture.example.invalid/application',title:'Fixture'}],
              onActivated:{addListener:listener=>window.changedTab=listener},onUpdated:{addListener:()=>{}}},
            permissions:{request:async()=>window.permissionsAllowed},
            storage:{session:{get:async()=>({}),set:async()=>{throw Error('Attachment must not persist');}}},
            scripting:{executeScript:async request=>{
              if(request.files)return [];
              const [action,body]=request.args;
              if(action==='scan')return [{result:{status:'fields',fields:[{id:'upload',label:'Resume PDF'}],message:'Choose field'}}];
              if(action==='preview')return [{result:{status:'preview',token:'attachment-token',expires_at:Date.now()+120000,
                approval_id:body.receipt.approval_id,variant:'resume',job_url:body.receipt.job_url,
                sha256:body.receipt.files.resume.sha256,filename:body.filename,field_label:'Resume PDF',message:'Review upload'}}];
              if(action==='attach'){window.attaches.push(body);return [{result:{status:'attached_unconfirmed',message:'Attached; not submitted'}}];}
              if(action==='cancel')window.cancelCount++;
              if(action==='submit')throw Error('Must not submit');
              return [{result:{status:'cancelled'}}];
            }}};
        ''')
        errors = []
        popup.on('pageerror', lambda error: errors.append(str(error)))
        popup.goto('https://extension-fixture.invalid/popup.html')
        popup.locator('#attachment-panel > summary').click()

        def popup_preview(content=PDF, receipt=RECEIPT):
            popup.locator('#attachment-pdf').set_input_files({'name': 'resume.pdf', 'mimeType': 'application/pdf', 'buffer': content})
            popup.locator('#attachment-receipt').set_input_files({'name': 'receipt.json', 'mimeType': 'application/json', 'buffer': json.dumps(receipt).encode()})
            popup.locator('#attachment-scan').click()
            popup.wait_for_function('!finalBusy')
            popup.locator('#attachment-field').select_option('upload')
            popup.locator('#attachment-preview').click()
            popup.wait_for_function('!finalBusy')

        for backend_mode in ['invalid', 'mismatch', 'denied', 'offline']:
            popup_preview()
            assert popup.locator('#attachment-send').is_disabled()
            popup.locator('#attachment-approve').check()
            popup.locator('#attachment-send').click()
            popup.wait_for_function('!finalBusy')
            assert popup.evaluate('window.attaches.length') == 0
            assert 'Manual handoff' in popup.locator('#attachment-status').inner_text()
            checks += 1

        popup_preview(PDF + b'changed')
        assert popup.locator('#attachment-approve').is_disabled()
        popup_preview(receipt={**RECEIPT, 'job_url': URL + '?other'})
        assert popup.locator('#attachment-approve').is_disabled()
        checks += 2
        backend_mode = 'valid'
        popup_preview()
        popup.evaluate('window.permissionsAllowed=false')
        popup.locator('#attachment-approve').check()
        popup.locator('#attachment-send').click()
        popup.wait_for_function('!finalBusy')
        assert popup.evaluate('window.attaches.length') == 0
        popup.evaluate('window.permissionsAllowed=true')
        checks += 1

        popup_preview()
        popup.locator('#attachment-approve').check()
        popup.locator('#attachment-cancel').click()
        assert popup.locator('#attachment-send').is_disabled()
        popup_preview()
        popup.locator('#attachment-approve').check()
        popup.evaluate('window.changedTab()')
        assert popup.locator('#attachment-send').is_disabled()
        checks += 2

        popup_preview()
        popup.locator('#attachment-approve').check()
        popup.locator('#attachment-send').click()
        popup.wait_for_function('!finalBusy')
        assert popup.evaluate('window.attaches.length') == 1
        assert popup.locator('#submission-send').is_disabled()
        assert popup.locator('#attachment-send').is_disabled()
        assert popup.evaluate('window.cancelCount') > 0
        assert 'nothing is marked submitted' in popup.locator('#submission-status').text_content(), popup.locator('#submission-status').text_content()
        assert not errors, errors
        assert not unexpected, unexpected
        checks += 1
        browser.close()
    print(f'PASS: {checks} synthetic attachment checks; exact PDF binding, guarded backend approval, no live requests or submissions.')


if __name__ == '__main__':
    main()
