"""Synthetic native-DOM reviewed choices; no live hosts, private data or models."""

import argparse
import html
import json
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE = Path(__file__).resolve().parent.parent
ORIGIN = 'https://reviewed-choice.example.invalid'
EXECUTABLE = None
BODY = '''<form id="application" action="/application" method="post">
<label id="question-label" for="choice">Synthetic screening question</label>
<div class="fixture__control"><input id="choice" name="screening" type="text"
role="combobox" aria-labelledby="question-label" aria-required="true" aria-expanded="false"></div>
<label>Email<input id="known" type="email"></label>
<button id="submit" type="submit">Submit application</button>
<button id="reset" type="reset">Reset</button></form>
<div id="unrelated" role="listbox"><div role="option" onclick="counts.unrelated++">Yes</div></div>'''
HARNESS = r'''
window.counts={focus:0,opens:0,controlClicks:0,optionClicks:0,inputs:0,keys:0,submits:0,resets:0,unrelated:0,queries:[]};
window.allowed=true;window.guardCalls=0;
window.guard=()=>{guardCalls++;return allowed;};
document.addEventListener('submit',event=>{event.preventDefault();counts.submits++;});
document.addEventListener('reset',event=>{event.preventDefault();counts.resets++;});
const input=document.getElementById('choice');
window.generation=0;
window.makeList=()=>{
  const box=document.createElement('div');box.id='choices-'+generation;box.setAttribute('role','listbox');
  box.innerHTML=config.options||'<div role="option">Yes</div><div role="option">No</div>';
  document.body.append(box);
  if(config.nested)box.innerHTML='<div role="listbox">'+box.innerHTML+'</div>';
  if(config.multi)box.setAttribute('aria-multiselectable','true');
  if(config.duplicateID){const copy=box.cloneNode(true);document.body.append(copy);}
  if(config.otherOwner){const owner=document.createElement('input');owner.setAttribute('aria-controls',box.id);document.body.append(owner);}
  for(const option of box.querySelectorAll('[role="option"]'))option.addEventListener('click',()=>{
    counts.optionClicks++;counts.queries.push(input.value);
    if(config.stopOnClick)allowed=false;
    if(config.commit==='none')return;
    const commit=()=>{
      if(config.commit==='typed-only'){
        input.value=option.textContent.trim();box.hidden=true;input.setAttribute('aria-expanded','false');return;
      }
      option.setAttribute('aria-selected','true');
      if(config.commit==='conflicting'){
        input.setAttribute('aria-valuetext','Different answer');input.value=option.textContent.trim();
        box.remove();input.setAttribute('aria-expanded','false');return;
      }
      if(config.commit!=='generic'){
        const display=document.createElement('div');display.className='fixture__single-value';
        display.textContent=option.textContent.trim();input.parentElement.append(display);
      }else input.value=option.textContent.trim();
      if(config.commit!=='open'){
        box.remove();input.setAttribute('aria-expanded','false');
        if(config.teardown)input.removeAttribute(config.link||'aria-controls');
      }
      if(config.commit==='false-collapse'){
        document.body.append(box);input.setAttribute('aria-expanded','false');
      }
    };
    if(config.delayCommit)setTimeout(commit,config.delayCommit);else commit();
  });
  return box;
};
window.openMenu=phase=>{
  if(config.phase&&config.phase!==phase)return;
  counts.opens++;
  if(config.noMenu)return;
  const run=()=>{
    let box=document.getElementById('choices-'+generation);
    if(!box)box=makeList();box.hidden=false;
    input.setAttribute('aria-expanded','true');
    if(!config.noLink)input.setAttribute(config.link||'aria-controls',box.id+(config.multipleIDs?' unrelated':''));
    if(config.stopOnOpen)allowed=false;
    if(config.swapLink)setTimeout(()=>input.setAttribute(config.link||'aria-controls','unrelated'),30);
    if(config.transientSwap){
      input.setAttribute(config.link||'aria-controls','unrelated');
      input.setAttribute(config.link||'aria-controls',box.id);
    }
  };
  if(config.delayOpen)setTimeout(run,config.delayOpen);else run();
};
input.addEventListener('focus',()=>{counts.focus++;openMenu('focus');});
input.addEventListener('click',()=>{counts.controlClicks++;openMenu('click');});
input.addEventListener('input',()=>counts.inputs++);
input.addEventListener('keydown',()=>counts.keys++);
window.closeMenu=()=>{
  document.getElementById('choices-'+generation)?.remove();
  input.setAttribute('aria-expanded','false');input.removeAttribute(config.link||'aria-controls');
  generation++;
};
'''


class ReviewedChoiceBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch(
                headless=True, **({'executable_path': EXECUTABLE} if EXECUTABLE else {}))
        except Exception:
            cls.playwright.stop()
            raise
        cls.sources = [(BASE / 'extension' / name).read_text()
                       for name in ('controls.js', 'reviewed-choice.js')]

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.context = self.browser.new_context(service_workers='block')
        self.page = self.context.new_page()
        self.errors = []
        self.traffic = []
        self.fixture = ''
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))

        def route(request):
            if request.request.url == ORIGIN + '/application' and request.request.method == 'GET':
                request.fulfill(content_type='text/html', body=self.fixture)
            else:
                self.traffic.append((request.request.method, request.request.url))
                request.abort()

        self.context.route('**/*', route)

    def tearDown(self):
        try:
            self.assertEqual(self.errors, [])
            self.assertEqual(self.traffic, [], 'No external or submission traffic is allowed')
        finally:
            self.context.close()

    def load(self, config=None, setup='', body=BODY):
        self.fixture = ('<!doctype html><html><head><title>Synthetic choice review</title></head><body>'
                        + body + '<script>window.config=' + json.dumps(config or {}) + ';'
                        + HARNESS + setup + '</script></body></html>')
        self.page.goto(ORIGIN + '/application')
        for source in self.sources:
            self.page.add_script_tag(content=source)

    def preview(self):
        return self.page.evaluate('''async()=>{
          const result=await RoleAtlasReviewedChoice.preview(document.getElementById('choice'),{guard});
          window.localPlan=result.plan;
          return {status:result.status,options:result.options,message:result.message};
        }''')

    def fill(self, answer='Yes', approved=True):
        return self.page.evaluate('''({answer,approved})=>RoleAtlasReviewedChoice.fill(localPlan,answer,{approved,guard})''',
                                  {'answer': answer, 'approved': approved})

    def counts(self):
        return self.page.evaluate('counts')

    def assert_safe(self, clicks=None):
        counts = self.counts()
        for key in ('inputs', 'keys', 'submits', 'resets', 'unrelated'):
            self.assertEqual(counts[key], 0, counts)
        self.assertTrue(all(query == '' for query in counts['queries']), counts)
        if clicks is not None:
            self.assertEqual(counts['optionClicks'], clicks, counts)

    def test_dynamic_link_and_exact_both_answers_react_empty_query(self):
        for link in ('aria-controls', 'aria-owns'):
            for phase in ('focus', 'click'):
                for answer in ('Yes', 'No'):
                    with self.subTest(link=link, phase=phase, answer=answer):
                        self.load({'link': link, 'phase': phase, 'teardown': True})
                        self.assertIsNone(self.page.locator('#choice').get_attribute(link))
                        result = self.preview()
                        self.assertEqual(result['status'], 'preview', result)
                        self.assertEqual(result['options'], ['Yes', 'No'])
                        self.assertIn('remain open', result['message'])
                        self.assert_safe(0)
                        result = self.fill(answer)
                        self.assertTrue(result['filled'], result)
                        self.assertEqual(self.page.locator('#choice').input_value(), '')
                        self.assertEqual(self.page.locator('.fixture__single-value').inner_text(), answer)
                        self.assertFalse(self.fill(answer)['filled'])
                        self.assert_safe(1)

    def test_delayed_menu_and_delayed_commit(self):
        self.load({'phase': 'click', 'delayOpen': 100, 'delayCommit': 180})
        self.assertEqual(self.preview()['status'], 'preview')
        result = self.fill('No')
        self.assertTrue(result['filled'], result)
        self.assert_safe(1)

    def test_initial_empty_association_and_conflicting_dual_links(self):
        self.load(setup="input.setAttribute('aria-controls','')")
        self.assertEqual(self.preview()['status'], 'preview')
        self.assertTrue(self.fill()['filled'])
        self.assert_safe(1)
        self.load(setup="input.setAttribute('aria-controls','choices-0');input.setAttribute('aria-owns','unrelated')")
        self.assertEqual(self.preview()['status'], 'manual')
        self.assert_safe(0)

    def test_reopen_teardown_new_list_and_options_same_review(self):
        self.load({'phase': 'click'})
        self.assertEqual(self.preview()['status'], 'preview')
        self.page.evaluate('closeMenu();document.getElementById("known").value="fixture@example.invalid"')
        result = self.fill('No')
        self.assertTrue(result['filled'], result)
        self.assertEqual(self.page.locator('#known').input_value(), 'fixture@example.invalid')
        self.assert_safe(1)

    def test_duplicate_nested_disabled_hidden_unsafe_and_unowned_menus(self):
        variants = [
            {'options': '<div role="option">Yes</div><div role="option">Yes</div>'},
            {'nested': True}, {'multi': True}, {'duplicateID': True}, {'otherOwner': True},
            {'multipleIDs': True}, {'noLink': True},
            {'options': '<div role="option" aria-disabled="true">Yes</div>'},
            {'options': '<button type="button" disabled role="option">Yes</button>'},
            {'options': '<div role="option" hidden>Yes</div><div role="option">No</div>'},
            {'options': '<a href="/unsafe" role="option">Yes</a>'},
            {'options': '<button role="option">Yes</button>'},
            {'options': '<button type="submit" role="option">Yes</button>'},
            {'options': '<button type="reset" role="option">Yes</button>'},
            {'options': '<div role="option">Yes<button type="button">Action</button></div>'},
            {'options': '<div role="option">Yes<input type="submit"></div>'},
            {'options': '<div role="option">Yes<span onclick="counts.unrelated++">Action</span></div>'},
            {'options': '<label for="reset" role="option">Yes</label>'},
            {'options': ''.join(f'<div role="option">Option {index}</div>' for index in range(51))},
        ]
        for config in variants:
            with self.subTest(config=config):
                self.load(config)
                result = self.preview()
                self.assertEqual(result['status'], 'manual', result)
                self.assert_safe(0)

    def test_explicit_button_option_is_safe(self):
        self.load({'options': '<button type="button" role="option">Yes</button><button type="button" role="option">No</button>'})
        self.assertEqual(self.preview()['status'], 'preview')
        self.assertTrue(self.fill()['filled'])
        self.assert_safe(1)

    def test_no_global_fallback_and_bounded_wait(self):
        self.load({'noMenu': True})
        result = self.page.evaluate('''async()=>{
          const start=performance.now();const result=await RoleAtlasReviewedChoice.preview(document.getElementById('choice'),{guard});
          return {...result,elapsed:performance.now()-start};
        }''')
        self.assertEqual(result['status'], 'manual', result)
        self.assertLess(result['elapsed'], 1500, result)
        self.assertLessEqual(self.counts()['controlClicks'], 1)
        self.assert_safe(0)

    def test_existing_display_multichips_query_readonly_and_unsupported(self):
        setups = [
            "input.value='Previously typed'",
            "input.parentElement.insertAdjacentHTML('beforeend','<div class=fixture__single-value>Existing</div>')",
            "input.setAttribute('aria-valuetext','Existing')",
            "input.parentElement.insertAdjacentHTML('beforeend','<div class=fixture__multi-value>Existing</div>')",
            "input.readOnly=true", "input.disabled=true", "input.hidden=true",
            "input.setAttribute('aria-readonly','true')", "input.setAttribute('aria-disabled','true')",
            "input.type='search'", "input.setAttribute('role','textbox')",
            "input.setAttribute('multiple','')",
            "input.parentElement.insertAdjacentHTML('beforeend','<input role=combobox>')",
        ]
        for setup in setups:
            with self.subTest(setup=setup):
                self.load(setup=setup)
                result = self.preview()
                self.assertEqual(result['status'], 'manual', result)
                self.assertEqual(self.counts()['opens'], 0)
                self.assert_safe(0)
        for markup in ('<button id="other" role="combobox">Select</button>',
                       '<div id="other" role="combobox" tabindex="0">Select</div>'):
            with self.subTest(markup=markup):
                self.load(setup=f"document.body.insertAdjacentHTML('beforeend',{json.dumps(markup)})")
                result = self.page.evaluate("RoleAtlasReviewedChoice.preview(document.getElementById('other'),{guard})")
                self.assertEqual(result['status'], 'manual', result)
                self.assert_safe(0)
        self.load(setup="window.shadowInput=input.cloneNode(true);const host=document.createElement('div');document.body.append(host);host.attachShadow({mode:'open'}).append(shadowInput)")
        self.assertEqual(self.page.evaluate('RoleAtlasReviewedChoice.preview(shadowInput,{guard})')['status'], 'manual')

    def test_changed_options_order_labels_and_new_disabled_choice_refuse(self):
        mutations = [
            "document.querySelector('#choices-0 [role=option]').textContent='Different'",
            "document.querySelector('#choices-0').append(document.querySelector('#choices-0 [role=option]'))",
            "document.querySelector('#choices-0 [role=option]').setAttribute('aria-disabled','true')",
            "closeMenu();config.options='<div role=option>Yes</div><div role=option>Different</div>'",
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.load()
                self.assertEqual(self.preview()['status'], 'preview')
                self.page.evaluate(mutation)
                self.assertFalse(self.fill()['filled'])
                self.assert_safe(0)

    def test_structural_signature_and_widget_replacement(self):
        mutations = [
            "input.name='other'", "input.id='other'", "input.type='search'",
            "input.setAttribute('role','textbox')", "input.required=true",
            "input.setAttribute('aria-required','false')", "input.setAttribute('aria-label','Different question')",
            "input.setAttribute('aria-labelledby','unrelated')", "input.setAttribute('maxlength','1')",
            "input.setAttribute('pattern','[0-9]+')", "input.setAttribute('data-metadata','changed')",
            "document.getElementById('question-label').textContent='Different question'",
            "document.getElementById('application').action='/different'",
            "document.getElementById('application').method='get'",
            "input.replaceWith(input.cloneNode(true))", "input.readOnly=true",
            "input.setAttribute('aria-valuetext','Existing')", "input.value='Existing'",
            "history.replaceState({},'', '/different-application')",
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.load()
                self.assertEqual(self.preview()['status'], 'preview')
                self.page.evaluate(mutation)
                result = self.fill()
                self.assertFalse(result['filled'], result)
                self.assert_safe(0)

    def test_guard_missing_false_throwing_and_stopping_after_await(self):
        self.load()
        for expression in ('{}', '{guard:()=>false}', '{guard:()=>{throw Error("stop")}}'):
            with self.subTest(expression=expression):
                result = self.page.evaluate(f"RoleAtlasReviewedChoice.preview(input,{expression})")
                self.assertEqual(result['status'], 'manual', result)
                self.assertEqual(self.counts()['opens'], 0)
        self.load({'delayOpen': 90, 'stopOnOpen': True, 'phase': 'click'})
        self.assertEqual(self.preview()['status'], 'manual')
        self.assert_safe(0)
        self.load()
        self.assertEqual(self.preview()['status'], 'preview')
        self.page.evaluate('allowed=false')
        self.assertFalse(self.fill()['filled'])
        self.assert_safe(0)

    def test_guard_after_click_cannot_claim_success_or_retry(self):
        self.load({'stopOnClick': True})
        self.assertEqual(self.preview()['status'], 'preview')
        self.assertFalse(self.fill()['filled'])
        self.page.evaluate('allowed=true')
        self.assertFalse(self.fill()['filled'])
        self.assert_safe(1)

    def test_association_changes_during_wait_and_transient_swap_refused(self):
        for config in ({'transientSwap': True},
                       {'transientSwap': True, 'phase': 'click', 'delayOpen': 50},
                       {'swapLink': True, 'options': '<div>Loading</div>'}):
            with self.subTest(config=config):
                self.load(config)
                result = self.preview()
                self.assertEqual(result['status'], 'manual', result)
                self.assert_safe(0)

    def test_open_menu_link_swap_and_option_replacement_during_fill_guard(self):
        self.load()
        self.assertEqual(self.preview()['status'], 'preview')
        self.page.evaluate('''()=>{
          const box=document.getElementById('choices-0').cloneNode(true);box.id='swapped';
          document.body.append(box);input.setAttribute('aria-controls','swapped');
        }''')
        self.assertFalse(self.fill()['filled'])
        self.assert_safe(0)
        self.load()
        self.assertEqual(self.preview()['status'], 'preview')
        self.page.evaluate('''()=>{
          window.guard=()=>{
            guardCalls++;
            if(!window.mutated){window.mutated=true;queueMicrotask(()=>{
              const box=document.getElementById('choices-0');box.replaceChildren(...[...box.children].map(node=>node.cloneNode(true)));
            });}
            return true;
          };guardCalls=0;
        }''')
        result = self.fill()
        self.assertFalse(result['filled'], result)
        self.assert_safe(0)

    def test_reopen_recreates_hidden_list_with_same_id(self):
        self.load()
        self.assertEqual(self.preview()['status'], 'preview')
        self.page.evaluate('''()=>{
          document.getElementById('choices-0').hidden=true;input.setAttribute('aria-expanded','false');
          input.blur();input.addEventListener('focus',()=>{
            document.getElementById('choices-0').remove();makeList();input.setAttribute('aria-expanded','true');
          });
        }''')
        self.assertTrue(self.fill()['filled'])
        self.assert_safe(1)

    def test_approval_local_plan_and_exact_answer_required(self):
        self.load()
        self.assertEqual(self.preview()['status'], 'preview')
        result = self.page.evaluate('RoleAtlasReviewedChoice.fill(JSON.parse(JSON.stringify(localPlan)),"Yes",{approved:true,guard})')
        self.assertFalse(result['filled'])
        self.assertFalse(self.fill(approved=False)['filled'])
        self.assertFalse(self.page.evaluate('RoleAtlasReviewedChoice.fill(localPlan,"Yes",{approved:true})')['filled'])
        self.assertTrue(self.fill()['filled'])
        self.assert_safe(1)
        for answer in ('yes', ' Yes ', 'Y', 'Yes please', ''):
            with self.subTest(answer=answer):
                self.load()
                self.assertEqual(self.preview()['status'], 'preview')
                self.assertFalse(self.fill(answer)['filled'])
                self.assert_safe(0)

    def test_unconfirmed_open_and_typed_only_not_success(self):
        for mode in ('none', 'open', 'typed-only', 'false-collapse', 'conflicting'):
            with self.subTest(mode=mode):
                self.load({'commit': mode})
                self.assertEqual(self.preview()['status'], 'preview')
                result = self.fill()
                self.assertFalse(result['filled'], result)
                self.assertFalse(self.fill()['filled'])
                self.assert_safe(1)

    def test_generic_selected_flag_and_value_commit(self):
        self.load({'commit': 'generic'})
        self.assertEqual(self.preview()['status'], 'preview')
        result = self.fill('No')
        self.assertTrue(result['filled'], result)
        self.assertEqual(self.page.locator('#choice').input_value(), 'No')
        self.assertTrue(self.page.evaluate('RoleAtlasControls.selectionConfirmed(input)'))
        self.assert_safe(1)

    def test_fifty_options_and_controls_reinjection(self):
        options = ''.join(f'<div role="option">{html.escape("Choice " + str(index))}</div>' for index in range(50))
        self.load({'options': options})
        result = self.preview()
        self.assertEqual(result['status'], 'preview', result)
        self.assertEqual(len(result['options']), 50)
        for source in self.sources:
            self.page.add_script_tag(content=source)
        self.assertTrue(self.fill('Choice 49')['filled'])
        self.assert_safe(1)


def main():
    global EXECUTABLE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executable', help='Explicit Chrome/Chromium binary; otherwise Playwright Chromium')
    args = parser.parse_args()
    EXECUTABLE = args.executable
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReviewedChoiceBrowser)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()
