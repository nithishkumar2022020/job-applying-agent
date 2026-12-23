"""Bounded Playwright orchestration using RoleAtlas's existing native adapters."""
import argparse
import json
import os
import uuid
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from engine.apply_profile import export_apply_profile


SCRIPTS = ('rules.js', 'controls.js', 'application-entry.js', 'autofill.js', 'answer-runtime.js',
           'attachment.js', 'document-runner.js', 'wizard.js')


@dataclass(frozen=True)
class RunApproval:
    url: str
    enter_saved_facts: bool = False
    advance_steps: bool = False
    add_history: bool = False
    select_profile_choices: bool = False
    reuse_answers: bool = False
    upload_documents: bool = False
    max_steps: int = 5
    step_urls: tuple = ()
    open_application: bool = False
    allowed_profile_keys: tuple = ()

    def validate(self):
        parsed = urlsplit(self.url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
            raise ValueError('Approve one exact HTTPS application URL without credentials or fragments')
        if not self.enter_saved_facts or type(self.max_steps) is not int or not 0 <= self.max_steps <= 5:
            raise ValueError('Saved-field entry approval and a zero-to-five Next budget are required')
        if not isinstance(self.step_urls, tuple) or len(self.step_urls) > 5:
            raise ValueError('Approve at most five exact additional same-origin step URLs')
        if type(self.open_application) is not bool:
            raise ValueError('Application opening requires an explicit boolean approval')
        if (not isinstance(self.allowed_profile_keys, tuple)
                or any(not isinstance(key, str) or not key for key in self.allowed_profile_keys)
                or self.allowed_profile_keys and (self.add_history or self.reuse_answers)):
            raise ValueError('A scoped profile fill cannot add history or reuse screening answers')
        for value in self.step_urls:
            step = urlsplit(value)
            if step.scheme != 'https' or step.netloc != parsed.netloc or step.username or step.password or step.fragment:
                raise ValueError('Additional steps must be exact same-origin HTTPS URLs without credentials or fragments')


class PlaywrightApplication:
    def __init__(self, base, profile_loader, answers=None, documents=None, reasoner=None, log=None):
        self.base = Path(base)
        self.profile_loader = profile_loader
        self.answers = answers
        self.documents = documents
        self.reasoner = reasoner
        self.log = log or (lambda event: None)
        self._submission_review = None
        self._document_draft = None

    def submission_preview(self, page, approval):
        approval.validate()
        self._submission_review = None
        profile = export_apply_profile(self.profile_loader())
        self._guard(page, approval, profile)
        page.add_script_tag(content=(self.base / 'extension/submission.js').read_text())
        preview = page.evaluate('RoleAtlasSubmission.preview()')
        if preview.get('status') == 'preview':
            self._submission_review = dict(token=preview['token'], url=page.url, initial_url=approval.url, profile=profile)
        self.log(dict(event='final_submission_preview', status=preview.get('status')))
        return preview

    def submit_reviewed(self, page, approval, token, *, approved=False):
        review = self._submission_review
        self._submission_review = None
        if approved is not True or not review or token != review['token'] or approval.url != review['initial_url'] or page.url != review['url']:
            return dict(status='handoff', message='Separate approval of the current final submission is required.')
        self._guard(page, approval, review['profile'])
        self.log(dict(event='final_submission_separately_approved', confirmation='not_observed'))
        try:
            return page.evaluate('request=>RoleAtlasSubmission.submit(request)', dict(token=token, approved=True))
        except Exception:
            return dict(status='submission_attempted_unconfirmed', message='Final interaction interrupted. Inspect the employer page; no retry or success was inferred.')

    def _record(self, report, event, **details):
        item = dict(event=event, **details)
        report['events'].append(item)
        self.log(item)

    def _guard(self, page, approval, profile):
        allowed = page.url in (approval.url, *approval.step_urls)
        if not allowed and approval.open_application:
            try:
                allowed = page.evaluate('request=>Boolean(globalThis.RoleAtlasApplicationEntry&&request.approved.some(url=>RoleAtlasApplicationEntry.allows(url,request.current)))',
                                        dict(approved=[approval.url,*approval.step_urls],current=page.url))
            except Exception:
                allowed = False
        if not allowed:
            raise ValueError('Application URL changed. No continuation or retry without a fresh approval.')
        if export_apply_profile(self.profile_loader()) != profile:
            raise ValueError('Saved profile changed. Review the new profile before restarting.')

    def _questions(self, page, approval, report, job_id, job_binding_confirmed):
        report['questions'] = []
        report.pop('answer_draft', None)
        report.pop('reasoning', None)
        report.pop('reasoning_status', None)
        report.pop('reasoning_error_code', None)
        scan = page.evaluate('RoleAtlasAnswerRuntime.scan()')
        if scan.get('status') not in ('scanned', 'fields') or not scan.get('fields'):
            report['manual_controls'] = scan.get('issues', [])
            return
        if self.answers is None:
            report['questions'] = [dict(label=field['label'], required=field.get('required', False), state='missing') for field in scan['fields']]
            return
        draft = self.answers.create(scan['url'], scan['fields'], job_id=job_id,
                                    binding_confirmed=job_binding_confirmed, reuse_approved=approval.reuse_answers)
        approved = [item for item in draft['answers'] if item['state'] == 'approved' and item.get('review_required') is False]
        if approved and approval.reuse_answers:
            result = page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',
                                   dict(token=scan['token'], draft=dict(url=draft['url'], answers=approved), approved=True))
            report['answers_filled'] += len(result.get('filled', []))
            if result.get('status') in ('manual', 'handoff'):
                raise ValueError(result.get('message', 'Reviewed-answer entry needs manual review'))
        pending = [item for item in draft['answers'] if item['state'] != 'approved']
        report['questions'] = [dict(field_id=item['field']['id'], label=item['field']['label'], required=item['field'].get('required', False), state=item['state'], reason=item.get('reason', '')) for item in pending]
        report['answer_draft'] = dict(id=draft['id'], revision=draft['revision'])
        report['manual_controls'] = scan.get('issues', [])
        if pending and self.reasoner is not None:
            report['reasoning'] = self.reasoner.propose(draft)
            report['reasoning_status'] = self.reasoner.last_status
            report['reasoning_error_code'] = getattr(self.reasoner, 'last_error_code', None)
            if report['reasoning']:
                draft = self.answers.stage_model_proposals(draft['id'], draft['revision'], report['reasoning'])
                report['answer_draft'] = dict(id=draft['id'], revision=draft['revision'])
            self._record(report, 'reasoning_result', status=report['reasoning_status'],
                         error_code=report['reasoning_error_code'], proposals=len(report['reasoning']))

    def _advance(self, page, approval, profile, request, report):
        if request['allow_next'] is not True:
            return page.evaluate('request=>RoleAtlasWizard.run(request)', request)
        context = page.evaluate('RoleAtlasWizard.navigationContext()')
        identifier = uuid.uuid4().hex
        checkpoint = {}
        attempted = []
        active = True
        def receive(source, message):
            if (not active or checkpoint or source['page'] is not page or source['frame'] != page.main_frame
                    or not isinstance(message, dict) or message.get('type') != 'roleatlas-wizard-checkpoint'
                    or message.get('session_id') != identifier or message.get('document_nonce') != context['document_nonce']
                    or not isinstance(message.get('next_step'), str) or not 0 < len(message['next_step']) <= 200):
                return dict(accepted=False)
            self._guard(page, approval, profile)
            target = message.get('next_url')
            if target is not None and target not in (approval.url, *approval.step_urls):
                return dict(accepted=False)
            checkpoint.update(message)
            return dict(accepted=True)
        def navigation(network_request):
            if network_request.is_navigation_request() and network_request.frame == page.main_frame:
                attempted.append((network_request.method, network_request.url))
                if network_request.url not in (approval.url, *approval.step_urls):
                    self._record(report, 'unapproved_navigation_observed')
        def guard_navigation(route):
            network_request = route.request
            if (network_request.is_navigation_request() and network_request.frame == page.main_frame
                    and network_request.url not in (approval.url, *approval.step_urls)):
                route.abort()
                self._record(report, 'unapproved_navigation_blocked')
                return
            route.fallback()
        binding = '_roleatlas_checkpoint_'+identifier
        page.expose_binding(binding, receive)
        page.on('request', navigation)
        page.route('**/*', guard_navigation)
        payload = {**request, 'checkpoint_id': identifier}
        try:
            failure = None
            try:
                result = page.evaluate('''async ({request,binding})=>RoleAtlasWizard.run({...request,
                    checkpoint:message=>globalThis[binding](message)})''', dict(request=payload, binding=binding))
            except Exception as error:
                failure = error
                result = {}
            target = checkpoint.get('next_url')
            if target and attempted.count(('POST', target)) == 1:
                page.wait_for_load_state('domcontentloaded', timeout=10000)
                self._guard(page, approval, profile)
                for filename in SCRIPTS:
                    page.add_script_tag(content=(self.base / 'extension' / filename).read_text())
                fresh = page.evaluate('RoleAtlasWizard.navigationContext()')
                if fresh['document_nonce'] != context['document_nonce'] and fresh['current_step'].casefold() == checkpoint['next_step'].casefold():
                    self._record(report, 'approved_native_post_step_verified', target_scope='explicit_step_url')
                    return dict(state='step_advanced', steps=1, filled=0, missing=[], message='One approved native POST opened the expected wizard step.')
                raise ValueError('Native POST arrived at an unexpected or unproven wizard step; no retry')
            if failure is not None:
                raise failure
            return result
        finally:
            active = False
            report['native_post_attempts'] = report.get('native_post_attempts', 0)+sum(method == 'POST' for method, url in attempted)
            page.remove_listener('request', navigation)
            page.unroute('**/*', guard_navigation)

    def _attach(self, page, approval, report, receipt, variants):
        if not approval.upload_documents or receipt is None:
            return
        if self.documents is None:
            raise ValueError('Document approval service is required; arbitrary file uploads are not accepted')
        for variant in variants:
            self._guard(page, approval, report['_profile'])
            content, metadata = self.documents.approved_download(receipt['approval_id'], page.url, variant)
            scan = page.evaluate('RoleAtlasAttachment.scan()')
            fields = scan.get('fields', [])
            import re
            pattern = r'\bcover[ -]?letter\b' if variant == 'cover_letter' else r'\b(?:resume|cv|curriculum vitae)\b'
            other = r'\b(?:resume|cv)\b' if variant == 'cover_letter' else r'\bcover[ -]?letter\b'
            matching = [field for field in fields if re.search(pattern, field['label'], re.I) and not re.search(other, field['label'], re.I)]
            if len(matching) != 1:
                self._record(report, 'upload_not_attempted', variant=variant, reason='No unique empty requested field; existing uploads are never replaced')
                continue
            plan = page.evaluate('request=>RoleAtlasAttachment.preview(request)',
                                 dict(field_id=matching[0]['id'], filename=metadata['filename'], bytes=list(content), receipt=receipt))
            if plan.get('status') != 'preview':
                raise ValueError(plan.get('message', 'Upload preview requires review'))
            check = self.documents.approval_check(plan['approval_id'], variant, plan['job_url'], plan['sha256'], plan['filename'])
            self._guard(page, approval, report['_profile'])
            result = page.evaluate('request=>RoleAtlasAttachment.attach(request)', dict(token=plan['token'], approval=check, approved=True))
            if result.get('status') != 'attached_unconfirmed':
                raise ValueError(result.get('message', 'Upload status requires review; no automatic retry'))
            report['documents_attached'] += 1
            self._record(report, 'native_file_attached_processing_unconfirmed', variant=variant)

    def _prepare_documents(self, page, report, job_id, job_binding_confirmed, receipt):
        if receipt is not None or self.documents is None or report.get('document_draft'):
            return
        import re
        scan = page.evaluate('RoleAtlasAttachment.scan()')
        requested = [field for field in scan.get('fields', [])
                     if re.search(r'\b(?:resume|cv|curriculum vitae|cover[ -]?letter)\b', field['label'], re.I)]
        manual_upload = not requested and any(variant in ('resume', 'cover_letter') for variant in scan.get('draft_requests', []))
        if not requested and not manual_upload:
            return
        if not job_id or job_binding_confirmed is not True:
            report['document_status'] = 'Confirm the saved job matches this application before drafting documents.'
            return
        try:
            draft = None
            if self._document_draft and self._document_draft['job_id'] == job_id:
                cached = self.documents.review(self._document_draft['id'])
                if not cached['stale']:
                    try:
                        for variant in ('resume', 'cover_letter'):
                            self.documents.file(cached['id'], variant)
                        draft = cached
                    except (ValueError, OSError):
                        self._document_draft = None
            if draft is None:
                draft = self.documents.create(job_id, self.documents.inventory()['revision'])
                self._document_draft = dict(id=draft['id'], job_id=job_id)
        except (ValueError, OSError) as error:
            report['document_status'] = 'Document preparation needs review: '+str(error)[:300]
            self._record(report, 'document_preparation_requires_review', error_type=type(error).__name__)
            return
        report['document_draft'] = dict(id=draft['id'], revision=draft['revision'], status=draft['status'],
                                       local_archive=draft.get('local_archive'))
        report['document_status'] = 'Documents prepared for review; no upload approval was inferred.'
        if manual_upload:
            report['document_status'] += ' Custom upload control detected; attach manually after review.'
        self._record(report, 'document_pair_prepared_for_review')

    def run(self, page, approval, *, job_id=None, job_binding_confirmed=False, receipt=None, variants=()):
        approval.validate()
        if len(set(variants)) != len(variants) or any(variant not in ('resume', 'cover_letter') for variant in variants):
            raise ValueError('Choose distinct resume/cover_letter variants explicitly')
        profile = export_apply_profile(self.profile_loader())
        report = dict(state='starting', fields_filled=0, answers_filled=0, documents_attached=0,
                      next_clicks=0, questions=[], manual_controls=[], events=[],
                      submitted=False, submission_clicks=0, submission_readiness='not_verified', _profile=profile)
        fill_profile = profile if not approval.allowed_profile_keys else {
            'schema_version': profile['schema_version'],
            'fields': {key: value for key, value in profile['fields'].items() if key in approval.allowed_profile_keys},
        }
        try:
            for step in range(approval.max_steps + 1):
                self._guard(page, approval, profile)
                for filename in SCRIPTS:
                    page.add_script_tag(content=(self.base / 'extension' / filename).read_text())
                if step == 0 and approval.open_application:
                    entry = page.evaluate('RoleAtlasApplicationEntry.preview()')
                    if entry.get('status') == 'preview':
                        self._guard(page, approval, profile)
                        entry = page.evaluate('request=>RoleAtlasApplicationEntry.open(request)', dict(token=entry['token'],approved=True))
                        self._record(report, 'application_entry_result', status=entry.get('status'))
                    if entry.get('status') not in ('opened', 'not_needed'):
                        report.update(state='manual',message=entry.get('message','Application opening needs manual review'))
                        return report
                    self._guard(page, approval, profile)
                request = dict(profile=fill_profile, approved=True, max_steps=1, prepare_only=True,
                               allow_next=False, allow_history_rows=approval.add_history,
                               max_history_rows=max(0, 5-report.get('rows_added', 0)), allow_profile_choices=approval.select_profile_choices)
                result = page.evaluate('request=>RoleAtlasWizard.run(request)', request)
                report['rows_added'] = report.get('rows_added', 0) + result.get('rows_added', 0)
                report['fields_filled'] += result.get('filled', 0)
                self._record(report, 'known_fields_processed', state=result.get('state'), count=result.get('filled', 0))
                if result.get('state') != 'prepared':
                    report.update(state=result.get('state', 'manual'), message=result.get('message', ''), missing=result.get('missing', []))
                    return report
                self._guard(page, approval, profile)
                self._prepare_documents(page, report, job_id, job_binding_confirmed, receipt)
                self._attach(page, approval, report, receipt, variants)
                self._questions(page, approval, report, job_id, job_binding_confirmed)
                self._guard(page, approval, profile)
                report['required_checklist'] = page.evaluate('RoleAtlasWizard.checklist()')
                request.update(prepare_only=False, single_step=True, allow_next=approval.advance_steps and step < approval.max_steps,
                               allow_history_rows=False, max_history_rows=0)
                result = self._advance(page, approval, profile, request, report)
                report['fields_filled'] += result.get('filled', 0)
                report['next_clicks'] += result.get('steps', 0)
                report.update(state=result.get('state', 'manual'), message=result.get('message', ''), missing=result.get('missing', []))
                report['required_missing_count'] = len(report['missing'])
                self._record(report, 'step_result', state=report['state'], next_clicks=result.get('steps', 0), fields_filled=result.get('filled', 0))
                if report['state'] != 'step_advanced':
                    self._guard(page, approval, profile)
                    report['required_checklist'] = page.evaluate('RoleAtlasWizard.checklist()')
                    report['profile_readback'] = page.evaluate('profile=>WranglerApply.readback(profile)', fill_profile)
                    return report
            report.update(state='paused', message='Approved navigation budget exhausted; review before continuing')
        except Exception as error:
            reasons = {'Application URL changed. No continuation or retry without a fresh approval.': 'unapproved_url',
                       'Saved profile changed. Review the new profile before restarting.': 'profile_changed',
                       'Native POST arrived at an unexpected or unproven wizard step; no retry': 'unexpected_native_step'}
            reason = reasons.get(str(error), 'interrupted_or_unconfirmed')
            self._record(report, 'manual_handoff', error_type=type(error).__name__, reason=reason)
            report.update(state='manual', handoff_reason=reason, message='Execution interrupted or context changed. Inspect the page; no automatic retry.',
                          navigation_outcome_may_be_unknown=approval.advance_steps)
        finally:
            report.pop('_profile', None)
        return report


