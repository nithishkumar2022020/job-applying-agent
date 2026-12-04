"""Native synthetic settling regressions; no API, private profile or employer traffic.

Visibility loss is emulated through document.visibilityState, not OS tab focus.
Observer accounting covers wizard-created observers, excluding Playwright's own.
Run with --case NAME for a single independent regression.
"""
import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE=Path(__file__).resolve().parent.parent
URL='https://employer.example.invalid/application/settling-fixture'
PROFILE=dict(schema_version=1,fields=dict(first_name='Fixture',email='fixture@example.invalid'))
CASES=('required-busy','required-no-busy','late-email','late-existing-email','regenerating',
       'busy-clears','initial-busy-clears','persistent-busy','ancestor-busy','mutations',
       'outside-animation','stop','hidden','url-change','checkpoint-busy',
       'checkpoint-required','checkpoint-structure','checkpoint-value','final-busy','failed-widget-no-retry')
HTML='''<!doctype html><title>Synthetic application settling</title>
<div id=ticker>Outside animation</div><ol><li aria-current=step>Contact</li><li>Review</li></ol>
<main id=wrapper><form id=contact><h1>Contact</h1><label>First name<input id=first name=first required></label><button type=button id=next>Next</button></form></main>
<section id=review hidden><h1>Review application</h1><label>I certify my answers<input type=checkbox id=consent required></label><button type=button id=submit>Submit application</button></section>
<script>
window.mode=__MODE__;window.events=[];window.nextClicks=0;window.checkpoints=0;window.submissions=0;window.mutations=0;window.conditionalCount=0;window.activeObservers=0;window.optionClicks=0;window.syntheticHidden=false;
Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>syntheticHidden?'hidden':'visible'});
const observed=new WeakSet(),originalObserve=MutationObserver.prototype.observe,originalDisconnect=MutationObserver.prototype.disconnect;
MutationObserver.prototype.observe=function(...args){const result=originalObserve.apply(this,args);if(!observed.has(this)&&new Error().stack.includes('roleatlas-settling-wizard.js')){observed.add(this);activeObservers++}return result};
MutationObserver.prototype.disconnect=function(){if(observed.delete(this))activeObservers--;return originalDisconnect.call(this)};
const form=document.getElementById('contact'),wrapper=document.getElementById('wrapper'),first=document.getElementById('first'),next=document.getElementById('next');
const record=(type,extra={})=>events.push({type,at:performance.now(),...extra});
const setBusy=(node=form)=>{node.setAttribute('aria-busy','true');record('busy')};
const clearBusy=(node=form)=>{node.removeAttribute('aria-busy');record('clear')};
function addRequired(known=false,existing=false){
 const label=document.createElement('label');label.textContent=known?'Email':'Employer follow-up';
 const input=document.createElement('input');input.id='conditional-'+(++conditionalCount);input.required=true;
 if(known){input.type='email';if(existing)input.value='already-entered@example.invalid'}
 if(mode==='regenerating')input.addEventListener('input',()=>setTimeout(()=>addRequired(true),120),{once:true});
 label.append(input);form.insertBefore(label,next);record('required',{id:input.id,known,existing});
}
window.chrome={runtime:{sendMessage:async message=>{
 if(message.type!=='roleatlas-wizard-checkpoint')throw new Error('Unexpected message '+message.type);
 checkpoints++;record('checkpoint',{busy:form.getAttribute('aria-busy')});
 if(mode==='checkpoint-busy')setBusy();
 if(mode==='checkpoint-required')addRequired();
 if(mode==='checkpoint-structure'){const input=document.createElement('input');input.id='checkpoint-added';form.append(input);record('structural-change')}
 if(mode==='checkpoint-value'){first.value='Different valid fixture';record('silent-value-change')}
 return {accepted:true};
}}};
first.addEventListener('input',()=>{
 record('first-input');
 if(mode==='required-busy'){setBusy();setTimeout(()=>{addRequired();clearBusy()},120)}
 if(mode==='required-no-busy')setTimeout(()=>addRequired(),120);
 if(mode==='late-email'||mode==='regenerating')setTimeout(()=>addRequired(true),120);
 if(mode==='late-existing-email')setTimeout(()=>addRequired(true,true),120);
 if(mode==='busy-clears'){setBusy();setTimeout(()=>clearBusy(),120)}
 if(mode==='persistent-busy')setBusy();
 if(mode==='ancestor-busy')setBusy(wrapper);
 if(mode==='mutations')window.animation=setInterval(()=>{form.setAttribute('aria-invalid',String(++mutations%2===0));first.toggleAttribute('required')},60);
 if(mode==='stop')setTimeout(()=>{record('stop');RoleAtlasWizard.cancel()},80);
 if(mode==='hidden')setTimeout(()=>{record('hidden');syntheticHidden=true;document.dispatchEvent(new Event('visibilitychange'))},80);
 if(mode==='url-change')setTimeout(()=>{record('url-change');history.replaceState({},'', '/application/changed')},80);
},{once:true});
next.onclick=()=>{nextClicks++;record('NEXT',{busy:form.getAttribute('aria-busy'),valid:form.checkValidity()});form.hidden=true;document.getElementById('review').hidden=false};
document.getElementById('submit').onclick=()=>submissions++;
document.addEventListener('submit',event=>{event.preventDefault();submissions++});
window.startScenario=()=>{
 if(mode==='failed-widget-no-retry'){
  const button=document.createElement('button');button.type='button';button.id='country';button.textContent='Select country';button.setAttribute('aria-label','Country');button.setAttribute('aria-haspopup','listbox');button.setAttribute('aria-controls','country-options');button.setAttribute('aria-expanded','false');form.insertBefore(button,next);
  button.onclick=()=>{if(document.getElementById('country-options'))return;const list=document.createElement('div');list.id='country-options';list.setAttribute('role','listbox');const option=document.createElement('div');option.setAttribute('role','option');option.textContent='India';option.onclick=()=>{optionClicks++;record('option-click');if(optionClicks===1)setTimeout(()=>addRequired(true),120)};list.append(option);form.append(list);button.setAttribute('aria-expanded','true')};
 }
 if(mode==='outside-animation')window.animation=setInterval(()=>{document.getElementById('ticker').textContent=String(++mutations)},40);
 if(mode==='initial-busy-clears'){setBusy();setTimeout(()=>clearBusy(),120)}
 if(mode==='final-busy'){
  next.textContent='Submit application';next.onclick=()=>submissions++;setBusy();
  setTimeout(()=>{window.busyInspection=RoleAtlasWizard.inspect()},120);
  setTimeout(()=>clearBusy(),500);
 }
};
</script>'''


