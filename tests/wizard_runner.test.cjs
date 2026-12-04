const test=require('node:test');
const assert=require('node:assert/strict');
const {create}=require('../extension/wizard-runner.js');

const revision='a'.repeat(64);
const profile={full_name:'Approved Fixture Person',email:'private-person@fixture.invalid',experience_years:4};
const finalResult={state:'final_review',filled:2,rows_added:0,missing:[],message:'Review before submitting.'};

function deferred(){
  let resolve;
  const promise=new Promise(done=>{resolve=done;});
  return {promise,resolve};
}

async function until(read,predicate,label='expected runner state'){
  for(let attempt=0;attempt<200;attempt++){
    const value=await read();
    if(predicate(value))return value;
    await new Promise(resolve=>setTimeout(resolve,1));
  }
  assert.fail('Timed out waiting for '+label);
}

function fixture(){
  const data={},writes=[],requests=[],loads=[],answerFills=[],answerRequests=[],documentRequests=[],documentUploads=[];
  const tab={id:42,windowId:3,active:true,status:'complete',url:'https://careers.fixture.invalid/apply?candidate=private-token'};
  const item={data,writes,requests,loads,answerFills,answerRequests,documentRequests,documentUploads,tab,view:{document_nonce:'doc1',current_step:'Contact'},focused:true,granted:true,disabled:false,visible:true,time:1000};
  const api={
    runtime:{id:'a'.repeat(32),getURL:path=>'chrome-extension://'+'a'.repeat(32)+'/'+path},
    storage:{
      session:{
        get:async key=>structuredClone(key===null?data:{[key]:data[key]}),
        set:async values=>{writes.push(structuredClone(values));Object.assign(data,structuredClone(values));},
        remove:async key=>{delete data[key];}
      },
      local:{get:async()=>({roleatlasDisabledSites:item.disabled?[new URL(tab.url).origin]:[]})}
    },
    tabs:{query:async()=>item.visible?[structuredClone(tab)]:[]},
    windows:{get:async()=>({focused:item.focused})},
    permissions:{contains:async()=>item.granted},
    scripting:{executeScript:async request=>{
      assert.equal(request.target.tabId,42);
      if(request.files){loads.push(structuredClone(request.files));return [];}
      const source=request.func.toString();
      if(source.includes('navigationContext'))return [{result:structuredClone(item.view)}];
      if(source.includes('RoleAtlasWizard.inspect')&&item.inspect)return [{result:item.inspect()}];
      if(source.includes('cancel')){item.cancelled=true;return [];}
      if(source.includes('RoleAtlasAnswerRuntime.scan'))return [{result:structuredClone(item.scan)}];
      if(source.includes('RoleAtlasAnswerRuntime.fill')){answerFills.push(structuredClone(request.args[0]));return [{result:structuredClone(item.answerResult||{status:'review_required',filled:['Approved project'],skipped:[]})}];}
      if(source.includes('RoleAtlasDocumentRun.preview'))return [{result:structuredClone(item.uploadPlan)}];
      if(source.includes('RoleAtlasDocumentRun.prepare'))return [{result:{status:'preview',token:'attachment-token',approval_id:item.receipt.approval_id,job_url:item.tab.url,variant:request.args[0].variant,...item.receipt.files[request.args[0].variant]}}];
      if(source.includes('RoleAtlasDocumentRun.attach')){documentUploads.push(structuredClone(request.args[0]));return [{result:await item.upload(request.args[0])}];}
      assert.match(source,/RoleAtlasWizard\.run/);
      const payload=structuredClone(request.args[0]);
      requests.push(payload);
      return [{result:await item.run(payload)}];
    }}
  };
  item.api=api;
  item.getProfile=async()=>({profile:structuredClone(profile),revision});
  item.makeRunner=()=>create(api,{profile:()=>item.getProfile(),now:()=>item.time,request:async(path,body)=>{answerRequests.push({path,body});return item.answerService(path,body);},documentRequest:async(action,body,binary)=>{documentRequests.push({action,body,binary});return item.documentService(action,body,binary);}});
  item.runner=item.makeRunner();
  item.run=async()=>structuredClone(finalResult);
  item.toolbar={id:api.runtime.id,url:api.runtime.getURL('popup.html')};
  item.source=()=>({id:api.runtime.id,frameId:0,url:tab.url,tab:{id:42}});
  item.start=(extra={})=>item.runner.handle({type:'roleatlas-wizard-start',tab_id:42,approved:true,...extra},item.toolbar);
  item.checkpoint=(payload,extra={},sender=item.source())=>item.runner.handle({
    type:'roleatlas-wizard-checkpoint',session_id:payload.checkpoint_id,document_nonce:'doc1',
    next_step:'Education',next_url:null,filled:2,rows_added:0,...extra
  },sender);
  item.terminal=()=>until(()=>item.runner.read(42),record=>record&&['paused','finished'].includes(record.phase));
  return item;
}