def approved_documents_for_application(documents, draft_id, url, *, job_id=None, binding_confirmed=False):
    receipt = documents.receipt(draft_id)
    if receipt['job_url'] == url:
        return receipt
    draft = documents.get(draft_id)
    if binding_confirmed is not True or not job_id or draft['job']['id'] != job_id:
        raise ValueError('A different application URL requires explicit confirmation of this exact saved job/document binding')
    return documents.bind_application(draft_id, url, approved=True)['receipt']


def review_local_answers(service, reference, *, ask=input, show=print):
    from engine.answer_bridge import packet_for
    draft = service.get(reference['id'])
    if draft['revision'] != reference['revision']:
        raise ValueError('Answer draft changed; scan the current form again')
    eligible = {field['id'] for field in packet_for(draft)['fields']}
    approved = 0
    for item in list(draft['answers']):
        if item['field']['id'] not in eligible:
            continue
        show(item['field']['label'])
        if item.get('answer'):
            show(item['answer'])
            response = ask('Type APPROVE only if this exact answer is accurate; Enter skips: ')
            if response != 'APPROVE':
                continue
            answer = item['answer']
        else:
            answer = ask('Enter your truthful answer to approve for this question, or Enter to skip: ')
            if not answer.strip():
                continue
        draft = service.approve(draft['id'], draft['revision'], item['field']['id'], answer, truth_confirmed=True)
        approved += 1
    return approved


