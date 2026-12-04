const test = require('node:test');
const assert = require('node:assert/strict');
const rules = require('../extension/rules.js');

test('Greenhouse current-city label maps without confusing preferred or historical places',()=>{
  assert.equal(rules.matchField({label:'Location (City)*'}).key,'city');
  for(const context of ['Preferred job location','Previous employer address','School address'])assert.equal(rules.matchField({label:'Location (City)*',context}).key,null);
  for(const label of ['Are you able to legally work in the region you are applying for?','Are you legally able to work in India?','Are you eligible to legally work?'])assert.equal(rules.matchField({label}).blocked,true);
});

test('current-employer notice period proposes only the saved notice with individual review',()=>{
  for(const label of ['What is your official notice period with your current employer?','Notice period in days with your current employer','Your notice period at your current employer in months']){
    const match=rules.matchField({label});
    assert.equal(match.key,'notice_days',label);
    assert.ok(match.confidence<.9,label);
    assert.match(match.reason,/does not confirm an employer/);
  }
  assert.equal(rules.matchField({ariaLabel:'What is your official notice period with your current employer?'}).key,'notice_days');
  for(const field of [
    {label:'Notice period with your previous employer'},
    {label:'What is your official notice period with your current employer?',context:'Previous employment'},
    {label:'What is your official notice period with your current employer?',name:'expectedSalary'},
    {label:'Notice period with your current employer and permission to contact them'},
    {label:'Will you agree to shorten your notice period with your current employer?'},
    {label:'Current employer email',autocomplete:'email'},
  ])assert.equal(rules.matchField(field).key,null,JSON.stringify(field));
});

test('decorated current-city choices require the saved state and country and remain unique',()=>{
  const options=texts=>texts.map((text,index)=>({text,value:String(index)}));
  const context={state:'Telangana',country:'India'};
  const target='Hyderabad, Telangana, India';
  assert.equal(rules.optionMatch('city','Hyderabad',options([target,'Hyderabad, Sindh, Pakistan']),context).text,target);
  for(const missing of [{},{state:'Telangana'},{country:'India'},{state:'Sindh',country:'India'},{state:'Telangana',country:'Pakistan'}])assert.equal(rules.optionMatch('city','Hyderabad',options([target]),missing),null);
  for(const choices of [[target,target],['Secunderabad, Telangana, India'],['Hyderabad, India'],['Hyderabad, Telangana, India, Asia'],['Hyderabad - Telangana - India'],['Greater Hyderabad, Telangana, India']])assert.equal(rules.optionMatch('city','Hyderabad',options(choices),context),null);
  assert.equal(rules.optionMatch('city','Hyderabad',[{text:target,value:'disabled',disabled:true}],context),null);
});

test('site-independent HTTPS forms, not known ATS lookalikes or insecure pages', () => {
  assert.equal(rules.supported('https://jobs.lever.co/example/job'), true);
  assert.equal(rules.supported('https://job-boards.greenhouse.io/example/jobs/123'), true);
  assert.equal(rules.supported('https://jobs.ashbyhq.com/example/123'), true);
  assert.equal(rules.supported('https://careers.example.invalid/application'),true);
  assert.equal(rules.supported('https://www.linkedin.com/jobs'),true);
  for (const url of ['https://jobs.lever.co.evil.invalid/', 'http://jobs.lever.co/example', 'javascript:alert(1)', 'https://user:pass@example.invalid']) assert.equal(rules.supported(url), false);
});

