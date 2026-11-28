"use strict";
(() => {
  let busy=false, cursor=null, visible=[], engineState=null, previous='';
  let enabled=localStorage.getItem('roleatlas_browser_alerts')==='true';
  const supported=()=>window.isSecureContext&&'Notification' in window;
  const supportedLock=()=>Boolean(navigator.locks?.request);
  function permissionText(){
    if(!supported())return 'Browser notifications are unavailable here. Use Chrome or Edge on localhost; the inbox still works.';
    if(Notification.permission==='denied')return 'Notifications are blocked. Allow them in browser site settings and macOS notification settings, then enable alerts again.';
    return (enabled&&Notification.permission==='granted'?'Browser alerts enabled. ':'Browser alerts off. ')+'Keep this tab open; suspended tabs can delay delivery. Quiet 10pm–8am IST; digest at 9am IST. Closing the tab does not stop searches.';
  }
  function permissionUI(){
    $('browserAlerts').textContent=enabled?'Disable browser alerts':'Enable browser alerts';
    $('browserAlertStatus').textContent=permissionText();
    $('browserAlerts').disabled=!state.live||!supported();
    $('testBrowserAlerts').disabled=!state.live||!supported()||Notification.permission!=='granted'||!enabled;
  }
  function render(){
    $('alertList').innerHTML=visible.map(item=>'<article class="inbox-row"><div class="section-heading"><h3>'+esc(item.title)+'</h3><span class="badge">'+esc(item.kind==='strong'?'Strong fit':item.kind==='digest'?'Review digest':'Review lead')+'</span></div><p>'+esc(item.company||'')+(item.company?' · ':'')+esc(item.body)+'</p><p class="field-hint">'+esc(formatDate(item.created_at))+' · '+(item.read_at?'Read':'Unread')+'</p>'+(item.job_id?'<button class="text-button" data-alert-job="'+esc(item.job_id)+'" data-alert-id="'+item.id+'">View listing</button>':'')+(item.items?'<details><summary>View digest leads</summary>'+item.items.map(job=>'<p><button class="text-button" data-alert-job="'+esc(job.job_id)+'" data-alert-id="'+item.id+'">'+esc(job.company)+' · '+esc(job.title)+'</button></p>').join('')+'</details>':'')+(!item.read_at?'<button class="text-button" data-alert-read="'+item.id+'">Mark read</button>':'')+'</article>').join('')||'<p class="field-hint">No new alerts yet. Existing jobs form a silent baseline; source backfills go into review rather than flooding notifications.</p>';
    $('moreAlerts').hidden=!cursor;
    $('readAlerts').disabled=!visible.some(item=>!item.read_at);
  }
  async function inbox(earlier=false){
    const payload=await api('/api/alerts'+(earlier&&cursor?'?before='+cursor:''));
    visible=earlier?[...visible,...payload.items]:payload.items;
    cursor=payload.next_cursor;
    $('alertUnread').textContent=payload.unread;
    const signature=JSON.stringify(visible);
    if(signature!==previous){previous=signature;render();}
  }
  async function acknowledge(ids, action, token=''){
    return api('/api/alerts/ack',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ids,action,token})});
  }
  async function deliver(){
    if(!enabled||!supported()||Notification.permission!=='granted')return;
    const claimed=await api('/api/alerts/claim',{method:'POST'});
    if(!claimed.items.length)return;
    const ids=claimed.items.map(item=>item.id), first=claimed.items[0];
    try{
      const notification=new Notification(claimed.items.length===1?first.title:claimed.items.length+' RoleAtlas updates',{
        body:claimed.items.length===1?first.body:'New leads and digests are waiting in your private inbox.',
        tag:'roleatlas-'+ids.join('-'),silent:true
      });
      notification.onclick=async()=>{
        window.focus();
        if(claimed.items.length===1&&first.job_id){showTab('jobs');await showJob(first.job_id);}else showTab('sources');
        await acknowledge(ids,'read');notification.close();await inbox();
      };
      notification.onerror=()=>acknowledge(ids,'release',claimed.token).catch(()=>{});
      await acknowledge(ids,'requested',claimed.token);
    }catch(error){await acknowledge(ids,'release',claimed.token);throw error;}
  }
  async function refresh(){
    if(busy||!state.live)return;
    busy=true;
    try{
      engineState=await api('/api/engine');
      $('engineSummary').textContent=engineState.reason+(engineState.running?' · local service active':' · install/start the local service to enable scheduling')+(engineState.current_source?' · Fetching '+engineState.current_source+' since '+factDate(engineState.source_started_at):'');
      $('engineSchedule').textContent='Last completed: '+factDate(engineState.last_completed)+' · Next search: '+factDate(engineState.next_scan)+' · Next employer research: '+factDate(engineState.next_research)+(engineState.research_note?' · '+engineState.research_note:'')+(engineState.schedule_error?' · '+engineState.schedule_error:'');
      $('engineToggle').disabled=!engineState.running;
      $('engineToggle').textContent=engineState.enabled?'Pause scheduled searches':'Resume scheduled searches';
      permissionUI();await inbox();
      try{
        if(supportedLock())await navigator.locks.request('roleatlas-browser-alerts',{ifAvailable:true},lock=>lock?deliver():undefined);
        else await deliver();
      }catch(error){$('browserAlertStatus').textContent='Notification request failed; your inbox is safe. '+error.message;}
    }catch(error){$('engineSummary').textContent='Engine/alerts unavailable · '+error.message;}
    finally{busy=false;}
  }
  $('browserAlerts').onclick=async()=>{
    if(enabled){enabled=false;}else{
      try{enabled=(await Notification.requestPermission())==='granted';}catch{enabled=false;}
    }
    localStorage.setItem('roleatlas_browser_alerts',String(enabled));permissionUI();await refresh();
  };
  $('testBrowserAlerts').onclick=()=>{
    try{new Notification('RoleAtlas notification test',{body:'Test only. Searches run locally; nothing applies for jobs automatically.',tag:'roleatlas-test',silent:true});toast('Test requested. If no banner appears, check browser/macOS notification settings and Focus mode.');}catch(error){toast('Notification test failed: '+error.message);}
  };
  $('engineToggle').onclick=async()=>{
    try{await api('/api/engine/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:!engineState.enabled})});await refresh();}catch(error){toast(error.message);}
  };
  $('readAlerts').onclick=async()=>{await acknowledge(visible.filter(item=>!item.read_at).slice(0,100).map(item=>item.id),'read');await inbox();};
  $('moreAlerts').onclick=()=>inbox(true).catch(error=>toast(error.message));
  document.addEventListener('click',async event=>{
    const read=event.target.closest('[data-alert-read]'),job=event.target.closest('[data-alert-job]');
    if(!read&&!job)return;
    try{await acknowledge([Number(read?.dataset.alertRead||job.dataset.alertId)],'read');if(job)await showJob(job.dataset.alertJob);await inbox();}catch(error){toast(error.message);}
  });
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
  window.addEventListener('focus',refresh);
  window.addEventListener('storage',event=>{if(event.key==='roleatlas_browser_alerts'){enabled=event.newValue==='true';permissionUI();}});
  const shortcut=document.createElement('button');shortcut.className='text-button';shortcut.textContent='Alerts & engine';shortcut.onclick=()=>{showTab('sources');refresh();};
  document.querySelector('.search-context').append(shortcut);
  window.RoleAtlasAlerts={refresh};
  permissionUI();
})();
