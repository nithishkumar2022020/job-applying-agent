"use strict";
(() => {
  const panel=document.createElement('div');
  panel.className='surface research-workspace';
  panel.innerHTML='<h2>Adaptive research</h2><p>Search beyond connected feeds, then check the actual employer page. Search snippets never prove eligibility.</p><p id="researchStatus" role="status">Connect your local backend. Public snapshots cannot run research.</p><div class="toolbar"><button id="researchCreate" disabled>New research plan</button><button id="researchRefresh" class="secondary" disabled>Refresh progress</button><button id="researchVerify" class="secondary" disabled>Verify next 3 candidates</button><button id="researchNext" class="secondary" disabled>Plan follow-up searches</button></div><div id="researchSummary"></div><details><summary>Search plan and imported candidates</summary><div id="researchQueries"></div><form id="researchImport"><h3>Add an actual search result</h3><div class="form-grid"><label>Source query<select id="researchQuery" required></select></label><label>Employer<select id="researchEmployer" required></select></label><label>Exact listing title<input id="researchTitle" maxlength="500" required></label><label>Official listing URL<input id="researchUrl" type="url" required maxlength="2048"></label></div><button id="researchAdd" class="secondary" disabled>Add for verification</button><p class="field-hint">Only catalogue employers and reviewed official hosts are fetched. Other sources remain manual-review leads. Opening a search does not mark it executed.</p></form><div id="researchCandidates"></div></details>';
  $('sources').querySelector('.standard-intro').after(panel);
  panel.querySelector('details').id='researchManual';
  const automatic=document.createElement('details');
  automatic.id='researchAutomatic';
  automatic.innerHTML='<summary>Automated search · ₹0 paid usage</summary><p id="researchAutomaticStatus" role="status">Loading private research settings.</p><form id="researchSettings"><div class="form-grid"><label>Provider<select id="researchProvider"><option value="gemini">Gemini</option></select></label><label>Exact model<input id="researchModel" maxlength="80" placeholder="Choose a reviewed free-search model"></label></div><p class="field-hint">Reviewed free-search model: gemini-2.5-flash-lite, eligibility expires 7 December 2026. No automatic model changes. Save a changed model first, then separately confirm billing below. Credentials stay on the local service.</p><label class="check-line"><input type="checkbox" id="researchBilling">I confirm this API project has billing disabled and cannot incur paid usage. This is my attestation, not an automatic Google billing check.</label><label class="check-line"><input type="checkbox" id="researchEnabled">Enable daily adaptive research on charger and network</label><div class="toolbar"><button id="researchSaveSettings" class="secondary" disabled>Save research settings</button><button id="researchRun" type="button" disabled>Run / resume research</button><button id="researchPause" type="button" class="secondary" disabled>Pause API research</button></div></form><p class="field-hint">Maximum 12 attempted provider requests daily, 3 rounds and 30 candidates per run. Search quota is not billing protection. Missing or expired free eligibility blocks API research; ordinary feeds continue.</p>';
  panel.querySelector('#researchSummary').after(automatic);
  const coverage=document.createElement('details');
  coverage.innerHTML='<summary>Unresolved coverage queue</summary><p>Latest unresolved decisions across the last 50 research runs. Access restrictions are not evidence of no jobs. New sources require ownership review before promotion.</p><div id="researchCoverage"></div><p id="researchPilot"></p>';
  automatic.after(coverage);
  let run=null,busy=false,last='',employerSignature='',settingsSignature='',automationRunning=false;
  const buttons=['researchCreate','researchRefresh','researchVerify','researchNext','researchAdd'];
  function controls(progress={}){
    for(const id of buttons)$(id).disabled=!state.live||busy||progress.running;
    $('researchVerify').disabled ||= !run?.counts.pending;
    $('researchNext').disabled ||= !run||run.round>=3||run.counts.pending>0||run.counts.queries_pending>0;
    $('researchAdd').disabled ||= !run;
  }
  function render(data){
    run=data.run;
    const progress=data.progress;
    const automation=data.automation;
    automationRunning=Boolean(automation?.progress.running);
    if(automation){
      const current=automation.progress;
      $('researchAutomaticStatus').textContent=(automation.gate.ready?'Ready · ':'Blocked · ')+automation.gate.reasons.join(' · ')+(current.action?' · '+current.action:'')+(current.employer?' · '+current.employer:'')+' · '+automation.quota.remaining+'/12 requests left today · Last successful search: '+factDate(current.last_success)+(current.error?' · '+current.error:'')+' · Next run: '+factDate(automation.next_run);
      const signature=JSON.stringify(automation.settings);
      if(signature!==settingsSignature){
        settingsSignature=signature;
        $('researchModel').value=automation.settings.model;
        $('researchBilling').checked=automation.settings.billing_disabled_confirmed;
        $('researchEnabled').checked=automation.settings.enabled;
      }
      $('researchSaveSettings').disabled=!state.live||busy;
      $('researchRun').disabled=!state.live||busy||automationRunning||progress.running||!automation.gate.ready||!automation.quota.remaining||automation.quota.provider_exhausted;
      $('researchPause').disabled=!state.live||busy||!automation.settings.enabled;
      const pilot=automation.pilot;
      $('researchPilot').textContent=pilot?.started_at?'Observation pilot · '+pilot.status+' · '+Object.keys(pilot.days||{}).length+' observed days · Review after '+factDate(pilot.review_after)+'. This is not proof of seven successful autonomous days.':'Seven-day observation starts with the background service; API research may remain blocked.';
    }
    $('researchCoverage').innerHTML=(data.coverage_queue||[]).map(item=>'<article class="research-query"><a target="_blank" rel="noopener noreferrer" href="'+esc(safeUrl(item.url))+'">'+esc(item.company)+' · '+esc(item.title)+'</a><p>'+esc(item.reason)+'</p></article>').join('')||'<p>No unresolved records in the retained research window.</p>';
    $('researchStatus').textContent=automationRunning?'Automated research is running. Follow the action and quota below. No applications are submitted.':progress.running?'Verifying official pages: '+progress.checked+' / '+progress.total+'. No applications or model calls.':progress.error||'Manual research remains available. Automatic searches require the separate zero-paid-usage gate below.';
    const signature=JSON.stringify(run);
    if(signature!==last){
      last=signature;
      $('researchSummary').textContent=run?'Round '+run.round+' / 3 · '+run.counts.queries_complete+'/'+run.counts.queries+' successful/recorded queries · '+(run.counts.queries_failed||0)+' failed · '+(run.counts.queries_deferred||0)+' deferred · '+run.counts.candidates+' discovered · '+run.counts.verified_review+' verified for review · '+run.counts.excluded+' excluded · '+run.counts.needs_review+' unresolved · '+run.counts.access_blocked+' access restricted · '+(run.counts.duplicate||0)+' duplicate · '+(run.counts.closed||0)+' closed':'';
      const selected=$('researchQuery').value;
      $('researchQuery').innerHTML=(run?.queries||[]).map(query=>'<option value="'+esc(query.id)+'">Round '+query.round+' · '+esc(query.query)+'</option>').join('');
      if((run?.queries||[]).some(query=>query.id===selected))$('researchQuery').value=selected;
      $('researchQueries').innerHTML=(run?.queries||[]).map(query=>'<article class="research-query"><p>'+esc(query.query)+'</p><div class="toolbar"><a target="_blank" rel="noopener noreferrer" href="https://www.google.com/search?q='+encodeURIComponent(query.query)+'">Open search</a><span>'+esc(query.status)+'</span>'+(query.status==='pending'?'<button type="button" class="text-button" data-complete-query="'+esc(query.id)+'">I searched this · complete query</button>':'')+'</div>'+(query.error?'<p>'+esc(query.error)+'</p>':'')+(query.search_queries?'<p>Executed provider queries: '+esc(query.search_queries.join(' · '))+'</p>':'')+(query.suggestions?'<iframe title="Provider search suggestions" sandbox="allow-popups allow-popups-to-escape-sandbox" referrerpolicy="no-referrer" srcdoc="'+esc('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src https://www.gstatic.com; base-uri \'none\'; form-action \'none\'">'+query.suggestions)+'"></iframe>':'')+'</article>').join('');
      $('researchCandidates').innerHTML=(run?.candidates||[]).map(candidate=>'<article class="research-query"><h3><a target="_blank" rel="noopener noreferrer" href="'+esc(safeUrl(candidate.url))+'">'+esc(candidate.title)+'</a></h3><p>'+esc(candidate.company)+' · '+esc(candidate.status.replaceAll('_',' '))+'</p><p>'+esc(candidate.result?.reason||'Awaiting official-page verification. Discovery notes are not verified facts.')+'</p>'+(candidate.result?.evidence?.length?'<details><summary>Official-page evidence</summary>'+candidate.result.evidence.map(item=>'<p>'+esc(item.excerpt||item.text||'')+'</p>').join('')+'</details>':'')+'</article>').join('');
    }
    const employers=state.directory.employers||[];
    const currentSignature=employers.map(item=>item.id).join(',');
    if(currentSignature!==employerSignature){
      const selected=$('researchEmployer').value;
      employerSignature=currentSignature;
      $('researchEmployer').innerHTML='<option value="">Choose employer</option>'+[...employers].sort((first,second)=>first.name.localeCompare(second.name)).map(item=>'<option value="'+esc(item.id)+'">'+esc(item.name)+'</option>').join('');
      $('researchEmployer').value=selected;
    }
    controls({...progress,running:progress.running||automationRunning});
  }
  async function refresh(){
    if(!state.live||busy)return;
    try{render(await api('/api/research/status'));}catch(error){$('researchStatus').textContent=error.message;controls();}
  }
  async function action(path,body={}){
    busy=true;controls();
    try{
      await api('/api/research'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      busy=false;await refresh();
    }catch(error){busy=false;controls();$('researchStatus').textContent=error.message;}
  }
  $('researchCreate').onclick=()=>action('/runs');
  $('researchRefresh').onclick=refresh;
  $('researchVerify').onclick=()=>action('/runs/'+run.id+'/verify');
  $('researchNext').onclick=()=>action('/runs/'+run.id+'/next-round');
  $('researchSettings').onsubmit=event=>{
    event.preventDefault();
    action('/settings',{provider:$('researchProvider').value,model:$('researchModel').value.trim(),enabled:$('researchEnabled').checked,billing_disabled_confirmed:$('researchBilling').checked});
  };
  $('researchRun').onclick=()=>action('/start',run?{run_id:run.id}:{});
  $('researchPause').onclick=()=>action('/pause');
  $('researchQueries').onclick=event=>{
    const button=event.target.closest('[data-complete-query]');
    if(button&&!busy)action('/runs/'+run.id+'/complete-query',{query_id:button.dataset.completeQuery});
  };
  $('researchImport').onsubmit=event=>{
    event.preventDefault();
    const employer=state.directory.employers.find(item=>item.id===$('researchEmployer').value);
    if(!employer||!run||busy)return;
    action('/runs/'+run.id+'/results',{items:[{query_id:$('researchQuery').value,employer_id:employer.id,company:employer.name,title:$('researchTitle').value,url:$('researchUrl').value}]});
  };
  setInterval(()=>{if(state.tab==='sources')refresh();},4000);
  refresh();
})();