test('compound country/dial labels require both saved facts and a unique option',()=>{
  const choices=[{text:'India +91',value:'india'},{text:'United States +1',value:'us'},{text:'Canada +1',value:'canada'}];
  assert.equal(rules.optionMatch('country','India',choices,{phone_country_code:'+91'}).value,'india');
  assert.equal(rules.optionMatch('country','India',choices),null);
  assert.equal(rules.optionMatch('country','India',choices,{phone_country_code:'+1'}),null);
  assert.equal(rules.optionMatch('country','India',[...choices,{text:'India+91',value:'duplicate'}],{phone_country_code:'+91'}),null);
  assert.equal(rules.optionMatch('country','India',[{text:'India (+91)',value:'parentheses'}],{phone_country_code:'+91'}).value,'parentheses');
  assert.equal(rules.optionMatch('country','India',[{text:'India remote +91',value:'wrong'}],{phone_country_code:'+91'}),null);
  assert.equal(rules.optionMatch('phone_country_code','+1',choices),null);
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
  assert.deepEqual(value.fields, {full_time_years:'0.5',notice_days:'0',full_time_months:'6'});
  assert.throws(() => rules.validateProfile({schema_version:1,fields:{notice_days:-1}}));
  assert.throws(() => rules.validateProfile({schema_version:1,fields:{full_time_years:'Infinity'}}));
  assert.throws(() => rules.validateProfile({schema_version:1,fields:{first_name:{nested:'bad'}}}));
  assert.throws(() => rules.validateProfile({fields:{email:'fixture@example.invalid'}}));
});
test('field signals match aliases, autocomplete and candidate context with conflict protection',()=>{
  assert.equal(rules.matchField({label:'Given name (required)'}).key,'first_name');
  assert.equal(rules.matchField({label:'LinkedIn Profile URL (optional)'}).key,'linkedin');
  assert.equal(rules.matchField({label:'Name',context:'Personal details'}).key,'full_name');
  assert.equal(rules.matchField({name:'firstName'}).key,'first_name');
  assert.ok(rules.matchField({name:'firstName'}).confidence<.9);
  assert.equal(rules.matchField({label:'First name',autocomplete:'family-name'}).key,null);
  assert.equal(rules.matchField({label:'Your surname'}).key,'last_name');
  assert.equal(rules.matchField({label:'Years of full-time professional experience'}).key,'full_time_years');
  assert.equal(rules.matchField({label:'Total experience',name:'full_time_years'}).key,null);
  assert.equal(rules.matchField({label:'Years of Python experience',name:'full_time_years'}).key,null);
  assert.equal(rules.matchField({label:'First name',name:'references[0].first_name'}).blocked,true);
  assert.equal(rules.matchField({label:'Country of birth',name:'country'}).blocked,true);
  assert.equal(rules.matchField({label:'Preferred city'}).key,null);
});
test('dropdown matching handles explicit units and unique options without rounding',()=>{
  const options=texts=>texts.map((text,index)=>({text,value:String(index+1),disabled:false}));
  assert.equal(rules.optionMatch('country','India',options(['Select country','India','USA'])).text,'India');
  assert.equal(rules.optionMatch('degree','Bachelor of Technology',options(['B.Tech','MBA'])).text,'B.Tech');
  assert.equal(rules.optionMatch('field_of_study','Electronics and Communication Engineering',options(['ECE','CSE'])).text,'ECE');
  assert.equal(rules.optionMatch('full_time_years','0.5',options(['0 years','1 year'])),null);
  assert.equal(rules.optionMatch('full_time_years','0.5',options(['0–1 years','1–2 years'])).text,'0–1 years');
  assert.equal(rules.optionMatch('full_time_years','1',options(['0–1 years','1–2 years'])),null);
  assert.equal(rules.optionMatch('notice_days','0',options(['Immediate','30 days'])).text,'Immediate');
  assert.equal(rules.optionMatch('country','India',options(['India','India'])),null);
});
test('profile derivations remain explicit and reject conflicting experience',()=>{
  const value=rules.validateProfile({schema_version:1,fields:{phone:'+91 0000000000',phone_country_code:'+91',full_time_months:6}});
  assert.equal(value.fields.national_phone,'0000000000');
  assert.equal(value.fields.full_time_years,'0.5');
  assert.throws(()=>rules.validateProfile({schema_version:1,fields:{full_time_years:.5,full_time_months:12}}));
});
test('full-time skill and internship experience cannot become total work experience',()=>{
  for(const label of ['Years of full-time Python experience','Full-time relevant experience in years','Full-time internship experience in months','Full-time experience using Kubernetes in years']){
    assert.equal(rules.matchField({label,name:'full_time_years'}).key,null,label);
  }
  assert.equal(rules.matchField({ariaLabel:'Years of Python experience',name:'full_time_years'}).key,null);
  assert.equal(rules.matchField({label:'Years of full-time experience',context:'Python skills'}).key,null);
  assert.equal(rules.fieldKey('Full-time work experience in months'),'full_time_months');
  assert.equal(rules.fieldKey('Years of full-time professional experience'),'full_time_years');
});
test('sensitive and third-party questions stay blocked across accessibility and metadata',()=>{
  for(const field of [
    {ariaLabel:'Expected pay',autocomplete:'email'},
    {label:'Email',name:'currentSalary'},
    {labelledBy:'Annual remuneration',name:'full_name'},
    {placeholder:'Referee email',type:'email'},
    {label:'Email',context:'Professional referees'},
    {label:'First name',id:'ref_1_first_name'},
    {ariaLabel:'I agree to the declaration',name:'full_name'},
  ]){
    const result=rules.matchField(field);
    assert.equal(result.key,null,JSON.stringify(field));
    assert.equal(result.blocked,true,JSON.stringify(field));
  }
});
test('non-current and institution locations never receive the current candidate address',()=>{
  for(const field of [
    {label:'Permanent city',autocomplete:'address-level2'},
    {label:'Address line 2',autocomplete:'address-line1'},
    {label:'Full postal address',autocomplete:'street-address'},
    {ariaLabel:'Preferred city',autocomplete:'address-level2'},
    {label:'City',context:'University address',autocomplete:'address-level2'},
    {label:'Postal code',context:'Previous address',autocomplete:'postal-code'},
  ]) assert.equal(rules.matchField(field).key,null,JSON.stringify(field));
  assert.equal(rules.fieldKey('Address line 1'),'address_line1');
  assert.equal(rules.fieldKey('Current city'),'city');
  assert.equal(rules.matchField({label:'Preferred name',autocomplete:'name'}).key,null);
});
test('education scope and graduation components do not substitute unrelated profile values',()=>{
  for(const field of [
    {label:'Name',context:'University details',autocomplete:'name'},
    {label:'Degree',context:'Secondary school'},
    {label:'Institution',context:'Masters education'},
    {label:'Year of passing',context:'Higher secondary school'},
    {label:'Graduation month',name:'graduation_year'},
    {label:'Expected graduation year',name:'graduation_year'},
  ])assert.equal(rules.matchField(field).key,null,JSON.stringify(field));
  assert.equal(rules.fieldKey('University name'),'institution');
  assert.equal(rules.fieldKey('Degree'),'degree');
  assert.equal(rules.fieldKey('Graduation year'),'graduation_year');
  assert.equal(rules.optionMatch('graduation_year','2025',[{text:'2025 months',value:'wrong'}]),null);
});
