const test = require('node:test');
const assert = require('node:assert/strict');
const controls = require('../extension/controls.js');

test('adapted platform detection checks host boundaries and never implies form support', () => {
  const root = {querySelector: () => null};
  assert.equal(controls.platform('https://tenant.myworkdayjobs.com/careers', root), 'workday');
  assert.equal(controls.platform('https://jobs.ashbyhq.com/company/role', root), 'ashby');
  assert.equal(controls.platform('https://jobs.ashbyhq.com.attacker.invalid/company', root), 'custom');
  assert.equal(controls.platform('https://employer.invalid/apply', {querySelector: selector => selector === '[data-automation-id]' ? {} : null}), 'workday');
});

test('populated custom menus are not treated as empty', () => {
  const button = (textContent, value = null) => ({textContent, getAttribute: () => value});
  assert.equal(controls.dropdownEmpty(button('Select country')), true);
  assert.equal(controls.dropdownEmpty(button('India')), false);
  assert.equal(controls.dropdownEmpty(button('Select country', 'India')), false);
});
