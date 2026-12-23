const test = require('node:test');
const assert = require('node:assert/strict');
const rules = require('../extension/rules.js');

test('common Workday contact and education labels use separate saved fields', () => {
  assert.equal(rules.fieldKey('Given Name(s)*'), 'first_name');
  assert.equal(rules.fieldKey('Given Names'), 'first_name');
  assert.equal(rules.fieldKey('Reference given name(s)'), null);
  assert.equal(rules.fieldKey('Address Line 2'), 'address_line2');
  assert.equal(rules.fieldKey('School or University'), 'institution');
  assert.equal(rules.fieldKey('Country Phone Code'), 'phone_country_code');
  assert.equal(rules.fieldKey('Portfolio URL'), 'portfolio');
  assert.equal(rules.matchField({label:'Website'}).key, 'portfolio');
  assert.ok(rules.matchField({label:'Website'}).confidence < .9);
  assert.equal(rules.fieldKey('CGPA (out of 10)'), 'gpa');
  assert.equal(rules.fieldKey('Earliest available start date'), 'available_start_date');
  assert.equal(rules.matchField({label:'Address Line 2',autocomplete:'address-line1'}).key, null);
  assert.equal(rules.optionMatch('phone_country_code','+91',[{value:'IN',text:'India (+91)'},{value:'US',text:'United States (+1)'}]).value,'IN');
  assert.equal(rules.optionMatch('phone_country_code','+1',[{value:'US',text:'United States (+1)'},{value:'CA',text:'Canada (+1)'}]),null);
});

test('current employment is never substituted into previous or generic company records', () => {
  assert.equal(rules.fieldKey('Current employer'), 'current_employer');
  assert.equal(rules.fieldKey('Current job title'), 'current_job_title');
  for (const field of [{label:'Company',name:'current_employer'},{label:'Current employer',context:'Previous work experience'},{label:'Reference company'},{label:'Work authorization'},{label:'Expected salary'}]) {
    assert.equal(rules.matchField(field).key, null);
  }
});

test('grade/date profile values are validated rather than inferred', () => {
  assert.equal(rules.validateProfile({schema_version:1,fields:{available_start_date:'2026-12-10',gpa:8.4,gpa_scale:10}}).fields.gpa,'8.4');
  assert.throws(() => rules.validateProfile({schema_version:1,fields:{available_start_date:'2026-02-30'}}));
  assert.throws(() => rules.validateProfile({schema_version:1,fields:{gpa_scale:0}}));
});
