"use strict";
(() => {
  const panel=document.createElement('section');
  panel.className='surface document-workspace';
  panel.innerHTML='<h2>Tailored resume &amp; cover letter</h2><p>Prepare both as PDFs for one selected job. Only facts you confirm can be included. No model calls, invented achievements or automatic submission.</p><p id="documentsStatus" role="status">Connect the local backend to keep your documents private.</p><div class="toolbar"><button id="documentsSeed" class="secondary" disabled>Import profile facts</button><button id="documentsOriginal" class="secondary" disabled>Read existing resume PDF</button><button id="documentsRefresh" class="text-button" disabled>Refresh inventory</button></div><details><summary>1. Review your factual inventory</summary><p>These are candidate-provided facts, not independent employment verification. Review conflicts between profile and original resume. Unchecked facts are not used.</p><div id="documentFacts"></div><label class="check-line"><input id="documentTruth" type="checkbox">The selected facts are accurate and consistent. Full-time work and internships remain separate.</label><button id="documentsConfirm" disabled>Confirm selected facts</button><details><summary>Add a verified achievement or project</summary><form id="documentFactForm"><div class="form-grid"><label>Category<select id="documentFactKind"><option value="project">Project</option><option value="experience">Professional experience</option><option value="internship">Internship</option><option value="education">Education</option><option value="skill">Skill</option><option value="note">Other factual detail</option></select></label><label>Heading<input id="documentFactLabel" maxlength="160" required></label><label class="span-two">Exact factual statement<textarea id="documentFactText" rows="4" maxlength="2000" required></textarea></label></div><button id="documentFactAdd" class="secondary" disabled>Add for review</button></form></details><div id="documentSources"></div></details><h3>2. Prepare for a specific job</h3><label>Selected employer listing<select id="documentJob"><option value="">Choose a listing</option></select></label><button id="documentsPrepare" disabled>Generate both PDF previews</button><p class="field-hint">Import your profile, confirm accurate facts, then select a job. Original resume bytes remain unchanged. Preparation does not open or submit an application.</p><div id="documentDraft"></div>';
  $('assistant').querySelector('.standard-intro').after(panel);
  const history=document.createElement('label');history.textContent='Saved document pairs';
  const historySelect=document.createElement('select');historySelect.id='documentHistory';historySelect.append(new Option('Choose a saved pair',''));history.append(historySelect);
  panel.querySelector('#documentDraft').before(history);
  let inventory=null,draft=null,busy=false,dirty=false,editDirty=false,jobsSignature='';
  function controls(){
    for(const field of panel.querySelectorAll('input,textarea,select'))field.disabled=!state.live||busy||Boolean(field.dataset.documentFact&&inventory?.facts.find(fact=>fact.id===field.dataset.documentFact)?.superseded);
    for(const button of panel.querySelectorAll('[data-fact-editor] button'))button.disabled=!state.live||busy;
    for(const id of ['documentsSeed','documentsOriginal','documentsRefresh','documentFactAdd'])$(id).disabled=!state.live||busy;
    $('documentsConfirm').disabled=!state.live||busy||editDirty||!inventory||!$('documentTruth').checked;
    $('documentsPrepare').disabled=!state.live||busy||dirty||!inventory?.facts.some(fact=>fact.confirmed)||!$('documentJob').value;
    if($('documentsApprove'))$('documentsApprove').disabled=busy||dirty||draft?.stale||draft?.status==='revoked'||!$('documentReviewed').checked;
  }
  function renderInventory(value){
    inventory=value;dirty=false;editDirty=false;$('documentTruth').checked=false;
    const groups=new Map();
    for(const fact of value.facts){
      const group=fact.superseded?'Superseded original resume (not selectable)':fact.source.kind==='profile'?'Profile facts':fact.source.kind==='original_resume'?'Original resume · '+fact.source.id.slice(0,12):'Manually supplied facts';
      if(!groups.has(group))groups.set(group,[]);
      groups.get(group).push(fact);
    }
    $('documentFacts').innerHTML='<p>'+value.facts.filter(fact=>fact.confirmed).length+' confirmed · '+value.facts.filter(fact=>!fact.confirmed&&!fact.superseded).length+' awaiting confirmation · Inventory revision '+value.revision+'</p>'+[...groups].map(([group,facts])=>'<section class="document-fact-group"><h4>'+esc(group)+'</h4>'+facts.map(fact=>'<div class="document-fact-row"><label class="document-fact"><input type="checkbox" data-document-fact="'+esc(fact.id)+'" '+(fact.confirmed?'checked':'')+'><span><b>'+esc(fact.kind)+' · '+esc(fact.label)+'</b><span class="document-fact-text">'+esc(fact.text)+'</span><small>Source: '+esc(fact.source.kind)+(fact.source.key?' · '+esc(fact.source.key):'')+(fact.source.page?' · page '+fact.source.page:'')+' · '+(fact.superseded?'Superseded; not selectable':fact.confirmed?'Confirmed by you':'Awaiting your confirmation')+(fact.edited?' · Candidate correction; original excerpt unchanged':'')+'</small></span></label><details class="document-fact-source"><summary>Source excerpt'+(fact.superseded?'':' and edit fact')+'</summary><pre>'+esc(fact.source.excerpt)+'</pre>'+(fact.superseded?'':'<p>Editing changes only this inventory fact, not your profile or original PDF. Saving resets this fact’s confirmation and invalidates older pairs. Reimport keeps corrections only while the source excerpt is unchanged.</p><form data-fact-editor="'+esc(fact.id)+'"><label>Category<select name="kind">'+['name','contact','education','experience','internship','project','skill','note'].filter(kind=>['name','contact'].includes(fact.kind)?kind===fact.kind:!['name','contact'].includes(kind)).map(kind=>'<option value="'+kind+'" '+(kind===fact.kind?'selected':'')+'>'+esc(kind)+'</option>').join('')+'</select></label><label>Heading<input name="label" maxlength="160" value="'+esc(fact.label)+'" required></label><label>Exact factual statement<textarea name="text" maxlength="2000" rows="4" required>'+esc(fact.text)+'</textarea></label><div class="toolbar"><button type="submit" class="secondary">Save correction for review</button><button type="button" data-fact-cancel class="text-button">Discard unsaved changes</button></div></form>')+'</details></div>').join('')+'</section>').join('')+(value.facts.length?'':'<p>No facts yet. Import your existing profile; nothing is confirmed automatically.</p>');
    for(const form of $('documentFacts').querySelectorAll('[data-fact-editor]')){
      form.oninput=()=>{dirty=true;editDirty=true;$('documentTruth').checked=false;controls();};
      form.onsubmit=event=>{event.preventDefault();const fields=new FormData(form);action(async()=>renderInventory(await request('/inventory/facts/'+encodeURIComponent(form.dataset.factEditor)+'/edit',{revision:inventory.revision,kind:fields.get('kind'),label:fields.get('label'),text:fields.get('text')})));};
      form.querySelector('[data-fact-cancel]').onclick=()=>renderInventory(inventory);
    }
    $('documentSources').innerHTML=value.sources.map(source=>'<details><summary>Full extracted original resume · '+esc(source.id.slice(0,12))+'</summary><p>Read-only extraction, not independent verification. Section grouping may be imperfect; correct categories and facts above without altering this source.</p>'+(source.warnings||[]).map(warning=>'<p class="record-warning">'+esc(warning)+'</p>').join('')+source.pages.map((page,index)=>'<h4>Page '+(index+1)+'</h4><pre>'+esc(page)+'</pre>').join('')+'</details>').join('');
    if(draft&&draft.inventory_revision!==inventory.revision){draft=null;$('documentDraft').textContent='Facts changed. Previous document approvals are stale; generate a fresh pair.';}
    controls();
  }
  function updateJobs(){
    const jobs=state.payload.jobs.filter(job=>job.active&&job.status!=='excluded');
    const signature=jobs.map(job=>job.id).join(',');
    if(signature===jobsSignature)return;
    jobsSignature=signature;
    const selected=$('documentJob').value;
    $('documentJob').innerHTML='<option value="">Choose a listing</option>'+jobs.map(job=>'<option value="'+esc(job.id)+'">'+esc(job.company)+' · '+esc(job.title)+'</option>').join('');
    $('documentJob').value=selected;
    controls();
  }
  async function request(path,body){
    return api('/api/documents'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  }
  async function action(task){
    if(busy)return;
    busy=true;controls();$('documentsStatus').textContent='Working locally; no model calls or application submission.';
    try{await task();await refreshHistory();$('documentsStatus').textContent='Private workspace updated. Review every claim and document before approving.';}
    catch(error){$('documentsStatus').textContent=error.message;}
    finally{busy=false;controls();}
  }
  async function refreshHistory(){
    const history=await request('/drafts');
    historySelect.replaceChildren(new Option('Choose a saved pair',''));
    for(const item of history)historySelect.add(new Option(item.company+' · '+item.title+' · '+item.status,item.id));
    if(draft)historySelect.value=draft.id;
  }
  historySelect.onchange=()=>{if(historySelect.value)action(async()=>{renderDraft(await request('/drafts/'+historySelect.value));});};
  function renderDraft(value){
    draft=value;
    const prefix=backend.replace(/\/$/,'')+'/api/documents/drafts/'+encodeURIComponent(value.id);
    $('documentDraft').innerHTML='<h3>3. Review both documents</h3><p>'+esc(value.job.company)+' · '+esc(value.job.title)+' · '+esc(value.status)+' · Not submitted</p><div class="toolbar"><a href="'+prefix+'/resume.pdf" target="_blank" rel="noopener noreferrer">Preview resume PDF</a><a href="'+prefix+'/cover_letter.pdf" target="_blank" rel="noopener noreferrer">Preview cover-letter PDF</a></div><p>Resume: '+value.artifacts.resume.pages+' page(s) · Cover letter: '+value.artifacts.cover_letter.pages+' page(s)</p><h4>Changes and eligibility warnings</h4><ul>'+[...value.changes,...value.warnings].map(note=>'<li>'+esc(note)+'</li>').join('')+'</ul><details><summary>Included facts and evidence</summary>'+value.evidence.map(fact=>'<p><b>'+esc(fact.label)+'</b> · '+esc(fact.text)+'<br><small>'+esc(fact.source.kind)+'</small></p>').join('')+'<p>'+value.omitted_fact_ids.length+' confirmed fact(s) omitted for relevance/length. No new factual claims were generated.</p></details><details><summary>Job-skill alignment and gaps</summary><p>'+esc(value.alignment_note)+'</p>'+value.alignment.map(item=>'<p><b>'+esc(item.skill)+' · '+esc(item.status)+'</b><br>'+esc(item.role_excerpt)+'</p>').join('')+'</details>'+(value.status==='approved'?'<h4>Approved downloads</h4><div class="toolbar"><a data-doc-download href="'+prefix+'/resume.pdf?download=true">Download resume PDF</a><a data-doc-download href="'+prefix+'/cover_letter.pdf?download=true">Download cover-letter PDF</a><a data-doc-download href="'+prefix+'/receipt">Download attachment approval receipt</a></div><p>Open the official application page and use extension 0.4.0 or later to select a PDF and its approval receipt. Attachment and final submission each need separate approval. Unsupported forms remain manual.</p><a class="apply" href="'+esc(safeUrl(value.job.url))+'" target="_blank" rel="noopener noreferrer">Open official application</a>':'<label class="check-line"><input id="documentReviewed" type="checkbox">I reviewed both PDFs, their source facts, omissions and eligibility warnings. I approve these exact documents for this job—not attachment or submission.</label><button id="documentsApprove" disabled>Approve this PDF pair</button>');
    if(value.resume_source){
      const sourceNote=document.createElement('p');sourceNote.className='record-warning';
      sourceNote.textContent='Resume: '+(value.resume_rendering==='fresh_latex_compilation'?'freshly compiled from your pinned LaTeX source with unchanged wording and layout':'your pinned source PDF is preserved unchanged')+', not tailored to this job. Its claims have not been reconciled into the confirmed inventory. Review the entire PDF, including its '+value.artifacts.resume.pages+' page(s), before approval. The facts and omissions below describe cover-letter preparation and role analysis, not a claim-by-claim audit of that resume.';
      $('documentDraft').prepend(sourceNote);
      const facts=[...$('documentDraft').querySelectorAll('details')].find(detail=>detail.querySelector('summary')?.textContent==='Included facts and evidence');
      if(facts){facts.querySelector('summary').textContent='Confirmed facts for cover letter and role analysis';facts.lastElementChild.textContent='The supplied resume is separate candidate-provided evidence. Its source text was not shortened, reordered or verified by this inventory selection.';}
    }
    if(value.local_archive?.path){
      const archiveNote=document.createElement('p');archiveNote.className='record-warning document-archive-path';
      archiveNote.textContent='Saved locally: '+value.local_archive.path+' — both PDFs and LaTeX sources. This archive is a draft, not approval or proof of submission.';
      $('documentDraft').prepend(archiveNote);
    }
    const review=document.createElement('details');
    review.innerHTML='<summary>Omitted facts and requirement matrix</summary><p>Resume omissions are shown in full below. The letter uses '+(value.letter_fact_ids?.length??'a subset of')+' background facts; inspect its preview separately.</p>'+(value.omitted_facts||[]).map(fact=>'<p><b>'+esc(fact.label)+'</b> · '+esc(fact.reason)+'<span class="document-fact-text">'+esc(fact.text)+'</span></p>').join('')+'<div class="document-matrix-wrap"><table class="document-matrix"><thead><tr><th>Skill</th><th>Role wording</th><th>Confirmed evidence</th></tr></thead><tbody>'+value.alignment.map(item=>'<tr><th>'+esc(item.skill)+'</th><td>'+esc(item.requirement||'mentioned')+'<details><summary>Role excerpt</summary>'+esc(item.role_excerpt)+'</details></td><td>'+esc(item.status==='supported'?'Keyword supported (not expertise)':item.status==='partial'?'Limited / learning evidence':'No confirmed evidence')+(item.fact_ids||[]).map(id=>{const fact=value.evidence.find(fact=>fact.id===id);return fact?'<details><summary>'+esc(fact.label)+'</summary>'+esc(fact.text)+'</details>':'<p>Confirmed inventory fact not selected for this resume; check inventory.</p>';}).join('')+'</td></tr>').join('')+'</tbody></table></div>';
    const oldMatrix=[...$('documentDraft').querySelectorAll('details')].find(detail=>detail.querySelector('summary')?.textContent==='Job-skill alignment and gaps');
    if(value.resume_source)review.querySelector('p').textContent='These omissions describe confirmed-inventory selection for cover-letter preparation and role analysis. They are not omissions from your unchanged source resume. Inspect both PDFs separately.';
    if(oldMatrix)oldMatrix.remove();
    const matrixNote=document.createElement('p');matrixNote.textContent=value.alignment_note;review.querySelector('summary').after(matrixNote);
    if(!Array.isArray(value.omitted_facts)||!Array.isArray(value.letter_omitted_fact_ids)){
      const legacyWarning=document.createElement('p');legacyWarning.className='record-warning';legacyWarning.textContent='This older saved pair lacks detailed omission or letter-selection metadata. Review the inventory and PDFs, or generate a fresh pair for a complete selection audit.';$('documentDraft').prepend(legacyWarning);
    }
    const letterOmissions=document.createElement('details');
    const letterMissing=new Set(value.letter_omitted_fact_ids||[]);
    letterOmissions.innerHTML='<summary>Facts not selected for the cover letter</summary>'+[...value.evidence,...(value.omitted_facts||[])].filter(fact=>letterMissing.has(fact.id)).map(fact=>'<p><b>'+esc(fact.label)+'</b><span class="document-fact-text">'+esc(fact.text)+'</span></p>').join('');
    review.append(letterOmissions);
    $('documentDraft').append(review);
    if($('documentReviewed'))$('documentReviewed').onchange=controls;
    if($('documentsApprove'))$('documentsApprove').onclick=()=>action(async()=>renderDraft(await request('/drafts/'+draft.id+'/approve',{revision:draft.revision,reviewed:$('documentReviewed').checked})));
    if(value.stale||value.status==='revoked'){
      const warning=document.createElement('p');warning.className='record-warning';warning.textContent='This saved pair is stale or revoked. Generate and approve a fresh pair before use.';
      $('documentDraft').prepend(warning);
      for(const link of $('documentDraft').querySelectorAll('[data-doc-download]'))link.remove();
    }
    if(value.status==='approved'&&!value.stale){
      const revoke=document.createElement('button');revoke.className='secondary';revoke.textContent='Revoke document approval';
      revoke.onclick=()=>action(async()=>renderDraft(await request('/drafts/'+draft.id+'/revoke',{})));
      $('documentDraft').append(revoke);
    }
    controls();
  }
  $('documentsSeed').onclick=()=>action(async()=>renderInventory(await request('/inventory/seed',{revision:inventory?.revision||0})));
  $('documentsOriginal').onclick=()=>action(async()=>renderInventory(await request('/inventory/import-original',{revision:inventory?.revision||0})));
  $('documentsRefresh').onclick=()=>action(async()=>renderInventory(await request('/inventory')));
  $('documentTruth').onchange=controls;
  $('documentFacts').onchange=()=>{dirty=true;$('documentTruth').checked=false;controls();};
  $('documentsConfirm').onclick=()=>action(async()=>renderInventory(await request('/inventory/confirm',{revision:inventory.revision,truth_confirmed:$('documentTruth').checked,confirmed_ids:[...panel.querySelectorAll('[data-document-fact]:checked')].map(input=>input.dataset.documentFact)})));
  $('documentFactForm').onsubmit=event=>{event.preventDefault();action(async()=>renderInventory(await request('/inventory/facts',{revision:inventory?.revision||0,kind:$('documentFactKind').value,label:$('documentFactLabel').value,text:$('documentFactText').value})));};
  $('documentJob').onchange=()=>{draft=null;$('documentDraft').replaceChildren();controls();};
  $('documentsPrepare').onclick=()=>action(async()=>renderDraft(await request('/drafts',{job_id:$('documentJob').value,revision:inventory.revision})));
  panel.onclick=event=>{
    const link=event.target.closest('[data-doc-download]');
    if(!link)return;
    event.preventDefault();
    if(dirty){$('documentsStatus').textContent='Save your fact selection and prepare a fresh draft before downloading.';return;}
    action(async()=>{
      const response=await fetch(link.href,{cache:'no-store'});
      if(!response.ok){let value;try{value=await response.json();}catch{}throw new Error(value?.detail||'Approved document is unavailable');}
      const variant=link.href.includes('/cover_letter.pdf')?'cover_letter':'resume';
      downloadBlob(await response.blob(),link.href.endsWith('/receipt')?'roleatlas-document-approval.json':draft.artifacts[variant].filename);
    });
  };
  function openWorkspace(jobId){
    if(typeof jobId!=='string'||!jobId.trim())return;
    if($('jobDialog').open)$('jobDialog').close();
    showTab('assistant');updateJobs();$('documentJob').value=jobId;controls();
    if(!inventory&&state.live)action(async()=>renderInventory(await request('/inventory')));
    panel.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',block:'start'});
  }
  const handledPrepareEvents=new WeakSet();
  function prepareFromEvent(event){
    if(handledPrepareEvents.has(event)||typeof event.detail?.jobId!=='string'||!event.detail.jobId.trim())return;
    handledPrepareEvents.add(event);
    openWorkspace(event.detail.jobId);
  }
  document.addEventListener('roleatlas-prepare-documents',prepareFromEvent);
  window.addEventListener('roleatlas-prepare-documents',prepareFromEvent);
  document.addEventListener('click',event=>{
    const trigger=event.target.closest('[data-prepare-documents]');
    if(trigger)openWorkspace(trigger.dataset.prepareDocuments);
  });
  setInterval(()=>{if(state.tab==='assistant'){updateJobs();if(!inventory&&state.live&&!busy)action(async()=>renderInventory(await request('/inventory')));controls();}},4000);
})();
