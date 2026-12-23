"use strict";
(() => {
  const launcher=document.createElement('button');
  launcher.className='site-assistant-launcher';launcher.id='siteAssistantLauncher';launcher.textContent='Ask RoleAtlas';
  const dialog=document.createElement('dialog');dialog.className='site-assistant';dialog.id='siteAssistant';dialog.setAttribute('aria-labelledby','siteAssistantTitle');
  dialog.innerHTML='<header><h2 id="siteAssistantTitle">Your workspace assistant</h2><button class="secondary" id="siteAssistantClose" aria-label="Close assistant">Close</button></header><div class="site-assistant-content"><p class="site-assistant-small">Search, manage listings and update your stack. Changes are previewed. Marking a job irrelevant also learns a reversible similar-role rule.</p><label for="siteAssistantJob">Listing context</label><select id="siteAssistantJob"><option value="">No listing selected</option></select><div class="toolbar"><button class="secondary" data-assistant-prompt="retrieve hidden jobs">Hidden jobs & rules</button><button class="secondary" data-assistant-prompt="open profile">Profile</button><button class="secondary" data-assistant-prompt="search jobs now">Search jobs now</button></div><div id="siteAssistantTranscript" class="site-assistant-transcript" aria-live="polite"></div><form id="siteAssistantForm"><label for="siteAssistantMessage">What would you like to do?</label><textarea id="siteAssistantMessage" maxlength="2000" placeholder="Add Kubernetes to my tech stack, or mark this job irrelevant…" required></textarea><div class="toolbar"><button id="siteAssistantSend">Send request</button><span id="siteAssistantStatus" class="site-assistant-small" role="status">Local command tools · no external model calls</span></div></form></div>';
  document.body.append(launcher,dialog);
  const connections=document.createElement('details');connections.id='siteAssistantConnections';
  connections.innerHTML='<summary>Tools & connections</summary><p>Opt-in MCP expansion. This first adapter connects to a local MCP bridge only; it does not inherit Codex accounts, device access or credentials.</p><p id="siteAssistantMCPStatus" role="status"></p><label>Connection name<input id="siteAssistantMCPName" maxlength="80" placeholder="My local tools"></label><label>Local MCP endpoint<input id="siteAssistantMCPUrl" placeholder="http://127.0.0.1:8765/mcp"></label><label class="check-line"><input type="checkbox" id="siteAssistantMCPConfirmed">I trust this locally running server and approve inspecting its tools. Each tool still needs its own permission.</label><div class="toolbar"><button type="button" id="siteAssistantMCPConnect">Add connection</button><button type="button" class="secondary" id="siteAssistantMCPRefresh">Refresh connections</button></div><div id="siteAssistantMCPRows"></div>';
  dialog.querySelector('.site-assistant-content').append(connections);
  let busy=false,records=new Map();
  const preparedControls=new Map();
  const observedTasks=new Set();
  function message(title,text){
    const section=document.createElement('section');section.className='site-assistant-message';
    const heading=document.createElement('h3');heading.textContent=title;section.append(heading);
    if(text){const body=document.createElement('p');body.textContent=text;section.append(body);}
    $('siteAssistantTranscript').append(section);section.scrollIntoView({block:'nearest'});return section;
  }
  function populate(selected){
    const previous=selected??$('siteAssistantJob').value;
    const jobs=[...new Map([...availableJobs(),...records.values()].map(job=>[job.id,job])).values()];
    $('siteAssistantJob').innerHTML='<option value="">No listing selected</option>'+jobs.map(job=>'<option value="'+esc(job.id)+'">'+esc(job.company+' · '+job.title)+'</option>').join('');
    $('siteAssistantJob').value=previous;
  }
  function open(jobId){populate(jobId??($('jobDialog').open?dialogJobId:undefined));controls();if(!dialog.open)dialog.showModal();$('siteAssistantMessage').focus();}
  launcher.onclick=()=>open();$('siteAssistantClose').onclick=()=>dialog.close();
  function controls(){
    dialog.setAttribute('aria-busy',String(busy));
    $('siteAssistantSend').disabled=busy;
    $('siteAssistantStatus').textContent=busy?'Working…':state.live?'Local command tools · no external model calls':'Read-only snapshot · connect your local backend for assistant actions';
  }
  async function request(path,body){return api('/api/site-assistant'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
  async function loadConnections(){
    if(!state.live){$('siteAssistantMCPStatus').textContent='Local backend required.';return;}
    try{
      const value=await api('/api/site-assistant/mcp');
      $('siteAssistantMCPStatus').textContent=value.sdk_available?'Optional MCP client available. Connections remain opt-in.':'Optional MCP client not installed. Install requirements-mcp.txt locally before inspecting a server; no tools are automatically enabled.';
      $('siteAssistantMCPRows').replaceChildren();
      for(const connector of value.connectors){
        const section=document.createElement('section'),heading=document.createElement('h3'),note=document.createElement('p');
        heading.textContent=connector.name;note.textContent=connector.url+' · '+(connector.enabled?'enabled':'disabled')+' · '+(connector.discovery_complete?'catalogue complete':'catalogue not yet complete');section.append(heading,note);
        const inspect=document.createElement('button');inspect.className='secondary';inspect.textContent='Inspect tools';inspect.disabled=!connector.enabled;
        inspect.onclick=async()=>{inspect.disabled=true;try{await request('/mcp/inspect',{connector_id:connector.id});await loadConnections();}catch(error){$('siteAssistantMCPStatus').textContent=error.message;inspect.disabled=false;}};section.append(inspect);
        const choices=[];
        for(const tool of connector.tools){
          const label=document.createElement('label'),checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=Boolean(connector.allowed[tool.name]);label.append(checkbox,document.createTextNode(' '+tool.name));section.append(label);choices.push({tool,checkbox});
          const details=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('pre');summary.textContent='Review tool definition';body.textContent=JSON.stringify(tool,null,2);details.append(summary,body);section.append(details);
          const args=document.createElement('textarea');args.rows=2;args.value='{}';args.setAttribute('aria-label',tool.name+' JSON arguments');
          const call=document.createElement('button');call.className='secondary';call.textContent='Preview '+tool.name;call.disabled=!connector.enabled||!connector.allowed[tool.name];
          call.onclick=()=>{try{const value=JSON.parse(args.value);send('call mcp '+connector.id+' '+tool.name+' '+JSON.stringify(value));}catch{message('Invalid tool arguments','Enter a valid JSON object. No tool was called.');}};
          section.append(args,call);
        }
        const confirmation=document.createElement('label'),confirmed=document.createElement('input');confirmed.type='checkbox';confirmation.append(confirmed,document.createTextNode(' I reviewed and approve these exact selected tool definitions. Descriptions are not trusted instructions.'));section.append(confirmation);
        const allow=document.createElement('button');allow.className='secondary';allow.textContent='Allow selected tools';allow.disabled=true;confirmed.onchange=()=>allow.disabled=!confirmed.checked;
        allow.onclick=async()=>{allow.disabled=true;try{await request('/mcp/permissions',{connector_id:connector.id,allowed_tools:choices.filter(item=>item.checkbox.checked).map(item=>item.tool.name),enabled:true});await loadConnections();}catch(error){message('Permissions unchanged',error.message);allow.disabled=false;}};
        const disable=document.createElement('button');disable.className='secondary';disable.textContent='Disable connection';disable.onclick=async()=>{try{await request('/mcp/permissions',{connector_id:connector.id,allowed_tools:[],enabled:false});await loadConnections();}catch(error){message('Connection not disabled',error.message);}};
        section.append(allow,disable);$('siteAssistantMCPRows').append(section);
      }
    }catch(error){$('siteAssistantMCPStatus').textContent=error.message;}
  }
  $('siteAssistantMCPRefresh').onclick=loadConnections;
  $('siteAssistantMCPConnect').onclick=async()=>{
    if(!$('siteAssistantMCPConfirmed').checked){$('siteAssistantMCPStatus').textContent='Review and check the connection opt-in first.';return;}
    try{await request('/mcp/connect',{name:$('siteAssistantMCPName').value,url:$('siteAssistantMCPUrl').value,opt_in:true});$('siteAssistantMCPConfirmed').checked=false;await loadConnections();}
    catch(error){$('siteAssistantMCPStatus').textContent=error.message;}
  };
  connections.addEventListener('toggle',()=>{if(connections.open)loadConnections();});
  async function refresh(){await refreshJobs();renderSaved();populate();}
  async function clientAction(action,planId){
    if(action.action==='bookmark'){
      if(state.saved.has(action.job_id)!==action.saved)toggleSaved(action.job_id);
      return {state:'ui_applied',message:action.saved?'Listing bookmarked in this browser.':'Bookmark removed in this browser.'};
    }
    if(action.action==='job_workspace'){
      if(action.destination==='listing'){
        const section=message('Stored listing link','Use this link to open the saved URL. A displayed link is not proof that the employer page loaded.');
        const anchor=document.createElement('a');anchor.href=safeUrl(action.source_url);anchor.target='_blank';anchor.rel='noopener noreferrer';anchor.className='secondary';anchor.textContent='Open saved listing URL';section.append(anchor);
        return {state:'manual_required',message:'Stored listing URL is ready for a direct click, avoiding browser popup restrictions.'};
      }
      dialog.close();window.dispatchEvent(new CustomEvent(action.destination==='documents'?'roleatlas-prepare-documents':'roleatlas-open-application',{detail:{jobId:action.job_id}}));
      return {state:'dispatched',message:'Selected-job '+action.destination+' workflow opened. Its own validation and approvals still apply; no document completion or application submission is implied.'};
    }
    if(action.action==='site_control'){
      const prepared=preparedControls.get(planId);
      if(!prepared)throw Error('This control preview is no longer in this browser. Create a fresh preview.');
      dialog.close();
      return RoleAtlasSiteControls.execute(prepared,tab=>showTab(tab));
    }
    if(action.action==='navigate'){dialog.close();showTab(action.target);return {state:'ui_applied',message:'Opened '+action.target+'.'};}
    const target=action.target;
    if(target==='catalogue'){
      const section=message('Website action catalogue','References are current website controls, not arbitrary code. Try “set experience filter to 0.5” or “click apply filters”. Personal confirmations remain manual.');
      const groups=new Map();
      for(const item of RoleAtlasSiteControls.catalogue()){
        const group=item.tab||'global';
        if(!groups.has(group)){
          const details=document.createElement('details'),summary=document.createElement('summary');summary.textContent=group;details.append(summary);section.append(details);groups.set(group,details);
        }
        const row=document.createElement('p');row.textContent=item.target+' · '+item.label+' · '+item.type+(item.disabled?' · unavailable until prerequisites are met':'')+(item.manual_reason?' · direct user decision required':'');groups.get(group).append(row);
      }
      return {state:'ui_applied',message:'Displayed the current control catalogue.'};
    }
    if(['mapView','listView','themeToggle','refreshJobsNow'].includes(target)){
      const button=$(target);if(!button||button.disabled)throw Error('That control is unavailable or already busy.');
      if(target!=='themeToggle'){dialog.close();showTab('jobs');}button.click();
      return {state:target==='refreshJobsNow'?'dispatched':'ui_applied',message:target==='refreshJobsNow'?'Search request dispatched; see Source activity for its actual progress.':'Updated the website view.'};
    } else if(['dark','light'].includes(target)){
      if(document.documentElement.dataset.theme!==target)$('themeToggle').click();
      return {state:'ui_applied',message:'Theme is now '+target+'.'};
    } else if(['save','unsave'].includes(target)){
      if(!action.job_id)throw Error('Select a listing first.');
      if((target==='save')!==state.saved.has(action.job_id))toggleSaved(action.job_id);
      return {state:'ui_applied',message:'Bookmark state updated.'};
    } else if(target==='documents'){
      if(!action.job_id)throw Error('Select a listing first.');
      dialog.close();window.dispatchEvent(new CustomEvent('roleatlas-prepare-documents',{detail:{jobId:action.job_id}}));
      return {state:'dispatched',message:'Document preparation handed to its existing workspace; PDFs and approvals are not assumed complete.'};
    } else throw Error('This control is not connected yet; no action taken.');
  }
  function showRules(section,result){
    const rules=result.rules||[];
    if(!rules.some(rule=>rule.active)){const text=document.createElement('p');text.textContent='No active learned rules.';section.append(text);}
    for(const rule of rules.filter(item=>item.active)){
      const row=document.createElement('div');const text=document.createElement('p');text.textContent=rule.explanation;row.append(text);
      const disable=document.createElement('button');disable.className='secondary';disable.textContent='Disable rule';
      disable.onclick=async()=>{disable.disabled=true;try{await request('/rules/disable',{rule_id:rule.id});await refresh();text.textContent='Rule disabled. Listings hidden individually remain hidden until restored.';}catch(error){message('Could not disable rule',error.message);disable.disabled=false;}};
      row.append(disable);section.append(row);
    }
  }
  async function renderResult(proposal){
    const result=proposal.result||{};
    const section=message('RoleAtlas',result.message||'Action completed.');
    if(proposal.status==='running'){
      if(!observedTasks.has(proposal.id)){
        observedTasks.add(proposal.id);
        let checks=0;
        const poll=async()=>{
          checks++;
          try{
            const current=await api('/api/site-assistant/actions/'+encodeURIComponent(proposal.id));
            if(current.status!=='running'){await renderResult(current);return;}
          }catch{if(checks>=30){message('Action status unavailable','The action may still be running. Check history before retrying; no second request was started.');return;}}
          if(checks<30)setTimeout(poll,1500);
          else message('Check still pending','Inspect action history for the eventual outcome. No automatic second investigation was started.');
        };
        setTimeout(poll,1000);
      }
      return;
    }
    if(result.verification){
      const text=document.createElement('p');text.textContent='Evidence: '+(result.verification.evidence||[]).map(item=>item.excerpt||item.source_url).join(' · ');section.append(text);
      if(['verified_review','duplicate','excluded'].includes(result.verification.status))await refresh();
    }
    if(result.client_action){
      let observation;
      try{observation=await clientAction(result.client_action,proposal.id);}
      catch(error){observation={state:'failed',message:error.message};}
      const receipt=document.createElement('p');receipt.textContent=observation.message;section.append(receipt);
      try{await request('/receipt',{plan_id:proposal.id,token:proposal.receipt_token,state:observation.state});}
      catch{message('Receipt not saved','The browser action may have happened. Check its current state before retrying; no automatic repeat.');}
    }
    if(result.skills){const text=document.createElement('p');text.textContent='Saved stack: '+result.skills.join(', ');section.append(text);await loadPrivateProfile();await refresh();}
    if(result.rule){const text=document.createElement('p');text.textContent='Learned: '+result.rule.explanation;section.append(text);showRules(section,{rules:[result.rule]});}
    if(result.feedback)await refresh();
    if(result.disabled_rule)await refresh();
    if(result.rules)showRules(section,result);
    if(result.history){const list=document.createElement('ul');for(const item of result.history){const row=document.createElement('li');row.textContent=item.action.action+' · '+item.status+' · '+item.message;list.append(row);}section.append(list);}
    if(result.connectors){const text=document.createElement('p');text.textContent=result.connectors.length+' opted-in connections. Open Tools & connections to inspect definitions and manage exact tool permissions.';section.append(text);}
    if(result.mcp_output){const output=document.createElement('pre');output.textContent='Untrusted connector output:\n'+(result.mcp_output.content||[]).map(item=>item.text||'').join('\n');section.append(output);}
    const jobs=result.jobs||(result.job?[result.job]:[]);
    if(result.jobs){const text=document.createElement('p');text.textContent=result.total+' matching cached listings'+(result.total>30?' · showing first 30':'');section.append(text);}
    for(const job of jobs){
      records.set(job.id,job);
      const button=document.createElement('button');button.className='site-assistant-result';button.textContent=job.company+' · '+job.title+(job.user_feedback?.hidden?' · hidden':'');
      button.onclick=async()=>{try{if(!availableJobs().some(value=>value.id===job.id))archivedJobs.set(job.id,job);dialog.close();await showJob(job.id); }catch(error){toast(error.message);}};
      section.append(button);
      if(job.user_feedback?.hidden){const restore=document.createElement('button');restore.className='secondary';restore.textContent='Restore listing';restore.onclick=()=>send('restore this listing',job.id);section.append(restore);}
      if(result.job){const text=document.createElement('p');text.textContent=[job.location,modeLabels[job.work_mode]||'Office arrangement unknown',job.minimum_years==null?'Experience unknown':job.minimum_years+'+ years stated',...(job.reasons||[]),...(job.warnings||[])].join(' · ');section.append(text);const verify=document.createElement('button');verify.className='secondary';verify.textContent='Check official listing again';verify.onclick=()=>send('verify this listing',job.id);section.append(verify);}
    }
    populate();
  }
  async function execute(proposal){
    const result=await request('/execute',{plan_id:proposal.id,confirmed:true});await renderResult(result);
  }
  async function presentProposal(proposal,immediate=false){
      const action=proposal.action;
      let controlPreview=null;
      if(action.action==='site_control'){
        controlPreview=RoleAtlasSiteControls.prepare(action);preparedControls.set(proposal.id,controlPreview);
      }
      if(immediate||!['skills','hide','irrelevant','restore','site_control','verify_job','mcp_call','bookmark','job_workspace','disable_rule'].includes(action.action))await execute(proposal);
      else {
        const preview=message('Review change',controlPreview?.description.label||action.job_label||(action.action==='skills'?'Your saved tech stack':action.action==='disable_rule'?'Learned relevance rule':'Connected tool / website workflow'));
        const text=document.createElement('p');text.textContent=controlPreview?(controlPreview.description.manual_reason||action.operation+' '+action.target+(action.operation==='set'?' to '+action.value:'')+'. Existing validation stays in force; clicking a control does not prove its downstream operation finished.'):action.action==='verify_job'?'Recheck '+action.source_url+' using employer-ownership and access restrictions. New employer facts may update the cached record; no application or model request.':action.action==='skills'?'Before: '+action.before.join(', ')+'\nAfter: '+action.after.join(', '):action.action==='irrelevant'?'Hide this listing and learn: '+action.similar_rule.explanation:action.action==='hide'?'Hide this listing only. History and source evidence stay intact.':'Restore this listing. Existing hard filters still apply.';preview.append(text);
        if(action.action==='mcp_call')text.textContent='Call '+action.connector_name+' / '+action.tool+' with exactly these arguments: '+JSON.stringify(action.arguments)+'. This external tool may have side effects or fees; its description does not guarantee read-only/free behaviour. The Gemini ₹0 gate does not certify this server’s costs.';
        if(action.action==='bookmark')text.textContent=(action.saved?'Save':'Unsave')+' this listing in this browser. Employer facts and application history are unchanged.';
        if(action.action==='job_workspace')text.textContent='Open the selected role’s '+action.destination+' workflow. Documents, attachment decisions, page access and final submission are not assumed complete.';
        if(action.action==='disable_rule')text.textContent='Disable: '+action.explanation+'. Individual hides and hard eligibility filters remain in force.';
        const apply=document.createElement('button');apply.textContent='Apply change';
        apply.onclick=async()=>{if(busy)return;busy=true;controls();apply.disabled=true;cancel.disabled=true;try{await execute(proposal);}catch(error){message('Action not completed',error.message);}finally{busy=false;controls();}};
        const cancel=document.createElement('button');cancel.className='secondary';cancel.textContent='Cancel';cancel.onclick=()=>{apply.disabled=true;cancel.disabled=true;message('Cancelled','No change was applied.');};preview.append(apply,cancel);
      }
  }
  async function send(text,jobId,immediate=false){
    if(busy)return;
    if(!state.live){message('Local backend required','Open the local dashboard to use private assistant actions. Public snapshots do not store your profile or learned feedback.');return;}
    busy=true;controls();message('You',text);
    try{
      const proposal=await request('/plan',{message:text,job_id:jobId||$('siteAssistantJob').value||null});
      if(proposal.status==='clarification'){message('More information needed',proposal.message);return;}
      await presentProposal(proposal,immediate);
    }catch(error){message('Could not complete request',error.message);}
    finally{busy=false;controls();}
  }
  $('siteAssistantForm').onsubmit=event=>{event.preventDefault();const text=$('siteAssistantMessage').value.trim();if(text){$('siteAssistantMessage').value='';send(text);}};
  dialog.addEventListener('click',event=>{const button=event.target.closest('[data-assistant-prompt]');if(button)send(button.dataset.assistantPrompt);});
  document.addEventListener('click',event=>{
    const ask=event.target.closest('[data-ask-job]');if(ask){open(ask.dataset.askJob);return;}
    const irrelevant=event.target.closest('[data-irrelevant-job]');if(irrelevant){open(irrelevant.dataset.irrelevantJob);send('mark this job irrelevant',irrelevant.dataset.irrelevantJob,true);}
    const restore=event.target.closest('[data-restore-job]');if(restore){open(restore.dataset.restoreJob);send('restore this listing',restore.dataset.restoreJob,true);}
  });
  window.RoleAtlasSiteAssistant={open,send,reviewProposal:proposal=>presentProposal(proposal),appendMessage:message,isBusy:()=>busy,setBusy:value=>{busy=Boolean(value);controls();}};controls();
})();
