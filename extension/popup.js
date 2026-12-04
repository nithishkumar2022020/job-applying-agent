const element = id => document.getElementById(id);
element('version').textContent='Installed version '+chrome.runtime.getManifest().version+' · unpacked updates require reloading the installed folder.';
let profile = null, preview = null, tabId = null, mappingDirty=false;
let revision=0, aiReady=false, aiBusy=false;
let finalPreview=null, finalTab=null, finalBusy=false, finalTimer=null;
let attachmentPreview=null, attachmentTab=null, attachmentTimer=null, attachmentRevision=0;
let filling=false;
let knownFilled=0,knownBusy=false,profileBooted=false;
const panelReady=(async()=>{
  if(window.top===window)return {valid:true};
  document.body.style.visibility='hidden';
  const nonce=new URL(location.href).searchParams.get('panel');
  const context=nonce?await chrome.runtime.sendMessage({type:'roleatlas-validate-panel',nonce}).catch(()=>({valid:false})):{valid:false};
  document.body.style.visibility='';
  if(!context?.valid){document.querySelector('main').hidden=true;const notice=document.createElement('p');notice.textContent='Open RoleAtlas from its approved on-page launcher or browser toolbar.';document.body.append(notice);return {valid:false};}
  document.body.dataset.panel='true';knownFilled=context.progress?.filled||0;
  return context;
})();
(async()=>{try{const context=await panelReady;if(!context.valid)return;const [tab]=await chrome.tabs.query({active:true,currentWindow:true});if(context.tabId&&context.tabId!==tab?.id)return;element('role-name').textContent=tab?.title||'Current application';element('employer-name').textContent=new URL(tab.url).hostname.replace(/^www\./,'');}catch{element('role-name').textContent='Open an employer careers page';}})();
async function syncProfile(unchanged=false){
  try{
    const changed=await globalThis.RoleAtlasProfileSync?.check();
    if(changed&&unchanged){message('Website profile changed. Scan again and approve the latest values before continuing.');return false;}
    return true;
  }catch{message('Website profile could not be refreshed. Start the local backend or reconnect; stale values will not be used.');return false;}
}
function clearAttachmentApproval(){
  attachmentRevision++;attachmentPreview=null;clearTimeout(attachmentTimer);
  element('attachment-approve').checked=false;element('attachment-approve').disabled=true;element('attachment-send').disabled=true;
}
function clearFinalApproval(){
  finalPreview=null;finalTab=null;clearTimeout(finalTimer);
  element('submission-approve').checked=false;element('submission-approve').disabled=true;element('submission-send').disabled=true;
}
const aiOrigin='http://127.0.0.1:8011';
element('extension-id').textContent='Installed extension ID: '+chrome.runtime.id;
element('workspace-activity').onchange=async()=>{
  if(!element('workspace-activity').checked){element('workspace-activity-status').textContent='Off. No action reports will be sent.';return;}
  try{
    const allowed=await chrome.permissions.request({origins:[aiOrigin+'/*']});
    element('workspace-activity').checked=allowed;
    element('workspace-activity-status').textContent=allowed?'On for this popup session. Create a local workspace first; reports remain unconfirmed.':'Local permission declined; activity recording remains off.';
  }catch{element('workspace-activity').checked=false;element('workspace-activity-status').textContent='Activity permission unavailable; recording remains off.';}
};
async function recordObservation(tab,event,approvalId,approvedJobUrl){
  if(!element('workspace-activity').checked)return;
  try{
    const url=new URL(approvedJobUrl||tab.url);
    if(!ApplyRules.supported(url.href)||[...url.searchParams.keys()].some(key=>/token|secret|password|email|api.?key|session|auth|signature/i.test(key)))throw new Error('Potentially private URL parameters; report not sent');
    url.hash='';
    const body={job_url:url.href,event,idempotency_key:crypto.randomUUID()};
    if(approvalId)body.approval_id=approvalId;
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),5000);
    try{
      const response=await fetch(aiOrigin+'/api/workspace/observations',{method:'POST',headers:{'Content-Type':'application/json',...globalThis.RoleAtlasProfileSync?.headers()},body:JSON.stringify(body),credentials:'omit',redirect:'error',cache:'no-store',signal:controller.signal});
      if(!response.ok)throw new Error('Local activity endpoint unavailable');
      const result=await response.json();
      element('workspace-activity-status').textContent=result.recorded?'Unconfirmed action report saved. Review checklist and submission confirmation remain yours.':'Not recorded. Create a workspace for this listing in the local dashboard first.';
    }finally{clearTimeout(timer);}
  }catch{element('workspace-activity-status').textContent='Action report not saved. No retry was made; inspect the employer page and update the workspace manually.';}
}
const aiMessage=text=>{element('ai-status').textContent=text;};
function refreshAI(){element('ai-suggest').disabled=finalBusy||aiBusy||!aiReady||!preview?.token||!element('ai-consent').checked;}
const message = text => {element("status").textContent = text;};
function invalidate() {revision++;clearAttachmentApproval();clearFinalApproval();preview = null; mappingDirty=false;element('ai-consent').checked=false;refreshAI();element("approve").checked = false; element("fill").disabled = true; element('resolve').disabled=true;element("fields").replaceChildren(); element("manual").replaceChildren();globalThis.RoleAtlasLearning?.clear();}
chrome.tabs.onActivated?.addListener(()=>{knownFilled=0;invalidate();element('fill-progress').textContent='Application changed · rescan to continue';message('Active tab changed. Scan this form again.');});
chrome.tabs.onUpdated?.addListener((id,change)=>{if((id===tabId||id===finalTab?.id||id===attachmentTab?.id)&&(change.url||change.status==='loading')){knownFilled=0;invalidate();element('fill-progress').textContent='Application changed · rescan to continue';message('Page changed. Scan this form again.');}});
function showProfile() {
  element("profile").textContent = profile ? (globalThis.RoleAtlasProfileSync?.connected()?'Synced from your website: ':'Loaded for this browser session: ') + (profile.fields.full_name || profile.fields.email || "candidate") + ". Review values before filling." : "Connect once to load your saved website profile automatically. No exports needed.";
  element("preview").disabled = !profile||finalBusy;
  element('assist-start').disabled=!profile||finalBusy||knownBusy;
}
async function activeTab() {
  const context=await panelReady;
  if(!context.valid)throw new Error('Untrusted panel. Use the approved launcher.');
  const [tab] = await chrome.tabs.query({active:true, currentWindow:true});
  if (!tab?.id || !ApplyRules.supported(tab.url)) throw new Error('Open a trusted HTTPS application form. Insecure pages, browser settings and local files cannot be filled.');
  if(context.tabId&&tab.id!==context.tabId)throw new Error('Application tab changed. Reopen the assistant for this tab.');
  element('role-name').textContent=tab.title||'Current application';element('employer-name').textContent=new URL(tab.url).hostname.replace(/^www\./,'');
  return tab;
}
async function invoke(action, argument) {
  const expectedTab=tabId;
  const tab = await activeTab();
  if (tab.id !== expectedTab || tabId !== expectedTab) throw new Error("Active tab changed. Preview this job again.");
  const results = await chrome.scripting.executeScript({target:{tabId:expectedTab}, func:(action, argument) => {
    if (!globalThis.WranglerApply) throw new Error("Application page changed. Preview again.");
    return globalThis.WranglerApply[action](argument);
  }, args:[action, argument]});
  const current=await activeTab();
  if(current.id!==expectedTab||current.url!==tab.url||tabId!==expectedTab)throw new Error('Active tab changed. Preview this job again.');
  return results[0].result;
}
async function aiRequest(path, body){
  const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),35000);
  try{
    const response=await fetch(aiOrigin+path,{method:body?'POST':'GET',credentials:'omit',redirect:'error',cache:'no-store',signal:controller.signal,
      headers:{...globalThis.RoleAtlasProfileSync?.headers(),...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});
    if(response.status===403)throw new Error('Local access denied. Connect this extension using Automatic website profile sync, or check the existing extension allowlist.');
    if(!response.ok)throw new Error('Local AI unavailable (HTTP '+response.status+'). Check backend configuration.');
    return await response.json();
  }catch(error){
    if(error.name==='AbortError')throw new Error('Local AI timed out. Check the local backend; retry only when ready.');
    if(error instanceof TypeError)throw new Error('Cannot reach local AI. Start the backend at '+aiOrigin+' and set ROLEATLAS_AGENT_EXTENSION_ID='+chrome.runtime.id+' before restarting it.');
    throw error;
  }finally{clearTimeout(timer);}
}
element('ai-connect').onclick=async()=>{
  aiReady=false;refreshAI();
  try{
    const allowed=await chrome.permissions.request({origins:[aiOrigin+'/*']});
    if(!allowed)throw new Error('Local connection permission declined. Deterministic matching remains available.');
    const status=await aiRequest('/api/agent/status');
    aiReady=status.enabled===true&&status.configured===true;
    aiMessage((status.message||'Check local backend configuration.')+' Provider: '+String(status.provider||'not configured')+' · Model: '+String(status.model||'not configured'));
  }catch(error){aiMessage(error.message+' Deterministic matching remains available.');}
  finally{refreshAI();}
};
element('ai-consent').onchange=()=>{revision++;refreshAI();};
element('ai-suggest').onclick=async()=>{
  if(aiBusy||!aiReady||!preview?.token||!element('ai-consent').checked)return;
  const token=preview.token, expectedRevision=revision;
  const current=()=>revision===expectedRevision&&preview?.token===token&&element('ai-consent').checked;
  aiBusy=true;refreshAI();
  try{
    const described=await invoke('describeUnresolved',{token});
    if(!current())return;
    if(described.status!=='unresolved')throw new Error('Page or preview changed; scan again before requesting AI suggestions.');
    const fields=described.fields.slice(0,30);
    if(!fields.length){aiMessage('No eligible unresolved fields remain.');return;}
    const available_keys=ApplyRules.keys.filter(key=>profile.fields[key]!==undefined);
    const result=await aiRequest('/api/agent/field-matches',{approved:true,fields,available_keys});
    if(!current())return;
    const fresh=await invoke('describeUnresolved',{token});
    if(!current())return;
    if(fresh.status!=='unresolved')throw new Error('Page or preview changed; scan again. AI suggestions discarded.');
    const eligible=new Set(fresh.fields.filter(field=>fields.some(original=>JSON.stringify(original)===JSON.stringify(field))).map(field=>field.id));
    if(result.status!=='suggestions'){aiMessage(result.message||'AI unavailable. Use the local mapping pickers.');return;}
    let count=0;
    const seen=new Set();
    for(const suggestion of (Array.isArray(result.suggestions)?result.suggestions:[]).slice(0,30)){
      if(!eligible.has(suggestion.id)||!available_keys.includes(suggestion.key)||seen.has(suggestion.id))continue;
      seen.add(suggestion.id);
      const picker=[...element('manual').querySelectorAll('[data-map]')].find(select=>select.dataset.map===suggestion.id);
      if(!picker||picker.value)continue;
      for(const option of picker.options)if(option.dataset.ai)option.remove();
      const reason=typeof suggestion.reason==='string'?' · '+suggestion.reason.slice(0,200):'';
      const option=new Option('AI suggestion: '+ApplyRules.names[suggestion.key]+reason+' — select only after review',suggestion.key);
      option.dataset.ai='true';picker.add(option,1);picker.value='';
      count++;
    }
    aiMessage(count+' AI suggestions shown unselected in mapping pickers. Choose each mapping, update preview, then give fresh approval. Nothing filled or submitted.');
  }catch(error){if(current())aiMessage(error.message+' Deterministic matching remains available.');}
  finally{aiBusy=false;refreshAI();}
};
element("import").onchange = async event => {
  invalidate();
  try {
    const file = event.target.files[0];
    if (!file || file.size > 200000) throw new Error("Choose a profile JSON file smaller than 200 KB, including your bounded history records.");
    const next = ApplyRules.validateProfile(JSON.parse(await file.text()));
    await globalThis.RoleAtlasProfileSync?.disconnect();
    await chrome.storage.session.set({candidate:next});
    profile = next; showProfile(); message("Profile loaded in memory for this browser session. No cloud synchronization.");
  } catch (error) {message(error.message);}
};
element("forget").onclick = async () => {await globalThis.RoleAtlasProfileSync?.disconnect();await chrome.storage.session.remove("candidate"); profile = null; invalidate(); showProfile(); message("Profile forgotten and automatic connection cleared. Your website profile is unchanged.");};
function mappingPicker(id,key=''){
  const select=document.createElement('select');select.dataset.map=id;select.setAttribute('aria-label','Choose verified profile detail');
  select.add(new Option('Choose a known detail…',''));
  for(const candidate of ApplyRules.keys)if(profile.fields[candidate]!==undefined)select.add(new Option(ApplyRules.names[candidate]+' · '+profile.fields[candidate],candidate));
  select.value=key;
  select.onchange=()=>{revision++;mappingDirty=true;element('approve').checked=false;element('fill').disabled=true;element('resolve').disabled=false;};
  return select;
}
function renderPreview(result,learn=true){
  invalidate();preview=result;
  const scan=result.report?'\nPlatform: '+result.platform+' · '+Object.entries(result.report).map(([key,count])=>key.replaceAll('_',' ')+': '+count).join(' · ')+'\nDiagnostics stay in this popup; no hosted telemetry.':'';
  let diagnostics=element('scan-diagnostics');if(!diagnostics){diagnostics=document.createElement('p');diagnostics.id='scan-diagnostics';element('diagnostics').append(diagnostics);}diagnostics.textContent=result.message+scan;
  message(result.status==='handoff'?result.message:'Saved details are ready. Existing answers are left untouched; review anything uncertain below.');
  for(const field of result.fields||[]){
    const box=document.createElement('div');box.className='field';
    const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.value=field.id;check.checked=!field.review_required;
    label.append(check,document.createTextNode(' '+field.label));
    const value=document.createElement('span');value.className='value';value.textContent=field.value+(field.optionText?' → '+(field.adapter==='radio'?'choice':'dropdown')+': '+field.optionText:'');
    const reason=document.createElement('p');reason.className='match-reason';reason.textContent=(ApplyRules.names[field.key]||'Approved role-specific answer')+' · '+(field.review_required?'Review needed':'Strong match')+' · '+field.reason;
    box.append(label,value,reason);if(field.key!=='learned_answer'&&!field.source_record)box.append(mappingPicker(field.id,field.key));element('fields').append(box);
  }
  for(const field of result.manual||[]){
    const box=document.createElement('div');box.className='manual-field';const heading=document.createElement('b');heading.textContent=field.label;
    const reason=document.createElement('p');reason.textContent=(field.reason_code?'['+field.reason_code.replaceAll('_',' ')+'] ':'')+field.reason;box.append(heading,reason);
    if(field.canMap)box.append(mappingPicker(field.id));element('manual').append(box);
  }
  refreshAI();
  updateProgress(result);
  if(learn)globalThis.RoleAtlasLearning?.inspect(result);
}
element("preview").onclick = async () => {
  element('review-panel').open=true;
  if(!await syncProfile())return;
  invalidate();
  const expectedRevision=revision;
  try {
    const tab = await activeTab(); tabId = tab.id;
    await chrome.scripting.executeScript({target:{tabId}, files:["rules.js", "controls.js", "autofill.js"]});
    const result=await invoke('preview',profile);
    if(revision===expectedRevision)renderPreview(result);
  } catch (error) {if(revision===expectedRevision){invalidate(); message(error.message);}}
};
function updateProgress(result){
  const manual=result.manual||[],review=(result.fields||[]).filter(field=>field.required);
  const missing=manual.filter(field=>field.required&&['missing_profile_value','unmatched_label'].includes(field.reason_code));
  const handoffs=manual.filter(field=>!['missing_profile_value','unmatched_label'].includes(field.reason_code));
  const required=manual.filter(field=>field.required).length+review.length;
  element('fill-progress').textContent=knownFilled+' fields filled · '+required+' scanned required fields need attention'+(handoffs.length||review.length?' · '+(handoffs.length+review.length)+' controls need review':'')+' · Documents and final review are separate';
  element('question-count').textContent=missing.length+' missing answers · '+required+' required fields to review';
}
async function runKnown(manualTrigger=false){
  if(knownBusy||filling||finalBusy||!profile)return;
  if(!await syncProfile())return;
  knownBusy=true;filling=true;invalidate();showProfile();element('stop').disabled=false;
  element('assist-start').textContent='Filling saved details…';element('fill-progress').textContent='Filling known details first…';message('Matching saved facts to compatible empty controls. Missing information comes afterwards.');
  try{
    const tab=await activeTab();tabId=tab.id;
    await chrome.scripting.executeScript({target:{tabId},files:['rules.js','controls.js','autofill.js']});
    const scan=await invoke('preview',profile);
    if(!scan.token){message(scan.message);return;}
    const keys=['first_name','middle_name','last_name','full_name','email','phone','national_phone','phone_country_code','linkedin','github','portfolio','city','state','country','address_line1','address_line2','postal_code','degree','field_of_study','institution','graduation_year','full_time_months','full_time_years','notice_days'];
    const ids=(scan.fields||[]).filter(field=>(keys.includes(field.key)||field.source_record)&&!field.review_required&&field.confidence>=.9&&['input','textarea','select'].includes(field.adapter)).map(field=>field.id);
    const filled=ids.length?await invoke('fill',{token:scan.token,ids,approved:true,known_first:true,manual_trigger:manualTrigger===true}):{filled:[],skipped:[]};
    knownFilled+=filled.filled?.length||0;
    const after=await invoke('preview',profile);renderPreview(after,false);
    if(filled.status==='handoff')message(filled.message);
    else message('Saved details filled first. Review remaining questions below. Existing answers and submission are unchanged.');
    await globalThis.RoleAtlasLearning?.inspect(after);
    if(chrome.tabs.sendMessage)await chrome.tabs.sendMessage(tab.id,{type:'roleatlas-assistant-progress',filled:knownFilled,required:(after.manual||[]).filter(field=>field.required).length+(after.fields||[]).filter(field=>field.required).length}).catch(()=>{});
    if(filled.filled?.length)await recordObservation(tab,'fields_filled_unconfirmed');
  }catch(error){message(error.message+' Review any partial values; nothing was submitted.');}
  finally{knownBusy=false;filling=false;element('stop').disabled=true;element('assist-start').textContent='Fill saved details';showProfile();}
}
element('assist-start').onclick=()=>runKnown(true);
element('resolve').onclick=async()=>{
  if(!preview?.token)return;
  const expectedRevision=++revision, token=preview.token;
  try{
    const mappings=[...document.querySelectorAll('[data-map]')].filter(select=>select.value).map(select=>({id:select.dataset.map,key:select.value}));
    const result=await invoke('resolve',{token,mappings});
    if(revision===expectedRevision)renderPreview(result);
  }catch(error){if(revision===expectedRevision){invalidate();message(error.message);}}
};
function refreshApproval() {element("fill").disabled = finalBusy || mappingDirty || !preview?.token || !element("approve").checked || !element("fields").querySelector("input:checked");}
element("approve").onchange = refreshApproval;
element("fields").onchange = refreshApproval;
element("fill").onclick = async () => {
  if(filling||finalBusy)return;
  if(!await syncProfile(true))return;
  const approved = element("approve").checked;
  const ids = Array.from(element("fields").querySelectorAll("input:checked"), field => field.value);
  if (mappingDirty || !preview?.token || !approved || !ids.length) return;
  const token = preview.token;
  let recheck=false;
  filling=true;
  revision++;element('ai-consent').checked=false;refreshAI();
  element("fill").disabled = true; element("stop").disabled = false; element("preview").disabled = true;
  element("import").disabled = true; element("forget").disabled = true;element('resolve').disabled=true;
  element('approve').disabled=true;document.querySelectorAll('[data-map],#fields input').forEach(control=>control.disabled=true);
  try {
    message("Filling selected empty fields with paced input. Do not change the page; Stop interrupts remaining characters.");
    const activityTab=await activeTab();
    const result = await invoke("fill", {token, ids, approved});
    knownFilled+=result.filled?.length||0;
    recheck=Boolean((result.filled?.length||0)+(result.skipped?.length||0));
    message(result.message + "\nFilled: " + (result.filled?.join(", ") || "none") + "\nNeeds review: " + (result.skipped?.join(", ") || "check all remaining fields"));
    if(result.filled?.length)await recordObservation(activityTab,'fields_filled_unconfirmed');
  } catch (error) {message(error.message + " Check partially filled fields; nothing is marked submitted.");}
  finally {filling=false;invalidate(); element('approve').disabled=false;element("stop").disabled = false; element("import").disabled = false; element("forget").disabled = false; showProfile();if(recheck)setTimeout(()=>element('preview').click(),0);}
};
element("stop").onclick = async () => {try {const tab=await activeTab();await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>globalThis.WranglerApply?.cancel()});message('Stop requested. Review any partially filled fields.');} catch (error) {message(error.message);}};
async function finalAction(tab,action,request){
  const current=await activeTab();
  if(current.id!==tab.id||current.url!==tab.url)throw new Error('Tab or application URL changed. Final approval discarded.');
  const results=await chrome.scripting.executeScript({target:{tabId:tab.id},func:(action,request)=>{
    if(!globalThis.RoleAtlasSubmission)throw new Error('Submission preview unavailable. Preview again.');
    return globalThis.RoleAtlasSubmission[action](request);
  },args:[action,request]});
  return results[0].result;
}
function lockFinal(busy){
  finalBusy=busy;
  for(const id of ['submission-preview','submission-cancel','preview','import','forget','resolve','fill','ai-suggest','attachment-scan','attachment-preview','attachment-send','attachment-pdf','attachment-receipt','attachment-field'])element(id).disabled=busy;
  if(!busy){showProfile();refreshAI();refreshApproval();refreshAttachment();element('resolve').disabled=!mappingDirty;}
}
function showFinalActivity(activity){
  if(!activity)return;
  element('submission-history').textContent='Last final-click activity: '+activity.state+' · '+activity.site+' · '+new Date(activity.at).toLocaleString()+'. Not proof of a submitted application; verify with the employer. Session-only record.';
}
element('submission-preview').onclick=async()=>{
  if(finalBusy)return;
  if(!await syncProfile())return;
  invalidate();const expectedRevision=revision;lockFinal(true);
  try{
    const tab=await activeTab();
    await chrome.scripting.executeScript({target:{tabId:tab.id},files:['rules.js','submission.js']});
    const result=await finalAction(tab,'preview');
    const current=await activeTab();
    if(revision!==expectedRevision||current.id!==tab.id||current.url!==tab.url)throw new Error('Application changed. Preview again.');
    element('submission-status').textContent=tab.title+'\n'+tab.url+'\n'+result.message;
    if(result.status==='preview'&&result.token){
      finalPreview=result;finalTab=tab;element('submission-approve').disabled=false;
      element('submission-status').textContent+='\nFinal button: '+result.button_label+' · '+result.control_count+' controls · Target: '+result.form_action+'\nApproval expires in 60 seconds.';
      finalTimer=setTimeout(()=>{clearFinalApproval();element('submission-status').textContent='Final preview expired. Review the employer page and preview again.';},60000);
    }
  }catch(error){clearFinalApproval();element('submission-status').textContent=error.message;}
  finally{lockFinal(false);}
};
element('submission-approve').onchange=()=>{
  element('submission-send').disabled=finalBusy||!finalPreview?.token||!element('submission-approve').checked;
};
element('submission-send').onclick=async()=>{
  if(finalBusy||!finalPreview?.token||!element('submission-approve').checked)return;
  if(!await syncProfile(true)||!finalPreview?.token||!element('submission-approve').checked)return;
  const request={token:finalPreview.token,approved:true},tab=finalTab;
  clearFinalApproval();lockFinal(true);
  try{
    const activity={at:Date.now(),site:new URL(tab.url).origin,state:'approval requested; outcome unknown'};
    await chrome.storage.session.set({lastSubmission:activity});showFinalActivity(activity);
    const result=await finalAction(tab,'submit',request);
    element('submission-status').textContent=result.message;
    activity.state=result.status==='submission_attempted_unconfirmed'?'click attempted; confirmation unknown':'handoff; no click reported';
    await chrome.storage.session.set({lastSubmission:activity});showFinalActivity(activity);
    if(result.status==='submission_attempted_unconfirmed')await recordObservation(tab,'submission_attempted_unconfirmed');
  }catch(error){element('submission-status').textContent='Submission outcome is unconfirmed: '+error.message+' Check the employer page before taking any further action. No retry was made.';}
  finally{invalidate();lockFinal(false);}
};
element('submission-cancel').onclick=async()=>{
  const tab=finalTab;clearFinalApproval();
  if(tab)try{await finalAction(tab,'cancel');}catch{}
  element('submission-status').textContent='Final approval cancelled. No submission click was requested by this action.';
};
panelReady.then(context=>context.valid?chrome.storage.session.get("candidate"):null).then(saved => {
  if(!saved)return;
  if(saved.candidate)profile=ApplyRules.validateProfile(saved.candidate);showProfile();
  return globalThis.RoleAtlasProfileSync?.init({updated:next=>{profile=next;invalidate();showProfile();message('Latest website details loaded. Review a fresh preview before filling.');if(profileBooted&&element('known-first').checked)setTimeout(runKnown,0);},unavailable:()=>{profile=null;invalidate();showProfile();},paused:()=>filling||finalBusy||aiBusy});
}).then(async()=>{
  profileBooted=true;
  const saved=await chrome.storage.session.get('roleatlasAutoScan'),pending=saved.roleatlasAutoScan;
  if(!pending||!profile||Date.now()-pending.at>30000)return;
  await chrome.storage.session.remove('roleatlasAutoScan');
  const tab=await activeTab();if(tab.id!==pending.tabId)return;
  const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(tab.url)))].map(value=>value.toString(16).padStart(2,'0')).join('');
  if(hash===pending.pageHash){
    const saved=await chrome.storage.local.get('roleatlasKnownFirst');
    if(saved.roleatlasKnownFirst===true){await runKnown();}
    else message('Ready to fill your saved details first. Click Fill saved details; missing questions come afterwards.');
  }
}).catch(error => message(error.message));
panelReady.then(context=>context.valid?chrome.storage.session.get('lastSubmission'):null).then(saved=>{if(saved)showFinalActivity(saved.lastSubmission);}).catch(()=>{});

