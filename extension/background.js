async function openDetectedAssistant(message, sender, api=chrome) {
  if (!['roleatlas-form-detected','roleatlas-open-assistant'].includes(message?.type)||sender.id!==api.runtime.id||sender.frameId!==0||!sender.tab?.id) return {opened:false};
  let url;
  try {url=new URL(sender.url);if(url.protocol!=='https:'||url.username||url.password||url.port)return {opened:false};}catch{return {opened:false};}
  const saved=await api.storage.local.get('roleatlasAutoSites');
  if (!(saved.roleatlasAutoSites||[]).includes(url.origin)||!await api.permissions.contains({origins:[url.origin+'/*']})) return {opened:false};
  const [active]=await api.tabs.query({active:true,lastFocusedWindow:true});
  if (active?.id!==sender.tab.id||active.url!==sender.url) return {opened:false};
  if (api.windows?.get&&!(await api.windows.get(sender.tab.windowId)).focused) return {opened:false};
  if (message.type==='roleatlas-form-detected') {
    const signature=/^[a-f0-9]{64}$/.test(message.form_signature||'')?message.form_signature:'';
    const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sender.url+signature)))].map(value=>value.toString(16).padStart(2,'0')).join('');
    const key='roleatlasAutoSeen'+sender.tab.id, previous=await api.storage.session.get(key);
    if(previous[key]&&(Date.now()-previous[key].at<15000||previous[key].hash===hash&&Date.now()-previous[key].at<600000))return {opened:false};
    await api.storage.session.set({[key]:{hash,at:Date.now()}});
  }
  const pageHash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sender.url)))].map(value=>value.toString(16).padStart(2,'0')).join('');
  await api.storage.session.set({roleatlasAutoScan:{tabId:sender.tab.id,pageHash,at:Date.now()}});
  try {await api.action.openPopup({windowId:sender.tab.windowId});return {opened:true};}
  catch {return {opened:false,message:'Use the RoleAtlas on-page prompt or toolbar icon.'};}
}
if(globalThis.chrome?.runtime?.onMessage) chrome.runtime.onMessage.addListener((message,sender,reply)=>{
  openDetectedAssistant(message,sender).then(reply).catch(()=>reply({opened:false}));return true;
});
if(typeof module!=='undefined')module.exports={openDetectedAssistant};