test('approved toolbar start fills one bounded step and stops at final review without a submission request',async()=>{
  const item=fixture();
  assert.equal((await item.start()).running,true);
  const record=await item.terminal();
  assert.equal(record.phase,'finished');
  assert.equal(record.filled,2);
  assert.equal(await item.runner.running(42),false);
  assert.deepEqual(item.loads[0],['rules.js','controls.js','autofill.js','wizard.js']);
  assert.equal(item.requests.length,1);
  assert.deepEqual(item.requests[0],{
    profile,approved:true,max_steps:1,single_step:true,allow_history_rows:false,
    max_history_rows:5,checkpoint_id:record.id,allow_next:true
  });
  await item.runner.updated(42,{status:'complete'});
  assert.equal(item.requests.length,1);
  await item.runner.removed(42);
  assert.equal(await item.runner.read(42),undefined);
});

test('SPA checkpoints confirm the expected step and enforce five Next clicks and five history rows',async()=>{
  const item=fixture();
  item.run=async payload=>{
    if(!payload.allow_next){
      assert.deepEqual(await item.checkpoint(payload),{accepted:false});
      return {...finalResult,filled:0};
    }
    assert.deepEqual(await item.checkpoint(payload,{rows_added:payload.max_history_rows+1}),{accepted:false});
    const step='Education '+item.requests.length;
    assert.deepEqual(await item.checkpoint(payload,{next_step:step,rows_added:1}),{accepted:true});
    item.view.current_step=step;
    return {state:'step_advanced',filled:2,rows_added:1};
  };
  await item.start({allow_history_rows:true});
  const record=await item.terminal();
  assert.equal(record.phase,'finished');
  assert.equal(record.clicks,5);
  assert.equal(record.rows_added,5);
  assert.equal(record.filled,10);
  assert.equal(item.requests.length,6);
  assert.deepEqual(item.requests.map(request=>request.max_history_rows),[5,4,3,2,1,0]);
  assert.deepEqual(item.requests.map(request=>request.allow_next),[true,true,true,true,true,false]);
  assert.ok(item.requests.every(request=>request.allow_history_rows===true&&request.single_step&&request.max_steps===1));
});

test('profile revision changes pause before page execution',async()=>{
  const item=fixture();
  let calls=0;
  item.getProfile=async()=>({profile,revision:++calls===1?revision:'b'.repeat(64)});
  await item.start();
  const record=await item.terminal();
  assert.match(record.message,/profile changed/i);
  assert.equal(item.requests.length,0);
});

test('saved-profile widget choices require an explicit per-run scope',async()=>{
  for(const allowed of [false,true]){
    const item=fixture();await item.start({allow_profile_choices:allowed});await item.terminal();
    assert.equal(item.requests[0].allow_profile_choices,allowed?true:undefined);
  }
});

for(const [name,change,reason] of [
  ['inactive tab',item=>{item.visible=false;},/no longer active/i],
  ['different active tab',item=>{item.tab.id=99;},/no longer active/i],
  ['unfocused window',item=>{item.focused=false;},/not focused/i],
  ['ungranted origin',item=>{item.granted=false;},/not granted/i],
  ['disabled site',item=>{item.disabled=true;},/disabled/i]
]){
  test(name+' cannot start or continue assistance',async()=>{
    const denied=fixture();
    change(denied);
    await assert.rejects(denied.start(),reason);
    assert.equal(await denied.runner.read(42),undefined);
    assert.equal(denied.requests.length,0);
    const item=fixture();
    let calls=0;
    item.getProfile=async()=>{
      if(++calls===1)change(item);
      return {profile,revision};
    };
    await item.start();
    assert.match((await item.terminal()).message,reason);
    assert.equal(item.requests.length,0);
  });
}

