const test=require('node:test');const assert=require('node:assert/strict');
const {openDetectedAssistant}=require('../extension/background.js');
function fixture(){
  const sender={id:'a'.repeat(32),frameId:0,url:'https://employer.example.invalid/apply',tab:{id:42,windowId:3}};
  const session={};let opens=0;
  const api={runtime:{id:sender.id},storage:{local:{get:async()=>({roleatlasAutoSites:['https://employer.example.invalid']})},session:{get:async()=>session,set:async value=>Object.assign(session,value)}},permissions:{contains:async()=>true},tabs:{query:async()=>[{id:42,url:sender.url}]},windows:{get:async()=>({focused:true})},action:{openPopup:async()=>{opens++;}}};
  return {sender,api,session,opens:()=>opens};
}
test('granted active application gets a protected on-page panel, never popup spam',async()=>{
  const item=fixture();const first=await openDetectedAssistant({type:'roleatlas-form-detected'},item.sender,item.api);assert.equal(first.available,true);assert.match(first.panel_url,/popup\.html\?panel=/);assert.equal(first.opened,false);
  assert.equal((await openDetectedAssistant({type:'roleatlas-form-detected'},item.sender,item.api)).opened,false);
  assert.equal((await openDetectedAssistant({type:'roleatlas-open-assistant'},item.sender,item.api)).available,true);
  assert.equal(item.opens(),0);assert.ok(!JSON.stringify(item.session).includes(item.sender.url));
});
test('no grant, wrong sender/frame, background tabs and blocked browsers never open/fill',async()=>{
  for(const change of [item=>item.sender.frameId=1,item=>item.sender.id='other',item=>item.api.permissions.contains=async()=>false,item=>item.api.tabs.query=async()=>[{id:99}],item=>item.api.windows.get=async()=>({focused:false}),item=>item.api.storage.local.get=async()=>({roleatlasDisabledSites:['https://employer.example.invalid']})]){
    const item=fixture();change(item);assert.equal((await openDetectedAssistant({type:'roleatlas-form-detected'},item.sender,item.api)).opened,false);assert.equal(item.opens(),0);
  }
  const item=fixture();item.api.action.openPopup=async()=>{throw Error('Not supported')};assert.equal((await openDetectedAssistant({type:'roleatlas-form-detected'},item.sender,item.api)).opened,false);
});
