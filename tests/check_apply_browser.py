"""Optional isolated browser regression: no live employer requests or applications."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright


BASE = Path(__file__).resolve().parent.parent
PROFILE = {'schema_version': 1, 'fields': {'first_name': 'Fixture', 'email': 'fixture@example.invalid',
                                         'full_time_years': '0.5', 'notice_days': '0'}}
FORM = '''<!doctype html><title>Fixture employer application</title><form>
<label>First Name<input name="first_name"></label>
<label>Email<input name="email" type="email"></label>
<label>Years of full-time experience<input name="experience" type="number" step="0.5"></label>
<label>Notice period (days)<input name="notice" type="number"></label>
<label>Manager email<input name="manager" type="email"></label>
<label>Expected salary<input name="salary"></label>
<label>Why join us?<textarea name="essay"></textarea></label>
<label>Agree to terms<input name="consent" type="checkbox"></label>
<input name="resume" type="file"><button type="submit">Submit application</button></form>
<script>window.submissions=0;window.clicks=0;document.querySelector('form').addEventListener('submit',event=>{event.preventDefault();window.submissions++;});document.querySelector('button').onclick=()=>window.clicks++;</script>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--executable')
    args = parser.parse_args()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        page = browser.new_page()
        page.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html', body=FORM))

        def preview(body=FORM):
            page.goto('https://jobs.lever.co/fixture/job')
            if body != FORM:
                page.set_content(body)
            for filename in ('rules.js', 'controls.js', 'autofill.js'):
                page.add_script_tag(content=(BASE / 'extension' / filename).read_text())
            return page.evaluate('profile => WranglerApply.preview(profile)', PROFILE)

        def fill(plan, approved=True):
            return page.evaluate('request => WranglerApply.fill(request)', {'token': plan.get('token'), 'ids': [field['id'] for field in plan['fields']], 'approved': approved})

        plan = preview()
        assert len(plan['fields']) == 4
        assert len(plan['manual']) == 5
        assert fill(plan, False)['status'] == 'handoff'
        assert page.locator('[name=first_name]').input_value() == ''
        result = fill(plan)
        assert result['status'] == 'review_required', result
        assert len(result['filled']) == 4, result
        assert page.locator('[name=experience]').input_value() == '0.5'
        assert page.locator('[name=notice]').input_value() == '0'
        for name in ('manager', 'salary', 'essay'):
            assert page.locator(f'[name={name}]').input_value() == ''
        assert not page.locator('[name=consent]').is_checked()
        assert page.evaluate('window.submissions + window.clicks') == 0
        assert fill(plan)['status'] == 'handoff'

        plan = preview(FORM.replace('step="0.5"', 'step="1"'))
        assert not any(field['key'] == 'full_time_years' for field in plan['fields'])
        plan = preview()
        page.locator('[name=first_name]').fill('Existing')
        result = fill(plan)
        assert page.locator('[name=first_name]').input_value() == 'Existing'
        assert result['skipped']

        for body in ('<p>Verify you are human</p>', '<input type="password">', '<p>Too many requests</p>'):
            assert preview(body)['status'] == 'handoff'

        plan = preview()
        page.evaluate('history.pushState({}, "", "/fixture/different-job")')
        assert fill(plan)['status'] == 'handoff'

        plan = preview()
        request = {'token': plan['token'], 'ids': [field['id'] for field in plan['fields']], 'approved': True}
        page.evaluate('request => {window.filling = WranglerApply.fill(request); return true;}', request)
        page.wait_for_timeout(100)
        page.evaluate('WranglerApply.cancel()')
        assert page.evaluate('window.filling')['status'] == 'handoff'
        assert page.evaluate('window.submissions + window.clicks') == 0

        generic = '''<!doctype html><title>Independent employer application</title><form><section><h2>Personal details</h2>
        <label>Name<input id="candidate" autocomplete="name"></label>
        <label>E-mail address<input type="email" id="emailAddress"></label>
        <span id="city-label">City of residence</span><input id="city" aria-labelledby="city-label">
        <label>Country of residence<select id="country"><option value="" disabled selected>Select country</option><option value="IN">India</option><option value="US">United States</option></select></label>
        <label>Highest qualification<select id="degree"><option value="" selected>Select degree</option><option value="bt">B.Tech</option><option value="ms">M.Sc</option></select></label>
        <label>Residential address<textarea id="address"></textarea></label>
        <label>Full-time experience (months)<input id="months" type="number" step="1"></label>
        <label>Notice period<select id="notice"><option value="">Choose notice</option><option value="immediate">Immediate</option><option value="thirty">30 days</option></select></label>
        <label>Mobile number<input id="mobile" type="tel" maxlength="10"></label>
        <label>Application display text<input id="unclear"></label>
        <label>City<input id="custom-city" role="combobox" aria-controls="city-options"></label><div role="listbox" id="city-options"></div>
        <label>First name<input id="conflict" autocomplete="family-name"></label>
        <fieldset><legend>Reference contact</legend><label>First name<input id="ref-first"></label><label>Email<input id="ref-email" type="email"></label></fieldset>
        <label>Years of Python experience<input id="python" name="full_time_years"></label>
        <label>Expected salary<input id="salary"></label><label>Consent<input id="consent" type="checkbox"></label>
        </section><button type="submit">Submit application</button></form><script>
        window.submissions=0;window.clicks=0;window.changes=0;
        document.querySelector('form').onsubmit=event=>{event.preventDefault();window.submissions++;};
        document.querySelector('button').onclick=()=>window.clicks++;
        document.querySelector('form').addEventListener('change',()=>window.changes++);
        document.getElementById('custom-city').oninput=event=>{
          const box=document.getElementById('city-options');box.replaceChildren();
          if(event.target.value==='Noida'){const option=document.createElement('div');option.setAttribute('role','option');option.textContent='Noida';option.onclick=()=>option.setAttribute('aria-selected','true');box.append(option);}
        };</script>'''
        page.goto('https://careers.example.invalid/apply')
        page.set_content(generic)
        for filename in ('rules.js', 'controls.js', 'autofill.js'):
            page.add_script_tag(content=(BASE / 'extension' / filename).read_text())
        expanded = {'schema_version': 1, 'fields': {'full_name': 'Fixture Candidate', 'first_name': 'Fixture', 'last_name': 'Candidate',
                    'email': 'fixture@example.invalid', 'city': 'Noida', 'country': 'India', 'degree': 'Bachelor of Technology',
                    'address_line1': 'Fixture address', 'full_time_years': '0.5', 'notice_days': '0',
                    'phone': '+91 9000000001', 'phone_country_code': '+91'}}
        plan = page.evaluate('profile=>WranglerApply.preview(profile)', expanded)
        keys = {field['key'] for field in plan['fields']}
        assert {'full_name', 'email', 'city', 'country', 'degree', 'address_line1', 'full_time_months', 'notice_days', 'phone'} <= keys, plan
        assert any(field['review_required'] for field in plan['fields'] if field['key'] == 'phone')
        assert any(field['review_required'] for field in plan['fields'] if field['adapter'] == 'combobox')
        assert not any(page.locator('#'+identifier).input_value() for identifier in ['candidate', 'emailAddress', 'months', 'address'])
        unclear = next(field for field in plan['manual'] if field['label'] == 'Application display text')
        descriptors = page.evaluate('token=>WranglerApply.describeUnresolved({token})', plan['token'])
        assert descriptors['status'] == 'unresolved'
        assert unclear['id'] in [field['id'] for field in descriptors['fields']]
        for field in descriptors['fields']:
            assert set(field) == {'id', 'label', 'context', 'name', 'autocomplete', 'type', 'placeholder'}
        assert 'Fixture Candidate' not in str(descriptors)
        assert 'careers.example.invalid' not in str(descriptors)
        assert page.evaluate('WranglerApply.describeUnresolved({token:"stale"}).fields') == []
        page.locator('#unclear').fill('Existing private answer')
        assert unclear['id'] not in page.evaluate('token=>WranglerApply.describeUnresolved({token}).fields.map(field=>field.id)', plan['token'])
        page.locator('#unclear').fill('')
        page.locator('#unclear').evaluate('element=>element.placeholder="Changed"')
        assert unclear['id'] not in page.evaluate('token=>WranglerApply.describeUnresolved({token}).fields.map(field=>field.id)', plan['token'])
        page.locator('#unclear').evaluate('element=>element.removeAttribute("placeholder")')
        page.locator('#unclear').evaluate('element=>element.disabled=true')
        assert unclear['id'] not in page.evaluate('token=>WranglerApply.describeUnresolved({token}).fields.map(field=>field.id)', plan['token'])
        page.locator('#unclear').evaluate('element=>element.disabled=false')
        reference = next(field for field in plan['manual'] if field['label'] == 'Email')
        old_token = plan['token']
        plan = page.evaluate('request=>WranglerApply.resolve(request)', {'token': old_token, 'mappings': [{'id': unclear['id'], 'key': 'full_name'}, {'id': reference['id'], 'key': 'email'}]})
        assert plan['token'] != old_token
        assert next(field for field in plan['manual'] if field['id'] == reference['id'])['canMap'] is False
        assert page.evaluate('request=>WranglerApply.fill(request)', {'token': old_token, 'approved': True, 'ids': []})['status'] == 'handoff'
        result = fill(plan)
        assert result['status'] == 'review_required', result
        for identifier, value in [('candidate', 'Fixture Candidate'), ('emailAddress', 'fixture@example.invalid'), ('country', 'IN'), ('degree', 'bt'), ('months', '6'), ('notice', 'immediate'), ('mobile', '9000000001'), ('unclear', 'Fixture Candidate'), ('address', 'Fixture address')]:
            assert page.locator('#'+identifier).input_value() == value, (identifier, result)
        assert page.locator('#city-options [role=option]').get_attribute('aria-selected') == 'true'
        assert page.evaluate('window.changes') > 0
        assert page.evaluate('window.submissions + window.clicks') == 0
        for identifier in ['ref-first', 'ref-email', 'python', 'salary', 'conflict']:
            assert page.locator('#'+identifier).input_value() == ''
        assert not page.locator('#consent').is_checked()
        page.locator('#country').evaluate("element=>element.value=''")
        plan = page.evaluate('profile=>WranglerApply.preview(profile)', expanded)
        page.locator('#country').evaluate("element=>{const option=document.createElement('option');option.textContent='New choice';option.value='changed';element.append(option)}")
        result = fill(plan)
        assert page.locator('#country').input_value() == ''
        assert any('Country of residence' in skipped for skipped in result['skipped'])

        page.set_content('''<form><div style="opacity:0"><label>First name<input id="transparent"></label></div>
        <fieldset disabled><label>First name<input id="disabled-child"></label></fieldset>
        <div><h3>Reference contact</h3><label>First name<input id="reference-div"></label></div>
        <label>Given name<input id="real-name"></label></form>''')
        plan = page.evaluate('profile=>WranglerApply.preview(profile)', expanded)
        assert len(plan['fields']) == 1
        assert plan['fields'][0]['label'] == 'Given name'
        assert next(field for field in plan['manual'] if field['label'] == 'First name')['canMap'] is False
        fill(plan)
        for identifier in ['transparent', 'disabled-child', 'reference-div']:
            assert page.locator('#'+identifier).input_value() == ''
        assert page.locator('#real-name').input_value() == 'Fixture'

        page.set_content('<form>'+''.join(f'<label>Application display text<input name="display{index}"></label>' for index in range(35))+'<label>Expected salary<input name="salary"></label></form>')
        plan = page.evaluate('profile=>WranglerApply.preview(profile)', expanded)
        described = page.evaluate('token=>WranglerApply.describeUnresolved({token})', plan['token'])
        assert len(described['fields']) == 30
        assert all(field['label'] == 'Application display text' for field in described['fields'])
        page.locator('form').evaluate('form=>{const warning=document.createElement("p");warning.textContent="Verify you are human";form.append(warning)}')
        assert page.evaluate('token=>WranglerApply.describeUnresolved({token}).fields', plan['token']) == []

        popup = browser.new_page()
        folder = BASE / 'extension'
        def popup_file(route):
            from urllib.parse import urlsplit
            path = (folder / urlsplit(route.request.url).path.lstrip('/')).resolve()
            if path.is_relative_to(folder) and path.is_file():
                route.fulfill(path=str(path))
            else:
                route.fulfill(status=404, body='Not found')
        popup.route('https://extension-fixture.invalid/**', popup_file)
        popup.add_init_script('''
          window.activeId=42;window.permissionAllowed=true;window.aiCalls=[];window.permissionRequests=[];
          window.fetch=async(url,options)=>{
            window.aiCalls.push({url,options});
            if(window.holdAI && options.method==='POST')await new Promise(done=>window.releaseAI=done);
            if(window.failAI)return {ok:false,status:403};
            if(window.networkFailure)throw new TypeError('Failed to fetch');
            return {ok:true,json:async()=>options.method==='GET'?{enabled:!window.disabledAI,configured:!window.disabledAI,provider:'gemini',model:'fixture',message:window.disabledAI?'Disabled':'Ready'}:
              {status:window.unavailableAI?'unavailable':'suggestions',message:'Provider unavailable',suggestions:[{id:'unclear',key:'full_name',reason:'<img src=x onerror=alert(1)>'},{id:'known',key:'full_name'},{id:'unclear',key:'invented'}]}};
          };
          window.chrome={runtime:{id:'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',getManifest:()=>({version:'0.3.0'})},
          permissions:{request:async request=>{window.permissionRequests.push(request);return window.permissionAllowed;}},
          tabs:{query:async()=>[{id:window.activeId,url:'https://careers.example.invalid/apply'}],
            onActivated:{addListener:listener=>window.tabChanged=listener},onUpdated:{addListener:listener=>window.tabUpdated=listener}},
          storage:{session:{get:async()=>({candidate:{schema_version:1,fields:{full_name:'Fixture Candidate',first_name:'Fixture'}}}),set:async()=>{},remove:async()=>{}}},
          scripting:{executeScript:async request=>{
            if(request.files)return [];
            const [action,args]=request.args||[];
            const field={id:'known',label:'First name',key:'first_name',value:'Fixture',confidence:.98,reason:'Matched label',review_required:false};
            if(action==='preview')return [{result:{status:'preview',token:'old',fields:[field],manual:[{id:'unclear',label:'Display text',reason:'Choose a mapping',canMap:true}],message:'Fixture scan'}}];
            if(action==='describeUnresolved')return [{result:{status:window.staleAI?'handoff':'unresolved',fields:window.staleAI?[]:[{id:'unclear',label:'Display text',context:'Personal details',name:'display',autocomplete:'',type:'text',placeholder:''}]}}];
            if(action==='resolve')return [{result:{status:'preview',token:'new',fields:[field,{...field,id:'unclear',label:'Display text',key:'full_name',value:'Fixture Candidate'}],manual:[],message:'Mappings updated'}}];
            if(action==='fill'){window.lastFill=args;return [{result:{message:'Fixture filled',filled:['First name','Display text'],skipped:[]}}];}
            return [{result:{status:'stopping'}}];
          }}};
        ''')
        popup.goto('https://extension-fixture.invalid/popup.html')
        popup.locator('#assistant-settings').evaluate('node=>node.open=true')
        popup.wait_for_function("!document.getElementById('preview').disabled")
        popup.locator('#preview').click()
        popup.locator('#ai-panel summary').click()
        assert popup.evaluate('window.aiCalls.length') == 0
        assert popup.locator('#ai-suggest').is_disabled()
        popup.evaluate('window.permissionAllowed=false')
        popup.locator('#ai-connect').click()
        popup.wait_for_function("document.getElementById('ai-status').textContent.includes('declined')")
        assert popup.evaluate('window.aiCalls.length') == 0
        popup.evaluate('window.permissionAllowed=true')
        popup.evaluate('window.disabledAI=true')
        popup.locator('#ai-connect').click()
        popup.wait_for_function("document.getElementById('ai-status').textContent.includes('Disabled')")
        assert popup.locator('#ai-suggest').is_disabled()
        popup.evaluate('window.disabledAI=false')
        popup.locator('#ai-connect').click()
        popup.wait_for_function("document.getElementById('ai-status').textContent.includes('Ready')")
        assert popup.evaluate('window.permissionRequests[0].origins') == ['http://127.0.0.1:8011/*']
        assert popup.locator('#ai-suggest').is_disabled()
        popup.locator('#ai-consent').check()
        popup.locator('#ai-suggest').click()
        popup.wait_for_function("document.getElementById('ai-status').textContent.includes('1 AI suggestions')")
        assert popup.locator('#manual [data-map]').input_value() == ''
        assert popup.locator('#manual option[data-ai]').count() == 1
        assert popup.locator('#manual img').count() == 0
        assert popup.evaluate('window.lastFill') is None
        payload = popup.evaluate('JSON.parse(window.aiCalls[2].options.body)')
        assert set(payload) == {'approved', 'fields', 'available_keys'}
        assert payload['approved'] is True
        assert payload['available_keys'] == ['first_name', 'full_name']
        assert 'Fixture' not in str(payload) and 'https://' not in str(payload)
        assert popup.evaluate('window.aiCalls[2].options.credentials') == 'omit'
        assert popup.evaluate('window.aiCalls[2].options.headers') == {'Content-Type': 'application/json'}
        popup.locator('#approve').check()
        assert popup.locator('#fill').is_enabled()
        popup.locator('#manual [data-map]').select_option('full_name')
        popup.locator('#approve').check()
        assert popup.locator('#fill').is_disabled()
        popup.locator('#resolve').click()
        assert not popup.locator('#approve').is_checked()
        popup.locator('#approve').check()
        popup.locator('#fill').click()
        assert popup.evaluate('window.lastFill.token') == 'new'
        assert popup.evaluate('window.lastFill.ids.length') == 2
        assert popup.locator('#stop').is_enabled()

        def scan_for_ai():
            popup.locator('#preview').click()
            popup.locator('#ai-consent').check()

        scan_for_ai()
        popup.evaluate('window.failAI=true')
        popup.locator('#ai-suggest').click()
        popup.wait_for_function("document.getElementById('ai-status').textContent.includes('Local access denied')")
        assert popup.locator('#manual [data-map]').is_enabled()
        popup.evaluate('window.failAI=false;window.unavailableAI=true')
        popup.locator('#ai-suggest').click()
        popup.wait_for_function("document.getElementById('ai-status').textContent.includes('Provider unavailable')")
        assert popup.locator('#manual option[data-ai]').count() == 0
        popup.evaluate('window.unavailableAI=false;window.networkFailure=true')
        popup.locator('#ai-suggest').click()
        popup.wait_for_function("document.getElementById('ai-status').textContent.includes('Start the backend')")
        assert popup.locator('#manual [data-map]').is_enabled()
        popup.evaluate('window.networkFailure=false')
        popup.evaluate('window.failAI=false;window.holdAI=true')
        popup.locator('#ai-suggest').click()
        popup.wait_for_function('Boolean(window.releaseAI)')
        popup.locator('#manual [data-map]').select_option('first_name')
        popup.evaluate('window.releaseAI()')
        popup.wait_for_function("!document.getElementById('ai-suggest').disabled")
        assert popup.locator('#manual [data-map]').input_value() == 'first_name'
        assert popup.locator('#manual option[data-ai]').count() == 0

        for change in ['window.activeId=99;window.tabChanged()', 'window.tabUpdated(42,{status:"loading"})', 'window.staleAI=true']:
            popup.evaluate('window.activeId=42;window.staleAI=false;window.releaseAI=null')
            scan_for_ai()
            popup.locator('#ai-suggest').click()
            popup.wait_for_function('Boolean(window.releaseAI)')
            popup.evaluate(change+';window.releaseAI()')
            popup.wait_for_function('!aiBusy')
            assert popup.locator('#manual option[data-ai]').count() == 0

        popup.close()

        browser.close()
    print('PASS: deterministic matching/fill, no submission, metadata-only AI descriptors (30-field limit), opt-in permission/consent, unselected key-only suggestions, backend denial/unavailable/network fallback and stale/navigation/selection guards (mocked backend; no live AI calls)')


if __name__ == '__main__':
    main()
