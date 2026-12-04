"""Synthetic employer controls and actual private salary-answer service; no submissions."""
import argparse
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers


BASE=Path(__file__).resolve().parent.parent
URL='https://employer.example.invalid/apply/salary-fixture'
PROFILE=dict(career_details=dict(current_ctc_inr=420000,expected_compensation=dict(currency='INR',period='year',preference='negotiable_then_range',fallback_min_inr=500000,fallback_max_inr=900000,single_amount_policy='ask_candidate')))
FORM='''<title>Synthetic senior sales application</title><form>
<label>Current CTC (LPA)<input id=current type=number step=0.1 required></label>
<label>Expected salary<input id=expected required></label>
<label>Expected CTC (LPA)<input id=point type=number step=0.1 required></label>
<label>Expected compensation<select id=band required><option value="">Select</option><option value=approved>5 to 9 LPA</option><option value=other>9 to 12 LPA</option></select></label>
<label>Current CTC INR/year<input id=occupied value=777777></label>
<label>Bank account for salary<input id=bank></label>
<label>Visa sponsorship<input id=visa></label>
<label>I agree<input id=consent type=checkbox required></label>
<button type=submit>Submit application</button></form>
<script>window.submissions=0;document.querySelector('form').onsubmit=e=>{e.preventDefault();window.submissions++};</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory,sync_playwright() as runner:
        store=DiscoveryStore(Path(directory)/'fixture.db')
        documents=ApplicationDocuments(Path(directory),store,lambda:PROFILE)
        service=FormAnswers(store,lambda:PROFILE,documents)
        browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        page=browser.new_page();traffic=[]
        def route(request):
            traffic.append(request.request.url)
            if request.request.url==URL:request.fulfill(content_type='text/html',body=FORM)
            else:request.abort()
        page.route('**/*',route);page.goto(URL)
        for filename in ('rules.js','answer-runtime.js'):page.add_script_tag(content=(BASE/'extension'/filename).read_text())
        assert not page.evaluate('RoleAtlasAnswerRuntime.scan()')['fields']
        def prepare():
            scan=page.evaluate('RoleAtlasAnswerRuntime.scan({include_compensation:true})')
            draft=service.create(URL,scan['fields'],include_compensation=True,reuse_approved=True)
            assert len(draft['answers'])==4,draft
            assert all(item['requires_fresh_review'] and item['review_required'] for item in draft['answers'])
            point=next(item for item in draft['answers'] if item['field']['type']=='number' and 'Expected' in item['field']['label'])
            assert point['state']=='missing' and point['answer'] is None
            for item in draft['answers']:
                draft=service.approve(draft['id'],draft['revision'],item['field']['id'],'8' if item['field']['id']==point['field']['id'] else item['answer'],True)
            return scan,draft
        scan,draft=prepare()
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=dict(url=draft['url'],answers=draft['answers']),approved=True))
        assert len(result['filled'])==4,result
        for field,value in [('current','4.2'),('expected','Negotiable'),('point','8'),('band','approved'),('occupied','777777'),('bank',''),('visa','')]:
            assert page.locator('#'+field).input_value()==value,(field,value)
        assert not page.locator('#consent').is_checked() and page.evaluate('window.submissions')==0
        page.set_content(FORM);scan,draft=prepare()
        page.locator('#current').evaluate('node=>node.step="1"')
        page.locator('#band option[value=approved]').evaluate('node=>node.textContent="6 to 10 LPA"')
        page.locator('#expected').fill('Existing employer answer')
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert len(result['filled'])==1 and len(result['skipped'])==3,result
        assert page.locator('#current').input_value()=='' and page.locator('#band').input_value()==''
        assert page.locator('#expected').input_value()=='Existing employer answer'
        page.set_content(FORM);scan,draft=prepare();page.evaluate('RoleAtlasAnswerRuntime.cancel()')
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert not result['filled'] and page.locator('#current').input_value()==''
        assert page.evaluate('window.submissions')==0 and traffic==[URL]
        browser.close()
    print('PASS: reviewed compensation number/text/select; no guessed point, monetary reuse, overwrite, stale constraints/options, cancelled filling or submissions; synthetic employer only')


if __name__=='__main__':main()