for(const stage of ['start','pump']){
  test('stop during '+stage+' profile await never resurrects the run',async()=>{
    const item=fixture(),gate=deferred(),entered=deferred();
    let calls=0;
    item.getProfile=async()=>{
      calls++;
      if(calls===(stage==='start'?1:2)){entered.resolve();await gate.promise;}
      return {profile,revision};
    };
    const start=item.start();
    await entered.promise;
    if(stage==='pump')await start;
    await item.runner.handle({type:'roleatlas-wizard-stop',tab_id:42},item.toolbar);
    gate.resolve();
    const response=await start;
    if(stage==='start')assert.match(response.error,/stopped/i);
    await until(()=>calls,number=>number>0);
    await new Promise(resolve=>setTimeout(resolve,15));
    const record=await item.runner.read(42);
    assert.ok(!await item.runner.running(42));
    assert.ok(!record||record.phase==='paused');
    assert.equal(item.requests.length,0);
    assert.ok(!item.writes.some(write=>Object.values(write).some(value=>value.phase==='executing')));
  });
}

test('a restarted worker pauses an interrupted executing phase without replaying it',async()=>{
  const item=fixture(),entered=deferred(),gate=deferred();
  item.run=async()=>{entered.resolve();await gate.promise;return finalResult;};
  await item.start();
  await entered.promise;
  assert.equal((await item.runner.read(42)).phase,'executing');
  const recovered=item.makeRunner();
  const status=await recovered.handle({type:'roleatlas-wizard-status',tab_id:42},item.toolbar);
  assert.equal(status.phase,'paused');
  assert.match(status.message,/interrupted.*No action was replayed/i);
  await recovered.updated(42,{status:'complete'});
  assert.equal(item.requests.length,1);
  gate.resolve();
  await new Promise(resolve=>setTimeout(resolve,10));
  assert.equal((await recovered.read(42)).phase,'paused');
});

test('forged checkpoint senders and capabilities cannot advance the session',async()=>{
  const item=fixture();
  item.run=async payload=>{
    for(const sender of [
      {...item.source(),id:'foreign-extension'},
      {...item.source(),frameId:1},
      {...item.source(),url:'https://careers.fixture.invalid/forged'},
      {...item.source(),tab:{id:99}},
      {...item.source(),tab:undefined}
    ])assert.deepEqual(await item.checkpoint(payload,{},sender),{accepted:false});
    for(const extra of [
      {session_id:'forged'}, {document_nonce:'other-document'},
      {next_url:'https://foreign.fixture.invalid/education'},
      {filled:-1}, {rows_added:6}
    ])assert.deepEqual(await item.checkpoint(payload,extra),{accepted:false});
    assert.equal((await item.runner.read(42)).clicks,0);
    return finalResult;
  };
  await item.start();
  assert.equal((await item.terminal()).phase,'finished');
  assert.deepEqual(await item.checkpoint(item.requests[0]),{accepted:false});
});

for(const outcome of ['matching','wrong URL','wrong step']){
  test('native POST navigation requires exact approved URL and step: '+outcome,async()=>{
    const item=fixture(),departed=deferred();
    const nextUrl='https://careers.fixture.invalid/education?application=private-next';
    item.run=async payload=>{
      if(item.requests.length>1)return finalResult;
      assert.deepEqual(await item.checkpoint(payload,{next_url:nextUrl}),{accepted:true});
      item.tab.status='loading';
      departed.resolve();
      throw Error('Old document unloaded after native POST');
    };
    await item.start();
    await departed.promise;
    await new Promise(resolve=>setTimeout(resolve,10));
    assert.equal((await item.runner.read(42)).phase,'waiting');
    item.tab.url=outcome==='wrong URL'?nextUrl+'&unexpected=1':nextUrl;
    item.tab.status='complete';
    item.view={document_nonce:'doc2',current_step:outcome==='wrong step'?'Contact':'Education'};
    await item.runner.updated(42,{status:'complete'});
    const record=await item.terminal();
    assert.equal(record.phase,outcome==='matching'?'finished':'paused');
    assert.equal(item.requests.length,outcome==='matching'?2:1);
    if(outcome==='wrong URL')assert.match(record.message,/did not match/i);
    if(outcome==='wrong step')assert.match(record.message,/expected application step/i);
  });
}

