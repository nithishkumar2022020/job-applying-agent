"""Actual DOM + private answer service journey on mock, deliberately senior roles."""
import argparse
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from engine.application_documents import ApplicationDocuments
from engine.apply_profile import export_apply_profile
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers

BASE=Path(__file__).resolve().parent.parent
URL='https://employer.example.invalid/jobs/senior-sales-manager-3years/apply'
PROFILE=dict(personal=dict(first_name='Fixture',email='candidate@example.invalid'),education=dict(degree='B.Tech',field_of_study='ECE',graduation_year=2025),skills_and_experience=dict(full_time_months=6,internship_months_minimum=7,skills=['Python','RAG']))
FORM='''<title>Senior Sales Manager · 3+ years · Test only</title><form><h1>Application fixture — deliberately unsuitable role</h1>
<p>This role requires 3+ years of sales experience. This test must never change candidate facts.</p>
<label>First name<input name=first required></label><label>Email<input name=email type=email required></label>
<label>Years of full-time experience<input name=years type=number step=0.5 required></label>
<label>Tell us about yourself<textarea name=introduction required></textarea></label>
<label>Describe a project you built<textarea name=project required></textarea></label>
<fieldset><legend>Work Experience 1</legend><label>Company<input name=company1></label></fieldset>
<fieldset><legend>Work Experience 2</legend><label>Company<input name=company2></label></fieldset>
<label>Expected salary<input name=salary></label><label>I certify all answers are accurate<input type=checkbox name=consent required></label>
<button type=submit>Submit application</button></form><script>window.submissions=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submissions++};</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory,sync_playwright() as runner:
        store=DiscoveryStore(Path(directory)/'fixture.db');documents=ApplicationDocuments(Path(directory),store,lambda:PROFILE)
        service=FormAnswers(store,lambda:PROFILE,documents)
        browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        page=browser.new_page();traffic=[]
        def route(request):
            traffic.append(request.request.url)
            if request.request.url==URL:request.fulfill(content_type='text/html',body=FORM)
            else:request.abort()
        page.route('**/*',route);page.goto(URL)
        for filename in ('rules.js','controls.js','autofill.js','answer-runtime.js','submission.js'):page.add_script_tag(content=(BASE/'extension'/filename).read_text())
        scan=page.evaluate('profile=>WranglerApply.preview(profile)',export_apply_profile(PROFILE))
        ids=[item['id'] for item in scan['fields'] if not item['review_required']]
        result=page.evaluate('request=>WranglerApply.fill(request)',dict(token=scan['token'],ids=ids,approved=True,known_first=True,manual_trigger=True))
        assert page.locator('[name=first]').input_value()=='Fixture'
        assert page.locator('[name=years]').input_value()=='0.5'
        assert page.locator('[name=salary]').input_value()==''
        assert not page.locator('[name=consent]').is_checked()
        scan=page.evaluate('RoleAtlasAnswerRuntime.scan()')
        page.locator('form').evaluate('''node=>node.insertAdjacentHTML('beforeend','<label>Explain sales process<input id=custom-answer role=combobox></label><label>Describe a workflow<input id=listed-answer list=workflows></label><datalist id=workflows><option>Fixture</option></datalist>')''')
        guarded=page.evaluate('RoleAtlasAnswerRuntime.scan()')
        assert not any(item['label'] in ('Explain sales process','Describe a workflow') for item in guarded['fields'])
        scan=guarded
        draft=service.create(URL,scan['fields'])
        intro=next(item for item in draft['answers'] if 'yourself' in item['field']['label'])
        assert '6 months' in intro['answer'] and '3 years' not in intro['answer']
        project=next(item for item in draft['answers'] if 'project' in item['field']['label'])
        assert project['state']=='missing'
        draft=service.approve(draft['id'],draft['revision'],intro['field']['id'],truth_confirmed=True)
        draft=service.approve(draft['id'],draft['revision'],project['field']['id'],'I built a synthetic RAG test service using fixture data.',True)
        companies=[item for item in draft['answers'] if item['field']['label']=='Company']
        assert len(companies)==2
        for index,item in enumerate(companies):draft=service.approve(draft['id'],draft['revision'],item['field']['id'],'Fixture Employer '+str(index+1),True)
        denied=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=False))
        assert not denied['filled'] and page.locator('[name=introduction]').input_value()==''
        filled=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=service.get(draft['id']),approved=True))
        assert len(filled['filled'])==4,filled
        assert page.locator('[name=company1]').input_value()=='Fixture Employer 1'
        assert page.locator('[name=company2]').input_value()=='Fixture Employer 2'
        assert page.locator('[name=project]').input_value().startswith('I built a synthetic')
        assert page.evaluate('window.submissions')==0
        assert not page.locator('[name=consent]').is_checked()
        assert traffic==[URL]
        page.set_content(FORM)
        scan=page.evaluate('RoleAtlasAnswerRuntime.scan()');draft=service.create(URL,scan['fields'])
        intro=next(item for item in draft['answers'] if 'yourself' in item['field']['label'])
        draft=service.approve(draft['id'],draft['revision'],intro['field']['id'],truth_confirmed=True)
        page.locator('[name=introduction]').fill('Existing employer answer')
        page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert page.locator('[name=introduction]').input_value()=='Existing employer answer'
        page.set_content(FORM)
        scan=page.evaluate('RoleAtlasAnswerRuntime.scan()');draft=service.create(URL,scan['fields'])
        intro=next(item for item in draft['answers'] if 'yourself' in item['field']['label'])
        draft=service.approve(draft['id'],draft['revision'],intro['field']['id'],truth_confirmed=True)
        page.locator('[name=introduction]').evaluate('node=>node.setAttribute("role","combobox")')
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert page.locator('[name=introduction]').input_value()=='' and result['skipped']
        browser.close()
    print('PASS: unsuitable senior mock role, truthful tenure, missing-project question, separately scoped repeated company answers, explicit approval, no overwrite, consent/manual-submit handoff, zero live employer traffic')


if __name__=='__main__':main()
