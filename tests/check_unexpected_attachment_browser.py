"""Stop on documents restored by synthetic employer UI; no live traffic or files."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE=Path(__file__).resolve().parent.parent
URL='https://restored-document.example.invalid/application'
PROFILE=dict(schema_version=1,fields=dict(first_name='Fixture',email='fixture@example.invalid'))
FORM='''<title>Synthetic application</title><form id=application>
<label>First name<input id=first required></label><label>Email<input id=email required type=email></label>
<label>Tell us about yourself<textarea id=answer></textarea></label>
<label>Describe your skills<textarea id=skills></textarea></label>
<input type=file id=resume hidden><div id=documents></div>
<button type=button id=next>Next</button><button type=submit>Submit application</button></form>
<script>
window.audit={next:0,submit:0,remove:0};
document.querySelector('form').onsubmit=event=>{event.preventDefault();audit.submit++};
document.getElementById('next').onclick=()=>audit.next++;
window.restore=(kind)=>{
 if(kind==='native'){
  const transfer=new DataTransfer();transfer.items.add(new File(['synthetic bytes'],'private-fixture-document.pdf',{type:'application/pdf',lastModified:123}));
  document.getElementById('resume').files=transfer.files;
 }else{
  const button=document.createElement('button');button.type='button';button.textContent=kind==='generic'?'Remove employment':kind==='delete'?'Delete file':'Remove file';
  button.onclick=()=>audit.remove++;document.getElementById('documents').append(button);
 }
};
</script>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable',required=True);args=parser.parse_args()
    with sync_playwright() as runner:
        browser=runner.chromium.launch(headless=True,executable_path=args.executable)
        context=browser.new_context(service_workers='block');page=context.new_page();unexpected=[]
        def route(request):
            if request.request.url==URL:request.fulfill(content_type='text/html',body=FORM)
            else:unexpected.append(request.request.url);request.abort()
        page.route('**/*',route)
        def load():
            page.goto(URL)
            for filename in ('rules.js','controls.js','autofill.js','answer-runtime.js','wizard.js'):
                page.add_script_tag(content=(BASE/'extension'/filename).read_text())
        def fill():
            scan=page.evaluate('profile=>WranglerApply.preview(profile)',PROFILE)
            return page.evaluate('request=>WranglerApply.fill(request)',dict(token=scan['token'],ids=[field['id'] for field in scan['fields']],approved=True,known_first=True,manual_trigger=True))
        cases=0
        for kind in ('none','native','button','delete','generic','delayed'):
            load()
            if kind!='none':page.evaluate('kind=>document.getElementById("first").oninput=()=>kind==="delayed"?setTimeout(()=>restore("button"),80):restore(kind)',kind)
            result=fill();cases+=1
            changed=kind in ('native','button','delete','delayed')
            assert bool(result.get('unexpected_attachment'))==changed,(kind,result)
            assert result['status']==('handoff' if changed else 'review_required'),(kind,result)
            if kind in ('native','button','delete'):assert page.locator('#email').input_value()==''
            assert 'private-fixture-document.pdf' not in json.dumps(result)
            assert page.evaluate('audit')==dict(next=0,submit=0,remove=0)
        for kind in ('native','button','delete'):
            load();page.evaluate('kind=>restore(kind)',kind)
            result=fill();cases+=1
            assert len(result['filled'])==2 and not result.get('unexpected_attachment'),result
            assert page.evaluate('audit')==dict(next=0,submit=0,remove=0)
        load();page.evaluate('document.getElementById("answer").oninput=()=>restore("native")')
        scan=page.evaluate('RoleAtlasAnswerRuntime.scan()')
        assert len(scan['fields'])==2,scan
        draft=dict(url=URL,answers=[dict(field=field,state='approved',review_required=False,answer='Synthetic approved answer.') for field in scan['fields']])
        result=page.evaluate('request=>RoleAtlasAnswerRuntime.fill(request)',dict(token=scan['token'],draft=draft,approved=True));cases+=1
        assert result['status']=='manual' and result['unexpected_attachment'],result
        assert page.locator('#skills').input_value()==''
        assert page.locator('#resume').evaluate('node=>node.files.length')==1
        assert page.evaluate('audit')==dict(next=0,submit=0,remove=0)
        load();page.evaluate('document.getElementById("first").oninput=()=>restore("button")')
        result=page.evaluate('profile=>RoleAtlasWizard.run({profile,approved:true,max_steps:2})',PROFILE);cases+=1
        assert result['state']=='paused' and 'attachment' in result['message'].lower(),result
        assert page.locator('#email').input_value()==''
        assert page.evaluate('audit')==dict(next=0,submit=0,remove=0)
        assert not unexpected,unexpected
        context.close();browser.close()
    print(f'PASS: {cases} restored-attachment cases; known/reviewed answers and wizard stop, preexisting files preserved, no document removal, submission or external traffic')


if __name__=='__main__':main()