test('SPA arrival with an unexpected step pauses rather than replaying Next',async()=>{
  const item=fixture();
  item.run=async payload=>{
    assert.deepEqual(await item.checkpoint(payload),{accepted:true});
    return {state:'step_advanced',filled:2,rows_added:0};
  };
  await item.start();
  assert.match((await item.terminal()).message,/expected application step/i);
  assert.equal(item.requests.length,1);
});

test('session storage clones records and persists hashes, not profile answers or raw application URLs',async()=>{
  const item=fixture();
  item.run=async payload=>{
    if(item.requests.length>1)return finalResult;
    assert.deepEqual(await item.checkpoint(payload),{accepted:true});
    item.view.current_step='Education';
    return {state:'step_advanced',filled:2,rows_added:0};
  };
  await item.start();
  const record=await item.terminal();
  record.phase='tampered';
  assert.equal((await item.runner.read(42)).phase,'finished');
  const stored=JSON.stringify({data:item.data,writes:item.writes});
  for(const secret of [profile.full_name,profile.email,'experience_years',item.tab.url,'private-token','Contact','Education'])assert.ok(!stored.includes(secret),secret+' must not be persisted');
  assert.ok(stored.includes(new URL(item.tab.url).origin));
  for(const snapshot of item.writes){
    const saved=Object.values(snapshot)[0];
    assert.match(saved.url_hash,/^[a-f0-9]{64}$/);
    if(saved.pending)assert.match(saved.pending.step_hash,/^[a-f0-9]{64}$/);
  }
});

test('explicit approval and trusted toolbar identity are required',async()=>{
  const item=fixture();
  assert.match((await item.start({approved:false})).error,/approval/i);
  assert.match((await item.runner.handle({type:'roleatlas-wizard-start',tab_id:42,approved:true},{...item.toolbar,id:'foreign'})).error,/Untrusted/i);
  assert.match((await item.runner.handle({type:'roleatlas-wizard-start',tab_id:42,approved:true},{...item.toolbar,url:item.api.runtime.getURL('other.html')})).error,/Untrusted/i);
  assert.equal(item.requests.length,0);
  assert.equal(await item.runner.read(42),undefined);
});

test('concurrent starts cannot dispatch competing runs',async()=>{
  const item=fixture(),gate=deferred(),entered=deferred();
  item.getProfile=async()=>{entered.resolve();await gate.promise;return {profile,revision};};
  const first=item.start();await entered.promise;
  assert.match((await item.start()).error,/already active/i);
  gate.resolve();await first;await item.terminal();
  assert.equal(item.requests.length,1);
});

for(const event of ['tab','window']){
  test(event+' focus loss cancels in-flight work without resurrecting it',async()=>{
    const item=fixture(),gate=deferred(),entered=deferred();
    item.run=async()=>{entered.resolve();await gate.promise;return finalResult;};
    await item.start();await entered.promise;
    if(event==='tab')await item.runner.activated(99);else await item.runner.focusChanged(-1);
    assert.equal((await item.runner.read(42)).phase,'paused');
    assert.equal(item.cancelled,true);
    gate.resolve();await new Promise(resolve=>setTimeout(resolve,10));
    assert.equal((await item.runner.read(42)).phase,'paused');
    assert.equal(item.requests.length,1);
  });
}

test('expired approval cannot resume a saved navigation checkpoint',async()=>{
  const item=fixture(),departed=deferred();
  item.run=async payload=>{
    assert.deepEqual(await item.checkpoint(payload,{next_url:'https://careers.fixture.invalid/education'}),{accepted:true});
    item.tab.status='loading';departed.resolve();throw Error('Document unloaded');
  };
  await item.start();await departed.promise;await new Promise(resolve=>setTimeout(resolve,10));
  item.time+=900001;item.tab.status='complete';
  await item.runner.updated(42,{status:'complete'});
  assert.match((await item.terminal()).message,/expired/i);
  assert.equal(item.requests.length,1);
});