def review_local_documents(service, reference, form_url, *, job_id=None, binding_confirmed=False, ask=input, show=print):
    draft = service.review(reference['id'])
    if draft['revision'] != reference['revision'] or draft['stale']:
        raise ValueError('Documents changed or became stale; prepare and review a current pair')
    if form_url != draft['job']['url'] and (binding_confirmed is not True or job_id != draft['job']['id']):
        raise ValueError('Confirm the exact saved job/application binding before reviewing uploads')
    show(draft['job']['company']+' — '+draft['job']['title'])
    for variant in ('resume', 'cover_letter'):
        content, metadata = service.file(draft['id'], variant)
        show(variant+': '+str((service.root / (metadata['sha256']+'.pdf')).resolve()))
        show(str(metadata['pages'])+' page(s), '+str(len(content))+' bytes, SHA256 '+metadata['sha256'])
    for note in [*draft['changes'], *draft['warnings']]:
        show(note)
    if draft.get('local_archive'):
        show('Private company archive: '+draft['local_archive']['path'])
    if ask('Open and inspect BOTH PDFs. Type APPROVE DOCUMENTS only after reviewing the exact pair and warnings; Enter skips: ') != 'APPROVE DOCUMENTS':
        return None
    service.approve(draft['id'], draft['revision'], True)
    receipt = approved_documents_for_application(service, draft['id'], form_url, job_id=job_id, binding_confirmed=binding_confirmed)
    choice = ask('Separate upload approval: type UPLOAD resume, UPLOAD cover_letter or UPLOAD resume cover_letter; Enter uploads nothing: ')
    variants = {'UPLOAD resume': ('resume',), 'UPLOAD cover_letter': ('cover_letter',),
                'UPLOAD resume cover_letter': ('resume', 'cover_letter')}.get(choice, ())
    return dict(receipt=receipt, variants=variants)


