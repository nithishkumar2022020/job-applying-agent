"use strict";
(() => {
  const assistant=window.RoleAtlasSiteAssistant,dialog=$('siteAssistant');
  if(!assistant||!dialog)return;
  const toolbar=document.createElement('section');
  toolbar.innerHTML='<label for="assistantMode">Assistant mode</label><select id="assistantMode"><option value="commands">Quick command tools · no model calls</option><option value="conversation">General assistant · Gemini conversation</option></select><label for="assistantConversation">Private conversation</label><div class="toolbar"><select id="assistantConversation"><option value="">New conversation</option></select><button id="assistantNewConversation" type="button" class="secondary">New chat</button><button id="assistantRefreshConversation" type="button" class="secondary">Reload chat</button></div><p id="assistantChatStatus" class="site-assistant-small" role="status">Conversation AI requires explicit setup; command tools remain available.</p>';
  dialog.querySelector('.site-assistant-content').prepend(toolbar);
  const deleteChat=document.createElement('button');deleteChat.type='button';deleteChat.className='secondary';deleteChat.textContent='Delete chat';deleteChat.id='assistantDeleteConversation';toolbar.querySelector('.toolbar').append(deleteChat);
  const stop=document.createElement('button');stop.type='button';stop.className='secondary';stop.textContent='Stop reasoning';stop.id='assistantStopReasoning';stop.disabled=true;toolbar.querySelector('.toolbar').append(stop);
  const settings=document.createElement('details');settings.id='assistantChatSettings';
  settings.innerHTML='<summary>Conversation model & privacy</summary><p>Gemini receives your message, bounded recent chat, selected-listing metadata and reviewed tool results/metadata—not an automatic full-profile or document upload. Free-tier content may be used by the provider to improve products. Do not include secrets or permit sensitive tool results you do not want shared.</p><label>Exact model ID<input id="assistantChatModel" placeholder="Use your explicitly configured model ID"></label><label class="check-line"><input id="assistantChatEnabled" type="checkbox">Enable conversation AI</label><label class="check-line"><input id="assistantChatBillingConfirmed" type="checkbox">I confirm this provider project cannot incur paid usage. Request counters alone do not prevent billing.</label><label class="check-line"><input id="assistantChatSharingConfirmed" type="checkbox">I approve sharing the stated messages, reviewed tool results and metadata with Gemini.</label><button id="assistantChatSave" type="button" class="secondary">Save conversation settings</button><p>Changing the model disables AI and resets confirmations. Review the exact new model, then confirm again. No automatic upgrade, paid fallback or search grounding.</p>';
  dialog.querySelector('.site-assistant-content').append(settings);
  const readPermission=document.createElement('label');readPermission.className='check-line';readPermission.innerHTML='<input id="assistantChatLocalReads" type="checkbox">Allow bounded automatic reads of cached listings and saved career facts for my request. Changes, external sites and MCP calls still need review.';settings.querySelector('#assistantChatSave').before(readPermission);
  const contextFiles=document.createElement('details');contextFiles.id='assistantContextFiles';
  contextFiles.innerHTML='<summary>Attach text for this request</summary><p>Choose up to two UTF-8 .txt or .md files, 16 KB combined. Preview them below. Only these selected texts are shared with Gemini when you send; they are retained in this private chat, not saved as profile facts. Later requests do not automatically reattach the files. Prior answers may refer to their contents. No PDF, Word, image, folder or account access is granted.</p><label for="assistantTextFiles">Choose text files</label><input id="assistantTextFiles" type="file" accept=".txt,.md,text/plain,text/markdown" multiple><div id="assistantTextPreview"></div><p id="assistantTextStatus" role="status"></p><label class="check-line"><input id="assistantTextSharing" type="checkbox">Share exactly the previewed text with Gemini for my next request and retain it in this private chat.</label><button id="assistantTextClear" type="button" class="secondary">Remove selected text</button>';
  $('siteAssistantForm').before(contextFiles);
  const searchContext=document.createElement('details');searchContext.id='assistantSearchContext';
  searchContext.innerHTML='<summary>Include my current search view</summary><p>Optionally share the previewed applied filters, unsaved filter edits, search query and first 20 rendered job/saved-list rows for this request. No other form values, contact details or document contents are read. List rows are not the map viewport. Changes still require review.</p><button id="assistantSearchRefresh" type="button" class="secondary">Refresh search preview</button><pre id="assistantSearchPreview"></pre><label class="check-line"><input id="assistantSearchSharing" type="checkbox" disabled>Share exactly this search-view preview for my next request and retain it in this private chat.</label><p id="assistantSearchStatus" role="status"></p>';
  $('siteAssistantForm').before(searchContext);
  let viewPreview=null;
  function currentSearchView(){
    if(!state.filters)throw Error('Search filters are not loaded yet.');
    const selector=state.tab==='jobs'?'#results article[data-job]':state.tab==='saved'?'#savedResults article[data-job]':null;
    const rows=selector?[...document.querySelectorAll(selector)]:[];
    return JSON.parse(JSON.stringify({share_confirmed:true,tab:state.tab,view_mode:state.tab==='jobs'?jobView:'list',visible_job_ids:[...new Set(rows.slice(0,20).map(row=>row.dataset.job))],rendered_row_count:rows.length,
      applied_filters:state.filters,pending_filters:{query:$('query').value.trim().toLowerCase(),categories:selected('categories'),states:selected('states'),modes:selected('modes'),status:$('assessment').value,region:$('heroLocation').value,experience:$('experienceFilter').value,unknownExperience:$('unknownExperience').checked,unknownSalary:$('unknownSalary').checked,salaryException:$('salaryException').checked,track:$('roleTrack').value,confirmedFit:$('confirmedFit').checked,freshness:$('freshnessFilter').value},
      sort:$('sort').value,company_scope:state.companyScope,show_applied:showAppliedJobs}));
  }
  function clearSearchView(){viewPreview=null;$('assistantSearchSharing').checked=false;$('assistantSearchSharing').disabled=true;$('assistantSearchPreview').textContent='';$('assistantSearchStatus').textContent='Search view not included.';}
  function previewSearchView(){
    clearSearchView();
    try{viewPreview=currentSearchView();$('assistantSearchPreview').textContent=JSON.stringify(viewPreview,null,2);$('assistantSearchSharing').disabled=false;$('assistantSearchStatus').textContent='Preview only · not sent. Refresh if the search changes.';}
    catch(error){$('assistantSearchStatus').textContent=error.message;}
  }
  $('assistantSearchRefresh').onclick=previewSearchView;
  searchContext.addEventListener('toggle',()=>{if(searchContext.open)previewSearchView();});
  let selectedTexts=[],fileRead=0,filesLoading=false,fileError='';
  function clearTexts(){fileRead++;selectedTexts=[];filesLoading=false;fileError='';$('assistantTextFiles').value='';$('assistantTextSharing').checked=false;$('assistantTextPreview').replaceChildren();$('assistantTextStatus').textContent='No text selected.';}
  $('assistantTextClear').onclick=clearTexts;
  $('assistantTextFiles').onchange=async()=>{
    const generation=++fileRead;selectedTexts=[];filesLoading=true;fileError='';$('assistantTextSharing').checked=false;$('assistantTextPreview').replaceChildren();
    try{
      const files=[...$('assistantTextFiles').files],names=new Set();let size=0;
      if(files.length>2)throw Error('Choose at most two text files.');
      const loaded=[];
      for(const file of files){
        size+=file.size;
        if(size>16000||file.name.length>120||!/^.*\.(txt|md)$/i.test(file.name)||/[\\/\x00-\x1f\x7f]/.test(file.name)||names.has(file.name.toLowerCase()))throw Error('Use unique .txt/.md filenames, at most 120 characters and 16 KB combined.');
        const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
        if(!text.trim()||/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(text))throw Error('Choose nonempty UTF-8 plain text, not binary content.');
        names.add(file.name.toLowerCase());loaded.push({name:file.name,text});
      }
      if(generation!==fileRead)return;
      selectedTexts=loaded;
      for(const file of loaded){const heading=document.createElement('strong'),preview=document.createElement('pre');heading.textContent=file.name;preview.textContent=file.text;$('assistantTextPreview').append(heading,preview);}
      $('assistantTextStatus').textContent=loaded.length+' file(s) selected · '+size+' bytes · not sent yet';
    }catch(error){if(generation===fileRead){fileError=error.message;$('assistantTextStatus').textContent='Not attached: '+fileError;}}
    finally{if(generation===fileRead)filesLoading=false;}
  };
  const pricing=document.createElement('a');pricing.href='https://ai.google.dev/gemini-api/docs/pricing';pricing.target='_blank';pricing.rel='noopener noreferrer';pricing.textContent='Review official Gemini pricing and data-use terms';settings.append(pricing);
  let current='',loaded=false,pending=null;
  const observing=new Map();
  try{current=localStorage.getItem('roleatlas_conversation_id')||'';}catch{}
  function remember(){try{localStorage.setItem('roleatlas_conversation_id',current);}catch{}}
  async function request(path,body){return api('/api/site-assistant/chat'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
  async function status(){
    if(!state.live){$('assistantChatStatus').textContent='Open the local backend for private conversations.';return;}
    try{
      const value=await request('/status');
      $('assistantChatStatus').textContent=(value.gate.ready?'Conversation setup ready · configuration is not proof a live model request works':'Conversation unavailable: '+value.gate.reasons.join(' · '))+' · '+value.quota.remaining+' requests remaining today · owner-attested billing protection';
      for(const [id,key] of [['assistantChatEnabled','enabled'],['assistantChatBillingConfirmed','billing_disabled_confirmed'],['assistantChatSharingConfirmed','sharing_confirmed'],['assistantChatLocalReads','automatic_local_reads']])$(id).checked=value.settings[key];
      $('assistantChatModel').value=value.settings.model;
    }catch(error){$('assistantChatStatus').textContent=error.message;}
  }
  async function conversations(){
    const values=await request('/conversations');
    $('assistantConversation').innerHTML='<option value="">New conversation</option>'+values.map(item=>'<option value="'+esc(item.id)+'">'+esc(item.title)+'</option>').join('');
    $('assistantConversation').value=current;
    if(!$('assistantConversation').value){current='';remember();}
  }
  function appendUser(text,files=[]){
    const section=assistant.appendMessage('You',text);
    if(files.length){const note=document.createElement('p');note.textContent='Text included in this request: '+files.map(file=>file.name).join(', ')+'. Not automatically reattached.';section.append(note);}
  }
  function renderTurn(turn,showUser=true){
    if(showUser)appendUser(turn.message,turn.attachments||[]);
    const hasPending=(turn.steps||[]).some(step=>!step.automatic&&(!step.outcome||step.outcome==='proposed'));
    const label=['failed','cancelled','interrupted'].includes(turn.status)?'Assistant status · no unapproved changes executed':hasPending?'Assistant proposal · changes not executed':(turn.steps||[]).some(step=>step.automatic)?'Assistant answer · local reads recorded, not live-web verification':'Assistant answer · not externally verified';
    const section=assistant.appendMessage(label,turn.reply||'Model request still running. Reload this chat to inspect its outcome; no automatic retry.');
    if(turn.view_context){const note=document.createElement('p');note.textContent='Included an approved search-view snapshot · '+turn.view_context.visible_job_ids.length+' listing references · applied and pending filters kept separate.';section.append(note);}
    for(const step of turn.steps||[]){
      const row=document.createElement('p');row.textContent=(step.index+1)+'. '+step.call.tool+(step.outcome?' · '+step.outcome:' · pending');section.append(row);
      if(step.automatic){row.textContent+=' · automatic local read';continue;}
      const button=document.createElement('button');button.className='secondary';button.textContent='Review step '+(step.index+1);button.disabled=['failed','cancelled','interrupted'].includes(turn.status)||Boolean(step.outcome&&step.outcome!=='proposed');
      button.onclick=async()=>{
        if(assistant.isBusy())return;
        assistant.setBusy(true);button.disabled=true;
        try{const proposal=await request('/conversations/'+current+'/prepare',{turn_id:turn.id,step:step.index});await assistant.reviewProposal(proposal);}
        catch(error){assistant.appendMessage('Step not prepared',error.message);button.disabled=false;}
        finally{assistant.setBusy(false);}
      };
      section.append(button);
    }
  }
  async function reload(){
    if(!state.live)return;
    try{
      await conversations();
      if(current){const conversation=await request('/conversations/'+current);$('siteAssistantTranscript').replaceChildren();for(const turn of conversation.turns)if(turn.status!=='running')renderTurn(turn);for(const item of conversation.pending_requests||[])watch(current,item.request_id);}
    }catch(error){assistant.appendMessage('Chat could not reload',error.message);}
  }
  function observedControls(text){
    return RoleAtlasSiteControls.snapshot(RoleAtlasSiteControls.catalogue(),text,state.tab);
  }
  function watch(conversationId,requestId){
    const key=conversationId+'/'+requestId;
    if(observing.has(key))return observing.get(key);
    const promise=(async()=>{
      pending={conversationId,requestId};stop.disabled=false;assistant.setBusy(true);
      try{
        for(let attempt=0;attempt<80;attempt++){
          try{
            const value=await request('/conversations/'+conversationId+'/requests/'+encodeURIComponent(requestId));
            if(!['queued','running','cancel_requested'].includes(value.status)){
              if(current===conversationId){
                if(value.turn&&value.status!=='interrupted')renderTurn(value.turn,false);
                else assistant.appendMessage('Reasoning stopped',value.error||value.status+'. No automatic repeat was started.');
              }
              return;
            }
            $('assistantChatStatus').textContent=(value.status==='cancel_requested'?'Stopping after current bounded operation':value.turn?.phase||value.status)+' · model rounds '+(value.turn?.model_rounds||0)+' / 3 · local reads '+(value.turn?.local_reads||0)+' / 5';
          }catch{if(attempt===79)throw Error('Progress could not be read. Reload this chat before retrying; the original worker may still be running.');}
          await new Promise(resolve=>setTimeout(resolve,1000));
        }
        assistant.appendMessage('Reasoning still pending','Reload this chat for the existing request. No second model run was started.');
      }catch(error){assistant.appendMessage('Progress unavailable',error.message);}
      finally{observing.delete(key);if(pending?.requestId===requestId){pending=null;stop.disabled=true;}assistant.setBusy(false);await status();}
    })();
    observing.set(key,promise);return promise;
  }
  stop.onclick=async()=>{
    if(!pending)return;
    stop.disabled=true;
    try{const result=await request('/conversations/'+pending.conversationId+'/cancel',{request_id:pending.requestId});$('assistantChatStatus').textContent=result.message;}
    catch(error){assistant.appendMessage('Stop not confirmed',error.message+' Reload the existing request; do not start a duplicate.');stop.disabled=false;}
  };
  async function send(text){
    if(assistant.isBusy())return;
    if(!state.live){assistant.appendMessage('Local backend required','No message was sent to a model.');return;}
    assistant.setBusy(true);
    try{
      if(filesLoading||fileError)throw Error(filesLoading?'Wait for the selected text to finish loading.':fileError+' Remove it or choose a valid text file.');
      if(selectedTexts.length&&!$('assistantTextSharing').checked)throw Error('Review the selected text and explicitly approve sharing it, or remove it before sending.');
      const attachments=selectedTexts.map(file=>({...file,share_confirmed:true}));
      const contextGeneration=fileRead;
      const viewContext=$('assistantSearchSharing').checked?viewPreview:null;
      if($('assistantSearchSharing').checked&&(!viewContext||JSON.stringify(viewContext)!==JSON.stringify(currentSearchView())))throw Error('Your search changed after preview. Refresh and review the search preview before sending, or uncheck sharing.');
      if(!current){const conversation=await request('/conversations',{});current=conversation.id;remember();}
      appendUser(text,attachments);
      const requestId=crypto.randomUUID();
      const payload={request_id:requestId,message:text,job_id:$('siteAssistantJob').value||null,controls:observedControls(text),attachments};
      if(viewContext)payload.view_context=viewContext;
      await request('/conversations/'+current+'/start',payload);
      if(viewPreview===viewContext)clearSearchView();
      if($('siteAssistantMessage').value.trim()===text)$('siteAssistantMessage').value='';
      if(contextGeneration===fileRead)clearTexts();
      await watch(current,requestId);await conversations();
    }catch(error){assistant.appendMessage('Conversation request not confirmed',error.message+' Reload this chat to inspect any recorded outcome before retrying. No automatic provider retry.');settings.open=true;}
    finally{assistant.setBusy(false);await status();}
  }
  $('siteAssistantForm').addEventListener('submit',event=>{
    if($('assistantMode').value!=='conversation')return;
    event.preventDefault();event.stopImmediatePropagation();const text=$('siteAssistantMessage').value.trim();if(text)send(text);
  },true);
  $('assistantNewConversation').onclick=()=>{if(assistant.isBusy())return;clearTexts();clearSearchView();current='';remember();$('assistantConversation').value='';$('siteAssistantTranscript').replaceChildren();};
  $('assistantRefreshConversation').onclick=reload;
  deleteChat.onclick=async()=>{
    if(assistant.isBusy()||!current)return;
    if(!confirm('Delete this private chat? Separate action/application history and quota records are retained.'))return;
    try{await api('/api/site-assistant/chat/conversations/'+encodeURIComponent(current),{method:'DELETE'});clearTexts();clearSearchView();current='';remember();$('siteAssistantTranscript').replaceChildren();await conversations();}
    catch(error){assistant.appendMessage('Chat not deleted',error.message);}
  };
  $('assistantConversation').onchange=()=>{if(assistant.isBusy())return;clearTexts();clearSearchView();current=$('assistantConversation').value;remember();reload();};
  $('assistantChatSave').onclick=async()=>{
    try{await request('/settings',{provider:'gemini',model:$('assistantChatModel').value.trim(),enabled:$('assistantChatEnabled').checked,billing_disabled_confirmed:$('assistantChatBillingConfirmed').checked,sharing_confirmed:$('assistantChatSharingConfirmed').checked,automatic_local_reads:$('assistantChatLocalReads').checked});await status();}
    catch(error){$('assistantChatStatus').textContent=error.message;}
  };
  $('assistantMode').onchange=()=>{if($('assistantMode').value==='conversation'){status();if(!loaded){loaded=true;reload();}}};
  settings.addEventListener('toggle',()=>{if(settings.open)status();});
})();