function approvedAnswersFixture(){
  const item=fixture();
  item.scan={token:'fixture-scan',url:item.tab.url,fields:[{id:'project',label:'Describe a project',type:'textarea',required:true,context:'',options:[],max_length:2000}]};
  item.draft={id:'c'.repeat(32),url:item.tab.url,answers:[{state:'approved',review_required:false,field:item.scan.fields[0],answer:'Approved fixture project.'}]};
  item.answerService=async()=>structuredClone(item.draft);
  item.run=async request=>request.prepare_only?{state:'prepared',filled:2,rows_added:0}:({...finalResult,filled:0});
  return item;
}

test('explicit same-application answer reuse prepares known fields first and uses only fresh approved answers',async()=>{
  const item=approvedAnswersFixture();
  item.answerService=async()=>{assert.equal(item.requests[0].prepare_only,true);return structuredClone(item.draft);};
  await item.start({reuse_approved_answers:true});
  const record=await item.terminal();
  assert.equal(record.filled,3);assert.equal(record.approved_answers_filled,1);
  assert.equal(item.answerRequests[0].body.reuse_approved,true);
  assert.match(item.answerRequests[1].path,/\/draft\/[a-f0-9]{32}$/);
  assert.equal(item.answerFills.length,1);assert.equal(item.requests.length,2);
  assert.equal(item.requests[0].prepare_only,true);assert.equal(item.requests[1].prepare_only,undefined);
  assert.ok(!JSON.stringify(item.data).includes('Approved fixture project.'));
  assert.equal((await item.runner.handle({type:'roleatlas-wizard-status',tab_id:42},item.toolbar)).ready_for_manual_review,true);
});

test('answer-fill handoffs and unknown statuses pause before navigation or documents while retaining partial counts',async()=>{
  for(const status of ['manual','handoff','unexpected',undefined]){
    const item=approvedAnswersFixture();
    item.answerResult={status,filled:['Approved project'],skipped:[],message:'Review the restored attachment.'};
    await item.start({reuse_approved_answers:true});
    const record=await item.terminal();
    assert.equal(record.phase,'paused',String(status));
    assert.equal(record.filled,3);assert.equal(record.approved_answers_filled,1);
    assert.match(record.message,/restored attachment/);
    assert.equal(item.requests.length,1);assert.equal(item.requests[0].prepare_only,true);
    assert.equal(item.documentUploads.length,0);
    assert.equal((await item.runner.handle({type:'roleatlas-wizard-status',tab_id:42},item.toolbar)).ready_for_manual_review,false);
  }
  const item=approvedAnswersFixture();
  item.answerResult={status:'review_required',filled:[],unexpected_attachment:true};
  await item.start({reuse_approved_answers:true});
  assert.equal((await item.terminal()).phase,'paused');assert.equal(item.requests.length,1);
});

test('answer reuse remains off unless separately requested',async()=>{
  const item=approvedAnswersFixture();await item.start();await item.terminal();
  assert.equal(item.answerRequests.length,0);assert.equal(item.answerFills.length,0);
  assert.equal(item.requests[0].prepare_only,undefined);
});

test('background answer filling excludes fresh-review fields and unrelated private context',async()=>{
  const item=approvedAnswersFixture();
  item.draft.context={facts:[{text:'UNUSED_PRIVATE_COMPENSATION_FACT'}]};
  item.draft.answers.push({state:'approved',review_required:false,requires_fresh_review:true,answer:'PRIVATE_REVIEW_ONLY_SALARY',field:{id:'money',label:'Expected CTC'}});
  await item.start({reuse_approved_answers:true});await item.terminal();
  const supplied=item.answerFills[0].draft;
  assert.deepEqual(Object.keys(supplied).sort(),['answers','url']);
  assert.equal(supplied.answers.length,1);
  assert.ok(!JSON.stringify(item.answerFills).includes('UNUSED_PRIVATE_COMPENSATION_FACT'));
  assert.ok(!JSON.stringify(item.answerFills).includes('PRIVATE_REVIEW_ONLY_SALARY'));
});

