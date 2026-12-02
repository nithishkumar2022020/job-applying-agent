(() => {
  const element=id=>document.getElementById(id);
  async function site(){const [tab]=await chrome.tabs.query({active:true,currentWindow:true});if(!ApplyRules.supported(tab?.url))throw new Error('Open a public HTTPS careers page.');return {tab,origin:new URL(tab.url).origin};}
  async function update(disable){
    try{
      const current=await site(),saved=await chrome.storage.local.get('roleatlasDisabledSites');
      const granted=await chrome.permissions.contains({origins:[current.origin+'/*']});
      if(!disable&&!granted&&!await chrome.permissions.request({origins:[current.origin+'/*']}))throw new Error('Browser access was not granted. Enable website access in the extension’s browser settings.');
      await chrome.storage.local.setAccessLevel?.({accessLevel:'TRUSTED_CONTEXTS'});
      await chrome.storage.local.set({roleatlasDisabledSites:disable?[...new Set([...(saved.roleatlasDisabledSites||[]),current.origin])]:(saved.roleatlasDisabledSites||[]).filter(origin=>origin!==current.origin)});
      if(disable)await chrome.tabs.sendMessage(current.tab.id,{type:'roleatlas-disable-detector'}).catch(()=>{});
      else {
        await chrome.runtime.sendMessage?.({type:'roleatlas-reconcile-sites'});
        await chrome.scripting.executeScript({target:{tabId:current.tab.id},files:['form-assistant.js']});
      }
      element('auto-status').textContent=disable?'Paused on this site. Existing answers stay unchanged.':'Enabled on this site. Reload the employer page after extension updates.';
      element('site-summary').textContent=element('auto-status').textContent;
      element('grant-site').hidden=!disable;
    }catch(error){element('auto-status').textContent=error.message;element('site-summary').textContent=error.message;}
  }
  element('auto-enable').onclick=()=>update(false);element('auto-disable').onclick=()=>update(true);
  const control=element('known-first');
  if(control&&chrome.storage.local?.get){
    chrome.storage.local.get('roleatlasKnownFirst').then(saved=>{control.checked=saved.roleatlasKnownFirst===true;});
    control.onchange=async()=>{await chrome.storage.local.setAccessLevel?.({accessLevel:'TRUSTED_CONTEXTS'});await chrome.storage.local.set({roleatlasKnownFirst:control.checked});element('auto-status').textContent=control.checked?'Known fields fill first on newly detected forms. No final submission.':'Automatic filling paused. Manual preview remains available.';try{const current=await site();if(chrome.tabs.sendMessage)await chrome.tabs.sendMessage(current.tab.id,{type:'roleatlas-known-preference',enabled:control.checked});}catch{}if(control.checked)document.getElementById('assist-start').click();};
  }
  (async()=>{try{const current=await site(),granted=await chrome.permissions.contains({origins:[current.origin+'/*']}),saved=await chrome.storage.local.get('roleatlasDisabledSites');const enabled=granted&&!(saved.roleatlasDisabledSites||[]).includes(current.origin);element('auto-status').textContent=enabled?'Website access granted · careers launcher enabled.':'Enable this site once to allow its on-page assistant. Known-fields-first is a separate preference.';element('site-summary').textContent=element('auto-status').textContent;element('grant-site').hidden=enabled;}catch{}})();
})();
