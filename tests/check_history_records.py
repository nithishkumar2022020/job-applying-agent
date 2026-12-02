"""Record-aware actual browser regression: repeated native Workday-like sections."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE=Path(__file__).resolve().parent.parent
PROFILE=dict(schema_version=1,fields=dict(first_name='Fixture',institution='Do not copy primary school',current_employer='Do not copy current employer',degree='B.Tech',full_time_months='6'),records=dict(employment=[dict(id='fulltime',company='Fulltime Fixture',title='AI Engineer',location='Noida',start_month='2025-06',end_month='2025-12',employment_type='full_time',confirmed=True),dict(id='internship',company='Internship Fixture',title='Research Intern',start_month='2024-06',end_month='2024-12',employment_type='internship',confirmed=True)],education=[dict(id='college',institution='Fixture College',degree='B.Tech',field_of_study='ECE',gpa=8.4,gpa_scale=10,confirmed=True),dict(id='school',institution='Fixture School',degree='Class XII',gpa=83,gpa_scale=100,confirmed=True)]))
FORM='''<title>Workday-style repeated histories</title><form>
<div data-automation-id="workExperience-1"><h3>Work Experience 1</h3><label>Company<input id=company1></label><label>Job title<input id=title1></label><label>Location<input id=location1></label><label>Start date<input id=start1 type=month></label><label>End date<input id=end1 type=month></label></div>
<div data-automation-id="workExperience-2"><h3>Work Experience 2</h3><label>Company<input id=company2></label><label>Job title<input id=title2></label><div data-automation-id="startDate"><label>Month<select id=month2><option value="">Select</option><option value=jan>January</option><option value=jun>June</option></select></label><label>Year<input id=year2></label></div><label>End date<input id=day2 type=date></label></div>
<div data-automation-id="education-1"><h3>Education 1</h3><label>School<input id=school1></label><label>Degree<input id=degree1></label><label>Major<input id=major1></label><label>GPA / 10<input id=gpa1 type=number max=10 step=.1></label></div>
<div data-automation-id="education-2"><h3>Education 2</h3><label>School<input id=school2></label><label>Degree<input id=degree2></label><label>GPA / 4<input id=gpa2 type=number max=4 step=.1></label></div>
<div data-automation-id="workExperience-3"><h3>Work Experience 3</h3><label>Company<input id=company3></label></div><label>Years of full-time experience<input id=years type=number step=.5></label><button type=submit>Submit application</button></form><script>window.submitted=0;document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submitted++}</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable');args=parser.parse_args()
    with sync_playwright() as runner:
        browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        page=browser.new_page();page.route('**/*',lambda route:route.fulfill(content_type='text/html',body=FORM))
        def setup(body=FORM,profile=PROFILE):
            page.goto('https://fixture.myworkdayjobs.com/en-US/India/job/test/apply');page.set_content(body)
            for filename in ('rules.js','controls.js','autofill.js'):page.add_script_tag(content=(BASE/'extension'/filename).read_text())
            return page.evaluate('profile=>WranglerApply.preview(profile)',profile)
        def fill(scan):return page.evaluate('request=>WranglerApply.fill(request)',dict(token=scan['token'],ids=[field['id'] for field in scan['fields'] if not field['review_required']],approved=True,known_first=True,manual_trigger=True))
        scan=setup();result=fill(scan)
        for identifier,value in dict(company1='Fulltime Fixture',company2='Internship Fixture',title1='AI Engineer',title2='Research Intern',start1='2025-06',end1='2025-12',month2='jun',year2='2024',school1='Fixture College',school2='Fixture School',degree1='B.Tech',degree2='Class XII',gpa1='8.4',years='0.5').items():
            assert page.locator('#'+identifier).input_value()==value,(identifier,result)
        assert page.locator('#gpa2').input_value()==''
        assert page.locator('#day2').input_value()==''
        assert page.locator('#company3').input_value()==''
        assert page.evaluate('window.submitted')==0
        profile=__import__('copy').deepcopy(PROFILE);profile['records']['employment'][0]['confirmed']=False
        scan=setup(profile=profile);fill(scan)
        assert page.locator('#company1').input_value()==''
        assert page.locator('#company2').input_value()=='Internship Fixture'
        scan=setup(FORM.replace('workExperience-2','workExperience-1').replace('Work Experience 2','Work Experience 1'));fill(scan)
        assert page.locator('#company1').input_value()==page.locator('#company2').input_value()==''
        scan=setup();page.locator('[data-automation-id="workExperience-1"]').evaluate("node=>node.setAttribute('data-automation-id','workExperience-3')");fill(scan)
        assert page.locator('#company1').input_value()==''
        unnumbered=FORM.replace('education-1','educationOne').replace('education-2','educationTwo').replace('Education 1','Education').replace('Education 2','Education')
        scan=setup(unnumbered);fill(scan)
        assert page.locator('#school1').input_value()==page.locator('#school2').input_value()==''
        scan=setup(FORM.replace('id=company1','id=company1 value="Different Employer"'));fill(scan)
        assert page.locator('#company1').input_value()=='Different Employer'
        assert page.locator('#title1').input_value()==page.locator('#start1').input_value()==''
        scan=setup();page.locator('#company1').fill('Changed after preview');fill(scan)
        assert page.locator('#title1').input_value()==page.locator('#start1').input_value()==''
        browser.close()
    print('PASS: distinct work/education records, internship separation, month/year widgets, scale/day precision, unconfirmed/missing/duplicate sections, changed-record guard and no submission')


if __name__=='__main__':main()