test('freshly composed or revoked answers are not filled and final-control presence is not readiness',async()=>{
  const item=approvedAnswersFixture();item.draft.answers[0].state='proposed';item.draft.answers[0].review_required=true;
  item.run=async request=>request.prepare_only?{state:'prepared',filled:2,rows_added:0}:({...finalResult,filled:0,missing:['Describe a project']});
  await item.start({reuse_approved_answers:true});await item.terminal();
  const status=await item.runner.handle({type:'roleatlas-wizard-status',tab_id:42},item.toolbar);
  assert.equal(item.answerFills.length,0);assert.equal(status.ready_for_manual_review,false);
  assert.match(status.message,/required answers or confirmations remain/i);
  assert.deepEqual(status.missing,['Describe a project']);
});

test('approval revoked on the final draft refresh is not entered',async()=>{
  const item=approvedAnswersFixture();
  item.answerService=async path=>{
    const draft=structuredClone(item.draft);
    if(path.endsWith(item.draft.id)){draft.answers[0].state='proposed';draft.answers[0].review_required=true;}
    return draft;
  };
  await item.start({reuse_approved_answers:true});await item.terminal();
  assert.equal(item.answerFills.length,0);assert.equal(item.answerRequests.length,2);
  assert.equal((await item.runner.read(42)).approved_answers_filled,0);
});

test('stale or forgotten draft pauses with already filled known facts retained',async()=>{
  const item=approvedAnswersFixture();
  item.run=async request=>request.prepare_only?{state:'prepared',filled:2,rows_added:0,missing:['Describe a project']}:finalResult;
  item.answerService=async path=>{if(path.endsWith(item.draft.id))throw Error('Approved draft was forgotten or confirmed facts changed.');return structuredClone(item.draft);};
  await item.start({reuse_approved_answers:true});
  const record=await item.terminal();
  assert.equal(record.phase,'paused');assert.equal(record.filled,2);assert.equal(record.clicks,0);
  assert.deepEqual(record.missing,['Describe a project']);assert.equal(item.answerFills.length,0);
});

for(const changed of ['stop','url','profile']){
  test(changed+' while loading answers prevents entering them',async()=>{
    const item=approvedAnswersFixture(),gate=deferred(),entered=deferred();
    item.answerService=async()=>{entered.resolve();await gate.promise;return structuredClone(item.draft);};
    await item.start({reuse_approved_answers:true});await entered.promise;
    if(changed==='stop')await item.runner.handle({type:'roleatlas-wizard-stop',tab_id:42},item.toolbar);
    if(changed==='url')item.tab.url='https://careers.fixture.invalid/different-application';
    if(changed==='profile')item.getProfile=async()=>({profile,revision:'b'.repeat(64)});
    gate.resolve();await item.terminal();await new Promise(resolve=>setTimeout(resolve,10));
    assert.equal(item.answerFills.length,0);assert.equal(item.requests.length,1);
    assert.equal((await item.runner.read(42)).clicks,0);
  });
}

function documentsFixture(){
  const item=fixture();
  item.receipt={schema_version:1,approval_id:'approved-fixture',job_url:item.tab.url,files:{resume:{filename:'private-resume.pdf',bytes:20,sha256:'c'.repeat(64)},cover_letter:{filename:'private-cover.pdf',bytes:20,sha256:'d'.repeat(64)}}};
  item.uploadPlan={status:'preview',token:'bundle-token',expires_at:121000,fields:Object.entries(item.receipt.files).map(([variant,metadata])=>({variant,label:variant,...metadata}))};
  item.documentService=async(action,body)=>{
    if(action==='catalogue')return {documents:[{company:'Fixture Company',title:'Fixture Engineer',needs_binding:false,receipt:structuredClone(item.receipt)}]};
    if(action==='file')return [37,80,68,70,45];
    if(action==='check')return {valid:true,...body};
    assert.fail('Unexpected document request');
  };
  item.upload=async()=>({status:'attached_unconfirmed'});
  item.inspect=()=>({missing:item.documentUploads.length===1?['Cover letter PDF']:[]});
  item.run=async request=>request.prepare_only?{state:'prepared',filled:2,rows_added:0}:({...finalResult,filled:0});
  item.previewDocuments=()=>item.runner.handle({type:'roleatlas-wizard-document-preview',tab_id:42,approval_id:item.receipt.approval_id},item.toolbar);
  item.startDocuments=extra=>item.start({document_plan_token:item.uploadPlan.token,upload_approved:true,...extra});
  return item;
}

