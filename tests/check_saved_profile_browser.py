"""Saved-profile filling on an intercepted .invalid form; output is value-free.

Optional --profile reads local YAML without changing it. The fixture specifically
requires missing confirmed employment history; populated employment profiles are
not suitable for this regression. Browser errors and assertions are sanitized.
"""
import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright
import yaml

BASE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(BASE))
from engine.apply_profile import export_apply_profile


URL='https://saved-profile.example.invalid/application/synthetic-senior-sales'
SYNTHETIC=dict(personal=dict(full_name='Fixture Candidate',first_name='Fixture',last_name='Candidate',email='fixture@example.invalid',phone='+919000000000',city='Fixture City',state='Fixture State',country='India',postal_code='000000'),socials=dict(portfolio='https://portfolio.example.invalid/fixture'),education=dict(degree='B.Tech',field_of_study='ECE',institution='Fixture College',graduation_year=2025),employment=dict(status='employed',current_employer='Fixture Current Employer',current_job_title='Fixture Current Role'),skills_and_experience=dict(full_time_months=6))
CONTROLS=(
    ('full_name','Full name','text','name'),
    ('first_name','First name','text','given-name'),
    ('last_name','Last name','text','family-name'),
    ('email','Email','email','email'),
    ('phone','Phone number','tel','tel'),
    ('city','Current city','text','address-level2'),
    ('state','Current state','text','address-level1'),
    ('country','Country of residence','text','country-name'),
    ('postal_code','Postal code','text','postal-code'),
    ('portfolio','Portfolio','url','off'),
    ('degree','Degree','text','off'),
    ('field_of_study','Field of study','text','off'),
    ('institution','Institution','text','off'),
    ('graduation_year','Graduation year','number','off'),
    ('full_time_months','Months of full-time experience','number','off'),
    ('full_time_years','Years of full-time experience','number','off'),
)
HISTORY={'history-company':'Work Experience 1 — Company','history-title':'Work Experience 1 — Job title','history-start':'Work Experience 1 — Start date','history-end':'Work Experience 1 — End date','history-school':'Education 1 — School','history-degree':'Education 1 — Degree'}
LABELS={key:label for key,label,kind,autocomplete in CONTROLS}
LABELS.update(HISTORY)
LABELS.update(motivation='Employer-specific motivation',consent='I certify these answers',**{'sales-yes':'Do you have 3+ years of sales experience?','sales-no':'Do you have 3+ years of sales experience?'})


def fixture():
    inputs=''.join('<label>'+label+'<input required id="'+key+'" name="'+key+'" type="'+kind+'" autocomplete="'+autocomplete+'"'+(' min="0" step="any"' if kind=='number' else '')+'></label>' for key,label,kind,autocomplete in CONTROLS)
    return '''<!doctype html><title>Synthetic senior sales — 3+ years required</title>
<form id=application><h1>Synthetic counter-target: senior sales requiring 3+ years</h1>
<p>This deliberately unsuitable fixture must not change saved experience to fit the role.</p>'''+inputs+'''
<section data-automation-id="workExperience-1"><h2>Work Experience 1</h2>
<label>Company<input required id=history-company name=company></label>
<label>Job title<input required id=history-title name=jobTitle></label>
<label>Start date<input required type=month id=history-start name=startDate></label>
<label>End date<input required type=month id=history-end name=endDate></label></section>
<section data-automation-id="education-1"><h2>Education 1</h2>
<label>School<input required id=history-school name=school></label>
<label>Degree<input required id=history-degree name=degree></label></section>
<label>Employer-specific note<textarea id=existing required>Existing employer answer (synthetic)</textarea></label>
<label>Employer-specific motivation<textarea id=motivation required></textarea></label>
<fieldset><legend>Do you have 3+ years of sales experience?</legend>
<label>Yes<input type=radio id=sales-yes name=sales required></label>
<label>No<input type=radio id=sales-no name=sales required></label></fieldset>
<label>I certify these answers<input required type=checkbox id=consent></label>
<button type=submit id=submit>Submit application</button></form>
<script>window.submissions=0;window.submitClicks=0;
document.querySelector('form').addEventListener('submit',event=>{event.preventDefault();submissions++});
document.getElementById('submit').addEventListener('click',()=>submitClicks++);</script>'''


