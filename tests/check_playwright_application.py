"""Fresh Playwright orchestration fixtures; no employer requests or submissions."""
import argparse
import tempfile
import json
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from engine.playwright_application import PlaywrightApplication, RunApproval, review_local_documents
from engine.application_documents import ApplicationDocuments
from engine.application_reasoning import ApplicationReasoner
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers
from engine.company_feeds import Job


BASE = Path(__file__).resolve().parent.parent
URL = 'https://application.example.invalid/job/123'
PROFILE = dict(personal=dict(first_name='Fixture', email='candidate@example.invalid'),
               socials={}, education={}, skills_and_experience=dict(full_time_months=6))
FORM = '''<title>Fixture application</title><main id=step></main><script>
window.index=0;window.nextClicks=0;window.submissions=0;
window.render=()=>{
document.getElementById('step').innerHTML='<ol><li '+(index===0?'aria-current="step"':'')+'>Contact</li><li '+(index===1?'aria-current="step"':'')+'>Review</li></ol><form>'+(index===0?'<label>First name<input id=first required></label><label>Email<input id=email type=email required></label><button id=next type=button>Next</button>':'<label>I certify<input id=consent type=checkbox required></label><button id=submit type=button>Submit application</button>')+'</form>';
if(index===0)document.getElementById('next').onclick=()=>{nextClicks++;index++;render()};
else document.getElementById('submit').onclick=()=>submissions++;
};render();</script>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        page = browser.new_page()
        traffic = []
        body = FORM
        def route(request):
            traffic.append(request.request.url)
            if request.request.url == URL:
                request.fulfill(content_type='text/html', body=body)
            else:
                request.abort()
        page.route('**/*', route)
        runner = PlaywrightApplication(BASE, lambda: PROFILE)
        page.goto(URL)
        result = runner.run(page, RunApproval(URL, enter_saved_facts=True, advance_steps=True))
        assert result['state'] == 'final_review', result
        assert result['fields_filled'] == 2 and result['next_clicks'] == 1, result
        assert page.evaluate('window.nextClicks===1&&window.submissions===0')
        assert not page.locator('#consent').is_checked()
        assert not result['submitted'] and result['submission_clicks'] == 0
        page.goto(URL)
        result = runner.run(page, RunApproval(URL, enter_saved_facts=True, advance_steps=False))
        assert result['state'] == 'paused' and result['fields_filled'] == 2, result
        assert page.evaluate('window.nextClicks===0&&window.submissions===0')
        body = FORM.replace('<button id=next', '<label>Describe your sales experience<textarea required id=essay></textarea></label><button id=next')
        page.goto(URL)
        result = runner.run(page, RunApproval(URL, enter_saved_facts=True, advance_steps=True))
        assert result['state'] == 'needs_input' and result['fields_filled'] == 2, result
        assert page.evaluate('window.nextClicks===0&&window.submissions===0')
        assert any(item['label'] == 'Describe your sales experience' for item in result['questions']), result
        assert page.locator('#essay').input_value() == ''
        body = FORM.replace('<main', '<p>Verify you are human</p><main')
        page.goto(URL)
        result = runner.run(page, RunApproval(URL, enter_saved_facts=True, advance_steps=True))
        assert result['state'] in ('manual', 'paused'), result
        assert page.locator('#first').input_value() == ''
        assert page.evaluate('window.submissions===0')
        try:
            runner.run(page, RunApproval(URL))
            raise AssertionError('Missing entry approval was accepted')
        except ValueError:
            pass
        result = runner.run(page, RunApproval(URL+'?another', enter_saved_facts=True))
        assert result['state'] == 'manual'
        assert len(traffic) == 4, traffic
        with tempfile.TemporaryDirectory() as directory:
            profile = {**PROFILE, 'personal': {**PROFILE['personal'], 'full_name': 'Fixture Candidate'}}
            store = DiscoveryStore(Path(directory) / 'fixture.db')
            source = dict(name='Fixture employer', kind='fixture', category='product', enabled=True)
            listing = Job(source=source['name'], source_kind='fixture', external_id='123',
                          title='Graduate AI Engineer', company='Fixture', location='Noida, India',
                          description='Build Python APIs using FastAPI and SQL for AI services. Required experience: 0-1 years. Full time. Work mode: hybrid.',
                          apply_url=URL, work_mode='hybrid', employment_type='FullTime')
            store.save_source(source, [listing], profile)
            job_id = store.snapshot(profile)['jobs'][0]['id']
            documents = ApplicationDocuments(BASE, store, lambda: profile)
            inventory = documents.seed(0)
            inventory = documents.add_fact(inventory['revision'], 'project', 'API project', 'Built Python APIs using FastAPI.')
            documents.confirm(inventory['revision'], [item['id'] for item in inventory['facts']])
            answers = FormAnswers(store, lambda: profile, documents)
            calls = []
            def transport(**request):
                packet = json.loads(request['payload']['contents'][0]['parts'][0]['text'])
                calls.append(packet)
                fact = next(item for item in packet['facts'] if item['kind'] == 'project')
                plans = [dict(field_id=field['id'], action='facts', fact_ids=[fact['id']], job_evidence_ids=[]) for field in packet['fields']]
                return dict(candidates=[dict(finishReason='STOP', content=dict(parts=[dict(text=json.dumps(plans))]))])
            reasoner = ApplicationReasoner(enabled=True, api_key='fixture-key', model='gemini-fixture',
                                           professional_fact_sharing_consent=True, billing_disabled_owner_attestation=True,
                                           transport=transport)
            runner = PlaywrightApplication(BASE, lambda: profile, answers, documents, reasoner)
            body = '''<title>Graduate AI Engineer</title><h1>Graduate AI Engineer at Fixture</h1><form>
            <label>First name<input id=first required></label><label>Email<input id=email type=email required></label>
            <label>Describe a project you built<textarea id=essay required></textarea></label>
            <label>Resume PDF<input id=resume type=file accept=.pdf required></label>
            <label>Cover letter PDF<input id=cover type=file accept=.pdf></label>
            <label>I certify<input id=consent type=checkbox required></label>
            <button type=button id=submit>Submit application</button></form>
            <script>window.submissions=0;document.getElementById('submit').onclick=()=>submissions++;</script>'''
            page.goto(URL)
            result = runner.run(page, RunApproval(URL, enter_saved_facts=True), job_id=job_id, job_binding_confirmed=True)
            assert result['fields_filled'] == 2 and result.get('document_draft', {}).get('status') == 'draft', result
            assert len(calls) == 1 and result['reasoning'], result
            assert page.locator('#essay').input_value() == ''
            assert page.locator('#resume').evaluate('node=>node.files.length') == 0
            with patch.object(documents, 'create', side_effect=AssertionError('Unchanged document pair was regenerated')):
                cached = runner.run(page, RunApproval(URL, enter_saved_facts=True), job_id=job_id, job_binding_confirmed=True)
            assert cached['document_draft']['id'] == result['document_draft']['id']
            proposal = next(item for item in result['reasoning'].values() if item.get('answer'))
            answer_draft = answers.get(result['answer_draft']['id'])
            field = next(item['field']['id'] for item in answer_draft['answers'] if item['field']['label'] == 'Describe a project you built')
            answers.approve(answer_draft['id'], answer_draft['revision'], field, proposal['answer'], truth_confirmed=True)
            choices = iter(['APPROVE DOCUMENTS', 'UPLOAD resume cover_letter'])
            reviewed = review_local_documents(documents, result['document_draft'], URL,
                                              job_id=job_id, binding_confirmed=True,
                                              ask=lambda prompt:next(choices), show=lambda text:None)
            receipt = reviewed['receipt']
            result = runner.run(page, RunApproval(URL, enter_saved_facts=True, reuse_answers=True, upload_documents=True),
                                job_id=job_id, job_binding_confirmed=True, receipt=receipt, variants=reviewed['variants'])
            assert result['documents_attached'] == 2 and result['answers_filled'] == 1, result
            assert page.locator('#essay').input_value() == proposal['answer']
            assert page.locator('#resume').evaluate('node=>node.files.length') == 1
            assert page.locator('#cover').evaluate('node=>node.files.length') == 1
            assert not page.locator('#consent').is_checked()
            assert page.evaluate('window.submissions') == 0
            assert result['submitted'] is False and len(calls) == 1
            approval = RunApproval(URL, enter_saved_facts=True)
            page.locator('#submit').evaluate("node=>node.type='submit'")
            page.locator('form').evaluate('node=>node.onsubmit=event=>event.preventDefault()')
            assert runner.submission_preview(page, approval)['status'] == 'handoff'
            page.locator('#consent').check()
            preview = runner.submission_preview(page, approval)
            assert preview['status'] == 'preview', preview
            assert runner.submit_reviewed(page, approval, preview['token'])['status'] == 'handoff'
            assert page.evaluate('window.submissions') == 0
            preview = runner.submission_preview(page, approval)
            page.locator('#essay').fill('Changed after preview')
            assert runner.submit_reviewed(page, approval, preview['token'], approved=True)['status'] == 'handoff'
            assert page.evaluate('window.submissions') == 0
            preview = runner.submission_preview(page, approval)
            result = runner.submit_reviewed(page, approval, preview['token'], approved=True)
            assert result['status'] == 'submission_attempted_unconfirmed', result
            assert page.evaluate('window.submissions') == 1
            assert runner.submit_reviewed(page, approval, preview['token'], approved=True)['status'] == 'handoff'
            assert page.evaluate('window.submissions') == 1
            documents.revoke(result_document_id := documents.approval_document(receipt['approval_id'], URL)['id'])
            page.goto(URL)
            refreshed = runner.run(page, RunApproval(URL, enter_saved_facts=True), job_id=job_id, job_binding_confirmed=True)
            assert refreshed['document_draft']['id'] != result_document_id, refreshed
            assert refreshed['document_draft']['status'] == 'draft', refreshed
            assert page.locator('#resume').evaluate('node=>node.files.length') == 0
            assert page.evaluate('window.submissions') == 0
        browser.close()
    print('PASS: Playwright known-first fill, SPA Next, document preparation, two approved uploads, mocked Gemini proposals, approved answer reuse, final-review stop and separate one-use synthetic submission approval; zero unapproved submissions')


if __name__ == '__main__':
    main()
