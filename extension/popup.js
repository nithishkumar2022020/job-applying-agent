const element = id => document.getElementById(id);
element('version').textContent='Installed version '+chrome.runtime.getManifest().version+' · unpacked updates require reloading the installed folder.';
let profile = null, preview = null, tabId = null, mappingDirty=false;
let revision=0, aiReady=false, aiBusy=false;
let finalPreview=null, finalTab=null, finalBusy=false, finalTimer=null;
function clearFinalApproval(){
  finalPreview=null;finalTab=null;clearTimeout(finalTimer);
  element('submission-approve').checked=false;element('submission-approve').disabled=true;element('submission-send').disabled=true;
}
const aiOrigin='http://127.0.0.1:8011';
element('extension-id').textContent='Installed extension ID: '+chrome.runtime.id;
const aiMessage=text=>{element('ai-status').textContent=text;};
function refreshAI(){element('ai-suggest').disabled=finalBusy||aiBusy||!aiReady||!preview?.token||!element('ai-consent').checked;}
const message = text => {element("status").textContent = text;};
function invalidate() {revision++;clearFinalApproval();preview = null; mappingDirty=false;element('ai-consent').checked=false;refreshAI();element("approve").checked = false; element("fill").disabled = true; element('resolve').disabled=true;element("fields").replaceChildren(); element("manual").replaceChildren();}
chrome.tabs.onActivated?.addListener(()=>{invalidate();message('Active tab changed. Scan this form again.');});
chrome.tabs.onUpdated?.addListener((id,change)=>{if((id===tabId||id===finalTab?.id)&&(change.url||change.status==='loading')){invalidate();message('Page changed. Scan this form again.');}});
function showProfile() {
  element("profile").textContent = profile ? "Loaded for this browser session: " + (profile.fields.full_name || profile.fields.email || "candidate") + ". Review values before filling." : "No profile loaded. Export it from the dashboard's Apply assistant tab.";
  element("preview").disabled = !profile||finalBusy;
}
async function activeTab() {
  const [tab] = await chrome.tabs.query({active:true, currentWindow:true});
  if (!tab?.id || !ApplyRules.supported(tab.url)) throw new Error('Open a trusted HTTPS application form. Insecure pages, browser settings and local files cannot be filled.');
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
      ...(body?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});
    if(response.status===403)throw new Error('Local AI denied access. Set ROLEATLAS_AGENT_EXTENSION_ID='+chrome.runtime.id+' in the backend and restart it.');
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
    if (!file || file.size > 20000) throw new Error("Choose a profile JSON file smaller than 20 KB.");
    const next = ApplyRules.validateProfile(JSON.parse(await file.text()));
    await chrome.storage.session.set({candidate:next});
    profile = next; showProfile(); message("Profile loaded in memory for this browser session. No cloud synchronization.");
  } catch (error) {message(error.message);}
};
element("forget").onclick = async () => {await chrome.storage.session.remove("candidate"); profile = null; invalidate(); showProfile(); message("Profile forgotten. Delete the downloaded private JSON separately if no longer needed.");};
function mappingPicker(id,key=''){
  const select=document.createElement('select');select.dataset.map=id;select.setAttribute('aria-label','Choose verified profile detail');
  select.add(new Option('Choose a known detail…',''));
  for(const candidate of ApplyRules.keys)if(profile.fields[candidate]!==undefined)select.add(new Option(ApplyRules.names[candidate]+' · '+profile.fields[candidate],candidate));
  select.value=key;
  select.onchange=()=>{revision++;mappingDirty=true;element('approve').checked=false;element('fill').disabled=true;element('resolve').disabled=false;};
  return select;
}
function renderPreview(result){
  invalidate();preview=result;
  message((result.title?result.title+'\n'+result.url+'\n\n':'')+result.message+(result.skipped?.length?'\n'+result.skipped.length+' existing/embedded fields were left untouched.':''));
  for(const field of result.fields||[]){
    const box=document.createElement('div');box.className='field';
    const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.value=field.id;check.checked=!field.review_required;
    label.append(check,document.createTextNode(' '+field.label));
    const value=document.createElement('span');value.className='value';value.textContent=field.value+(field.optionText?' → dropdown: '+field.optionText:'');
    const reason=document.createElement('p');reason.className='match-reason';reason.textContent=ApplyRules.names[field.key]+' · '+(field.review_required?'Review needed':'Strong match')+' · '+field.reason;
    box.append(label,value,reason,mappingPicker(field.id,field.key));element('fields').append(box);
  }
  for(const field of result.manual||[]){
    const box=document.createElement('div');box.className='manual-field';const heading=document.createElement('b');heading.textContent=field.label;
    const reason=document.createElement('p');reason.textContent=field.reason;box.append(heading,reason);
    if(field.canMap)box.append(mappingPicker(field.id));element('manual').append(box);
  }
  refreshAI();
}
element("preview").onclick = async () => {
  invalidate();
  const expectedRevision=revision;
  try {
    const tab = await activeTab(); tabId = tab.id;
    await chrome.scripting.executeScript({target:{tabId}, files:["rules.js", "autofill.js"]});
    const result=await invoke('preview',profile);
    if(revision===expectedRevision)renderPreview(result);
  } catch (error) {if(revision===expectedRevision){invalidate(); message(error.message);}}
};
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
  const approved = element("approve").checked;
  const ids = Array.from(element("fields").querySelectorAll("input:checked"), field => field.value);
  if (mappingDirty || !preview?.token || !approved || !ids.length) return;
  const token = preview.token;
  revision++;element('ai-consent').checked=false;refreshAI();
  element("fill").disabled = true; element("stop").disabled = false; element("preview").disabled = true;
  element("import").disabled = true; element("forget").disabled = true;element('resolve').disabled=true;
  element('approve').disabled=true;document.querySelectorAll('[data-map],#fields input').forEach(control=>control.disabled=true);
  try {
    message("Filling selected empty fields with paced input. Do not change the page; Stop interrupts remaining characters.");
    const result = await invoke("fill", {token, ids, approved});
    message(result.message + "\nFilled: " + (result.filled?.join(", ") || "none") + "\nNeeds review: " + (result.skipped?.join(", ") || "check all remaining fields"));
  } catch (error) {message(error.message + " Check partially filled fields; nothing is marked submitted.");}
  finally {invalidate(); element('approve').disabled=false;element("stop").disabled = false; element("import").disabled = false; element("forget").disabled = false; showProfile();}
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
  for(const id of ['submission-preview','submission-cancel','preview','import','forget','resolve','fill','ai-suggest'])element(id).disabled=busy;
  if(!busy){showProfile();refreshAI();refreshApproval();element('resolve').disabled=!mappingDirty;}
}
function showFinalActivity(activity){
  if(!activity)return;
  element('submission-history').textContent='Last final-click activity: '+activity.state+' · '+activity.site+' · '+new Date(activity.at).toLocaleString()+'. Not proof of a submitted application; verify with the employer. Session-only record.';
}
element('submission-preview').onclick=async()=>{
  if(finalBusy)return;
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
  const request={token:finalPreview.token,approved:true},tab=finalTab;
  clearFinalApproval();lockFinal(true);
  try{
    const activity={at:Date.now(),site:new URL(tab.url).origin,state:'approval requested; outcome unknown'};
    await chrome.storage.session.set({lastSubmission:activity});showFinalActivity(activity);
    const result=await finalAction(tab,'submit',request);
    element('submission-status').textContent=result.message;
    activity.state=result.status==='submission_attempted_unconfirmed'?'click attempted; confirmation unknown':'handoff; no click reported';
    await chrome.storage.session.set({lastSubmission:activity});showFinalActivity(activity);
  }catch(error){element('submission-status').textContent='Submission outcome is unconfirmed: '+error.message+' Check the employer page before taking any further action. No retry was made.';}
  finally{invalidate();lockFinal(false);}
};
element('submission-cancel').onclick=async()=>{
  const tab=finalTab;clearFinalApproval();
  if(tab)try{await finalAction(tab,'cancel');}catch{}
  element('submission-status').textContent='Final approval cancelled. No submission click was requested by this action.';
};
chrome.storage.session.get("candidate").then(saved => {if (saved.candidate) profile = ApplyRules.validateProfile(saved.candidate); showProfile();}).catch(error => message(error.message));
chrome.storage.session.get('lastSubmission').then(saved=>showFinalActivity(saved.lastSubmission)).catch(()=>{});