test('metadata-only PDF preview needs separate consent then uploads both documents after known fields',async()=>{
  const item=documentsFixture();const preview=await item.previewDocuments();
  assert.equal(preview.status,'preview');assert.equal(item.documentRequests.length,1);
  assert.equal(item.documentUploads.length,0);
  assert.match((await item.startDocuments({upload_approved:false})).error,/separate upload approval/i);
  item.upload=async()=>{
    assert.equal(item.requests[0].prepare_only,true);
    assert.equal((await item.runner.read(42)).uploads_attempted,item.documentUploads.length);
    return {status:'attached_unconfirmed'};
  };
  await item.startDocuments();const record=await item.terminal();
  assert.equal(record.documents_attached,2);assert.equal(record.uploads_attempted,2);assert.equal(record.filled,2);
  assert.deepEqual(item.documentUploads.map(upload=>upload.variant),['resume','cover_letter']);
  assert.ok(item.documentUploads.every(upload=>upload.approved===true));
  assert.equal(record.document_token,null);
  const stored=JSON.stringify(item.data);
  assert.ok(!stored.includes('private-resume.pdf')&&!stored.includes('approved-fixture')&&!stored.includes('private-token'));
});

for(const change of ['expiry','url','profile','document']){
  test(change+' invalidates the exact-field PDF preview before a run',async()=>{
    const item=documentsFixture();await item.previewDocuments();
    if(change==='expiry')item.time=121001;
    if(change==='url')item.tab.url='https://careers.fixture.invalid/other';
    if(change==='profile')item.getProfile=async()=>({profile,revision:'b'.repeat(64)});
    if(change==='document')item.view.document_nonce='other-document';
    assert.match((await item.startDocuments()).error,/fresh exact-field/i);
    assert.equal(item.documentUploads.length,0);assert.equal(item.requests.length,0);
  });
}

test('backend revocation before the second PDF preserves first upload without retry',async()=>{
  const item=documentsFixture();await item.previewDocuments();const original=item.documentService;let checks=0;
  item.documentService=async(action,body)=>action==='check'&&++checks===2?{valid:false}:original(action,body);
  await item.startDocuments();const record=await item.terminal();
  assert.equal(record.phase,'paused');assert.equal(record.documents_attached,1);assert.equal(record.uploads_attempted,1);
  assert.deepEqual(record.missing,['Cover letter PDF']);
  await item.runner.updated(42,{status:'complete'});assert.equal(item.documentUploads.length,1);
  assert.ok((await item.startDocuments()).error);assert.equal(item.documentUploads.length,1);
});

test('stop during PDF download prevents insertion and never resurrects the run',async()=>{
  const item=documentsFixture();await item.previewDocuments();const original=item.documentService,gate=deferred(),entered=deferred();
  item.documentService=async(action,body)=>{if(action==='file'){entered.resolve();await gate.promise;}return original(action,body);};
  await item.startDocuments();await entered.promise;
  await item.runner.handle({type:'roleatlas-wizard-stop',tab_id:42},item.toolbar);gate.resolve();
  await item.terminal();await new Promise(resolve=>setTimeout(resolve,10));
  assert.equal(item.documentUploads.length,0);assert.equal((await item.runner.read(42)).phase,'paused');
});

test('an open widget pauses before answer reuse or PDF download',async()=>{
  for(const documents of [false,true]){
    const item=documents?documentsFixture():approvedAnswersFixture();
    item.run=async()=>({state:'prepared',filled:2,rows_added:0,blocking_widget:true,missing:['Country — dropdown remains open']});
    if(documents){await item.previewDocuments();await item.startDocuments();}
    else await item.start({reuse_approved_answers:true});
    const record=await item.terminal();
    assert.equal(record.phase,'paused');assert.equal(record.filled,2);assert.equal(record.clicks,0);
    assert.equal(item.answerFills.length,0);assert.equal(item.documentUploads.length,0);
    assert.ok(!item.documentRequests.some(request=>request.action==='file'));
    assert.match(record.message,/open dropdown/);
  }
});
