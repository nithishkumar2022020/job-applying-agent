"""Precise PDF/application binding in intercepted HTTPS DOM fixtures only.

The assertions express the fixed Attachment 4 / DocumentRun 3 contract. Running
against older adapters intentionally exposes stale-role approval and scope gaps.
All PDFs, receipts, profiles, uploads and backend approvals are synthetic.
"""

import argparse
import hashlib
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE = Path(__file__).resolve().parent.parent
URL = 'https://upload-context.example.invalid/application'
TITLE = 'Synthetic Platform Engineer'
COMPANY = 'Fixture Employer'
PDFS = {'resume': b'%PDF-1.4\nSynthetic context resume\n%%EOF',
        'cover_letter': b'%PDF-1.4\nSynthetic context cover letter\n%%EOF'}
FILENAMES = {'resume': 'fixture-resume.pdf', 'cover_letter': 'fixture-cover.pdf'}
RECEIPT = {'schema_version': 1, 'approval_id': 'synthetic-context-approval', 'job_url': URL,
           'files': {variant: {'filename': FILENAMES[variant], 'bytes': len(content),
                               'sha256': hashlib.sha256(content).hexdigest()}
                     for variant, content in PDFS.items()}}
EXECUTABLE = None
SCRIPTS = ('rules.js', 'controls.js', 'submission.js', 'attachment.js', 'document-runner.js')
AUDIT = '''<script>
window.audit={clicks:0,submits:0,input:[],change:[]};
document.addEventListener('click',event=>{if(event.target.closest('button,input[type=submit]'))audit.clicks++;});
document.addEventListener('submit',event=>{event.preventDefault();audit.submits++;});
for(const type of ['input','change'])document.addEventListener(type,event=>{
  if(event.target.type==='file')audit[type].push(event.target.id);
});
</script>'''


def fields(cover=True, hidden=False):
    style = ' style="display:none"' if hidden else ''
    result = ('<label for="resume">Upload resume PDF</label>'
              f'<input id="resume" name="resume" type="file" accept=".pdf"{style}>')
    if cover:
        result += ('<label for="cover">Upload cover letter PDF</label>'
                   f'<input id="cover" name="cover" type="file" accept="application/pdf"{style}>')
    return (result + '<label>Name<input id="known" name="name"></label>'
            '<div class="fixture__control"><label for="country">Country</label>'
            '<input id="country" role="combobox" aria-expanded="false">'
            '<div class="fixture__single-value">India</div></div>'
            '<p id="upload-status" role="status">No files selected</p>'
            '<button type="button">Continue</button><button type="submit">Submit application</button>')


def fixture(dialog=False, native_form=True, cover=True, hidden=False):
    controls = fields(cover, hidden)
    scope = (f'<form id="application" action="/receive" method="post">{controls}</form>'
             if native_form else f'<div id="applyForm">{controls}</div>')
    requisition = '<input id="requisitionId" type="hidden" name="requisition_id" value="fixture-role-1">'
    if dialog:
        scope = ('<dialog id="applyModal" aria-labelledby="applyTitle"><h3 id="applyTitle">Apply</h3>'
                 f'<p id="applyRoleLabel">ROLE {TITLE}</p>{requisition}{scope}</dialog>')
    else:
        scope = requisition + scope
    return ('<!doctype html><html><head><title>Fixture careers</title></head><body>'
            f'<header><h1>{COMPANY} careers</h1></header><h2 id="outer-role">{TITLE}</h2>'
            + scope + AUDIT + '</body></html>')


class UploadContextBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch(
                headless=True, **({'executable_path': EXECUTABLE} if EXECUTABLE else {}))
        except Exception:
            cls.playwright.stop()
            raise
        cls.sources = [(name, (BASE / 'extension' / name).read_text()) for name in SCRIPTS]
        version_page = cls.browser.new_page()
        for name, source in cls.sources:
            version_page.add_script_tag(content=source)
        versions = version_page.evaluate('({attachment:RoleAtlasAttachment.api_version,bundle:RoleAtlasDocumentRun.api_version})')
        print(f'Loaded source APIs: {versions}', flush=True)
        version_page.close()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.context = self.browser.new_context(service_workers='block')
        self.page = self.context.new_page()
        self.errors = []
        self.unexpected = []
        self.body = ''
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))

        def intercept(route):
            if route.request.url == URL and route.request.method == 'GET' and route.request.is_navigation_request():
                route.fulfill(content_type='text/html', body=self.body)
            else:
                self.unexpected.append((route.request.method, route.request.url))
                route.abort()

        self.context.route('**/*', intercept)

    def tearDown(self):
        try:
            self.assertEqual(self.unexpected, [], 'No employer or backend traffic may leave the fixture')
            self.assertEqual(self.errors, [])
            self.assertEqual(self.page.evaluate('[audit.clicks,audit.submits]'), [0, 0])
        finally:
            self.context.close()

    def load(self, body=None, setup='', **kwargs):
        self.body = body if body is not None else fixture(**kwargs)
        self.page.goto(URL)
        self.page.evaluate("document.querySelectorAll('dialog').forEach(dialog=>dialog.show())")
        if setup:
            self.page.evaluate(setup)
        for name, source in self.sources:
            self.page.add_script_tag(content=source)

    def scan(self):
        return self.page.evaluate('RoleAtlasAttachment.scan()')

    def single_preview(self, scan=None, receipt=None, variant='resume'):
        scan = self.scan() if scan is None else scan
        field_id = 'resume' if variant == 'resume' else 'cover'
        entries = [field for field in scan.get('fields', []) if field['dom_id'] == field_id]
        self.assertEqual(len(entries), 1, scan)
        return self.page.evaluate('request=>RoleAtlasAttachment.preview(request)', {
            'field_id': entries[0]['id'], 'filename': FILENAMES[variant],
            'bytes': list(PDFS[variant]), 'receipt': RECEIPT if receipt is None else receipt})

    def bundle_preview(self, receipt=None):
        return self.page.evaluate('receipt=>RoleAtlasDocumentRun.preview(receipt)',
                                  RECEIPT if receipt is None else receipt)

    def prepare(self, bundle, variant='resume', receipt=None):
        return self.page.evaluate('request=>RoleAtlasDocumentRun.prepare(request)', {
            'token': bundle.get('token'), 'variant': variant, 'bytes': list(PDFS[variant]),
            'receipt': RECEIPT if receipt is None else receipt})

    def approval(self, document, receipt=None):
        receipt = RECEIPT if receipt is None else receipt
        return {'valid': True, **{key: document.get(key) for key in
                                 ('approval_id', 'variant', 'job_url', 'sha256', 'filename')},
                **{key: receipt[key] for key in ('company', 'title') if key in receipt}}

    def attach(self, document, bundle=None, variant='resume', receipt=None, approval=None):
        request = {'token': document.get('token'), 'approved': True,
                   'approval': self.approval(document, receipt) if approval is None else approval}
        if bundle is not None:
            request.update(token=bundle.get('token'), attachment_token=document.get('token'), variant=variant)
        return self.page.evaluate('request=>RoleAtlas' + ('DocumentRun' if bundle else 'Attachment') + '.attach(request)', request)

    def expect_preview(self, result):
        self.assertEqual(result['status'], 'preview', result)
        self.assertTrue(result.get('token'), result)
        return result

    def selected(self):
        return self.page.evaluate("Object.fromEntries([...document.querySelectorAll('input[type=file]')].map(field=>[field.id,[...field.files].map(file=>file.name)]))")

    def expect_denied(self, result):
        self.assertEqual(result['status'], 'handoff', {'observed': result, 'selected': self.selected()})

    def no_uploads(self):
        self.assertTrue(all(not files for files in self.selected().values()), self.selected())
        self.assertEqual(self.page.evaluate('[audit.input,audit.change]'), [[], []])

    def expect_attached(self, document, bundle=None, variant='resume', receipt=None):
        result = self.attach(document, bundle, variant, receipt)
        self.assertEqual(result['status'], 'attached_unconfirmed', result)
        field = 'resume' if variant == 'resume' else 'cover'
        actual = self.page.locator('#' + field).evaluate('''async field=>Promise.all([...field.files].map(async file=>({
          name:file.name,type:file.type,bytes:[...new Uint8Array(await file.arrayBuffer())]
        })))''')
        self.assertEqual(actual, [{'name': FILENAMES[variant], 'type': 'application/pdf', 'bytes': list(PDFS[variant])}])

    def benign_changes(self):
        self.page.evaluate('''()=>{
          const known=document.getElementById('known');known.value='Synthetic Approved Applicant';
          known.setAttribute('value',known.value);known.dispatchEvent(new Event('input',{bubbles:true}));
          document.querySelector('.fixture__single-value').textContent='United States';
          document.getElementById('upload-status').textContent='Resume PDF uploaded and ready';
        }''')

    def test_outer_h2_role_change_invalidates_individual_scan_and_preview(self):
        for stage in ('before-preview', 'before-attach'):
            with self.subTest(stage=stage):
                self.load()
                scan = self.scan()
                document = self.expect_preview(self.single_preview(scan)) if stage == 'before-attach' else None
                self.page.locator('#outer-role').evaluate("node=>node.textContent='Different Sales Director'")
                result = self.attach(document) if document else self.single_preview(scan)
                self.expect_denied(result)
                self.no_uploads()

    def test_outer_h2_role_change_invalidates_bundle_before_prepare_and_attach(self):
        for stage in ('before-prepare', 'before-attach'):
            with self.subTest(stage=stage):
                self.load()
                bundle = self.expect_preview(self.bundle_preview())
                document = self.expect_preview(self.prepare(bundle)) if stage == 'before-attach' else None
                self.page.locator('#outer-role').evaluate("node=>node.textContent='Different Sales Director'")
                self.expect_denied(self.attach(document, bundle) if document else self.prepare(bundle))
                self.no_uploads()

    def test_explicit_dialog_role_caption_invalidates_individual(self):
        for native_form in (True, False):
            for stage in ('before-preview', 'before-attach'):
                with self.subTest(native_form=native_form, stage=stage):
                    self.load(dialog=True, native_form=native_form, hidden=not native_form)
                    scan = self.scan()
                    document = self.expect_preview(self.single_preview(scan)) if stage == 'before-attach' else None
                    self.page.locator('#applyRoleLabel').evaluate("node=>node.textContent='ROLE Different Employer Role'")
                    self.expect_denied(self.attach(document) if document else self.single_preview(scan))
                    self.no_uploads()

    def test_explicit_dialog_role_caption_invalidates_bundle(self):
        for native_form in (True, False):
            for stage in ('before-prepare', 'before-attach'):
                with self.subTest(native_form=native_form, stage=stage):
                    self.load(dialog=True, native_form=native_form, hidden=not native_form)
                    bundle = self.expect_preview(self.bundle_preview())
                    document = self.expect_preview(self.prepare(bundle)) if stage == 'before-attach' else None
                    self.page.locator('#applyRoleLabel').evaluate("node=>node.textContent='ROLE Different Employer Role'")
                    self.expect_denied(self.attach(document, bundle) if document else self.prepare(bundle))
                    self.no_uploads()

    def test_passive_role_caption_and_heading_still_bind_approved_pdfs(self):
        for marker in ('outer-role', 'applyRoleLabel'):
            for mode in ('individual', 'bundle-before-prepare', 'bundle-before-attach'):
                with self.subTest(marker=marker, mode=mode):
                    self.load(dialog=marker == 'applyRoleLabel',
                              setup=f"document.getElementById('{marker}').style.pointerEvents='none'")
                    bundle = self.expect_preview(self.bundle_preview()) if mode != 'individual' else None
                    document = (self.expect_preview(self.prepare(bundle)) if mode == 'bundle-before-attach'
                                else self.expect_preview(self.single_preview()) if mode == 'individual' else None)
                    self.page.locator('#' + marker).evaluate("node=>node.textContent='ROLE Different Passive Caption'")
                    self.expect_denied(self.attach(document, bundle) if document else self.prepare(bundle))
                    self.no_uploads()

    def test_initial_explicit_role_caption_receipt_title_mismatch_refuses(self):
        receipt = {**RECEIPT, 'company': COMPANY, 'title': 'Different Sales Director'}
        for bundle_mode in (False, True):
            with self.subTest(bundle=bundle_mode):
                self.load(dialog=True)
                result = self.bundle_preview(receipt) if bundle_mode else self.single_preview(receipt=receipt)
                self.expect_denied(result)
                self.no_uploads()

    def test_initial_outside_form_caption_requires_matching_receipt_title(self):
        for marker in ('selectedRole', 'applyRoleLabel'):
            for matching in (False, True):
                for bundle_mode in (False, True):
                    with self.subTest(marker=marker, matching=matching, bundle=bundle_mode):
                        caption = f'<p id="{marker}">ROLE {TITLE}</p>'
                        self.load(body=fixture().replace('</header>', '</header>' + caption))
                        self.assertTrue(self.page.evaluate('''marker=>{
                          const caption=document.getElementById(marker),field=document.getElementById('resume');
                          return !document.querySelector('dialog')&&caption.closest('form')===null&&field.form===document.getElementById('application');
                        }''', marker))
                        receipt = {**RECEIPT, 'company': COMPANY,
                                   'title': TITLE if matching else 'Different Sales Director'}
                        result = self.bundle_preview(receipt) if bundle_mode else self.single_preview(receipt=receipt)
                        if matching:
                            self.expect_preview(result)
                            if bundle_mode:
                                self.expect_preview(self.prepare(result, receipt=receipt))
                        else:
                            self.expect_denied(result)
                        self.no_uploads()

    def test_initial_conflicting_outside_form_role_captions_refuse(self):
        captions = (f'<p id="selectedRole">ROLE {TITLE}</p>'
                    '<p id="applyRoleLabel">ROLE Different Sales Director</p>')
        for approved_title in (TITLE, 'Different Sales Director'):
            for bundle_mode in (False, True):
                with self.subTest(title=approved_title, bundle=bundle_mode):
                    self.load(body=fixture().replace('</header>', '</header>' + captions))
                    receipt = {**RECEIPT, 'company': COMPANY, 'title': approved_title}
                    result = self.bundle_preview(receipt) if bundle_mode else self.single_preview(receipt=receipt)
                    self.expect_denied(result)
                    self.no_uploads()

    def test_initial_outside_form_caption_excludes_candidate_job_title_labels(self):
        for label in ('<label id="jobTitle" for="candidate-role">Job title</label>',
                      '<div id="jobTitle">Job title</div>'):
            for bundle_mode in (False, True):
                with self.subTest(label=label, bundle=bundle_mode):
                    candidate = (label + '<input id="candidate-role" name="current_job_title" '
                                 'aria-labelledby="jobTitle" value="Synthetic Previous Occupation">')
                    caption = f'<p id="selectedRole">ROLE {TITLE}</p>'
                    body = fixture().replace('</header>', '</header>' + caption)
                    self.load(body=body.replace('</form>', candidate + '</form>'))
                    receipt = {**RECEIPT, 'company': COMPANY, 'title': TITLE}
                    result = self.bundle_preview(receipt) if bundle_mode else self.single_preview(receipt=receipt)
                    self.expect_preview(result)
                    if bundle_mode:
                        self.expect_preview(self.prepare(result, receipt=receipt))
                    self.assertEqual(self.page.locator('#candidate-role').input_value(), 'Synthetic Previous Occupation')
                    self.no_uploads()

    def test_legacy_and_optional_company_title_receipts_with_matching_backend(self):
        for metadata in ({}, {'company': COMPANY}, {'title': TITLE}, {'company': COMPANY, 'title': TITLE}):
            for bundle_mode in (False, True):
                with self.subTest(metadata=metadata, bundle=bundle_mode):
                    self.load(dialog=True)
                    receipt = {**RECEIPT, **metadata}
                    bundle = self.expect_preview(self.bundle_preview(receipt)) if bundle_mode else None
                    document = self.expect_preview(self.prepare(bundle, receipt=receipt) if bundle else self.single_preview(receipt=receipt))
                    self.expect_attached(document, bundle, receipt=receipt)

    def test_present_receipt_company_and_title_each_require_exact_backend_match(self):
        for bundle_mode in (False, True):
            for key in ('company', 'title'):
                for mutation in ('missing', 'different'):
                    with self.subTest(bundle=bundle_mode, key=key, mutation=mutation):
                        self.load(dialog=True)
                        receipt = {**RECEIPT, 'company': COMPANY, 'title': TITLE}
                        bundle = self.expect_preview(self.bundle_preview(receipt)) if bundle_mode else None
                        document = self.expect_preview(self.prepare(bundle, receipt=receipt) if bundle else self.single_preview(receipt=receipt))
                        approval = self.approval(document, receipt)
                        if mutation == 'missing':
                            approval.pop(key)
                        else:
                            approval[key] = 'Different approved identity'
                        self.expect_denied(self.attach(document, bundle, receipt=receipt, approval=approval))
                        self.no_uploads()

    def test_native_open_dialog_without_form_supports_one_and_two_linked_pdfs(self):
        for cover in (False, True):
            with self.subTest(cover=cover):
                self.load(dialog=True, native_form=False, hidden=True, cover=cover)
                self.assertEqual(self.page.locator('form').count(), 0)
                scan = self.scan()
                expected = ['resume', 'cover'] if cover else ['resume']
                self.assertEqual([field['dom_id'] for field in scan.get('fields', [])], expected, scan)
                self.assertTrue(all(field['adapter'] == 'linked_native_file' for field in scan['fields']))
                self.assertTrue(self.page.evaluate("RoleAtlasAttachment.applicationScope(document.getElementById('resume'))===document.getElementById('applyModal')"))
                bundle = self.expect_preview(self.bundle_preview())
                self.assertEqual([field['variant'] for field in bundle['fields']], ['resume', 'cover_letter'] if cover else ['resume'])
                for variant in ('resume', 'cover_letter') if cover else ('resume',):
                    document = self.expect_preview(self.prepare(bundle, variant))
                    self.expect_attached(document, bundle, variant)

    def test_context_helpers_track_role_and_requisition_not_profile_or_status(self):
        self.load(dialog=True, native_form=False, hidden=True)
        self.assertTrue(self.page.evaluate("RoleAtlasAttachment.applicationScope(document.getElementById('resume'))===document.getElementById('applyModal')"))
        before = self.page.evaluate("JSON.stringify(RoleAtlasAttachment.contextStamp(document.getElementById('resume')))")
        self.assertTrue(before)
        self.benign_changes()
        self.assertEqual(self.page.evaluate("JSON.stringify(RoleAtlasAttachment.contextStamp(document.getElementById('resume')))"), before)
        self.page.locator('#applyRoleLabel').evaluate("node=>node.textContent='ROLE Different Role'")
        self.assertNotEqual(self.page.evaluate("JSON.stringify(RoleAtlasAttachment.contextStamp(document.getElementById('resume')))"), before)
        before = self.page.evaluate("JSON.stringify(RoleAtlasAttachment.contextStamp(document.getElementById('resume')))")
        self.page.locator('#requisitionId').evaluate("node=>{node.value='fixture-role-2';node.setAttribute('value',node.value)}")
        self.assertNotEqual(self.page.evaluate("JSON.stringify(RoleAtlasAttachment.contextStamp(document.getElementById('resume')))"), before)
        self.no_uploads()

    def test_benign_known_values_selected_display_and_status_do_not_stale_individual(self):
        for dialog in (False, True):
            with self.subTest(dialog=dialog):
                self.load(dialog=dialog)
                document = self.expect_preview(self.single_preview())
                self.benign_changes()
                self.expect_attached(document)

    def test_cover_second_survives_first_file_status_and_benign_changes(self):
        for native_form in (True, False):
            with self.subTest(native_form=native_form):
                self.load(dialog=True, native_form=native_form, hidden=not native_form)
                bundle = self.expect_preview(self.bundle_preview())
                document = self.expect_preview(self.prepare(bundle))
                self.expect_attached(document, bundle)
                self.benign_changes()
                document = self.expect_preview(self.prepare(bundle, 'cover_letter'))
                self.page.locator('#upload-status').evaluate("node=>node.textContent='Resume processing complete'")
                self.page.locator('.fixture__single-value').evaluate("node=>node.textContent='India'")
                self.expect_attached(document, bundle, 'cover_letter')
                self.assertEqual(self.selected(), {'resume': [FILENAMES['resume']], 'cover': [FILENAMES['cover_letter']]})

    def test_current_role_change_after_resume_still_blocks_cover(self):
        for stage in ('before-prepare', 'before-attach'):
            with self.subTest(stage=stage):
                self.load(dialog=True)
                bundle = self.expect_preview(self.bundle_preview())
                self.expect_attached(self.expect_preview(self.prepare(bundle)), bundle)
                document = self.expect_preview(self.prepare(bundle, 'cover_letter')) if stage == 'before-attach' else None
                self.page.locator('#applyRoleLabel').evaluate("node=>node.textContent='ROLE Different Role'")
                self.expect_denied(self.attach(document, bundle, 'cover_letter') if document else self.prepare(bundle, 'cover_letter'))
                self.assertEqual(self.selected(), {'resume': [FILENAMES['resume']], 'cover': []})

    def test_hidden_requisition_change_outside_form_invalidates_individual_and_bundle(self):
        for dialog in (False, True):
            for bundle_mode in (False, True):
                with self.subTest(dialog=dialog, bundle=bundle_mode):
                    self.load(dialog=dialog)
                    bundle = self.expect_preview(self.bundle_preview()) if bundle_mode else None
                    document = self.expect_preview(self.prepare(bundle) if bundle else self.single_preview())
                    self.page.locator('#requisitionId').evaluate("node=>{node.value='different-requisition';node.setAttribute('value',node.value)}")
                    self.expect_denied(self.attach(document, bundle))
                    self.no_uploads()

    def test_native_dialog_close_reopen_invalidates_old_context(self):
        for mode in ('individual', 'bundle-before-prepare', 'bundle-before-attach'):
            with self.subTest(mode=mode):
                self.load(dialog=True, native_form=False, hidden=True)
                bundle = self.expect_preview(self.bundle_preview()) if mode != 'individual' else None
                document = (self.expect_preview(self.prepare(bundle)) if mode == 'bundle-before-attach'
                            else self.expect_preview(self.single_preview()) if mode == 'individual' else None)
                self.page.evaluate('''async()=>{
                  const dialog=document.getElementById('applyModal');
                  const closed=new Promise(resolve=>dialog.addEventListener('close',resolve,{once:true}));
                  dialog.close();await closed;dialog.show();
                }''')
                self.expect_denied(self.attach(document, bundle) if document else self.prepare(bundle))
                self.no_uploads()

    def test_explicit_role_data_attributes_invalidate_old_approval(self):
        for attribute in ('data-job-id', 'data-role-title'):
            for bundle_mode in (False, True):
                with self.subTest(attribute=attribute, bundle=bundle_mode):
                    self.load(dialog=True, setup=f"document.getElementById('applyModal').setAttribute('{attribute}','fixture-original')")
                    bundle = self.expect_preview(self.bundle_preview()) if bundle_mode else None
                    document = self.expect_preview(self.prepare(bundle) if bundle else self.single_preview())
                    self.page.locator('#applyModal').evaluate('(node,attribute)=>node.setAttribute(attribute,"fixture-different")', attribute)
                    self.expect_denied(self.attach(document, bundle))
                    self.no_uploads()

    def test_ordinary_job_title_profile_label_is_not_an_application_role_caption(self):
        for label in ('<label id="jobTitle" for="current-title">Current job title</label>',
                      '<div id="jobTitle">Current job title</div>'):
            with self.subTest(label=label):
                addition = label + '<input id="current-title" name="current_job_title" aria-labelledby="jobTitle">'
                self.load(body=fixture(dialog=True).replace('</form>', addition + '</form>'))
                receipt = {**RECEIPT, 'company': COMPANY, 'title': TITLE}
                document = self.expect_preview(self.single_preview(receipt=receipt))
                self.page.locator('#current-title').evaluate("node=>{node.value='Synthetic Current Role';node.setAttribute('value',node.value)}")
                self.expect_attached(document, receipt=receipt)

    def test_reparent_same_field_into_identical_scope_and_dom_replacement_refuse(self):
        for dialog in (False, True):
            for bundle_mode in (False, True):
                for mutation in ('scope-identity', 'field-identity'):
                    with self.subTest(dialog=dialog, bundle=bundle_mode, mutation=mutation):
                        self.load(dialog=dialog, native_form=not dialog)
                        bundle = self.expect_preview(self.bundle_preview()) if bundle_mode else None
                        document = self.expect_preview(self.prepare(bundle) if bundle else self.single_preview())
                        if mutation == 'field-identity':
                            self.page.locator('#resume').evaluate('node=>node.replaceWith(node.cloneNode(true))')
                        else:
                            self.page.evaluate('''()=>{
                              const scope=document.querySelector('dialog')||document.getElementById('application');
                              const replacement=scope.cloneNode(false);const children=[...scope.childNodes];
                              scope.replaceWith(replacement);replacement.append(...children);
                            }''')
                        self.expect_denied(self.attach(document, bundle))
                        self.no_uploads()

    def test_closed_hidden_occupied_or_ambiguous_dialog_fields_refuse(self):
        mutations = [
            "document.getElementById('applyModal').close()",
            "document.getElementById('applyModal').hidden=true",
            "document.getElementById('applyModal').style.display='none'",
            "document.getElementById('resume').hidden=true",
            "document.getElementById('resume').setAttribute('aria-hidden','true')",
            "document.querySelector('label[for=resume]').hidden=true",
            "document.getElementById('applyForm').insertAdjacentHTML('beforeend','<input id=resume type=file aria-label=Resume>')",
            "const transfer=new DataTransfer();transfer.items.add(new File(['%PDF-fixture'],'existing.pdf',{type:'application/pdf'}));document.getElementById('resume').files=transfer.files",
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.load(dialog=True, native_form=False, hidden=True, cover=False, setup=mutation)
                self.expect_denied(self.scan())
                self.expect_denied(self.bundle_preview())
                self.assertEqual(self.page.evaluate('[audit.input,audit.change]'), [[], []])
        self.load(dialog=True, native_form=False, hidden=True, cover=False,
                  setup="document.getElementById('applyForm').insertAdjacentHTML('beforeend','<label for=other>Upload resume PDF</label><input id=other type=file accept=.pdf>')")
        self.expect_denied(self.bundle_preview())
        self.no_uploads()

    def test_different_native_dialogs_cannot_share_one_bundle(self):
        body = fixture(dialog=True, native_form=False, cover=False, hidden=True)
        second = ('<dialog id="otherModal" aria-labelledby="otherTitle"><h3 id="otherTitle">Apply</h3>'
                  f'<p id="otherRoleLabel">ROLE {TITLE}</p><div><label for="cover">Upload cover letter PDF</label>'
                  '<input id="cover" type="file" accept=".pdf" style="display:none"></div></dialog>')
        self.load(body=body.replace('</body>', second + '</body>'))
        scan = self.scan()
        self.assertEqual({field['dom_id'] for field in scan.get('fields', [])}, {'resume', 'cover'}, scan)
        self.expect_denied(self.bundle_preview())
        self.no_uploads()


def main():
    global EXECUTABLE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executable', help='Explicit Chrome/Chromium binary; otherwise Playwright Chromium')
    args = parser.parse_args()
    EXECUTABLE = args.executable
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(UploadContextBrowser))
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()
