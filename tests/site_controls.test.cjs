const test=require('node:test');
const assert=require('node:assert/strict');
const controls=require('../web/site-controls.js');

test('the assistant conversation entry point parses before any browser setup',()=>{
  const {Script}=require('node:vm');
  const {readFileSync}=require('node:fs');
  assert.doesNotThrow(()=>new Script(readFileSync(require.resolve('../web/assistant-conversation.js'),'utf8')));
});

test('checkbox values are explicit, not guessed from arbitrary truthy strings',()=>{
  assert.equal(controls.booleanValue('false'),false);
  assert.equal(controls.booleanValue('YES'),true);
  assert.equal(controls.booleanValue(false),false);
  for(const value of ['',null,'maybe',1,'select all'])assert.throws(()=>controls.booleanValue(value));
});
test('dropdown choices preserve exact values and reject unavailable or ambiguous labels',()=>{
  const options=[{value:'0',label:'Fresher'},{value:'1',label:'Up to 1 year'},{value:'3',label:'Unavailable',disabled:true}];
  assert.equal(controls.choice(options,'0'),'0');
  assert.equal(controls.choice(options,'up to 1 year'),'1');
  assert.throws(()=>controls.choice(options,'3'));
  assert.throws(()=>controls.choice(options,'1 year'));
  assert.throws(()=>controls.choice([{value:'a',label:'Same'},{value:'b',label:'Same'}],'Same'));
});

test('request-ranked metadata reaches later tabs and generated controls without copying field values',()=>{
  const values=Array.from({length:250},(_,index)=>({target:'job-'+index,label:'Open listing',tab:'jobs',type:'button',value:'private saved answer'}));
  values.push({target:'generated-900',label:'Refresh employer coverage',tab:'sources',type:'button',value:'private key'});
  const result=controls.snapshot(values,'Refresh employer coverage','jobs');
  assert.equal(result[0].target,'generated-900');
  assert.ok(result.length<=160);
  assert.ok(!JSON.stringify(result).includes('private'));
  assert.ok(result.every(item=>!Object.hasOwn(item,'value')));
});

test('dropdown snapshots keep exact later options and disclose incomplete choice lists',()=>{
  const options=Array.from({length:125},(_,index)=>({value:String(index),label:'Region '+index}));
  options[124]={value:'north-eastern-region',label:'Arunachal Pradesh'};
  const [result]=controls.snapshot([{target:'region',label:'Office region',type:'select',options}], 'Choose Arunachal Pradesh');
  assert.equal(result.options[0].value,'north-eastern-region');
  assert.equal(result.options.length,100);
  assert.equal(result.options_total,125);
  assert.equal(result.options_truncated,true);
});

test('metadata byte budget handles multibyte labels without truncating option values',()=>{
  const values=Array.from({length:200},(_,index)=>({target:'choice-'+index,label:'地'.repeat(180),type:'select',options:Array.from({length:50},(_,choice)=>({value:'v'.repeat(190)+choice,label:'地'.repeat(60)}))}));
  const result=controls.snapshot(values);
  assert.ok(new TextEncoder().encode(JSON.stringify(result)).length<=24000);
  assert.ok(result.length>0);
  for(const item of result){assert.equal(item.options_total,50);for(const option of item.options)assert.ok(option.value.startsWith('v'.repeat(190)));}
});

test('active tab breaks equal relevance and duplicate control references are omitted',()=>{
  const result=controls.snapshot([{target:'one',label:'Search',tab:'jobs'},{target:'two',label:'Search',tab:'sources'},{target:'two',label:'Duplicate',tab:'sources'}],'search','sources');
  assert.equal(result[0].target,'two');
  assert.equal(result.length,2);
});
