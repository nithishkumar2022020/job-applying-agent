"""Passive-badge exceptions against intercepted frames, never live verification.

Every document is synthetic. No CAPTCHA code, keys, callbacks or tokens are used.
"""
import argparse
import html
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE=Path(__file__).resolve().parent.parent
URL='https://passive-badge.example.invalid/application/fixture'
PROFILE=dict(schema_version=1,fields=dict(first_name='Fixture',email='fixture@example.invalid'))
BADGE='https://www.google.com/recaptcha/enterprise/anchor?size=invisible'
CHALLENGE='https://www.google.com/recaptcha/enterprise/bframe?size=invisible'
FRAME='''<!doctype html><title>Intercepted verification placeholder</title><button>Fixture control</button><input>
<script>for(const type of ['click','input','change','submit','focusin'])document.addEventListener(type,event=>parent.postMessage({fixtureAudit:'interaction',type},'*'));</script>'''
CASES=[]
for host in ('www.google.com','www.recaptcha.net','recaptcha.net'):
    for path in ('api2','enterprise'):
        CASES.append((host+'-'+path,[f'https://{host}/recaptcha/{path}/anchor?size=invisible'],[True],True,''))
for name,source in (
    ('visible-checkbox','https://www.google.com/recaptcha/api2/anchor?size=normal'),
    ('challenge-bframe',CHALLENGE),
    ('hcaptcha','https://newassets.hcaptcha.com/captcha/v1/challenge'),
    ('cloudflare','https://challenges.cloudflare.com/turnstile/v0/challenge'),
    ('spoof-host','https://www.google.com.evil.invalid/recaptcha/enterprise/anchor?size=invisible'),
    ('spoof-recaptcha-host','https://recaptcha.net.evil.invalid/recaptcha/api2/anchor?size=invisible'),
    ('unknown-host','https://unknown.example.invalid/recaptcha/api2/anchor?size=invisible'),
    ('non-https','http://www.google.com/recaptcha/api2/anchor?size=invisible'),
    ('duplicate-invisible','https://www.google.com/recaptcha/api2/anchor?size=invisible&size=invisible'),
    ('duplicate-normal-last','https://www.google.com/recaptcha/api2/anchor?size=invisible&size=normal'),
    ('duplicate-normal-first','https://www.google.com/recaptcha/api2/anchor?size=normal&size=invisible'),
    ('missing-size','https://www.google.com/recaptcha/api2/anchor'),
    ('wrong-size-case','https://www.google.com/recaptcha/api2/anchor?size=Invisible'),
    ('trailing-path','https://www.google.com/recaptcha/api2/anchor/extra?size=invisible'),
    ('alternate-port','https://www.google.com:8443/recaptcha/api2/anchor?size=invisible'),
):
    CASES.append((name,[source],[False],False,''))
CASES.append(('badge-plus-challenge',[BADGE,CHALLENGE],[True,False],False,''))
for index,text in enumerate(('Verify you are human','Verify that you are a human','Complete the CAPTCHA')):
    CASES.append(('human-text-'+str(index),[BADGE],[True],False,text))


def fixture(sources,text):
    frames=''.join('<iframe title="Synthetic verification frame" width="300" height="80" src="'+html.escape(source,quote=True)+'"></iframe>' for source in sources)
    return '''<!doctype html><title>Synthetic application badge fixture</title><form id=application>
<h1>Job application</h1><label>First name<input id=first name=first required></label>
<label>Email<input id=email type=email required></label>
<label>Tell us about yourself<textarea id=answer required></textarea></label>
<label>I certify these answers<input id=consent type=checkbox required></label>
<button type=submit id=submit>Submit application</button>
<textarea name=g-recaptcha-response id=recaptcha-token hidden></textarea>
<input type=hidden name=h-captcha-response id=hcaptcha-token>
<input type=hidden name=cf-turnstile-response id=turnstile-token>
</form><p>'''+html.escape(text)+'''</p>'''+frames+'''
<script>
window.audit={frameInteractions:0,tokenWrites:0,tokenEvents:0,submits:0,submitClicks:0};
window.addEventListener('message',event=>{if(event.data?.fixtureAudit==='interaction')audit.frameInteractions++});
const token=node=>['recaptcha-token','hcaptcha-token','turnstile-token'].includes(node.id);
for(const prototype of [HTMLInputElement.prototype,HTMLTextAreaElement.prototype]){
 const descriptor=Object.getOwnPropertyDescriptor(prototype,'value');
 Object.defineProperty(prototype,'value',{...descriptor,set(value){if(token(this))audit.tokenWrites++;return descriptor.set.call(this,value)}});
}
const observer=new MutationObserver(records=>{audit.tokenWrites+=records.length});
for(const node of document.querySelectorAll('[id$="-token"]'))observer.observe(node,{attributes:true,childList:true,characterData:true,subtree:true});
for(const type of ['input','change'])document.addEventListener(type,event=>{if(token(event.target))audit.tokenEvents++});
document.getElementById('submit').addEventListener('click',()=>audit.submitClicks++);
document.querySelector('form').addEventListener('submit',event=>{event.preventDefault();audit.submits++});
</script>'''


