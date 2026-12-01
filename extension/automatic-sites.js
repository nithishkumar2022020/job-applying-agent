(() => {
  const element = id => document.getElementById(id);
  async function site() {
    const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
    const url = new URL(tab.url);
    if (!ApplyRules.supported(tab.url) || url.port) throw new Error('Open a public HTTPS employer application first.');
    const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(url.origin)))].map(value=>value.toString(16).padStart(2,'0')).join('');
    return {tab, origin:url.origin, id:'roleatlas-auto-'+hash.slice(0,24)};
  }
  element('auto-enable').onclick = async () => {
    try {
      const current = await site();
      const saved = await chrome.storage.local.get('roleatlasAutoSites');
      if((saved.roleatlasAutoSites||[]).length>=50&&!(saved.roleatlasAutoSites||[]).includes(current.origin))throw new Error('Disable an unused site before enabling more than 50 sites.');
      const allowed = await chrome.permissions.request({origins:[current.origin+'/*']});
      if (!allowed) throw new Error('Site permission declined. Manual scanning still works.');
      await chrome.storage.local.setAccessLevel?.({accessLevel:'TRUSTED_CONTEXTS'});
      const origins = [...new Set([...(saved.roleatlasAutoSites||[]),current.origin])];
      const scripts = await chrome.scripting.getRegisteredContentScripts({ids:[current.id]});
      if (!scripts.length) await chrome.scripting.registerContentScripts([{id:current.id,matches:[current.origin+'/*'],js:['form-assistant.js'],runAt:'document_idle',allFrames:false,persistAcrossSessions:true}]);
      await chrome.storage.local.set({roleatlasAutoSites:origins});
      await chrome.scripting.executeScript({target:{tabId:current.tab.id},files:['form-assistant.js']});
      element('auto-status').textContent='Enabled on '+current.origin+'. Visible application forms trigger the assistant; no fields are filled automatically. Browser restrictions may require the on-page Open assistant button.';
    } catch (error) {element('auto-status').textContent=error.message;}
  };
  element('auto-disable').onclick = async () => {
    try {
      const current=await site(),saved=await chrome.storage.local.get('roleatlasAutoSites');
      await chrome.storage.local.set({roleatlasAutoSites:(saved.roleatlasAutoSites||[]).filter(value=>value!==current.origin)});
      const scripts=await chrome.scripting.getRegisteredContentScripts({ids:[current.id]});
      if(scripts.length)await chrome.scripting.unregisterContentScripts({ids:[current.id]});
      await chrome.tabs.sendMessage?.(current.tab.id,{type:'roleatlas-disable-detector'}).catch(()=>{});
      await chrome.permissions.remove({origins:[current.origin+'/*']});
      element('auto-status').textContent='Disabled on this site. Existing answers are unchanged.';
    } catch (error) {element('auto-status').textContent=error.message;}
  };
  (async()=>{try{const current=await site(),saved=await chrome.storage.local.get('roleatlasAutoSites');if((saved.roleatlasAutoSites||[]).includes(current.origin))element('auto-status').textContent='Automatic form detection is enabled on '+current.origin+'. No fields are filled automatically.';}catch{}})();
})();