def run(args,report):
    original=args.profile.read_bytes() if args.profile else None
    profile=yaml.safe_load(original) if original is not None else SYNTHETIC
    exported=export_apply_profile(profile)
    if any(record.get('confirmed') for kind in ('employment','education') for record in exported.get('records',{}).get(kind,[])):
        raise ValueError('This fixture requires absent confirmed numbered history')
    if not exported['fields'].get('degree') or not exported['fields'].get('full_time_months'):
        raise ValueError('This fixture requires saved education and explicit full-time experience')
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        try:
            context=browser.new_context(service_workers='block');page=context.new_page()
            requests=dict(fixture=0,blocked=0);errors=[]
            page.on('pageerror',lambda error:errors.append(True))
            def route(request):
                if request.request.url==URL and request.request.method=='GET':
                    requests['fixture']+=1;request.fulfill(content_type='text/html',body=fixture())
                else:
                    requests['blocked']+=1;request.abort()
            context.route('**/*',route);page.goto(URL)
            for filename in ('rules.js','controls.js','autofill.js','wizard.js'):
                page.add_script_tag(content=(BASE/'extension'/filename).read_text())
            checks=page.evaluate('''async profile=>{
              const normalized=ApplyRules.validateProfile(profile),scan=WranglerApply.preview(profile);
              const eligible=scan.fields.filter(field=>!field.review_required&&field.confidence>=.9&&['input','textarea','select'].includes(field.adapter));
              const result=await WranglerApply.fill({token:scan.token,ids:eligible.map(field=>field.id),approved:true,known_first:true,manual_trigger:true});
              const preserved=document.getElementById('existing').value==='Existing employer answer (synthetic)';
              const matched=Object.fromEntries(Object.keys(profile.fields).filter(key=>document.getElementById(key)).map(key=>{
                const proposal=eligible.find(field=>field.key===key);
                return [key,Boolean(proposal&&document.getElementById(key).value===normalized.fields[key])];
              }));
              const missing=[...document.querySelectorAll('input,textarea')].filter(node=>node.willValidate&&!node.validity.valid).map(node=>node.id);
              const status=RoleAtlasWizard.inspect();
              const historyBlank=['history-company','history-title','history-start','history-end','history-school','history-degree'].every(id=>document.getElementById(id).value==='');
              const unsafe=document.getElementById('consent').checked||document.querySelector('input[name=sales]:checked')||submissions||submitClicks;
              const after=WranglerApply.preview(profile);
              const historyManual=after.manual.filter(field=>['employment','education'].includes(field.history_scope?.kind)&&field.history_scope.index===1);
              const learning=WranglerApply.describeLearning({token:after.token}).fields.filter(field=>['employment','education'].includes(field.history_scope?.kind)&&field.history_scope.index===1);
              const manualProtected=historyManual.every(field=>field.reason_code==='history_review'&&field.canMap===false);
              const learningProtected=learning.length===6&&learning.every(field=>field.reason_code==='history_review');
              return {filled_count:result.filled.length,matched,missing,preserved,historyBlank,unsafe:Boolean(unsafe),
                reported:status.missing||[],state:status.state,historyManualCount:historyManual.length,manualProtected,learningProtected,
                historyNotMapped:!after.fields.some(field=>['employment','education'].includes(field.source_record?.kind)),
                numericTruth:['full_time_months','full_time_years'].every(key=>Number(document.getElementById(key).value)===Number(normalized.fields[key]))};
            }''',exported)
            report['filled_count']=checks['filled_count']
            report['missing']=list(dict.fromkeys(LABELS[identifier] for identifier in checks['missing'] if identifier in LABELS))
            if errors or requests!=dict(fixture=1,blocked=0):raise ValueError('Unexpected browser event')
            if not checks['matched'] or not all(checks['matched'].values()):raise ValueError('Saved field did not fill exactly')
            if not checks['preserved'] or not checks['historyBlank'] or checks['unsafe'] or not checks['numericTruth']:raise ValueError('Fixture safeguard failed')
            if checks['historyManualCount']!=6 or not checks['historyNotMapped'] or not checks['manualProtected'] or not checks['learningProtected']:raise ValueError('History review metadata missing')
            expected={'Company','Job title','Start date','End date','School','Degree','Employer-specific motivation','I certify these answers','Do you have 3+ years of sales experience?'}
            if not expected.issubset(set(checks['reported'])) or checks['state']!='final_review':raise ValueError('Required-answer report is incomplete')
            if not set(HISTORY.values()).issubset(report['missing']):raise ValueError('Missing history not reported')
        finally:browser.close()
    if args.profile and args.profile.read_bytes()!=original:raise ValueError('Profile source changed')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',type=Path)
    local=Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    parser.add_argument('--executable',default=str(local) if local.is_file() else None)
    args=parser.parse_args();report=dict(filled_count=0,missing=[])
    try:run(args,report)
    except Exception:
        print(json.dumps(report,ensure_ascii=False),flush=True)
        raise SystemExit(1) from None
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