function refreshAttachment(){element('attachment-send').disabled=finalBusy||!attachmentPreview?.token||!element('attachment-approve').checked;}
function attachmentJobUrl(value){
  const url=new URL(value);
  if(!ApplyRules.supported(value))throw new Error('Unsupported job URL.');
  url.hash='';url.pathname=url.pathname.replace(/\/+$/,'');
  if(['jobs.lever.co','jobs.ashbyhq.com'].includes(url.hostname))url.pathname=url.pathname.replace(/\/apply$/,'');
  const tracking=new Set(['source','ref','referrer','trid','oga','lever-source','lever-origin']);
  const pairs=[...url.searchParams].filter(([key])=>!key.toLowerCase().startsWith('utm_')&&!tracking.has(key.toLowerCase()));
  url.search=new URLSearchParams(pairs.filter((pair,index)=>pairs.findIndex(other=>other[0]===pair[0]&&other[1]===pair[1])===index).sort((first,second)=>first[0]<second[0]?-1:first[0]>second[0]?1:first[1]<second[1]?-1:first[1]>second[1]?1:0)).toString();
  return url.href;
}
const attachmentMessage=text=>{element('attachment-status').textContent=text;};
async function attachmentAction(tab,action,request){
  const current=await activeTab();
  if(current.id!==tab?.id||current.url!==tab.url)throw new Error('Application tab or URL changed. Scan again.');
  const results=await chrome.scripting.executeScript({target:{tabId:tab.id},func:(action,request)=>{
    globalThis.RoleAtlasSubmission?.cancel();
    if(!globalThis.RoleAtlasAttachment)throw new Error('Attachment runtime unavailable. Scan again.');
    return globalThis.RoleAtlasAttachment[action](request);
  },args:[action,request]});
  const fresh=await activeTab();
  if(fresh.id!==tab.id||fresh.url!==tab.url)throw new Error('Application changed. Review the employer page manually.');
  return results[0].result;
}
async function cancelAttachment(){
  clearAttachmentApproval();
  const tab=attachmentTab;
  if(tab)try{await attachmentAction(tab,'cancel');}catch{}
}
for(const id of ['attachment-pdf','attachment-receipt','attachment-field'])element(id).onchange=async()=>{
  clearFinalApproval();lockFinal(true);
  try{await cancelAttachment();}finally{lockFinal(false);}
};
element('attachment-approve').onchange=refreshAttachment;
element('attachment-cancel').onclick=async()=>{await cancelAttachment();clearFinalApproval();attachmentMessage('Attachment approval cancelled. No attachment or submission requested.');};
element('attachment-scan').onclick=async()=>{
  if(finalBusy)return;
  invalidate();lockFinal(true);const expected=attachmentRevision;
  element('attachment-field').replaceChildren(new Option('Choose an empty labelled native field',''));
  try{
    const tab=await activeTab();attachmentTab=tab;
    await chrome.scripting.executeScript({target:{tabId:tab.id},files:['rules.js','controls.js','attachment.js']});
    const result=await attachmentAction(tab,'scan');
    if(expected!==attachmentRevision)return;
    attachmentMessage(result.message);
    for(const field of result.fields||[])element('attachment-field').add(new Option(field.label,field.id));
  }catch(error){attachmentMessage(error.message+' Use manual attachment.');}
  finally{lockFinal(false);}
};
element('attachment-preview').onclick=async()=>{
  if(finalBusy)return;
  invalidate();lockFinal(true);const expected=attachmentRevision;
  try{
    const pdf=element('attachment-pdf').files[0],receiptFile=element('attachment-receipt').files[0],field_id=element('attachment-field').value;
    if(!pdf||pdf.size>10*1024*1024||!pdf.size||!pdf.name.toLowerCase().endsWith('.pdf')||!receiptFile||receiptFile.size>50000||!field_id)throw new Error('Choose a PDF under 10 MB, its receipt JSON under 50 KB and an empty native field.');
    const receipt=JSON.parse(await receiptFile.text()),bytes=new Uint8Array(await pdf.arrayBuffer());
    const sha256=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(value=>value.toString(16).padStart(2,'0')).join('');
    const tab=await activeTab();
    if(receipt?.schema_version!==1||typeof receipt.approval_id!=='string'||typeof receipt.job_url!=='string'||attachmentJobUrl(receipt.job_url)!==attachmentJobUrl(tab.url)||tab.id!==attachmentTab?.id||tab.url!==attachmentTab.url)throw new Error('Approval receipt or canonical job URL does not match this application.');
    const matching=['resume','cover_letter'].filter(variant=>{const item=receipt.files?.[variant];return item?.filename===pdf.name&&item.bytes===pdf.size&&item.sha256===sha256;});
    if(matching.length!==1)throw new Error('PDF filename, size and SHA-256 must exactly and uniquely match its receipt.');
    if(expected!==attachmentRevision)return;
    const result=await attachmentAction(tab,'preview',{field_id,receipt,filename:pdf.name,bytes:Array.from(bytes)});
    if(expected!==attachmentRevision)return;
    attachmentMessage(result.message);
    if(result.status==='preview'&&result.token){
      attachmentPreview=result;element('attachment-approve').disabled=false;
      attachmentMessage(tab.url+'\n'+result.variant+' · '+result.filename+' · '+pdf.size+' bytes\nSHA-256: '+result.sha256+'\nField: '+result.field_label+'\n'+result.message);
      attachmentTimer=setTimeout(()=>{cancelAttachment();attachmentMessage('Attachment preview expired. Preview again.');},Math.max(0,result.expires_at-Date.now()));
    }
  }catch(error){clearAttachmentApproval();attachmentMessage(error.message+' Attach manually if unresolved.');}
  finally{lockFinal(false);}
};
element('attachment-send').onclick=async()=>{
  if(finalBusy||!attachmentPreview?.token||!element('attachment-approve').checked)return;
  const current=attachmentPreview,tab=attachmentTab;
  clearAttachmentApproval();clearFinalApproval();const expected=attachmentRevision;lockFinal(true);
  try{
    const allowed=await chrome.permissions.request({origins:[aiOrigin+'/*']});
    if(!allowed)throw new Error('Local backend permission declined.');
    const body=Object.fromEntries(['approval_id','variant','job_url','sha256','filename'].map(key=>[key,current[key]]));
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
    let approval;
    try{
      const response=await fetch(aiOrigin+'/api/documents/approval-check',{method:'POST',headers:{'Content-Type':'application/json',...globalThis.RoleAtlasProfileSync?.headers()},body:JSON.stringify(body),credentials:'omit',redirect:'error',cache:'no-store',signal:controller.signal});
      if(!response.ok)throw new Error('Local approval denied (HTTP '+response.status+').');
      approval=await response.json();
    }finally{clearTimeout(timer);}
    if(approval?.valid!==true||!Object.keys(body).every(key=>approval[key]===body[key]))throw new Error('Backend approval denied or no longer matches the current document inventory/job.');
    if(expected!==attachmentRevision)throw new Error('Attachment cancelled or changed.');
    if(Date.now()>=current.expires_at)throw new Error('Attachment preview expired.');
    const result=await attachmentAction(tab,'attach',{token:current.token,approved:true,approval});
    attachmentMessage(result.message);
    if(result.status==='attached_unconfirmed')await recordObservation(tab,'attachment_attempted_unconfirmed',current.approval_id,current.job_url);
  }catch(error){
    attachmentMessage('Manual handoff: '+error.message+' No automatic attachment retry. Start the backend at '+aiOrigin+' and connect using Automatic website profile sync. No Gemini configuration is needed.');
  }finally{
    await cancelAttachment();clearFinalApproval();lockFinal(false);
    element('submission-status').textContent='Final approval invalidated by attachment activity. Review the employer page and request a fresh final preview; nothing is marked submitted.';
  }
};
