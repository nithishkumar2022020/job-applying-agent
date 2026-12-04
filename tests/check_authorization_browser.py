"""Reviewed country-scoped screening on synthetic native controls, never Submit."""
import argparse
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from engine.application_documents import ApplicationDocuments
from engine.discovery import DiscoveryStore
from engine.form_answers import FormAnswers


BASE=Path(__file__).resolve().parent.parent
URL='https://employer.example.invalid/apply/authorization-fixture'
PROFILE=dict(work_authorization=dict(authorized_to_work=True,authorized_countries=['India'],requires_sponsorship_now=False,requires_sponsorship_future=False,sponsorship_scope_countries=['India']),career_details=dict(expected_compensation=dict(currency='INR',period='year',preference='negotiable_then_range',fallback_min_inr=500000,fallback_max_inr=900000,single_amount_policy='ask_candidate')))
FORM='''<title>Synthetic senior sales application</title><form>
<fieldset><legend>Are you legally authorized to work in India?</legend><label>Yes<input type=radio name=authorized id=allowed value=yes required></label><label>No<input type=radio name=authorized id=notallowed value=no required></label></fieldset>
<label>Will you require visa sponsorship to work in India now or in the future?<select id=sponsor required><option value="">Select</option><option value=yes>Yes</option><option value=no>No</option></select></label>
<label>Are you authorized to work in the United States?<input id=foreign></label>
<fieldset><legend>Are you a veteran?</legend><label>Yes<input type=radio name=veteran value=yes></label><label>No<input type=radio name=veteran value=no></label></fieldset>
<label>Work authorization passport number<input id=passport></label>
<label>Work authorization consent<input type=checkbox id=consent></label>
<button type=submit>Submit application</button></form>
<script>window.submissions=0;document.querySelector('form').onsubmit=e=>{e.preventDefault();window.submissions++};</script>'''
WIDGET_FORM='''<title>Synthetic custom screening application</title><form>
<label id=screening-label for=screening>Will you require visa sponsorship to work in India now or in the future?</label>
<div class=select-shell><div class=fixture__control><div id=chosen class=fixture__single-value hidden></div><input type=text role=combobox id=screening aria-labelledby=screening-label aria-required=true aria-expanded=false></div><input type=text required style="opacity:0" tabindex=-1 id=proxy></div>
<label>I certify my answers<input type=checkbox required id=consent></label><button type=submit>Submit application</button></form>
<script>(()=>{window.choices=0;window.queries=0;window.submissions=0;
document.querySelector('form').onsubmit=e=>{e.preventDefault();window.submissions++};
const field=document.getElementById('screening');field.oninput=()=>window.queries++;
const open=()=>{if(document.getElementById('screening-list'))return;const box=document.createElement('div');box.id='screening-list';box.setAttribute('role','listbox');box.innerHTML='<div role=option>Yes</div><div role=option>No</div>';document.querySelector('.select-shell').append(box);field.setAttribute('aria-controls',box.id);field.setAttribute('aria-expanded','true');box.querySelectorAll('[role=option]').forEach(option=>option.onclick=()=>{window.choices++;const display=document.getElementById('chosen');display.textContent=option.textContent;display.hidden=false;document.getElementById('proxy').value=option.textContent;field.value='';field.setAttribute('aria-expanded','false');field.removeAttribute('aria-controls');box.remove()})};field.onfocus=open;field.onclick=open;
})();</script>'''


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
        for filename in ('rules.js','controls.js','autofill.js','reviewed-choice.js','answer-runtime.js','wizard.js'):page.add_script_tag(content=(BASE/'extension'/filename).read_text())
        assert not page.evaluate('RoleAtlasAnswerRuntime.scan()')['fields']
        def prepare():
            scan=page.evaluate('RoleAtlasAnswerRuntime.scan({include_work_authorization:true})')
            assert len(scan['fields'])==3,scan
            draft=service.create(URL,scan['fields'],include_work_authorization=True,reuse_approved=True)
            for item in draft['answers']:
                assert item['requires_fresh_review'] and item['review_required']
                if 'United States' in item['field']['label']:
                    assert item['state']!='proposed' and not item['answer']
                    continue
                expected='Yes' if item['field']['type']=='radio' else 'No'
                assert item['answer']==expected,item
                draft=service.approve(draft['id'],draft['revision'],item['field']['id'],truth_confirmed=True)
            return scan,draft
        scan,draft=prepare()
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert len(result['filled'])==2,result
        assert page.locator('#allowed').is_checked() and not page.locator('#notallowed').is_checked()
        assert page.locator('#sponsor').input_value()=='no'
        assert page.locator('#foreign').input_value()==page.locator('#passport').input_value()==''
        assert not page.locator('[name=veteran]:checked').count() and not page.locator('#consent').is_checked()
        assert page.evaluate('window.submissions')==0
        page.set_content(FORM);scan,draft=prepare()
        page.locator('#notallowed').check();page.locator('#sponsor').select_option('yes')
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert not result['filled'] and len(result['skipped'])==2,result
        assert page.locator('#notallowed').is_checked() and page.locator('#sponsor').input_value()=='yes'
        page.set_content(FORM);scan,draft=prepare()
        page.locator('#notallowed').evaluate('node=>node.replaceWith(node.cloneNode(true))')
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert not page.locator('[name=authorized]:checked').count()
        assert len(result['filled'])==1 and len(result['skipped'])==1,result
        page.set_content(FORM);scan,draft=prepare()
        page.evaluate('RoleAtlasAnswerRuntime.scan()')
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert not result['filled'] and not page.locator('#allowed').is_checked()
        page.set_content('<ol><li aria-current=step>Screening</li><li>Review</li></ol>'+FORM.replace('<button type=submit>Submit application</button>','<button type=button id=next>Next</button>'))
        page.evaluate('''() => {window.nextClicks=0;document.getElementById('next').onclick=()=>{window.nextClicks++;document.body.innerHTML='<h1>Review application</h1><form><label>I certify my answers<input type=checkbox required id=final-consent></label><button type=button id=final>Submit application</button></form>';document.getElementById('final').onclick=()=>window.submissions++}}''')
        run=dict(profile=dict(schema_version=1,fields=dict(first_name='Fixture')),approved=True,max_steps=2)
        blocked=page.evaluate('request=>RoleAtlasWizard.run(request)',run)
        assert blocked['state']=='needs_input' and page.evaluate('window.nextClicks')==0,blocked
        scan,draft=prepare()
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True))
        assert len(result['filled'])==2,result
        final=page.evaluate('request=>RoleAtlasWizard.run(request)',run)
        assert final['state']=='final_review' and final['steps']==1,final
        assert page.evaluate('window.nextClicks')==1 and not page.locator('#final-consent').is_checked()
        page.set_content(WIDGET_FORM)
        scan=page.evaluate('RoleAtlasAnswerRuntime.scan({include_work_authorization:true})')
        assert len(scan['fields'])==1 and scan['fields'][0]['type']=='select',scan
        assert page.evaluate('window.choices')==page.evaluate('window.queries')==0
        draft=service.create(URL,scan['fields'],include_work_authorization=True)
        assert draft['answers'][0]['answer']=='No' and draft['answers'][0]['review_required']
        draft=service.approve(draft['id'],draft['revision'],draft['answers'][0]['field']['id'],truth_confirmed=True)
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=dict(url=draft['url'],answers=draft['answers']),approved=True))
        assert len(result['filled'])==1,result
        assert page.locator('#chosen').inner_text()=='No' and page.locator('#screening').input_value()==''
        assert page.evaluate('window.choices')==1 and page.evaluate('window.queries')==0
        assert not page.locator('#consent').is_checked()
        page.set_content(WIDGET_FORM.replace('field.onfocus=open;field.onclick=open;','field.onfocus=()=>setTimeout(open,100);field.onclick=()=>setTimeout(open,100);'))
        cancelled=page.evaluate('''async()=>{const scan=RoleAtlasAnswerRuntime.scan({include_work_authorization:true});setTimeout(()=>RoleAtlasAnswerRuntime.cancel(),25);return await scan}''')
        assert cancelled['status']=='manual' and not cancelled['fields'],cancelled
        assert page.evaluate('window.choices')==page.evaluate('window.queries')==0
        region=WIDGET_FORM.replace('Will you require visa sponsorship to work in India now or in the future?','Are you able to legally work in the region you are applying for?')
        page.set_content(region)
        assert not page.evaluate('RoleAtlasAnswerRuntime.scan()')['fields']
        scan=page.evaluate('RoleAtlasAnswerRuntime.scan({include_work_authorization:true})')
        assert len(scan['fields'])==1,scan
        draft=service.create(URL,scan['fields'],include_work_authorization=True,reuse_approved=True)
        assert draft['answers'][0]['state']=='missing' and draft['answers'][0]['answer'] is None,draft
        draft=service.approve(draft['id'],draft['revision'],draft['answers'][0]['field']['id'],answer='Yes',truth_confirmed=True)
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=dict(url=draft['url'],answers=draft['answers']),approved=True))
        assert len(result['filled'])==1 and page.locator('#chosen').inner_text()=='Yes',result
        repeated=service.create(URL,scan['fields'],include_work_authorization=True,reuse_approved=True)
        assert repeated['answers'][0]['state']=='missing' and repeated['answers'][0]['answer'] is None
        assert page.evaluate('window.queries')==0 and not page.locator('#consent').is_checked()
        salary=WIDGET_FORM.replace('Will you require visa sponsorship to work in India now or in the future?','Expected CTC (LPA)').replace('>Yes</div>','>Negotiable</div>').replace('>No</div>','>5 to 9 LPA</div>')
        page.set_content(salary)
        scan=page.evaluate('RoleAtlasAnswerRuntime.scan({include_compensation:true})')
        assert len(scan['fields'])==1 and scan['fields'][0]['type']=='select',scan
        draft=service.create(URL,scan['fields'],include_compensation=True)
        assert draft['answers'][0]['answer']=='Negotiable'
        draft=service.approve(draft['id'],draft['revision'],draft['answers'][0]['field']['id'],truth_confirmed=True)
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=dict(url=draft['url'],answers=draft['answers']),approved=True))
        assert len(result['filled'])==1 and page.locator('#chosen').inner_text()=='Negotiable',result
        assert page.evaluate('window.choices')==1 and page.evaluate('window.queries')==0
        assert page.evaluate('window.submissions')==0 and traffic==[URL]
        browser.close()
    print('PASS: opt-in reviewed India authorization radio/sponsorship select, unknown foreign permission, no inference/reuse/overwrite/stale members/scope withdrawal, wizard pause/approved resume to manual final review; zero submissions or live employer traffic')


if __name__=='__main__':main()
