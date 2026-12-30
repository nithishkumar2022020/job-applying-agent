const test=require('node:test');
const assert=require('node:assert/strict');
const handoff=require('../web/outreach-handoff.js');
const job={id:'job-1',company:'Fixture Company',title:'Python Engineer',apply_url:'https://careers.example.com/jobs/123',active:true,status:'shortlisted'};

test('handoff transfers only public selected-job metadata and is stable across visits',async()=>{
  const first=await handoff.prepare({...job,profile:{email:'private@example.invalid'},answers:['private'],documents:['resume.pdf'],token:'private'});
  const second=await handoff.prepare(job);
  assert.deepEqual(first,second);
  assert.deepEqual(Object.keys(first.snapshot),handoff.keys);
  assert.equal(first.snapshot.job_id,job.id);
  assert.match(first.snapshot.application_id,/^selection_[a-f0-9]{24}$/);
  assert.ok(Number.isSafeInteger(first.snapshot.source_revision));
  const target=new URL(first.url);
  assert.equal(target.origin,'http://127.0.0.1:8021');assert.equal(target.search,'');
  assert.deepEqual(JSON.parse(decodeURIComponent(target.hash.split('=')[1])),first.snapshot);
  assert.ok(!JSON.stringify(first).includes('private'));
});

test('metadata revisions change without claiming a new application or submission',async()=>{
  const first=await handoff.prepare(job),second=await handoff.prepare({...job,title:'Graduate Python Engineer'});
  assert.equal(first.snapshot.application_id,second.snapshot.application_id);
  assert.notEqual(first.snapshot.source_revision,second.snapshot.source_revision);
  assert.ok(!('submitted' in second.snapshot));
});

test('private, local, ambiguous and tracking URLs require review rather than being stripped',async()=>{
  for(const apply_url of ['http://careers.example.com/jobs/1','https://127.0.0.1/jobs/1','https://2130706433/jobs/1','https://[::1]/jobs/1','https://careers.local/jobs/1','https://careers.corp/jobs/1','https://careers.example.com:8443/jobs/1','https://user:secret@careers.example.com/jobs/1','https://careers.example.com/jobs/1#apply','https://careers.example.com/jobs/1?token=secret','https://careers.example.com/jobs/1?gh_src=tracking','https://careers.example.com/jobs/1?id=1&ID=2','https://careers.example.com/jobs/%2565mail/name','https://careers.example.com/jobs/one%2520two']){
    await assert.rejects(handoff.prepare({...job,apply_url}),undefined,apply_url);
  }
});

test('documented public ATS identifiers remain intact',async()=>{
  const apply_url='https://careers.example.com/jobdetails?id=AIOC-S01665346_en&lang=en';
  const result=await handoff.prepare({...job,apply_url});assert.equal(result.snapshot.posting_url,apply_url);
});

test('archived/excluded jobs, oversized or private-shaped identities are rejected',async()=>{
  for(const candidate of [{...job,active:false},{...job,status:'excluded'},{...job,id:'https://private.example/jobs/1'},{...job,id:'x'.repeat(101)},{...job,company:'Fixture\nSender'},{...job,title:'x'.repeat(201)}])await assert.rejects(handoff.prepare(candidate));
});

test('oversized encoded fragments do not create unusable local links',async()=>{
  await assert.rejects(handoff.prepare({...job,apply_url:'https://careers.example.com/jobs/'+'界'.repeat(1800)}),/too large/);
});

test('ResumeMaker local UI handoff link targets port 5173 and rejects non-loopback origins',async()=>{
  const prepared=await handoff.prepare(job);
  const rmTarget=new URL(prepared.resumeMakerUrl);
  assert.equal(rmTarget.origin,'http://localhost:5173');
  assert.deepEqual(JSON.parse(decodeURIComponent(rmTarget.hash.split('=')[1])),prepared.snapshot);
  const direct=await handoff.prepareResumeMaker(job,'http://127.0.0.1:5173');
  assert.equal(new URL(direct.url).origin,'http://127.0.0.1:5173');
  await assert.rejects(handoff.prepareResumeMaker(job,'https://evil.example.com'));
});