def gemini_application_config(settings, env=None):
    from engine.agent_assistant import AgentConfig
    env = dict(os.environ if env is None else env)
    configured = AgentConfig.from_environment(settings, env={**env, 'ROLEATLAS_AGENT_PROVIDER': 'gemini'})
    return replace(configured, model=env.get('ROLEATLAS_APPLICATION_MODEL') or env.get('GEMINI_MODEL') or configured.model)


def main():
    parser = argparse.ArgumentParser(description='Fill approved saved facts; final submission is never automatic.')
    parser.add_argument('--url', required=True)
    parser.add_argument('--approve-fill', action='store_true')
    parser.add_argument('--approve-next', action='store_true')
    parser.add_argument('--approve-open-application', action='store_true')
    parser.add_argument('--approve-history', action='store_true')
    parser.add_argument('--approve-choices', action='store_true')
    parser.add_argument('--max-steps', type=int, default=5)
    parser.add_argument('--approve-step-url', action='append', default=[])
    parser.add_argument('--browser-executable')
    parser.add_argument('--job-id')
    parser.add_argument('--confirm-job-binding', action='store_true')
    parser.add_argument('--reuse-approved-answers', action='store_true')
    parser.add_argument('--approved-document-draft')
    parser.add_argument('--upload', action='append', choices=('resume', 'cover_letter'), default=[])
    parser.add_argument('--enable-gemini', action='store_true')
    parser.add_argument('--share-professional-facts', action='store_true')
    parser.add_argument('--confirm-billing-disabled', action='store_true')
    args = parser.parse_args()
    base = Path(__file__).resolve().parent.parent
    from engine.local_credentials import load_local_credentials
    load_local_credentials(base)
    approval = RunApproval(args.url, args.approve_fill, args.approve_next, args.approve_history,
                           args.approve_choices, reuse_answers=args.reuse_approved_answers,
                           upload_documents=bool(args.upload), max_steps=args.max_steps, step_urls=tuple(args.approve_step_url),
                           open_application=args.approve_open_application)
    approval.validate()
    if args.upload and not args.approved_document_draft:
        parser.error('--upload requires an already reviewed and approved document draft')
    if args.confirm_job_binding and not args.job_id:
        parser.error('--confirm-job-binding requires --job-id')
    from playwright.sync_api import sync_playwright
    from engine.discovery import DiscoveryStore
    from engine.application_documents import ApplicationDocuments
    from engine.form_answers import FormAnswers
    from engine.application_reasoning import ApplicationReasoner
    from engine.events import EventLog
    profile = lambda: yaml.safe_load((base / 'config/profile.yaml').read_text())
    store = DiscoveryStore(os.environ.get('ROLEATLAS_DISCOVERY_DB', str(base / 'data/discovery.db')))
    documents = ApplicationDocuments(base, store, profile)
    answers = FormAnswers(store, profile, documents)
    configured = gemini_application_config(yaml.safe_load((base / 'config/settings.yaml').read_text()))
    reasoner = ApplicationReasoner(enabled=args.enable_gemini, api_key=configured.api_key,
                                  model=configured.model,
                                  professional_fact_sharing_consent=args.share_professional_facts,
                                  billing_disabled_owner_attestation=args.confirm_billing_disabled)
    receipt = approved_documents_for_application(documents, args.approved_document_draft, args.url,
                                                job_id=args.job_id, binding_confirmed=args.confirm_job_binding) if args.upload else None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False, **({'executable_path': args.browser_executable} if args.browser_executable else {}))
        page = browser.new_page()
        page.goto(args.url, wait_until='domcontentloaded')
        runner = PlaywrightApplication(base, profile, answers, documents, reasoner,
                                       log=lambda event: EventLog(store).write(json.dumps(event), category='applications'))
        document_reference = None
        while True:
            report = runner.run(page, approval, job_id=args.job_id, job_binding_confirmed=args.confirm_job_binding,
                                receipt=receipt, variants=tuple(args.upload))
            print(json.dumps(report, indent=2))
            document_reference = report.get('document_draft') or document_reference
            while True:
                command = input('Review the browser. [a] Answers, [d] documents, [r] continue, [s] final submission review, [Enter] close: ').strip().lower()
                if command not in ('', 'a', 'd', 'r', 's'):
                    print('Choose a, d, r, s or Enter; no browser action was taken.')
                    continue
                if command == 'a' and not report.get('answer_draft'):
                    print('No ordinary answer draft on this step. Missing sensitive/custom controls remain manual.')
                    continue
                if command == 'd' and not document_reference:
                    print('No document pair on this step. Confirm the saved job binding before preparing documents.')
                    continue
                if command == 's':
                    try:
                        preview = runner.submission_preview(page, approval)
                        print(json.dumps(preview, indent=2))
                        if preview.get('status') != 'preview':
                            continue
                        target_url = page.url
                        confirmation = input('Only after inspecting every answer, attachment and consent, type SUBMIT '+target_url+' to approve one final click: ')
                        result = runner.submit_reviewed(page, approval, preview['token'], approved=confirmation == 'SUBMIT '+target_url)
                        print(json.dumps(result, indent=2))
                        if result.get('status') == 'handoff':
                            continue
                        input('Inspect the employer confirmation. No success is inferred automatically. Press Enter to close. ')
                    except ValueError:
                        print('Final preview changed or is outside the approved scope. No stale approval was used; inspect manually.')
                        continue
                break
            if command == 'a' and report.get('answer_draft'):
                try:
                    if review_local_answers(answers, report['answer_draft']):
                        approval = replace(approval, reuse_answers=True)
                except (ValueError, OSError):
                    print('Answer review changed or expired. Rescanning; no stale answer was approved.')
                continue
            if command == 'd' and document_reference:
                try:
                    reviewed = review_local_documents(documents, document_reference, page.url,
                                                       job_id=args.job_id, binding_confirmed=args.confirm_job_binding)
                    if reviewed:
                        receipt = reviewed['receipt']
                        args.upload = list(reviewed['variants'])
                        approval = replace(approval, upload_documents=bool(args.upload))
                        current = documents.get(document_reference['id'])
                        document_reference = dict(id=current['id'], revision=current['revision'])
                except (ValueError, OSError):
                    print('Document review unavailable or changed. Confirm the job binding/current files; no stale approval was used.')
                continue
            if command == 'r':
                continue
            break
        browser.close()


if __name__ == '__main__':
    main()
