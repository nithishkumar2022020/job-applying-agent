"""Actual-DOM profile-choice regressions; every request is locally intercepted.

Run with --executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
or omit it to use Playwright's installed Chromium. No extension installation,
saved profile, model, employer endpoint, or browser permission grant is needed.
"""

import argparse
import html
import json
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE = Path(__file__).resolve().parent.parent
ORIGIN = 'https://profile-choices.example.invalid'
PROFILE = {'schema_version': 1, 'fields': {
    'country': 'India', 'state': 'Uttar Pradesh', 'city': 'Noida',
    'degree': 'Bachelor of Technology', 'institution': 'Fixture University',
    'field_of_study': 'Computer Science', 'phone_country_code': '+91',
}}
SCRIPTS = ('rules.js', 'controls.js', 'autofill.js', 'wizard.js')
EXECUTABLE = None


def widget(key='country', label='Country', option='India', adapter='combobox',
           options=None, attributes='', display=''):
    escaped_key = html.escape(key, quote=True)
    common = (f'id="{escaped_key}" aria-label="{html.escape(label, quote=True)}" '
              f'aria-required="true" aria-expanded="false" {attributes}')
    if adapter == 'dropdown':
        control = (f'<button type="button" {common} aria-haspopup="listbox" '
                   f'aria-controls="{escaped_key}-list">Select {html.escape(label)}</button>')
    else:
        control = f'<input type="text" role="combobox" {common}>'
    choices = options if options is not None else f'<div role="option">{html.escape(option)}</div>'
    return (f'<div class="fixture__control">{control}{display}</div>'
            f'<div id="{escaped_key}-list" role="listbox" hidden>{choices}</div>')


HARNESS = r'''
window.counts={opens:0,clicks:0,submits:0,resets:0,next:0,actions:0};
document.addEventListener('submit',event=>{event.preventDefault();counts.submits++;});
document.addEventListener('reset',event=>{event.preventDefault();counts.resets++;});
window.wire=(id,config={})=>{
  const input=document.getElementById(id),box=document.getElementById(id+'-list');
  const link=config.link||'aria-controls';
  const open=phase=>{
    counts.opens++;
    box.hidden=false;input.setAttribute('aria-expanded','true');
    if(!config.noLink&&(!config.phase||config.phase===phase))input.setAttribute(link,box.id);
    if(config.swapOnInput&&phase==='input')input.setAttribute(link,'unrelated');
    if(config.changeOnInput&&phase==='input')input.setAttribute(config.changeOnInput[0],config.changeOnInput[1]);
  };
  if(input.tagName==='BUTTON')input.addEventListener('click',()=>open('click'));
  else{
    input.addEventListener('focus',()=>open('focus'));
    input.addEventListener('input',()=>open('input'));
  }
  for(const option of box.querySelectorAll('[role=option]'))option.addEventListener('click',()=>{
    counts.clicks++;
    if(config.commit==='none')return;
    if(config.commit==='text-only'){input.value=option.textContent.trim();return;}
    const commit=()=>{
      if(!['display-only','collapsed-only'].includes(config.commit))option.setAttribute('aria-selected','true');
      if(config.commit!=='open'){
        input.setAttribute('aria-expanded','false');box.hidden=true;
      }
      if(!['generic','collapsed-only'].includes(config.commit)){
        if(config.react){
          const value=document.createElement('div');value.className='fixture__single-value';
          value.textContent=option.textContent.trim();input.parentElement.append(value);input.value='';
        }else input.setAttribute('aria-valuetext',option.textContent.trim());
      }
      if(input.tagName==='BUTTON')input.textContent=option.textContent.trim();
    };
    if(config.delay)setTimeout(commit,config.delay);else commit();
  });
};
'''


class ProfileChoicesBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch(
                headless=True, **({'executable_path': EXECUTABLE} if EXECUTABLE else {}))
        except Exception:
            cls.playwright.stop()
            raise
        cls.sources = {name: (BASE / 'extension' / name).read_text() for name in SCRIPTS}

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.context = self.browser.new_context(service_workers='block')
        self.page = self.context.new_page()
        self.errors = []
        self.unexpected_requests = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.fixture = ''

        def route(request):
            if request.request.url == ORIGIN + '/application' and request.request.method == 'GET':
                request.fulfill(status=200, content_type='text/html', body=self.fixture)
            else:
                self.unexpected_requests.append((request.request.method, request.request.url))
                request.abort()

        self.context.route('**/*', route)

    def tearDown(self):
        try:
            self.assertEqual(self.errors, [], 'Unexpected JavaScript errors')
            self.assertEqual(self.unexpected_requests, [], 'No external traffic is permitted')
        finally:
            self.context.close()

    def load(self, body=None, setup="wire('country')", review=False):
        if body is None:
            body = widget()
        progress = '<ol><li aria-current="step">Profile</li><li>Review</li></ol>'
        next_button = '<button id="next" type="button">Next</button>'
        self.fixture = ('<!doctype html><html><head><title>Synthetic profile application</title></head><body>'
                        + progress + '<form id="application"><h1>Profile</h1>' + body
                        + (next_button if review else '') + '</form><script>' + HARNESS
                        + setup + ';' + (r'''
document.getElementById('next').onclick=()=>{
  counts.next++;
  document.querySelector('ol').innerHTML='<li>Profile</li><li aria-current="step">Review</li>';
  document.querySelector('form').innerHTML='<h1>Final review</h1><label>I consent<input id="consent" type="checkbox" required></label><button type="submit">Submit application</button>';
};
''' if review else '') + '</script></body></html>')
        self.page.goto(ORIGIN + '/application')
        for name in SCRIPTS:
            self.page.add_script_tag(content=self.sources[name])
        return self.preview()

    def preview(self, profile=None):
        return self.page.evaluate('profile=>WranglerApply.preview(profile)', profile or PROFILE)

    def fill(self, plan, approved=True):
        return self.page.evaluate('request=>WranglerApply.fill(request)', {
            'token': plan['token'], 'ids': [field['id'] for field in plan['fields']],
            'approved': approved, 'manual_trigger': True})

    def wizard(self, profile=None, **kwargs):
        return self.page.evaluate('request=>RoleAtlasWizard.run(request)', {
            'profile': profile or PROFILE, 'approved': True, 'max_steps': 3, **kwargs})

    def counts(self):
        return self.page.evaluate('counts')

    def assert_safe(self):
        counts = self.counts()
        for key in ('submits', 'resets', 'actions'):
            self.assertEqual(counts[key], 0, counts)

    def test_generic_name_needs_unique_application_contact_scope(self):
        body='<label>Name<input id="person" required></label><label>Email<input type=email></label><label>Phone number<input type=tel></label><input type=file hidden>'
        profile=dict(schema_version=1,fields=dict(full_name='Fixture Candidate'))
        self.load(body,setup='')
        plan=self.preview(profile)
        self.assertEqual(len(plan['fields']),1,plan)
        self.assertEqual(plan['fields'][0]['key'],'full_name')
        self.assertFalse(plan['fields'][0]['review_required'])
        self.assertEqual(len(self.fill(plan)['filled']),1)
        self.assertEqual(self.page.locator('#person').input_value(),'Fixture Candidate')
        for variant in (
            body.replace('<input type=file hidden>',''),
            body.replace('Phone number','Reference phone number'),
            body.replace('Email','Recruiter email'),
            body+'<label>Name<input></label>',
            '<fieldset>'+body+'</fieldset>',
            '<div role=group>'+body+'</div>',
            '<div data-automation-id=workExperience-1>'+body+'</div>',
            body.replace('<input id="person" required>','<input id="person" required value="Existing answer">'),
        ):
            self.load(variant,setup='')
            self.assertFalse(any(field['key']=='full_name' for field in self.preview(profile)['fields']),variant)
            self.assert_safe()
        for state in ('selected','inactive','unlinked','duplicate'):
            self.load(body,setup='')
            self.page.evaluate('''state=>{
              const original=document.querySelector('form'),panel=document.createElement('div');panel.id='form';panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby','job-application-form');
              while(original.firstChild)panel.append(original.firstChild);original.replaceWith(panel);
              const tab=document.createElement('button');tab.type='button';tab.id='job-application-form';tab.setAttribute('role','tab');tab.textContent='Application';tab.setAttribute('aria-controls',state==='unlinked'?'other':'form');tab.setAttribute('aria-selected',state==='inactive'?'false':'true');panel.before(tab);
              if(state==='duplicate'){const duplicate=document.createElement('div');duplicate.id='form';panel.after(duplicate);}
            }''',state)
            plan=self.preview(profile)
            self.assertEqual(any(field['key']=='full_name' for field in plan['fields']),state=='selected',state)
            if state=='selected':
                self.assertEqual(len(self.fill(plan)['filled']),1)
                self.assertEqual(self.page.locator('#person').input_value(),'Fixture Candidate')
            self.assert_safe()

    def test_decorated_city_choice_requires_saved_geography_and_explicit_review(self):
        profile=dict(schema_version=1,fields=dict(city='Hyderabad',state='Telangana',country='India'))
        choices='<div role="option">Hyderabad, Sindh, Pakistan</div><div role="option">Hyderabad, Telangana, India</div>'
        self.load(widget('city','Location (City)*',options=choices),"wire('city',{react:true})")
        plan=self.preview(profile)
        self.assertTrue(plan['fields'][0]['review_required'])
        self.assertEqual(self.counts()['clicks'],0)
        result=self.fill(plan)
        self.assertEqual(len(result['filled']),1,result)
        self.assertEqual(self.page.locator('.fixture__single-value').inner_text(),'Hyderabad, Telangana, India')
        self.assertEqual(self.counts()['clicks'],1)
        self.assertFalse(self.preview(profile)['fields'])
        for values in (dict(city='Hyderabad'),dict(city='Hyderabad',state='Telangana'),dict(city='Hyderabad',state='Sindh',country='India')):
            self.load(widget('city','Location (City)*',options=choices),"wire('city')")
            result=self.fill(self.preview(dict(schema_version=1,fields=values)))
            self.assertFalse(result['filled'],result)
            self.assertEqual(self.counts()['clicks'],0)
            self.assert_safe()

    def test_current_employer_notice_is_reviewed_not_automatic_or_a_history_answer(self):
        body='<label>What is your official notice period with your current employer?<input id="notice" required></label>'
        self.load(body,setup='')
        profile=dict(schema_version=1,fields=dict(notice_days='0'))
        plan=self.preview(profile)
        self.assertEqual(len(plan['fields']),1,plan)
        self.assertEqual(plan['fields'][0]['key'],'notice_days')
        self.assertTrue(plan['fields'][0]['review_required'])
        result=self.page.evaluate('request=>WranglerApply.fill(request)',dict(token=plan['token'],ids=[plan['fields'][0]['id']],approved=True,known_first=True,manual_trigger=True))
        self.assertFalse(result['filled'],result)
        self.assertEqual(self.page.locator('#notice').input_value(),'')
        self.assertEqual(len(self.fill(self.preview(profile))['filled']),1)
        self.assertEqual(self.page.locator('#notice').input_value(),'0')
        self.assertFalse(self.preview(profile)['fields'])
        self.page.locator('#notice').fill('Employer answer')
        self.assertFalse(self.preview(profile)['fields'])
        self.assertEqual(self.page.locator('#notice').input_value(),'Employer answer')
        self.load(body.replace('period with','period in months with'),setup='')
        plan=self.preview(dict(schema_version=1,fields=dict(notice_days='30')))
        self.assertFalse(plan['fields'],plan)
        self.assertTrue(any('units differ' in field['reason'] for field in plan['manual']),plan)
        self.assert_safe()

    def test_preview_and_explicit_fill_approval(self):
        plan = self.load(widget() + widget('degree', 'Degree', 'B.Tech', 'dropdown')
                         + widget('city', 'City', 'Noida'),
                         "wire('country');wire('degree');wire('city')")
        self.assertEqual({field['key'] for field in plan['fields']}, {'country', 'degree', 'city'})
        self.assertTrue(all(field['review_required'] is True for field in plan['fields']), plan)
        self.assertEqual({field['adapter'] for field in plan['fields']}, {'combobox', 'dropdown'})
        self.assertEqual(self.counts()['opens'], 0)
        denied = self.fill(plan, approved=False)
        self.assertEqual(denied['status'], 'handoff', denied)
        self.assertEqual(self.counts()['opens'], 0)
        result = self.fill(plan)
        self.assertEqual(len(result['filled']), 3, result)
        self.assertEqual(self.page.locator('#degree').inner_text(), 'B.Tech')
        self.assertEqual(self.page.locator('#city').get_attribute('aria-valuetext'), 'Noida')
        self.assertEqual(self.counts()['clicks'], 3)
        self.assertEqual(self.fill(plan)['status'], 'handoff')
        self.assertEqual(self.counts()['clicks'], 3)
        self.assert_safe()

    def test_dynamic_associations_focus_and_input_controls_and_owns(self):
        for phase in ('focus', 'input'):
            for link in ('aria-controls', 'aria-owns'):
                with self.subTest(phase=phase, link=link):
                    plan = self.load(setup=f"wire('country',{{phase:{json.dumps(phase)},link:{json.dumps(link)}}})")
                    self.assertIsNone(self.page.locator('#country').get_attribute(link))
                    result = self.fill(plan)
                    self.assertEqual(result['filled'], ['Country'], result)
                    self.assertEqual(self.counts()['clicks'], 1)
                    self.assert_safe()

    def test_degree_aliases_exact_not_substring(self):
        for adapter in ('combobox', 'dropdown'):
            with self.subTest(adapter=adapter):
                choices = '<div role="option">B.Tech (Honours)</div><div role="option">B.Tech</div>'
                plan = self.load(widget('degree', 'Degree', adapter=adapter, options=choices), "wire('degree')")
                result = self.fill(plan)
                self.assertEqual(result['filled'], ['Degree'], result)
                self.assertEqual(self.page.locator('#degree').get_attribute('aria-valuetext'), 'B.Tech')
                self.assertEqual(self.counts()['clicks'], 1)

    def test_unrelated_list_never_used(self):
        for no_link in (False, True):
            with self.subTest(no_link=no_link):
                body = widget(options='<div role="option">United States</div>')
                body += '<div id="unrelated" role="listbox"><div role="option" onclick="counts.actions++">India</div></div>'
                plan = self.load(body, f"wire('country',{{noLink:{str(no_link).lower()}}})")
                result = self.fill(plan)
                self.assertEqual(result['filled'], [], result)
                self.assertEqual(self.counts()['clicks'], 0)
                self.assert_safe()

    def test_country_dial_options_need_separately_saved_matching_code(self):
        for code,options,expected in [('+91','<div role=option>India +91</div>',1),('', '<div role=option>India +91</div>',0),('+1','<div role=option>India +91</div>',0),('+91','<div role=option>India +91</div><div role=option>India+91</div>',0)]:
            with self.subTest(code=code,options=options):
                self.load(widget(options=options))
                profile=json.loads(json.dumps(PROFILE));profile['fields'].pop('phone_country_code',None)
                if code:profile['fields']['phone_country_code']=code
                result=self.fill(self.preview(profile))
                self.assertEqual(len(result['filled']),expected,result)
                self.assertEqual(self.counts()['clicks'],expected)
                self.assert_safe()

    def test_duplicate_disabled_and_nested_options(self):
        variants = [
            ('duplicate', '<div role="option">India</div><div role="option">India</div>', 0),
            ('aria disabled', '<div role="option" aria-disabled="true">India</div>', 0),
            ('native disabled', '<button type="button" role="option" disabled>India</button>', 0),
            ('one enabled', '<div role="option" aria-disabled="true">India</div><div role="option">India</div>', 1),
            ('nested list', '<div role="listbox"><div role="option">India</div></div>', 0),
        ]
        for name, choices, expected in variants:
            with self.subTest(name=name):
                plan = self.load(widget(options=choices))
                result = self.fill(plan)
                self.assertEqual(len(result['filled']), expected, result)
                self.assertEqual(self.counts()['clicks'], expected)
                self.assert_safe()

    def test_stale_label_role_and_association_before_fill(self):
        for attribute, value in [('aria-label', 'Citizenship consent'), ('role', 'textbox'),
                                 ('aria-controls', 'unrelated'), ('aria-owns', 'unrelated')]:
            with self.subTest(attribute=attribute):
                plan = self.load()
                self.page.locator('#country').evaluate(
                    '(element,pair)=>element.setAttribute(...pair)', [attribute, value])
                result = self.fill(plan)
                self.assertEqual(result['filled'], [], result)
                self.assertEqual(self.counts()['clicks'], 0)
                self.assertEqual(self.counts()['opens'], 0)

    def test_link_locked_after_focus_and_descriptor_changes_during_input(self):
        configs = [{'swapOnInput': True},
                   {'changeOnInput': ['aria-label', 'Sensitive question']},
                   {'changeOnInput': ['role', 'textbox']}]
        extra = '<div id="unrelated" role="listbox"><div role="option" onclick="counts.actions++">India</div></div>'
        for config in configs:
            with self.subTest(config=config):
                plan = self.load(widget() + extra, 'wire(\'country\',' + json.dumps(config) + ')')
                result = self.fill(plan)
                self.assertEqual(result['filled'], [], result)
                self.assertEqual(self.counts()['clicks'], 0)
                self.assert_safe()

    def test_multiple_linked_ids_and_duplicate_list_ids(self):
        for mode in ('multiple-controls', 'multiple-owns', 'duplicate-id'):
            with self.subTest(mode=mode):
                body = widget() + '<div id="unrelated" role="listbox"><div role="option">India</div></div>'
                setup = "wire('country',{noLink:true});"
                if mode == 'duplicate-id':
                    body += '<div id="country-list" role="listbox"><div role="option">India</div></div>'
                    setup += "document.getElementById('country').setAttribute('aria-controls','country-list')"
                else:
                    attribute = 'aria-controls' if mode == 'multiple-controls' else 'aria-owns'
                    setup += f"document.getElementById('country').setAttribute('{attribute}','country-list unrelated')"
                plan = self.load(body, setup)
                result = self.fill(plan)
                self.assertEqual(result['filled'], [], result)
                self.assertEqual(self.counts()['clicks'], 0)

    def test_only_verified_committed_choices_count(self):
        for mode in ('none', 'text-only', 'open', 'collapsed-only'):
            with self.subTest(mode=mode):
                plan = self.load(setup=f"wire('country',{{commit:{json.dumps(mode)}}})")
                result = self.fill(plan)
                self.assertEqual(result['filled'], [], result)
                self.assertEqual(self.counts()['clicks'], 1)
                again = self.preview()
                self.assertEqual(again['fields'], [], again)
                self.assert_safe()

    def test_committed_dropdown_with_open_popup_cannot_advance(self):
        plan = self.load(widget(adapter='dropdown'), "wire('country',{commit:'open'})",review=True)
        result = self.fill(plan)
        self.assertEqual(result['filled'], ['Country'], result)
        self.assertEqual(self.counts()['clicks'], 1)
        result=self.wizard(allow_profile_choices=True)
        self.assertEqual(result['state'],'needs_input',result)
        self.assertIn('open dropdown',result['message'])
        self.assertEqual(self.counts()['next'],0)
        self.assertEqual(self.counts()['clicks'],1)
        self.assert_safe()

    def test_typing_without_option_is_not_selection(self):
        plan = self.load(widget(options=''))
        result = self.fill(plan)
        self.assertEqual(result['filled'], [], result)
        self.assertEqual(self.page.locator('#country').input_value(), 'India')
        self.assertEqual(self.counts()['clicks'], 0)
        self.assertFalse(self.page.evaluate("RoleAtlasControls.selectionConfirmed(document.getElementById('country'))"))

    def test_multiselect_choices_are_not_treated_as_single_saved_values(self):
        plan=self.load(widget(attributes='aria-multiselectable="true"'))
        self.assertEqual(plan['fields'],[],plan)
        self.fill(plan);self.assertEqual(self.counts()['clicks'],0)
        plan=self.load(setup="wire('country');document.getElementById('country-list').setAttribute('aria-multiselectable','true')")
        result=self.fill(plan);self.assertEqual(result['filled'],[],result)
        self.assertEqual(self.counts()['clicks'],0)
        plan=self.load(widget(display='<div class="fixture__multi-value">France</div>'))
        self.assertEqual(plan['fields'],[],plan)
        self.fill(plan);self.assertEqual(self.counts()['clicks'],0)
        self.assertEqual(self.counts()['opens'],0)
        self.assert_safe()

    def test_delayed_commit_and_react_display(self):
        for config in ({'delay': 240}, {'delay': 240, 'react': True},
                       {'commit': 'generic'}, {'commit': 'display-only'}):
            with self.subTest(config=config):
                plan = self.load(setup='wire(\'country\',' + json.dumps(config) + ')')
                result = self.fill(plan)
                self.assertEqual(result['filled'], ['Country'], result)
                self.assertEqual(self.counts()['clicks'], 1)
                self.assertTrue(self.page.evaluate("RoleAtlasControls.selectionConfirmed(document.getElementById('country'))"))
                self.assertEqual(self.preview()['fields'], [])

    def test_action_safe_option_nodes(self):
        variants = [
            ('explicit button', '<button type="button" role="option">India</button>', 1),
            ('implicit submit', '<button role="option">India</button>', 0),
            ('submit', '<button type="submit" role="option">India</button>', 0),
            ('reset', '<button type="reset" role="option">India</button>', 0),
            ('anchor', '<a href="/must-not-navigate" role="option">India</a>', 0),
            ('descendant submit', '<div role="option">India<button type="submit" aria-label="submit"></button></div>', 0),
            ('descendant implicit', '<div role="option">India<button aria-label="submit"></button></div>', 0),
            ('descendant reset', '<div role="option">India<button type="reset" aria-label="reset"></button></div>', 0),
            ('descendant anchor', '<div role="option">India<a href="/must-not-navigate" aria-label="navigate"></a></div>', 0),
        ]
        for adapter in ('combobox', 'dropdown'):
            for name, choices, expected in variants:
                with self.subTest(adapter=adapter, name=name):
                    plan = self.load(widget(adapter=adapter, options=choices))
                    result = self.fill(plan)
                    self.assertEqual(len(result['filled']), expected, result)
                    self.assertEqual(self.counts()['clicks'], expected)
                    self.assert_safe()
                    self.assertEqual(self.page.url, ORIGIN + '/application')

    def test_existing_selection_and_preentered_value_not_overwritten(self):
        cases = [
            ('explicit', '', "document.getElementById('country').setAttribute('aria-valuetext','United States')"),
            ('react', '<div class="fixture__single-value">United States</div>', ''),
            ('typed', '', "document.getElementById('country').value='United States'"),
        ]
        for name, display, setup in cases:
            with self.subTest(name=name):
                plan = self.load(widget(display=display), "wire('country');" + setup)
                self.assertEqual(plan['fields'], [], plan)
                self.wizard(allow_profile_choices=True, prepare_only=True)
                self.assertEqual(self.counts()['opens'], 0)
                self.assertEqual(self.counts()['clicks'], 0)
                if name == 'typed':
                    self.assertEqual(self.page.locator('#country').input_value(), 'United States')
                else:
                    self.assertEqual(self.page.evaluate("RoleAtlasControls.selectedDisplay(document.getElementById('country'))"), 'United States')
                self.assert_safe()

    def test_manual_selection_after_preview_not_overwritten(self):
        plan = self.load()
        self.page.locator('#country').evaluate("element=>element.setAttribute('aria-valuetext','United States')")
        result = self.fill(plan)
        self.assertEqual(result['filled'], [], result)
        self.assertEqual(self.counts()['opens'], 0)
        self.assertEqual(self.page.locator('#country').get_attribute('aria-valuetext'), 'United States')

    def test_existing_dropdown_selection_not_overwritten(self):
        self.load(widget(adapter='dropdown'), "wire('country');document.getElementById('country').textContent='United States'", review=True)
        self.assertEqual(self.preview()['fields'], [])
        result = self.wizard(allow_profile_choices=True)
        self.assertEqual(result['filled'], 0, result)
        self.assertEqual(self.page.locator('#country').inner_text(), 'United States')
        self.assertEqual(self.counts()['clicks'], 0)
        self.assertEqual(self.counts()['opens'], 0)
        self.assert_safe()

    def test_hidden_ambiguous_or_unscoped_display_not_required_proof(self):
        displays = [
            '<div class="fixture__single-value" hidden>India</div>',
            '<div class="fixture__single-value" style="opacity:0">India</div>',
            '<div aria-hidden="true"><div class="fixture__single-value">India</div></div>',
            '<div class="fixture__single-value">India</div><div class="fixture__single-value">India</div>',
            '<input role="combobox" aria-label="Unrelated"><div class="fixture__single-value">India</div>',
        ]
        for display in displays:
            with self.subTest(display=display):
                self.load(widget(display=display), "wire('country');document.getElementById('country').value='India'", review=True)
                self.assertEqual(self.page.evaluate("RoleAtlasControls.selectedDisplay(document.getElementById('country'))"), '')
                state = self.page.evaluate('RoleAtlasWizard.inspect()')
                self.assertEqual(state['state'], 'needs_input', state)
                self.assertIn('Country', state['missing'])
                result = self.wizard(allow_profile_choices=True)
                self.assertEqual(result['state'], 'needs_input', result)
                self.assertEqual(self.counts()['next'], 0)
                self.assertEqual(self.counts()['clicks'], 0)

    def test_selection_registry_survives_controls_reinjection(self):
        plan = self.load(setup="wire('country',{commit:'generic'})", review=True)
        result = self.fill(plan)
        self.assertEqual(result['filled'], ['Country'], result)
        self.assertEqual(self.page.evaluate('RoleAtlasWizard.inspect().state'), 'next_available')
        self.assertEqual(self.page.evaluate("RoleAtlasControls.selectedDisplay(document.getElementById('country'))"), '')
        self.page.evaluate('window.originalControls=RoleAtlasControls')
        self.page.add_script_tag(content=self.sources['controls.js'])
        self.assertTrue(self.page.evaluate('originalControls===RoleAtlasControls'))
        self.assertEqual(self.page.evaluate('RoleAtlasWizard.inspect().state'), 'next_available')
        self.page.locator('#country').evaluate("element=>element.value='United States'")
        self.assertEqual(self.page.evaluate('RoleAtlasWizard.inspect().state'), 'needs_input')
        self.assertFalse(self.page.evaluate("RoleAtlasControls.selectionConfirmed(document.getElementById('country'))"))
        self.assertEqual(self.counts()['clicks'], 1)

    def test_wizard_default_off_then_opt_in_to_final_review(self):
        self.load(widget() + widget('degree', 'Degree', 'B.Tech', 'dropdown') + widget('city', 'City', 'Noida'),
                  "wire('country');wire('degree');wire('city')", review=True)
        result = self.wizard()
        self.assertEqual(result['state'], 'needs_input', result)
        self.assertEqual(result['filled'], 0)
        self.assertEqual(self.counts()['opens'], 0)
        result = self.wizard(allow_profile_choices=True)
        self.assertEqual(result['state'], 'final_review', result)
        self.assertEqual(result['filled'], 3, result)
        self.assertEqual(result['steps'], 1)
        self.assertEqual(self.counts()['next'], 1)
        self.assertEqual(self.counts()['clicks'], 3)
        self.assertFalse(self.page.locator('#consent').is_checked())
        self.assert_safe()

    def test_wizard_allowlisted_profile_keys(self):
        keys = ['country', 'state', 'city', 'degree', 'institution', 'field_of_study', 'phone_country_code']
        for key in keys:
            with self.subTest(key=key):
                label = {'field_of_study': 'Field of study', 'phone_country_code': 'Phone country code'}.get(key, key.title())
                option = 'B.Tech' if key == 'degree' else PROFILE['fields'][key]
                self.load(widget(key, label, option), f"wire('{key}')", review=True)
                result = self.wizard(allow_profile_choices=True)
                self.assertEqual(result['filled'], 1, result)
                self.assertEqual(result['state'], 'final_review', result)
                self.assertFalse(self.page.locator('#consent').is_checked())
                self.assert_safe()

    def test_wizard_excludes_radio_sensitive_and_unknown_choices(self):
        body = widget() + widget('salary', 'Expected salary', '900000')
        body += widget('mystery', 'Unrecognized employer question', 'Yes')
        body += widget('full_name', 'Full name', 'Fixture Candidate')
        body += ('<fieldset><legend>Country</legend><label>India<input type="radio" name="country_radio" value="IN"></label>'
                 '<label>US<input type="radio" name="country_radio" value="US"></label></fieldset>'
                 '<label>I agree to terms<input id="terms" type="checkbox" required></label>')
        self.load(body, "wire('country');wire('salary');wire('mystery');wire('full_name')", review=True)
        profile = {'schema_version': 1, 'fields': {**PROFILE['fields'], 'full_name': 'Fixture Candidate'}}
        plan = self.preview(profile)
        self.assertTrue(any(field['key'] == 'full_name' and field['confidence'] >= .9
                            for field in plan['fields']), plan)
        result = self.wizard(profile, allow_profile_choices=True)
        self.assertEqual(result['filled'], 1, result)
        self.assertEqual(result['state'], 'needs_input', result)
        self.assertEqual(self.counts()['clicks'], 1)
        self.assertEqual(self.page.locator('#salary').input_value(), '')
        self.assertEqual(self.page.locator('#mystery').input_value(), '')
        self.assertEqual(self.page.locator('#full_name').input_value(), '')
        self.assertEqual(self.page.locator('input[type=radio]:checked').count(), 0)
        self.assertFalse(self.page.locator('#terms').is_checked())
        self.assertEqual(self.counts()['next'], 0)
        self.assert_safe()

    def test_confirmed_source_record_choice_only(self):
        for confirmed in (False, True):
            with self.subTest(confirmed=confirmed):
                profile = {'schema_version': 1, 'fields': {'first_name': 'Fixture'}, 'records': {'employment': [{
                    'id': 'synthetic-work', 'confirmed': confirmed, 'company': 'Fixture Employer',
                    'title': 'Engineer', 'city': 'Noida',
                }]}}
                body = ('<section data-automation-id="workExperience-1"><h3>Work Experience 1</h3>'
                        + widget('record-city', 'City', 'Noida') + '</section>')
                self.load(body, "wire('record-city')", review=True)
                plan = self.preview(profile)
                if confirmed:
                    self.assertEqual(plan['fields'][0]['source_record']['id'], 'synthetic-work', plan)
                    self.assertEqual(plan['fields'][0]['key'], 'record_value', plan)
                    self.assertTrue(plan['fields'][0]['review_required'])
                else:
                    self.assertEqual(plan['fields'], [], plan)
                result = self.wizard(profile, allow_profile_choices=True)
                self.assertEqual(result['filled'], int(confirmed), result)
                self.assertEqual(self.counts()['clicks'], int(confirmed))
                self.assertEqual(result['state'], 'final_review' if confirmed else 'needs_input', result)
                self.assert_safe()

    def test_selected_history_identity_guards_entire_numbered_row(self):
        for kind in ('employment', 'education'):
            for adapter in ('react', 'dropdown'):
                for scenario in ('different', 'matching', 'changed-after-preview'):
                    with self.subTest(kind=kind, adapter=adapter, scenario=scenario):
                        if kind == 'employment':
                            saved = 'Fixture Employer'
                            record = {'id': 'fixture-work', 'confirmed': True,
                                      'company': saved, 'title': 'Engineer'}
                            row = 'workExperience-1'
                            identity_label = 'Company'
                            detail = '<label>Job title<input id="row-detail" name="title" required></label>'
                            setup = ''
                        else:
                            saved = 'Fixture University'
                            record = {'id': 'fixture-education', 'confirmed': True,
                                      'institution': saved, 'degree': 'Bachelor of Technology'}
                            row = 'education-1'
                            identity_label = 'School'
                            detail = widget('row-detail', 'Degree', 'B.Tech', 'dropdown')
                            setup = "wire('row-detail')"
                        current = 'Different Employer or School' if scenario == 'different' else saved
                        if adapter == 'react':
                            identity = (f'<label>{identity_label}<div class="fixture__control">'
                                        '<input id="identity" role="combobox" aria-expanded="false">'
                                        f'<div class="fixture__single-value">{current}</div></div></label>')
                        else:
                            identity = (f'<label>{identity_label}<button id="identity" type="button" '
                                        'aria-haspopup="listbox" aria-controls="identity-list">'
                                        f'{current}</button></label><div id="identity-list" role="listbox" hidden></div>')
                        profile = {'schema_version': 1, 'fields': {}, 'records': {kind: [record]}}
                        self.load(f'<section data-automation-id="{row}">{identity}{detail}</section>',
                                  setup, review=True)
                        plan = self.preview(profile)
                        if adapter == 'react':
                            self.assertEqual(self.page.locator('#identity').input_value(), '')
                            self.assertEqual(self.page.evaluate("RoleAtlasControls.selectedDisplay(document.getElementById('identity'))"), current)
                        if scenario == 'different':
                            self.assertEqual(plan['fields'], [], plan)
                            self.assertTrue(any('identity differs' in field['reason']
                                                for field in plan['manual']), plan)
                        else:
                            self.assertEqual(len(plan['fields']), 1, plan)
                            self.assertEqual(plan['fields'][0]['source_record']['id'], record['id'])
                            if scenario == 'changed-after-preview':
                                selector = '.fixture__single-value' if adapter == 'react' else '#identity'
                                self.page.locator(selector).evaluate("element=>element.textContent='Different Employer or School'")
                            result = self.fill(plan)
                            self.assertEqual(len(result['filled']), int(scenario == 'matching'), result)
                        if scenario != 'matching':
                            result = self.wizard(profile, allow_profile_choices=True)
                            self.assertEqual(result['state'], 'needs_input', result)
                            self.assertEqual(result['filled'], 0, result)
                            self.assertEqual(self.counts()['clicks'], 0)
                            self.assertEqual(self.counts()['opens'], 0)
                            self.assertEqual(self.counts()['next'], 0)
                            if kind == 'employment':
                                self.assertEqual(self.page.locator('#row-detail').input_value(), '')
                            else:
                                self.assertEqual(self.page.locator('#row-detail').inner_text(), 'Select Degree')
                        self.assert_safe()

    def test_verification_text_and_iframe_stop_without_bypass(self):
        for blocker in ('<p>Complete the security check</p>',
                        '<iframe title="hcaptcha" src="about:blank#hcaptcha"></iframe>'):
            with self.subTest(blocker=blocker):
                plan = self.load(widget() + blocker, review=True)
                self.assertFalse(plan.get('token'), plan)
                result = self.wizard(allow_profile_choices=True)
                self.assertEqual(result['state'], 'manual', result)
                self.assertEqual(self.counts()['opens'], 0)
                self.assertEqual(self.counts()['clicks'], 0)
                self.assertEqual(self.counts()['next'], 0)
                self.assert_safe()


    def test_required_proxy_reports_its_exact_owned_question_without_hiding_invalidity(self):
        body='<div class="select-shell">'+widget(label='Country*')+'<input type=text required style="opacity:0" tabindex=-1></div>'
        self.load(body,review=True)
        status=self.page.evaluate('RoleAtlasWizard.inspect()')
        self.assertEqual(status['missing'],['Country*'])
        self.page.locator('#country').evaluate("node=>node.setAttribute('aria-valuetext','India')")
        status=self.page.evaluate('RoleAtlasWizard.inspect()')
        self.assertEqual(status['missing'],['Country*'])
        self.assertEqual(status['state'],'needs_input')
        self.page.locator('input[required]').evaluate("node=>node.value='India'")
        self.assertEqual(self.page.evaluate('RoleAtlasWizard.inspect()')['state'],'next_available')
        self.assertEqual(self.counts()['next'],0)

    def test_ambiguous_required_proxies_are_not_merged_or_ignored(self):
        body='<div class="select-shell">'+widget(label='Country*')+'<input type=text required style="opacity:0"><input type=text required style="opacity:0"></div>'
        self.load(body,review=True)
        status=self.page.evaluate('RoleAtlasWizard.inspect()')
        self.assertEqual(len(status['missing']),3)
        self.assertEqual(status['missing'].count('Unlabelled required/invalid control'),2)
        self.assertEqual(status['state'],'needs_input')

    def test_required_custom_question_label_is_preserved_with_next_and_final_controls(self):
        body='<span id="eligibility-label">Confirm employer-specific eligibility</span><button type=button aria-haspopup=listbox aria-required=true aria-labelledby=eligibility-label>Select</button><button type=submit>Submit application</button>'
        self.load(body,setup='',review=True)
        status=self.page.evaluate('RoleAtlasWizard.inspect()')
        self.assertEqual(status['state'],'final_review')
        self.assertIn('Confirm employer-specific eligibility',status['missing'])
        self.assertEqual(self.counts()['submits'],0)


def main():
    global EXECUTABLE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executable', help='Explicit Chrome/Chromium binary; otherwise Playwright Chromium')
    args = parser.parse_args()
    EXECUTABLE = args.executable
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ProfileChoicesBrowser)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()
