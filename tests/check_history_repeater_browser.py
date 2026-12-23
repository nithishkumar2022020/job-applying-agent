"""Approved numbered native repeaters; no live employer requests or submissions."""
import argparse
import copy
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
PROFILE = dict(schema_version=1, fields=dict(first_name='Fixture'), records=dict(
    employment=[dict(id='work', confirmed=True, company='Existing Employer', title='AI Engineer'), dict(id='intern', confirmed=True, company='Internship Employer', title='Research Intern', employment_type='internship')],
    education=[dict(id='degree', confirmed=True, institution='Fixture College', degree='B.Tech'), dict(id='school', confirmed=True, institution='Fixture School', degree='Secondary')]))
FORM = '''<title>Senior sales application — synthetic test only</title>
<ol><li aria-current=step>History</li><li>Review</li></ol><form>
<section data-automation-id=workExperienceSection><h2>Employment</h2><div id=work-rows></div><button type=button id=add-work>Add Experience</button></section>
<section data-automation-id=educationSection><h2>Education</h2><div id=education-rows></div><button type=button id=add-school>Add Education</button></section>
<button type=button id=next>Next</button></form><script>
window.addClicks=0;window.nextClicks=0;window.submissions=0;window.saved=[];
window.addRow=(kind,index)=>{
  const root=document.getElementById(kind==='workExperience'?'work-rows':'education-rows');
  const number=index||root.children.length+1;
  const labels=kind==='workExperience'?['Company','Job title']:['School','Degree'];
  const row=document.createElement('div');row.dataset.automationId=kind+'-'+number;
  row.innerHTML='<h3>'+(kind==='workExperience'?'Work Experience ':'Education ')+number+'</h3>'+labels.map((label,position)=>'<label>'+label+'<input required id='+kind+'-'+number+'-'+position+'></label>').join('');root.append(row);
};addRow('workExperience');addRow('education');
document.getElementById('workExperience-1-0').value='Existing Employer';
document.getElementById('add-work').onclick=()=>{window.addClicks++;addRow('workExperience')};
document.getElementById('add-school').onclick=()=>{window.addClicks++;addRow('education')};
document.getElementById('next').onclick=()=>{window.nextClicks++;window.saved=[...document.querySelectorAll('input')].map(node=>[node.id,node.value]);document.querySelector('form').innerHTML='<h1>Review</h1><label>I certify<input type=checkbox required id=consent></label><button type=button id=submit>Submit application</button>';document.getElementById('submit').onclick=()=>window.submissions++};
</script>'''


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--executable'); args = parser.parse_args()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        page = browser.new_page(); traffic = []; errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        def route(request):
            traffic.append(request.request.url); request.fulfill(content_type='text/html', body=FORM)
        page.route('**/*', route)
        def setup():
            page.goto('https://employer.example.invalid/apply/senior-sales-3-years')
            for name in ('rules.js', 'controls.js', 'autofill.js', 'wizard.js'):
                page.add_script_tag(content=(BASE / 'extension' / name).read_text())
        def run(profile=PROFILE, **options):
            request = dict(profile=profile, approved=True, allow_history_rows=True, max_history_rows=5, max_steps=2)
            request.update(options)
            return page.evaluate('request=>RoleAtlasWizard.run(request)', request)
        setup(); result = run(allow_history_rows=False)
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 0, result
        setup(); result = run(approved=False)
        assert result['state'] == 'manual' and page.evaluate('window.addClicks') == 0
        setup(); result = run()
        assert result['state'] == 'final_review' and result['rows_added'] == 2, result
        saved = dict(page.evaluate('window.saved'))
        assert saved == {
            'workExperience-1-0': 'Existing Employer', 'workExperience-1-1': 'AI Engineer',
            'workExperience-2-0': 'Internship Employer', 'workExperience-2-1': 'Research Intern',
            'education-1-0': 'Fixture College', 'education-1-1': 'B.Tech',
            'education-2-0': 'Fixture School', 'education-2-1': 'Secondary',
        }, saved
        assert page.evaluate('window.addClicks') == 2 and not page.locator('#consent').is_checked()
        setup(); page.locator('#work-rows').evaluate('node=>node.replaceChildren()'); result = run()
        assert result['state'] == 'final_review' and result['rows_added'] == 3, result
        setup(); result = run(max_history_rows=1)
        assert result['state'] == 'needs_input' and result['rows_added'] == 1 and page.evaluate('window.nextClicks') == 0, result
        setup(); page.locator('#add-work').evaluate('node=>node.after(node.cloneNode(true))'); result = run()
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 0, result
        setup(); page.locator('[data-automation-id=workExperienceSection]').evaluate('node=>node.removeAttribute("data-automation-id")'); result = run()
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 0
        setup(); unconfirmed = copy.deepcopy(PROFILE); unconfirmed['records']['employment'][0]['confirmed'] = False
        result = run(profile=unconfirmed)
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 0
        setup(); page.locator('#add-work').evaluate("node=>node.onclick=()=>{window.addClicks++;addRow('workExperience',3)}"); result = run()
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 1 and page.evaluate('window.nextClicks') == 0, result
        assert page.locator('#workExperience-3-0').input_value() == ''
        setup(); page.locator('#add-work').evaluate('node=>node.onclick=()=>window.addClicks++'); result = run()
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 1 and 'No repeated click' in result['message'], result
        setup(); page.locator('#add-work').evaluate('node=>node.type="submit"'); result = run()
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 0
        setup(); page.locator('#add-work').evaluate("node=>node.onclick=()=>{window.addClicks++;addRow('workExperience');RoleAtlasWizard.cancel()}"); result = run()
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 1 and page.evaluate('window.nextClicks') == 0
        assert page.locator('#workExperience-2-0').input_value() == ''
        setup(); page.locator('#add-work').evaluate("node=>node.onclick=()=>{window.addClicks++;addRow('workExperience');history.pushState({},'', '/different-application')}"); result = run()
        assert result['state'] == 'needs_input' and page.evaluate('window.addClicks') == 1 and page.evaluate('window.nextClicks') == 0
        assert page.locator('#workExperience-2-0').input_value() == ''
        assert page.evaluate('window.submissions') == 0 and not errors, errors
        assert len(traffic) == 13, traffic
        browser.close()
    print('PASS: approved native history row creation, two record types, empty initial section, preservation, budget/ambiguity/unconfirmed/stalled/submission guards; no live traffic')


if __name__ == '__main__':
    main()
