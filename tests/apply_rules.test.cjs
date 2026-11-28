const test = require('node:test');
const assert = require('node:assert/strict');
const rules = require('../extension/rules.js');

test('supported exact HTTPS ATS hosts, not lookalikes or HTTP', () => {
  assert.equal(rules.supported('https://jobs.lever.co/example/job'), true);
  assert.equal(rules.supported('https://job-boards.greenhouse.io/example/jobs/123'), true);
  assert.equal(rules.supported('https://jobs.ashbyhq.com/example/123'), true);
  for (const url of ['https://jobs.lever.co.evil.invalid/', 'http://jobs.lever.co/example', 'https://www.linkedin.com/jobs', 'javascript:alert(1)']) assert.equal(rules.supported(url), false);
});
test('conservative labels never guess third-party details, salary or skill years', () => {
  assert.equal(rules.fieldKey('First Name *'), 'first_name');
  assert.equal(rules.fieldKey('last_name'), 'last_name');
  assert.equal(rules.fieldKey('Notice period (days)'), 'notice_days');
  assert.equal(rules.fieldKey('Years of full-time experience'), 'full_time_years');
  for (const label of ['Manager email', 'Reference full name', 'Current CTC', 'Expected salary', 'Years of Python experience', 'Total experience', 'Why join us?', 'Are you authorized to work here?', 'Disability', 'Password']) assert.equal(rules.fieldKey(label), null);
  assert.equal(rules.fieldKey('Manager email', 'email'), null);
  assert.equal(rules.fieldKey('Email', '', 'Emergency contact'), null);
  assert.equal(rules.fieldKey('First Name', '', 'Reference'), null);
  assert.equal(rules.fieldKey('Name'), null);
});
test('profile validates zeros and fractions without inventing missing fields', () => {
  const value = rules.validateProfile({schema_version:1,fields:{notice_days:0,full_time_years:0.5,salary:500000}});
  assert.deepEqual(value.fields, {full_time_years:'0.5',notice_days:'0'});
  assert.throws(() => rules.validateProfile({schema_version:1,fields:{notice_days:-1}}));
  assert.throws(() => rules.validateProfile({schema_version:1,fields:{full_time_years:'Infinity'}}));
  assert.throws(() => rules.validateProfile({schema_version:1,fields:{first_name:{nested:'bad'}}}));
  assert.throws(() => rules.validateProfile({fields:{email:'fixture@example.invalid'}}));
});
