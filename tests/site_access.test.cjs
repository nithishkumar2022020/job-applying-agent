const test=require('node:test');const assert=require('node:assert/strict');
const {panel,validate,reconcile}=require('../extension/site-access.js');
function fixture(){
  const id='a'.repeat(32),data={},tab={id:42,url:'https://careers.fixture.invalid/apply',windowId:3};
  const api={runtime:{id,getURL:path=>'chrome-extension://'+id+'/'+path},storage:{session:{get:async()=>data,set:async next=>Object.assign(data,next)},local:{get:async()=>({})}},tabs:{query:async()=>[tab]},permissions:{contains:async()=>true},windows:{get:async()=>({focused:true})}};
  return {id,data,tab,api};
}
test('panel capability binds the active granted tab and URL without exposing profile values',async()=>{
  const item=fixture(),source={id:item.id,tab:item.tab,url:item.tab.url};
  const url=await panel(source,item.api,{filled:2});
  const nonce=new URL(url).searchParams.get('panel');
  const sender={id:item.id,tab:item.tab,url};
  assert.equal((await validate({nonce},sender,item.api)).valid,true);
  assert.equal((await validate({nonce:'forged'},sender,item.api)).valid,false);
  item.tab.url='https://careers.fixture.invalid/other';
  assert.equal((await validate({nonce},sender,item.api)).valid,false);
  assert.ok(!JSON.stringify(item.data).includes('https://'));
});
test('panel refuses foreign senders, background tabs, revoked permission and user-paused sites',async()=>{
  for(const change of [item=>item.api.tabs.query=async()=>[],item=>item.api.permissions.contains=async()=>false,item=>item.api.windows.get=async()=>({focused:false}),item=>item.api.storage.local.get=async()=>({roleatlasDisabledSites:['https://careers.fixture.invalid']})]){
    const item=fixture(),url=await panel({tab:item.tab,url:item.tab.url},item.api),nonce=new URL(url).searchParams.get('panel');change(item);
    assert.equal((await validate({nonce},{id:item.id,tab:item.tab,url},item.api)).valid,false);
  }
});
test('existing granted host patterns are reused; no permission is requested',async()=>{
  let registration;
  const api={storage:{local:{},session:{}},permissions:{getAll:async()=>({origins:['https://careers.fixture.invalid/*','http://127.0.0.1:8011/*']})},scripting:{getRegisteredContentScripts:async()=>[],registerContentScripts:async scripts=>{registration=scripts;}}};
  await reconcile(api);
  assert.deepEqual(registration[0].matches,['https://careers.fixture.invalid/*']);
  assert.equal(registration[0].allFrames,false);assert.deepEqual(registration[0].js,['form-assistant.js']);
});

test('concurrent startup and permission reconciliation never duplicate registrations',async()=>{
  let registered=[],registrations=0,origins=['https://careers.fixture.invalid/*'];
  const api={storage:{local:{},session:{}},permissions:{getAll:async()=>({origins:[...origins]})},scripting:{
    getRegisteredContentScripts:async()=>{await new Promise(resolve=>setTimeout(resolve,5));return structuredClone(registered);},
    registerContentScripts:async scripts=>{assert.equal(registered.length,0,'duplicate script registration');registered=structuredClone(scripts);registrations++;},
    unregisterContentScripts:async()=>{registered=[];}
  }};
  await Promise.all([reconcile(api),reconcile(api),reconcile(api)]);
  assert.equal(registrations,1);assert.equal(registered.length,1);
  origins=[];await Promise.all([reconcile(api),reconcile(api)]);
  assert.deepEqual(registered,[]);
});

test('failed registration does not poison later reconciliation',async()=>{
  let attempts=0,registered=[];
  const api={storage:{local:{},session:{}},permissions:{getAll:async()=>({origins:['https://careers.fixture.invalid/*']})},scripting:{
    getRegisteredContentScripts:async()=>registered,
    registerContentScripts:async scripts=>{if(++attempts===1)throw Error('Fixture registration failure');registered=structuredClone(scripts);}
  }};
  await assert.rejects(reconcile(api),/registration failure/);
  await reconcile(api);assert.equal(registered.length,1);assert.equal(attempts,2);
});
