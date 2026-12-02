const test=require('node:test'),assert=require('node:assert/strict');
const rules=require('../extension/rules.js');
test('history preserves order and confirmation; no automatic promotion or experience summation',()=>{
  const profile=rules.validateProfile({schema_version:1,fields:{full_time_months:'6'},records:{employment:[{id:'first',company:'Fixture One',title:'Engineer',confirmed:false},{id:'second',company:'Fixture Two',title:'Intern',confirmed:true,employment_type:'internship',start_month:'2024-01',end_month:'2024-07'}],education:[]}});
  assert.equal(profile.fields.full_time_years,'0.5');assert.equal(profile.records.employment[0].confirmed,false);assert.equal(profile.records.employment[1].id,'second');
});
test('history validates dates, record identity, status and explicit scale',()=>{
  const seed={id:'first',company:'Fixture',title:'Engineer',confirmed:true};
  for(const change of [{start_month:'2025-13'},{start_month:'2025-05',end_month:'2024-01'},{current:true,end_month:'2025-12'},{confirmed:'yes'},{employment_type:'guess'},{company:''}])assert.throws(()=>rules.validateProfile({schema_version:1,fields:{first_name:'Fixture'},records:{employment:[{...seed,...change}]}}));
  assert.throws(()=>rules.validateProfile({schema_version:1,fields:{first_name:'Fixture'},records:{education:[{id:'school',confirmed:true,institution:'School',degree:'B.Tech',gpa:11,gpa_scale:10}]}}));
});
test('explicit GitHub/portfolio alternatives differ from ambiguous unrelated links',()=>{
  const match=rules.matchField({label:'Github/Portfolio URL (optional)',type:'url'});
  assert.equal(match.key,'portfolio');assert.deepEqual(match.alternatives,['github']);
  assert.equal(rules.matchField({label:'GitHub or Portfolio URL',type:'url'}).key,'portfolio');
  assert.equal(rules.matchField({label:'Employer Github/Portfolio URL',type:'url'}).key,null);
});
