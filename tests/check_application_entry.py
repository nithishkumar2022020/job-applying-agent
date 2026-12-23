"""Synthetic declarative application-entry checks; all requests intercepted."""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

from engine.playwright_application import PlaywrightApplication, RunApproval


BASE = Path(__file__).resolve().parent.parent
URL = 'https://fixture.example.invalid/application'
PROFILE = dict(personal=dict(first_name='Fixture',email='candidate@example.invalid'),socials={},education={},skills_and_experience={})
FORM = '''<title>Fixture role</title><h1>Fixture role</h1>
<a id=entry href="#applicant-form">Apply Now</a>
<div id=applicant-form hidden>
<label>First Name<input id=first name=first_name required></label>
<label>Email<input id=email name="applicant[email]" required></label>
<label>I certify<input id=consent type=checkbox required></label>
<button type=submit id=submit>Submit application</button></div>
<script>window.opens=0;window.submits=0;
document.getElementById('entry').onclick=()=>{window.opens++;document.getElementById('applicant-form').hidden=false};
document.getElementById('submit').onclick=()=>window.submits++;
</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        page=browser.new_page();body=FORM;unexpected=[]
        def route(request):
            if request.request.url==URL:request.fulfill(content_type='text/html',body=body)
            else:unexpected.append(request.request.url);request.abort()
        page.route('**/*',route)
        def load(html=FORM):
            nonlocal body
            body=html;page.goto(URL)
            page.add_script_tag(content=(BASE/'extension/application-entry.js').read_text())
        load()
        runner=PlaywrightApplication(BASE,lambda:PROFILE)
        result=runner.run(page,RunApproval(URL,enter_saved_facts=True))
        assert page.evaluate('window.opens')==0 and result['fields_filled']==0,result
        load()
        initial_entry=page.evaluate('RoleAtlasApplicationEntry.preview()')
        assert initial_entry['status']=='preview',initial_entry
        result=runner.run(page,RunApproval(URL,enter_saved_facts=True,open_application=True))
        assert result['state']=='final_review' and result['fields_filled']==2,result
        assert page.url==URL+'#applicant-form'
        assert page.evaluate('window.opens')==1 and page.evaluate('window.submits')==0
        assert not page.locator('#consent').is_checked()
        result=runner.run(page,RunApproval(URL,enter_saved_facts=True,open_application=True))
        assert result['fields_filled']==0 and page.evaluate('window.opens')==1,result
        result=runner.run(page,RunApproval(URL,enter_saved_facts=True))
        assert result['state']=='manual' and page.evaluate('window.opens')==1,result
        checks=4
        load()
        result=runner.run(page,RunApproval('https://fixture.example.invalid/posting',enter_saved_facts=True,
                                          open_application=True,step_urls=(URL,)))
        assert result['state']=='final_review' and result['fields_filled']==2,result
        assert page.evaluate('window.opens')==1 and page.evaluate('window.submits')==0
        checks+=1
        load()
        preview=page.evaluate('RoleAtlasApplicationEntry.preview()')
        refused=page.evaluate('request=>RoleAtlasApplicationEntry.open(request)',dict(token=preview['token'],approved=False))
        assert refused['status']=='handoff' and page.evaluate('window.opens')==0
        checks+=1
        load()
        preview=page.evaluate('RoleAtlasApplicationEntry.preview()')
        page.evaluate('''()=>{const original=Date.now;Date.now=()=>original()+61000}''')
        refused=page.evaluate('request=>RoleAtlasApplicationEntry.open(request)',dict(token=preview['token'],approved=True))
        assert refused['status']=='handoff' and page.evaluate('window.opens')==0
        checks+=1
        for html in (FORM.replace('href="#applicant-form"','href="https://different.example.invalid/apply"'),
                     FORM.replace('id=applicant-form hidden','id=different hidden'),
                     FORM.replace('<div id=applicant-form hidden>','<div id=applicant-form hidden></div><div id=applicant-form hidden>')):
            load(html)
            preview=page.evaluate('RoleAtlasApplicationEntry.preview()')
            assert preview['status']=='not_needed' and page.evaluate('window.opens')==0,preview
            checks+=1
        for marker in ('disabled','aria-disabled="true"','style="pointer-events:none"','target="_blank"','download'):
            load(FORM.replace('id=entry href', 'id=entry '+marker+' href'))
            preview=page.evaluate('RoleAtlasApplicationEntry.preview()')
            assert preview['status']=='not_needed' and page.evaluate('window.opens')==0,preview
            checks+=1
        for html in (FORM.replace('name=first_name required','name=first_name required value="Existing answer"'),
                     FORM.replace('<div id=applicant-form','<a href="#applicant-form">Apply Now</a><div id=applicant-form'),
                     FORM.replace('<div id=applicant-form','<button type=submit>Submit application</button><div id=applicant-form'),
                     FORM.replace('<h1>Fixture role</h1>','<h1>Verify you are human</h1>')):
            load(html)
            preview=page.evaluate('RoleAtlasApplicationEntry.preview()')
            assert preview['status']=='handoff',preview
            assert page.evaluate('window.opens')==0
            checks+=1
        load()
        preview=page.evaluate('RoleAtlasApplicationEntry.preview()')
        page.locator('#first').evaluate("node=>node.value='Changed before approval'")
        refused=page.evaluate('request=>RoleAtlasApplicationEntry.open(request)',dict(token=preview['token'],approved=True))
        assert refused['status']=='handoff' and page.evaluate('window.opens')==0
        checks+=1
        load(FORM.replace('document.getElementById(\'applicant-form\').hidden=false',"document.querySelector('h1').textContent='Different role';document.getElementById('applicant-form').hidden=false"))
        result=runner.run(page,RunApproval(URL,enter_saved_facts=True,open_application=True))
        assert result['state']=='manual' and result['fields_filled']==0,result
        assert page.evaluate('window.opens')==1 and page.evaluate('window.submits')==0
        checks+=1
        load(FORM.replace("document.getElementById('applicant-form').hidden=false","return false"))
        result=runner.run(page,RunApproval(URL,enter_saved_facts=True,open_application=True))
        assert result['state']=='manual' and page.evaluate('window.opens')==1,result
        result=runner.run(page,RunApproval(URL,enter_saved_facts=True,open_application=True))
        assert result['state']=='manual' and page.evaluate('window.opens')==1,result
        checks+=1
        assert not unexpected,unexpected
        browser.close()
    print(f'PASS: {checks} application-entry checks; opt-in only, exact fragment scope, known-first fill, no overwrite, no duplicate click, changed-role/answer refusal and zero submissions')


if __name__=='__main__':main()
