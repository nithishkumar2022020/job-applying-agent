"use strict";
(() => {
  let busy=false, rows=[], after=0, before=null, filters=new URLSearchParams(), extensionLoaded=false;
  const controls=['applyLogFilters','refreshLogs','olderLogs','downloadLogs'];
  function render(){
    const fragment=document.createDocumentFragment();
    for(const item of rows){
      const line=document.createElement('span');line.className='log-line log-'+item.level;
      const details=Object.entries(item.details||{}).map(([key,value])=>key+'='+value).join(' · ');
      line.textContent=formatDate(item.created_at)+' ['+item.level.toUpperCase()+'] '+item.category+(item.source?' · '+item.source:'')+(item.run_id?' #'+item.run_id:'')+'\n'+item.message+(details?'\n'+details:'')+'\n\n';
      fragment.append(line);
    }
    if(!rows.length)fragment.append(document.createTextNode('No retained events match these filters. Earlier in-memory sessions cannot be recovered.'));
    const nearBottom=$('logs').scrollTop+$('logs').clientHeight>=$('logs').scrollHeight-40;
    $('logs').replaceChildren(fragment);
    if($('followLogs').checked&&nearBottom)$('logs').scrollTop=$('logs').scrollHeight;
    $('olderLogs').disabled=!before;
  }
  async function extensionInfo(){
    if(extensionLoaded||!state.live)return;
    try{
      const info=await api('/api/apply-assistant/extension-info');
      $('extensionInstallInfo').textContent='Local version '+info.version+'. To avoid ZIP downloads, load unpacked once from '+info.folder+'. When these files change, reload the extension in chrome://extensions or edge://extensions and refresh the employer tab. This is not a silent automatic updater.';
      extensionLoaded=true;
    }catch{}
  }
  async function refresh(force=false, mode='live'){
    if(!state.live||busy||(!force&&(state.tab!=='sources'||!$('followLogs').checked)))return;
    busy=true;
    try{
      const query=new URLSearchParams(filters);
      if(mode==='older'&&before)query.set('before',before);
      else if(mode==='live'&&after)query.set('after',after);
      const payload=await api('/api/logs?'+query);
      if(mode==='older'){rows=[...payload.items,...rows];before=payload.next_before;$('followLogs').checked=false;}
      else if(mode==='reset'||!after){rows=payload.items;before=payload.next_before;after=payload.next_after;}
      else{rows=[...rows,...payload.items];after=payload.next_after;}
      rows=[...new Map(rows.map(item=>[item.id,item])).values()].sort((first,second)=>first.id-second.id);
      if(rows.length>1000){rows=mode==='older'?rows.slice(0,1000):rows.slice(-1000);before=rows[0]?.id;}
      render();
      if(mode==='older')$('logs').scrollTop=0;
      else if(force&&$('followLogs').checked)$('logs').scrollTop=$('logs').scrollHeight;
      for(const id of controls)if(id!=='olderLogs')$(id).disabled=false;
      $('logStatus').textContent=rows.length+' shown · '+payload.retained+' retained · refreshed '+formatDate(new Date().toISOString())+' · scheduler heartbeat: '+factDate(payload.heartbeat)+'. Logs stop updating if the backend is unreachable.';
      await extensionInfo();
    }catch(error){$('logStatus').textContent='Log connection unavailable; displayed history may be stale. '+error.message+' If the API is down, inspect data/service-logs/stderr.log locally.';}
    finally{busy=false;}
  }
  $('applyLogFilters').onclick=()=>{
    filters=new URLSearchParams();
    for(const [key,id]of [['level','logLevel'],['category','logCategory'],['source','logSource'],['q','logQuery']])if($(id).value.trim())filters.set(key,$(id).value.trim());
    after=0;before=null;refresh(true,'reset');
  };
  $('refreshLogs').onclick=()=>refresh(true);
  $('olderLogs').onclick=()=>refresh(true,'older');
  $('followLogs').onchange=()=>{if($('followLogs').checked){after=0;refresh(true,'reset').then(()=>$('logs').scrollTop=$('logs').scrollHeight);}};
  $('downloadLogs').onclick=async()=>{
    try{
      const query=new URLSearchParams(filters);query.set('download','true');
      const response=await fetch(backend.replace(/\/$/,'')+'/api/logs?'+query,{cache:'no-store'});
      if(!response.ok)throw new Error('Log export unavailable');
      const url=URL.createObjectURL(await response.blob()), link=document.createElement('a');
      link.href=url;link.download='roleatlas-events.ndjson';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(error){toast(error.message);}
  };
  const installInfo=document.createElement('p');installInfo.id='extensionInstallInfo';installInfo.className='field-hint';
  installInfo.textContent='For local development, load this repository’s extension folder once rather than repeatedly downloading ZIPs. Reload it from the browser Extensions page after changes. ZIP copies do not track this folder.';
  $('downloadExtension').after(installInfo);
  const shortcut=document.createElement('button');shortcut.className='text-button';shortcut.textContent='Activity logs';
  shortcut.onclick=()=>{showTab('sources');refresh(true);$('logs').focus({preventScroll:true});$('logs').closest('.log-surface').scrollIntoView({block:'start',behavior:'instant'});};
  document.querySelector('.search-context').append(shortcut);
  window.RoleAtlasLogs={refresh};
  setInterval(()=>{for(const id of controls)if(id!=='olderLogs')$(id).disabled=!state.live;refresh();extensionInfo();},8000);
})();
