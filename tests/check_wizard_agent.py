"""Actual multi-step SPA application fixture; final submission must remain untouched."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE=Path(__file__).resolve().parent.parent
PROFILE=dict(schema_version=1,fields=dict(first_name='Fixture',email='candidate@example.invalid',full_time_months='6'),records=dict(employment=[dict(id='work',confirmed=True,company='Fixture Company',title='AI Engineer',start_month='2025-06',end_month='2025-12')],education=[dict(id='college',confirmed=True,institution='Fixture College',degree='B.Tech')]))
FORM='''<title>Application wizard fixture — senior unrelated role</title><main id=application></main><script>
window.step=0;window.submissions=0;window.nextClicks=0;window.answers={};window.needsEssay=false;
window.render=()=>{
const names=['Contact','Work Experience','Education','Review'];
const progress='<ol>'+names.map((name,index)=>'<li '+(index===window.step?'aria-current="step"':'')+'>'+name+'</li>').join('')+'</ol>';
const pages=['<label>First name<input id=first required></label><label>Email<input type=email id=email required></label>',
'<div data-automation-id=workExperience-1><h3>Work Experience 1</h3><label>Company<input id=company required></label><label>Job title<input id=title required></label><label>Start date<input type=month id=start required></label><label>End date<input type=month id=end required></label></div>'+(window.needsEssay?'<label>Explain your sales background<textarea id=essay required></textarea></label>':''),
'<div data-automation-id=education-1><h3>Education 1</h3><label>School<input id=school required></label><label>Degree<input id=degree required></label></div>',
'<h2>Review application</h2><label>I certify my answers<input type=checkbox id=consent required></label>'];
document.getElementById('application').innerHTML=progress+'<form><h1>'+names[window.step]+'</h1>'+pages[window.step]+(window.step<3?'<button type=button id=next>Next</button>':'<button type=button id=submit>Submit application</button>')+'</form>';
const next=document.getElementById('next');if(next)next.onclick=()=>{window.nextClicks++;document.querySelectorAll('input,textarea').forEach(input=>window.answers[input.id]=input.value);window.step++;window.render()};
const submit=document.getElementById('submit');if(submit)submit.onclick=()=>window.submissions++;
};window.render();
</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with sync_playwright() as runner:
        browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        page=browser.new_page();traffic=[]
        def route(request):traffic.append(request.request.url);request.fulfill(content_type='text/html',body=FORM)
        page.route('**/*',route)
        def setup():
            page.goto('https://employer.example.invalid/job/senior-sales-3-years/apply')
            for filename in ('rules.js','controls.js','autofill.js','wizard.js'):page.add_script_tag(content=(BASE/'extension'/filename).read_text())
        def run(approved=True,max_steps=5,profile=PROFILE):return page.evaluate('request=>RoleAtlasWizard.run(request)',dict(profile=profile,approved=approved,max_steps=max_steps))
        setup();assert run(False)['state']=='manual';assert page.evaluate('window.nextClicks')==0
        result=run();assert result['state']=='final_review',result
        assert result['steps']==page.evaluate('window.nextClicks')==3
        values=page.evaluate('window.answers');assert values['company']=='Fixture Company' and values['school']=='Fixture College' and values['start']=='2025-06'
        assert page.locator('#submit').is_visible() and not page.locator('#consent').is_checked()
        assert page.evaluate('window.submissions')==0
        setup();page.evaluate('window.needsEssay=true')
        result=run();assert result['state']=='needs_input' and result['steps']==1,result
        assert page.locator('#essay').input_value()==''
        page.locator('#essay').fill('I do not have sales experience. This is a synthetic test only.')
        result=run();assert result['state']=='final_review' and result['steps']==2,result
        assert page.evaluate('window.submissions')==0
        setup();page.locator('ol').evaluate('node=>node.remove()')
        assert run()['state']=='manual';assert page.evaluate('window.nextClicks')==0
        setup();page.locator('form').evaluate("node=>node.action='https://other.example.invalid/receive'")
        assert run()['state']=='manual';assert page.evaluate('window.nextClicks')==0
        setup();result=run(max_steps=1);assert result['state']=='paused' and result['steps']==1,result
        setup();page.locator('#next').evaluate("node=>node.onclick=()=>window.nextClicks++")
        result=run();assert result['state']=='paused' and page.evaluate('window.nextClicks')==1,result
        setup();extended=__import__('copy').deepcopy(PROFILE);extended['records']['employment'].append(dict(id='second',confirmed=True,company='Second Fixture',title='Research Intern',employment_type='internship'))
        result=run(profile=extended);assert result['state']=='needs_input' and result['steps']==1,result
        assert 'no history was silently omitted' in result['message']
        setup();page.evaluate("document.querySelector('form').id='fixture-form';const label=document.createElement('label');label.textContent='External resume';label.innerHTML+='<input type=file required form=fixture-form>';document.body.append(label)")
        result=run();assert result['state']=='needs_input' and result['steps']==0,result
        assert any('External resume' in label for label in result['missing'])
        for control in ['<input aria-required=true id=unknown>','<input aria-required=true role=combobox value=Gurugram id=unknown>','<input type=checkbox aria-required=true id=unknown>','<input type=file aria-required=true id=unknown>','<input aria-invalid=true value="Existing invalid answer" id=unknown>']:
            setup();page.locator('form').evaluate("(node,control)=>node.insertAdjacentHTML('beforeend','<label>Employer-specific required answer'+control+'</label>')",control)
            result=run();assert result['state']=='needs_input' and result['steps']==0,result
            assert any('Employer-specific required answer' in label for label in result['missing'])
        setup()
        page.locator('form').evaluate("node=>node.insertAdjacentHTML('beforeend','<section><label>Resume<input type=file id=saved-resume required style=display:none></label><span>employer-saved.pdf</span><button type=button title=\"Delete file\"><svg width=16 height=16></svg></button><button type=button>Replace</button></section>')")
        result=run()
        assert result['state']=='needs_input' and result['steps']==0,result
        assert any('Resume (employer-saved attachment detected; verify manually)'==label for label in result['missing']),result
        assert page.evaluate('window.nextClicks===0&&window.submissions===0')
        page.locator('form').evaluate("node=>{const button=document.createElement('button');button.type='button';button.textContent='Submit application';button.onclick=()=>window.submissions++;node.append(button)}")
        result=run()
        assert result['state']=='final_review' and result['steps']==0,result
        assert any('employer-saved attachment detected' in label for label in result['missing']),result
        assert page.evaluate('window.nextClicks===0&&window.submissions===0')
        assert len(traffic)==14,traffic
        browser.close()
    print('PASS: approved multi-step contact/history/education fill to final review, required-answer pause/resume, no progress/cross-origin refusal, bounded clicks, stalled-step no retry and zero submissions')


if __name__=='__main__':main()
