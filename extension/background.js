if(typeof importScripts==='function')importScripts('site-access.js','wizard-runner.js');
else if(typeof require==='function'){globalThis.RoleAtlasSiteAccess=require('./site-access.js');globalThis.RoleAtlasWizardRunner=require('./wizard-runner.js');}
const wizardRunner=globalThis.chrome?.runtime?RoleAtlasWizardRunner.create(chrome):null;
const knownFlights=new Set();
const automaticKeys=new Set(['first_name','middle_name','last_name','full_name','email','phone','national_phone','phone_country_code','linkedin','github','portfolio','city','state','country','address_line1','address_line2','postal_code','degree','field_of_study','institution','graduation_year','full_time_months','full_time_years','notice_days']);
async function fillKnownFields(sender, saved, api) {
  if(wizardRunner&&await wizardRunner.running(sender.tab.id))return {message:'Bounded step assistance is active. Open the assistant for progress or Stop.'};
  if(saved.roleatlasKnownFirst!==true)return {message:'Enable known-fields-first in the assistant to fill saved details automatically. Employers may autosave.'};
  if(knownFlights.has(sender.tab.id))return {message:'Filling known fields is already in progress.'};
  knownFlights.add(sender.tab.id);
  try {
    let data;
    if(saved.roleatlasConnection?.token){
      const response=await fetch('http://127.0.0.1:8011/api/extension-sync/profile',{headers:{Authorization:'Bearer '+saved.roleatlasConnection.token,'X-RoleAtlas-Extension':api.runtime.id},credentials:'omit',cache:'no-store',redirect:'error',signal:AbortSignal.timeout(5000)});
      if(!response.ok)throw new Error('Profile unavailable. Start the local backend or reconnect.');
      data=await response.json();
    }else{const stored=await api.storage.session.get('candidate');data={profile:stored.candidate};}
    if(!data.profile)return {message:'Connect or import your saved profile once. No fields changed.'};
    const [active]=await api.tabs.query({active:true,lastFocusedWindow:true});
    if(active?.id!==sender.tab.id||active.url!==sender.url||api.windows?.get&&!(await api.windows.get(sender.tab.windowId)).focused)return {message:'Return to this application to continue.'};
    await api.scripting.executeScript({target:{tabId:sender.tab.id},files:['rules.js','controls.js','autofill.js']});
    const result=await api.scripting.executeScript({target:{tabId:sender.tab.id},func:async(profile,keys)=>{
      if(document.visibilityState!=='visible')return {message:'Tab is not visible; no fields changed.'};
      const scan=WranglerApply.preview(profile);
      if(!scan.token)return {message:scan.message};
      const ids=(scan.fields||[]).filter(field=>(keys.includes(field.key)||field.source_record)&&!field.review_required&&field.confidence>=.9&&['input','textarea','select'].includes(field.adapter)).map(field=>field.id);
      const filled=ids.length?await WranglerApply.fill({token:scan.token,ids,approved:true,known_first:true}):{filled:[],skipped:[]};
      const after=WranglerApply.preview(profile);
      const required=[...(after.manual||[]),...(after.fields||[])].filter(field=>field.required);
      const questions=required.filter(field=>field.reason_code==='missing_profile_value'||field.reason_code==='unmatched_label');
      const unsupported=required.filter(field=>field.reason_code==='unsupported_control'||field.reason_code==='value_mismatch');
      return {filled:filled.filled?.length||0,required:required.length,questions:questions.map(field=>field.label).slice(0,8),unsupported:unsupported.length,message:filled.status==='handoff'?filled.message:''};
    },args:[data.profile,[...automaticKeys]]});
    return result[0]?.result||{message:'Page changed. Open the assistant to rescan.'};
  }catch(error){return {message:error.message||'Unable to load the saved profile; nothing submitted.'};}
  finally{knownFlights.delete(sender.tab.id);}
}
async function openDetectedAssistant(message, sender, api=chrome) {
  if (!['roleatlas-form-detected','roleatlas-open-assistant','roleatlas-careers-detected'].includes(message?.type)||sender.id!==api.runtime.id||sender.frameId!==0||!sender.tab?.id) return {opened:false};
  let url;
  try {url=new URL(sender.url);if(url.protocol!=='https:'||url.username||url.password||url.port)return {opened:false};}catch{return {opened:false};}
  const saved=await api.storage.local.get(['roleatlasAutoSites','roleatlasDisabledSites','roleatlasKnownFirst','roleatlasConnection']);
  if ((saved.roleatlasDisabledSites||[]).includes(url.origin)||!await api.permissions.contains({origins:[url.origin+'/*']})) return {opened:false,disabled:true};
  const [active]=await api.tabs.query({active:true,lastFocusedWindow:true});
  if (active?.id!==sender.tab.id||active.url!==sender.url) return {opened:false};
  if (api.windows?.get&&!(await api.windows.get(sender.tab.windowId)).focused) return {opened:false};
  if(message.type==='roleatlas-careers-detected')return {available:true};
  const pageHash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sender.url)))].map(value=>value.toString(16).padStart(2,'0')).join('');
  if (message.type==='roleatlas-form-detected') {
    const signature=/^[a-f0-9]{64}$/.test(message.form_signature||'')?message.form_signature:'';
    const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sender.url+signature)))].map(value=>value.toString(16).padStart(2,'0')).join('');
    const key='roleatlasAutoSeen'+sender.tab.id, previous=await api.storage.session.get(key);
    if(previous[key]?.hash===hash&&Date.now()-previous[key].at<600000)return {opened:false,available:true};
    const count=previous[key]?.pageHash===pageHash?(previous[key].count||0):0;
    if(count>=12)return {opened:false,available:true,message:'Automatic rescan limit reached. Continue with Review fields.'};
    await api.storage.session.set({[key]:{hash,pageHash,count:count+1,at:Date.now()}});
  }
  const progress=message.type==='roleatlas-form-detected'?await fillKnownFields(sender,saved,api):{};
  await api.storage.session.set({roleatlasAutoScan:{tabId:sender.tab.id,pageHash,at:Date.now()}});
  return {opened:false,available:true,panel_url:await RoleAtlasSiteAccess.panel(sender,api,progress),...progress};
}
if(globalThis.chrome?.runtime?.onMessage) chrome.runtime.onMessage.addListener((message,sender,reply)=>{
  if(['roleatlas-wizard-start','roleatlas-wizard-status','roleatlas-wizard-stop','roleatlas-wizard-checkpoint','roleatlas-wizard-document-preview'].includes(message?.type)){wizardRunner.handle(message,sender).then(reply).catch(error=>reply({error:typeof error.message==='string'?error.message.replace(/https?:\/\/\S+/g,'[application URL]').slice(0,700):'Application assistance failed safely. Review the current page, local connection and approved document selection.'}));return true;}
  if(message?.type==='roleatlas-validate-panel'){RoleAtlasSiteAccess.validate(message,sender,chrome).then(reply).catch(()=>reply({valid:false}));return true;}
  if(message?.type==='roleatlas-reconcile-sites'&&sender.id===chrome.runtime.id&&sender.url?.startsWith(chrome.runtime.getURL('popup.html'))){RoleAtlasSiteAccess.reconcile(chrome).then(()=>reply({ok:true})).catch(()=>reply({ok:false}));return true;}
  openDetectedAssistant(message,sender).then(reply).catch(()=>reply({opened:false}));return true;
});
if(wizardRunner){
  chrome.tabs.onUpdated?.addListener((tabId,change)=>wizardRunner.updated(tabId,change).catch(()=>{}));
  chrome.tabs.onRemoved?.addListener(tabId=>wizardRunner.removed(tabId).catch(()=>{}));
  chrome.tabs.onActivated?.addListener(info=>wizardRunner.activated(info.tabId).catch(()=>{}));
  chrome.windows?.onFocusChanged?.addListener(windowId=>wizardRunner.focusChanged(windowId).catch(()=>{}));
}
if(globalThis.chrome?.runtime?.onInstalled){
  chrome.runtime.onInstalled.addListener(()=>RoleAtlasSiteAccess.reconcile(chrome).catch(()=>{}));
  chrome.runtime.onStartup?.addListener(()=>RoleAtlasSiteAccess.reconcile(chrome).catch(()=>{}));
  chrome.permissions.onAdded?.addListener(()=>RoleAtlasSiteAccess.reconcile(chrome).catch(()=>{}));
  chrome.permissions.onRemoved?.addListener(()=>RoleAtlasSiteAccess.reconcile(chrome).catch(()=>{}));
  RoleAtlasSiteAccess.reconcile(chrome).catch(()=>{});
}
if(typeof module!=='undefined')module.exports={openDetectedAssistant,fillKnownFields,automaticKeys};
