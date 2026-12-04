(() => {
  function create(options){
    const panel=document.createElement('details');panel.id='active-assistant';
    panel.innerHTML='<summary>Active Codex assistance · development bridge</summary><p>An active Codex chat can select confirmed evidence blocks for remaining text answers. This is not an always-on model service or a live Gemini connection. Keep this panel open. The backend makes no provider API call and generated proposals still require your review.</p><label><input id="assistant-bridge-consent" type="checkbox">Make this draft’s remaining text questions and confirmed evidence available to my active Codex assistant. Do not share raw files or allow filling/submission.</label><button id="assistant-bridge-request" class="secondary" disabled>Request grounded answer proposals</button><button id="assistant-bridge-cancel" class="quiet" disabled>Cancel assistant request</button><p id="assistant-bridge-status" role="status">Scan remaining answers first. Compensation, work-authorisation, consent and unsupported controls do not enter this bridge.</p>';
    options.target.append(panel);
    const element=id=>panel.querySelector('#'+id),message=text=>{element('assistant-bridge-status').textContent=text;};
    let task=null,timer=null,epoch=0,changing=false,consentScope='';
    const locked=()=>changing||task!==null;
    function eligible(snapshot){return Boolean(snapshot?.draft?.answers?.some(item=>['text','textarea'].includes(item.field.type)&&['missing','proposed'].includes(item.state)&&!item.requires_fresh_review));}
    function refresh(){
      const snapshot=options.snapshot(),scope=snapshot?.draft?JSON.stringify([snapshot.draft.id,snapshot.draft.revision,snapshot.scan?.token]):'';
      if(scope!==consentScope){consentScope=scope;element('assistant-bridge-consent').checked=false;}
      element('assistant-bridge-request').disabled=locked()||options.busy()||!eligible(snapshot)||!element('assistant-bridge-consent').checked;
      element('assistant-bridge-consent').disabled=locked()||!eligible(snapshot);
      element('assistant-bridge-cancel').disabled=!locked();
      options.lock(locked());
    }
    function stopTask(record){
      if(record?.status==='pending')return options.request('assistant/cancel',{task_id:record.id,revision:record.revision}).catch(()=>{});
      return Promise.resolve();
    }
    function cancel(){
      epoch++;clearTimeout(timer);timer=null;
      const previous=task;task=null;changing=false;stopTask(previous);refresh();
      message('Request stopped locally. Any saved proposals remain unapproved; an unreachable request expires automatically. Nothing was filled.');
    }
    function same(start,expected){
      const snapshot=options.snapshot();
      return epoch===expected&&snapshot?.generation===start.generation&&snapshot.draft?.id===start.draft.id&&snapshot.scan?.token===start.scan.token;
    }
    function checkTask(record,draftId){
      if(!record||!/^[a-f0-9]{32}$/.test(record.id||'')||!Number.isInteger(record.revision)||record.revision<1||record.draft_id!==draftId||!['pending','completed','cancelled','expired','stale'].includes(record.status)||!Number.isFinite(record.expires_at))throw Error('Invalid local assistant task. Rescan before requesting again.');
      return record;
    }
    async function poll(start,expected){
      if(!same(start,expected)||!task)return;
      try{
        await options.current();
        if(Date.now()>=task.expires_at*1000||Date.now()>=(start.scan.expires_at||start.deadline))throw Error('The current form/request expired. Scan and review again.');
        const fresh=checkTask(await options.request('assistant/task/'+task.id),start.draft.id);
        if(!same(start,expected))return;
        if(fresh.id!==task.id||fresh.revision<task.revision)throw Error('Assistant task changed unexpectedly. Rescan before reviewing proposals.');
        task=fresh;
        if(task.status==='pending'){timer=setTimeout(()=>poll(start,expected),1500);return;}
        if(task.status!=='completed')throw Error('Assistant request '+task.status+'. Rescan; existing employer answers are unchanged.');
        const updated=await options.request('draft/'+start.draft.id);
        await options.current();
        if(!same(start,expected))return;
        if(updated.url!==start.draft.url||JSON.stringify(updated.answers.map(item=>item.field))!==JSON.stringify(start.draft.answers.map(item=>item.field)))throw Error('Application questions changed. Scan again before reviewing proposals.');
        task=null;changing=false;timer=null;options.replace(updated);refresh();
        message('Assistant proposals are ready. They contain selected confirmed facts, not newly invented qualifications. Review and approve each answer; nothing was filled.');
      }catch(error){if(same(start,expected)){cancel();options.stop();message(error.message+' Nothing was submitted.');}}
    }
    element('assistant-bridge-consent').onchange=refresh;
    element('assistant-bridge-cancel').onclick=()=>options.stop();
    element('assistant-bridge-request').onclick=async()=>{
      if(locked()||options.busy()||!element('assistant-bridge-consent').checked)return;
      const snapshot=options.snapshot();
      if(!eligible(snapshot))return;
      if(snapshot.editing){message('Approve your current edits or rescan explicitly before requesting assistance. Your edits have not been discarded.');return;}
      const start={...snapshot,deadline:Date.now()+300000},expected=++epoch;
      changing=true;refresh();message('Creating a private, expiring request for the active assistant. No provider call or filling…');
      try{
        await options.current();
        const created=checkTask(await options.request('assistant/request',{draft_id:start.draft.id,revision:start.draft.revision,approved:true}),start.draft.id);
        if(!same(start,expected)){stopTask(created);return;}
        task=created;changing=false;refresh();
        message('Waiting for the active Codex assistant. No always-on model is connected. You can cancel and answer manually; nothing has been filled.');
        timer=setTimeout(()=>poll(start,expected),100);
      }catch(error){if(same(start,expected)){changing=false;task=null;refresh();message(error.message);}}
    };
    refresh();
    return {refresh,cancel,get locked(){return locked();}};
  }
  globalThis.RoleAtlasAnswerBridgeUI={create};
})();