def check(browser,case):
    page=browser.new_page();traffic=[];errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    def route(request):
        traffic.append((request.request.method,request.request.url))
        if request.request.url==URL and request.request.method=='GET':
            request.fulfill(content_type='text/html',body=HTML.replace('__MODE__',json.dumps(case)))
        else:request.abort()
    page.route('**/*',route)
    try:
        page.goto(URL)
        for filename in ('rules.js','controls.js','autofill.js','wizard.js'):
            page.add_script_tag(content=(BASE/'extension'/filename).read_text()+'\n//# sourceURL=roleatlas-settling-'+filename)
        result=page.evaluate('''async profile=>{
          startScenario();window.started=performance.now();
          const result=await RoleAtlasWizard.run({profile,approved:true,max_steps:1,single_step:true,checkpoint_id:'synthetic-checkpoint',allow_profile_choices:mode==='failed-widget-no-retry'});
          window.elapsed=performance.now()-started;window.busyAtReturn=contact.getAttribute('aria-busy');return result;
        }''',dict(PROFILE,fields=dict(PROFILE['fields'],country='India')))
        if case in ('required-busy','required-no-busy','stop','hidden','url-change'):
            page.wait_for_timeout(150)
        state=page.evaluate('''()=>({events,nextClicks,checkpoints,submissions,elapsed,mutations,conditionalCount,activeObservers,optionClicks,busyAtReturn,busyInspection:window.busyInspection,
          values:[...document.querySelectorAll('[id^=conditional-]')].map(input=>({value:input.value,missing:input.validity.valueMissing})),consent:document.getElementById('consent').checked})''')
        diagnostic=json.dumps(dict(case=case,result=result,**state))
        assert not errors,(errors,diagnostic)
        assert traffic==[('GET',URL)],traffic
        assert state['submissions']==0 and not state['consent'],diagnostic
        assert state['activeObservers']==0,diagnostic
        if case in ('busy-clears','initial-busy-clears','outside-animation','late-email','late-existing-email'):
            assert result['state']=='step_advanced' and state['nextClicks']==state['checkpoints']==1,diagnostic
            assert state['elapsed']>=380 and state['elapsed']<3500,diagnostic
            clicked=next(event for event in state['events'] if event['type']=='NEXT')
            assert not clicked['busy'] and clicked['valid'],diagnostic
            if case=='late-email':assert state['values']==[dict(value=PROFILE['fields']['email'],missing=False)],diagnostic
            if case=='late-existing-email':assert state['values']==[dict(value='already-entered@example.invalid',missing=False)],diagnostic
            if case=='outside-animation':assert state['mutations']>=3,diagnostic
            if case=='initial-busy-clears':
                cleared=next(event['at'] for event in state['events'] if event['type']=='clear')
                filled=next(event['at'] for event in state['events'] if event['type']=='first-input')
                assert filled>=cleared,diagnostic
        elif case=='final-busy':
            assert state['busyInspection'].get('processing') is True,diagnostic
            assert state['busyInspection']['state']!='final_review',diagnostic
            assert result['state']=='final_review' and not state['busyAtReturn'],diagnostic
            assert state['nextClicks']==state['checkpoints']==0,diagnostic
        else:
            assert state['nextClicks']==0 and result['steps']==0,diagnostic
            assert result['state'] in ('needs_input','paused','manual'),diagnostic
            if case.startswith('checkpoint-'):assert state['checkpoints']==1,diagnostic
            else:assert state['checkpoints']==0,diagnostic
            if case in ('required-busy','required-no-busy'):
                assert state['conditionalCount']==1 and state['values'][0]['missing'],diagnostic
                assert any('Employer follow-up' in label for label in result.get('missing',[])),diagnostic
            if case in ('persistent-busy','ancestor-busy','mutations'):
                assert 2400<=state['elapsed']<3500,diagnostic
            if case=='regenerating':
                assert 2<=state['conditionalCount']<=5,diagnostic
                assert state['elapsed']<4000,diagnostic
            if case=='failed-widget-no-retry':
                assert state['optionClicks']==1,diagnostic
                assert state['values']==[dict(value=PROFILE['fields']['email'],missing=False)],diagnostic
        if case=='stop':
            retry=page.evaluate('''async profile=>{window.mode='clean';first.value='';return RoleAtlasWizard.run({profile,approved:true,max_steps:1,single_step:true,checkpoint_id:'retry'})}''',PROFILE)
            assert retry['state']=='step_advanced',retry
            assert page.evaluate('activeObservers')==0
        return dict(case=case,state=result['state'],milliseconds=round(state['elapsed']),next=state['nextClicks'],checkpoints=state['checkpoints'])
    finally:page.close()


def main():
    parser=argparse.ArgumentParser()
    local_chrome=Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    parser.add_argument('--executable',default=str(local_chrome) if local_chrome.is_file() else None)
    parser.add_argument('--case',action='append',choices=CASES)
    args=parser.parse_args();failures=[];started=time.monotonic()
    with sync_playwright() as runner:
        browser=runner.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        try:
            for case in args.case or CASES:
                try:print('PASS '+json.dumps(check(browser,case)),flush=True)
                except Exception as error:
                    failures.append(case);print('FAIL '+case+': '+str(error),flush=True)
        finally:browser.close()
    if failures:raise AssertionError('Failed settling regressions: '+', '.join(failures))
    print('PASS: '+str(len(args.case or CASES))+' synthetic settling cases; observer cleanup; no consent/submit/API/provider traffic; '+str(round(time.monotonic()-started,1))+'s')


if __name__=='__main__':main()
