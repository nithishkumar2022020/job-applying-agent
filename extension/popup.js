const element = id => document.getElementById(id);
element('version').textContent='Installed version '+chrome.runtime.getManifest().version+' · unpacked updates require reloading the installed folder.';
let profile = null, preview = null, tabId = null, mappingDirty=false;
const message = text => {element("status").textContent = text;};
function invalidate() {preview = null; mappingDirty=false;element("approve").checked = false; element("fill").disabled = true; element('resolve').disabled=true;element("fields").replaceChildren(); element("manual").replaceChildren();}
function showProfile() {
  element("profile").textContent = profile ? "Loaded for this browser session: " + (profile.fields.full_name || profile.fields.email || "candidate") + ". Review values before filling." : "No profile loaded. Export it from the dashboard's Apply assistant tab.";
  element("preview").disabled = !profile;
}
async function activeTab() {
  const [tab] = await chrome.tabs.query({active:true, currentWindow:true});
  if (!tab?.id || !ApplyRules.supported(tab.url)) throw new Error('Open a trusted HTTPS application form. Insecure pages, browser settings and local files cannot be filled.');
  return tab;
}
async function invoke(action, argument) {
  const tab = await activeTab();
  if (tab.id !== tabId) throw new Error("Active tab changed. Preview this job again.");
  const results = await chrome.scripting.executeScript({target:{tabId}, func:(action, argument) => {
    if (!globalThis.WranglerApply) throw new Error("Application page changed. Preview again.");
    return globalThis.WranglerApply[action](argument);
  }, args:[action, argument]});
  return results[0].result;
}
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
  select.onchange=()=>{mappingDirty=true;element('approve').checked=false;element('fill').disabled=true;element('resolve').disabled=false;};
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
}
element("preview").onclick = async () => {
  invalidate();
  try {
    const tab = await activeTab(); tabId = tab.id;
    await chrome.scripting.executeScript({target:{tabId}, files:["rules.js", "autofill.js"]});
    renderPreview(await invoke('preview',profile));
  } catch (error) {invalidate(); message(error.message);}
};
element('resolve').onclick=async()=>{
  if(!preview?.token)return;
  try{
    const mappings=[...document.querySelectorAll('[data-map]')].filter(select=>select.value).map(select=>({id:select.dataset.map,key:select.value}));
    renderPreview(await invoke('resolve',{token:preview.token,mappings}));
  }catch(error){invalidate();message(error.message);}
};
function refreshApproval() {element("fill").disabled = mappingDirty || !preview?.token || !element("approve").checked || !element("fields").querySelector("input:checked");}
element("approve").onchange = refreshApproval;
element("fields").onchange = refreshApproval;
element("fill").onclick = async () => {
  const approved = element("approve").checked;
  const ids = Array.from(element("fields").querySelectorAll("input:checked"), field => field.value);
  if (mappingDirty || !preview?.token || !approved || !ids.length) return;
  const token = preview.token;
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
chrome.storage.session.get("candidate").then(saved => {if (saved.candidate) profile = ApplyRules.validateProfile(saved.candidate); showProfile();}).catch(error => message(error.message));
