const test = require('node:test');
const assert = require('node:assert/strict');
const {create, fromHistory} = require('../web/applied-jobs.js');
function storage() {
  const values = new Map();
  return {getItem: key => values.get(key), setItem: (key, value) => values.set(key, value)};
}
const job = {id: 'one', title: 'Engineer', apply_url: 'https://example.com/jobs/123?id=A'};
test('applied status survives refresh, aliases and tracking changes but not distinct requisitions', () => {
  const saved = storage();
  create(saved).mark(job);
  const next = create(saved);
  assert.ok(next.has(job));
  assert.ok(next.has({...job, id: 'new', aliases: ['one'], apply_url: 'https://different.example/jobs/one'}));
  assert.ok(next.has({...job, id: 'new', apply_url: job.apply_url + '&utm_source=feed#apply'}));
  assert.equal(next.has({...job, id: 'two', apply_url: 'https://example.com/jobs/123?id=B'}), false);
});
test('opened, filled, attempted and extension observations never count as submitted', () => {
  const saved = create(storage());
  for (const status of ['preparing', 'opened', 'filled', 'submission_attempted', 'submission_attempted_unconfirmed', 'failed']) {
    saved.ingest([{job, status, observations: [{event: 'submission_attempted_unconfirmed'}]}]);
    assert.equal(saved.has(job), false);
  }
  saved.ingest([{job, status: 'user_attested_submitted'}]);
  assert.ok(saved.has(job));
});
test('legacy URLs and archived workspace aliases resolve without title-only matching', () => {
  const saved = create(storage());
  saved.ingest([{job_url: job.apply_url, status: 'submitted'}]);
  assert.ok(saved.has(job));
  assert.equal(fromHistory({status: 'submitted', company_name: 'Example', job_title: 'Engineer'}), null);
  const withdrawn = create(storage());
  withdrawn.ingest([{job, aliases: ['legacy'], status: 'withdrawn', events: [{event: 'user_confirmed_submitted'}]}]);
  assert.ok(withdrawn.has({id: 'legacy'}));
});
test('Freshteam title routes and Ashby apply routes retain the same identity', () => {
  for (const [first, second] of [
    ['https://haptik.freshteam.com/jobs/abc/Old-Title', 'https://haptik.freshteam.com/jobs/abc/New-Title'],
    ['https://jobs.ashbyhq.com/example/abc/apply', 'https://jobs.ashbyhq.com/example/abc']
  ]) {
    const saved = create(storage());
    saved.mark({id:'old', apply_url: first});
    assert.ok(saved.has({id:'new', apply_url: second}));
  }
});
test('corrupt storage is ignored and failed saves do not falsely mark applied', () => {
  const saved = create({getItem: () => '{bad', setItem: () => {throw Error('Storage blocked');}});
  assert.equal(saved.has(job), false);
  assert.throws(() => saved.mark(job), /blocked/);
  assert.equal(saved.has(job), false);
});
test('another tab can import applied state without reloading an in-progress workspace', () => {
  const saved = storage(), first = create(saved), second = create(saved);
  first.mark(job);
  assert.equal(second.has(job), false);
  second.sync();
  assert.ok(second.has(job));
});
