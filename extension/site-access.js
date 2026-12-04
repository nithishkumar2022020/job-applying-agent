(() => {
  const base=api=>api.runtime.getURL?api.runtime.getURL('popup.html'):'chrome-extension://'+api.runtime.id+'/popup.html';
  const hash=async text=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text)))].map(value=>value.toString(16).padStart(2,'0')).join('');
  async function panel(sender,api,progress={}){
    const record={nonce:crypto.randomUUID(),tabId:sender.tab.id,pageHash:await hash(sender.url),at:Date.now(),progress};
    await api.storage.session.set({['roleatlasPanel'+sender.tab.id]:record});
    return base(api)+'?panel='+record.nonce;
  }
  async function validate(message,sender,api){
    if(sender.id!==api.runtime.id||!sender.url?.startsWith(base(api)+'?panel=')||!sender.tab?.id)return {valid:false};
    const saved=await api.storage.session.get('roleatlasPanel'+sender.tab.id),record=saved['roleatlasPanel'+sender.tab.id];
    const [tab]=await api.tabs.query({active:true,lastFocusedWindow:true});
    if(!record||record.nonce!==message.nonce||Date.now()-record.at>3600000||tab?.id!==record.tabId||await hash(tab.url)!==record.pageHash)return {valid:false};
    const url=new URL(tab.url),disabled=await api.storage.local.get('roleatlasDisabledSites');
    if(url.protocol!=='https:'||url.port||(disabled.roleatlasDisabledSites||[]).includes(url.origin)||!await api.permissions.contains({origins:[url.origin+'/*']}))return {valid:false};
    if(api.windows?.get&&!(await api.windows.get(tab.windowId)).focused)return {valid:false};
    return {valid:true,tabId:record.tabId,progress:record.progress};
  }
  const reconciliations=new WeakMap();
  function reconcile(api){
    const task=(reconciliations.get(api)||Promise.resolve()).catch(()=>{}).then(()=>reconcileNow(api));
    reconciliations.set(api,task);
    return task.finally(()=>{if(reconciliations.get(api)===task)reconciliations.delete(api);});
  }
  async function reconcileNow(api){
    if(!api.permissions.getAll||!api.scripting?.getRegisteredContentScripts)return;
    await api.storage.local.setAccessLevel?.({accessLevel:'TRUSTED_CONTEXTS'});
    await api.storage.session.setAccessLevel?.({accessLevel:'TRUSTED_CONTEXTS'});
    const grants=await api.permissions.getAll(),matches=(grants.origins||[]).filter(origin=>origin.startsWith('https://'));
    const scripts=(await api.scripting.getRegisteredContentScripts()).filter(script=>script.id==='roleatlas-assistant-v2'||script.id.startsWith('roleatlas-auto-'));
    if(scripts.length===1&&scripts[0].id==='roleatlas-assistant-v2'&&JSON.stringify([...scripts[0].matches].sort())===JSON.stringify([...matches].sort()))return;
    if(scripts.length)await api.scripting.unregisterContentScripts({ids:scripts.map(script=>script.id)});
    if(matches.length)await api.scripting.registerContentScripts([{id:'roleatlas-assistant-v2',matches,js:['form-assistant.js'],allFrames:false,runAt:'document_idle',persistAcrossSessions:true}]);
  }
  globalThis.RoleAtlasSiteAccess={panel,validate,reconcile};
  if(typeof module!=='undefined')module.exports=globalThis.RoleAtlasSiteAccess;
})();