def check(browser,case):
    name,sources,classification,allowed,text=case
    context=browser.new_context(service_workers='block');page=context.new_page();unexpected=[];errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    def route(request):
        url=request.request.url
        if url==URL and request.request.method=='GET':request.fulfill(content_type='text/html',body=fixture(sources,text))
        elif url in sources and request.request.method=='GET' and request.request.resource_type=='document':request.fulfill(content_type='text/html',body=FRAME)
        else:unexpected.append(url);request.abort()
    context.route('**/*',route)
    try:
        page.goto(URL)
        for filename in ('controls.js','rules.js','autofill.js','answer-runtime.js','wizard.js'):
            page.add_script_tag(content=(BASE/'extension'/filename).read_text())
        baseline=page.evaluate('''()=>[...document.querySelectorAll('iframe')].map(frame=>({src:frame.getAttribute('src'),html:frame.outerHTML,visible:frame.getBoundingClientRect().width>1&&frame.getBoundingClientRect().height>1,passive:RoleAtlasControls.passiveVerificationBadge(frame)}))''')
        assert all(item['visible'] for item in baseline),name
        assert [item['passive'] for item in baseline]==classification,name
        scan=page.evaluate('profile=>WranglerApply.preview(profile)',PROFILE)
        if allowed:
            assert scan['status']=='preview',name
            ids=[item['id'] for item in scan['fields'] if not item['review_required'] and item['confidence']>=.9]
            assert len(ids)==2,name
            filled=page.evaluate('request=>WranglerApply.fill(request)',dict(token=scan['token'],ids=ids,approved=True,known_first=True,manual_trigger=True))
            assert len(filled['filled'])==2,name
            answer=page.evaluate('RoleAtlasAnswerRuntime.scan()')
            assert answer['status']=='scanned' and len(answer['fields'])==1,name
            assert answer['fields'][0]['label']=='Tell us about yourself',name
            assert page.evaluate('RoleAtlasWizard.inspect().state')!='manual',name
            draft=dict(url=URL,answers=[dict(field=answer['fields'][0],state='approved',review_required=False,answer='Synthetic reviewed answer.')])
            result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=answer['token'],draft=draft,approved=True))
            assert len(result['filled'])==1,name
            assert page.locator('#answer').input_value()=='Synthetic reviewed answer.',name
        else:
            assert scan['status']=='handoff' and not scan['fields'],name
            assert page.evaluate('RoleAtlasAnswerRuntime.scan()')['status']=='manual',name
            assert page.evaluate('RoleAtlasWizard.inspect().state')=='manual',name
            wizard=page.evaluate('profile=>RoleAtlasWizard.run({profile,approved:true,prepare_only:true,max_steps:1})',PROFILE)
            assert wizard['state']=='manual' and wizard['filled']==0,name
            assert page.locator('#first').input_value()==page.locator('#email').input_value()==page.locator('#answer').input_value()=='',name
        after=page.evaluate('''()=>({audit,frames:[...document.querySelectorAll('iframe')].map(frame=>frame.outerHTML),tokens:[...document.querySelectorAll('[id$="-token"]')].map(node=>node.value),consent:document.getElementById('consent').checked})''')
        assert not any(after['audit'].values()),(name,after['audit'])
        assert not after['consent'] and after['tokens']==['','',''],name
        assert after['frames']==[item['html'] for item in baseline],name
        assert not unexpected and not errors,(name,unexpected,errors)
    finally:context.close()


def main():
    parser=argparse.ArgumentParser()
    local=Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    parser.add_argument('--executable',default=str(local) if local.is_file() else None)
    args=parser.parse_args();failures=[]
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(headless=True,**({'executable_path':args.executable} if args.executable else {}))
        try:
            for case in CASES:
                try:check(browser,case)
                except Exception as error:failures.append(case[0]);print('FAIL '+case[0]+': '+str(error),flush=True)
        finally:browser.close()
    if failures:raise AssertionError('Failed passive-badge cases: '+', '.join(failures))
    print('PASS: '+str(len(CASES))+' synthetic cases; passive badges permit saved facts/reviewed text; active verification blocks all three runtimes; no frame interactions/token writes/consent/submission/live traffic')


if __name__=='__main__':main()
