(() => {
  const target=document.getElementById('action-slot');if(!target)return;
  let busy=false,tab=null,stopped=false,backgroundBusy=false,documentPlan=null;
  const panel=document.createElement('details');panel.id='wizard-assistant';panel.innerHTML='<summary>Assist through supported application steps</summary><p>Fill compatible saved facts, then use Next only with valid native fields and explicit upcoming steps. Maximum five Next clicks; no final Submit. Stops for missing answers, uploads, consent, unsupported controls or URL changes.</p><label><input id="wizard-approve" type="checkbox">I approve entering saved facts and advancing these supported steps. The employer may autosave them. Final submission stays mine.</label><button id="wizard-run" class="secondary">Complete supported steps</button><button id="wizard-stop" class="quiet">Stop step assistance</button><p id="wizard-status" role="status"></p>';
  const rows=document.createElement('label');rows.innerHTML='<input id="wizard-add-history" type="checkbox">Also add up to five missing confirmed history rows in supported, clearly numbered sections. Never delete rows or overwrite existing answers.';
  panel.querySelector('#wizard-run').before(rows);
  const choices=document.createElement('label');choices.innerHTML='<input id="wizard-profile-choices" type="checkbox">Select exact saved country/city/education and confirmed-history values in supported dropdowns/autocomplete. Only unique linked options; no sensitive choices, guesses or overwriting existing selections.';
  panel.querySelector('#wizard-run').before(choices);
  const reloads=document.createElement('label');reloads.innerHTML='<input id="wizard-reloads" type="checkbox">Keep assisting across verified same-application page reloads, even if this panel closes. Active focused tab only; five Next clicks, five added rows, 15-minute limit. No final Submit.';
  panel.querySelector('#wizard-run').before(reloads);
  const answers=document.createElement('label');answers.innerHTML='<input id="wizard-reuse-answers" type="checkbox">During background assistance, reuse only text answers I already approved for this exact application/question with unchanged facts. New drafts, sensitive decisions and unknown answers still need my review.';
  panel.querySelector('#wizard-run').before(answers);
  const documents=document.createElement('section');documents.innerHTML='<button id="wizard-preview-documents" class="secondary">Preview approved PDF uploads for this step</button><p id="wizard-document-preview" role="status"></p><label><input id="wizard-upload-approve" type="checkbox" disabled>I reviewed these exact PDFs and native upload fields. Attach them during this background run; employer autosave may occur. No final submission or future-page upload approval.</label>';
  panel.querySelector('#wizard-run').before(documents);
  const questions=document.createElement('button');questions.id='wizard-open-questions';questions.className='secondary';questions.textContent='Review remaining text questions';questions.hidden=true;panel.append(questions);
  target.after(panel);const element=id=>document.getElementById(id),status=text=>element('wizard-status').textContent=text;
  document.addEventListener('roleatlas-documents-changed',()=>{documentPlan=null;element('wizard-upload-approve').checked=false;element('wizard-upload-approve').disabled=true;element('wizard-document-preview').textContent='Document selection changed. Preview current PDFs and exact fields again.';});
  function showRun(result){
    if(result.error)throw Error(result.error);
    if(result.phase==='idle')return;
    backgroundBusy=result.running===true;
    status((result.filled||0)+' fields filled'+(result.approved_answers_filled?' ('+result.approved_answers_filled+' approved answers reused)':'')+' · '+(result.documents_attached||0)+' PDFs attached (employer processing unconfirmed) · '+(result.rows_added||0)+' history rows added · '+(result.steps||0)+' reserved Next attempts · '+result.message+(result.missing?.length?' Remaining: '+result.missing.join('; '):''));
    if(backgroundBusy)filling=true;else if(!busy)filling=false;
    element('wizard-run').disabled=backgroundBusy;
    questions.hidden=backgroundBusy||!result.missing?.length;
  }
  async function refreshRun(){
    if(!chrome.runtime?.sendMessage||busy&&!backgroundBusy)return;
    try{const current=await activeTab();showRun(await chrome.runtime.sendMessage({type:'roleatlas-wizard-status',tab_id:current.id}));}catch{}
  }
  refreshRun();setInterval(refreshRun,1500);
  element('wizard-preview-documents').onclick=async()=>{
    if(busy||backgroundBusy||filling||finalBusy)return;
    busy=true;documentPlan=null;element('wizard-upload-approve').checked=false;element('wizard-upload-approve').disabled=true;element('wizard-preview-documents').disabled=true;
    if(typeof clearAttachmentApproval==='function')clearAttachmentApproval();if(typeof clearFinalApproval==='function')clearFinalApproval();
    try{
      if(!chrome.runtime?.sendMessage||!globalThis.RoleAtlasDocumentSync)throw Error('Reload the updated extension and connect the local website first.');
      const selected=await RoleAtlasDocumentSync.forWizard();tab=await activeTab();
      const result=await chrome.runtime.sendMessage({type:'roleatlas-wizard-document-preview',tab_id:tab.id,approval_id:selected.approval_id});
      if(result.error||result.status!=='preview')throw Error(result.error||result.message||'Supported upload preview unavailable.');
      documentPlan={token:result.token,expires_at:result.expires_at,tabId:tab.id,url:tab.url};
      element('wizard-document-preview').textContent=result.company+' · '+result.title+' — '+result.fields.map(field=>field.filename+' → '+field.label+' ('+field.bytes+' bytes; SHA256 '+field.sha256.slice(0,12)+'…)').join('; ')+'. Preview expires in two minutes. Nothing attached yet.';
      element('wizard-upload-approve').disabled=false;
    }catch(error){element('wizard-document-preview').textContent=error.message;}
    finally{busy=false;element('wizard-preview-documents').disabled=false;}
  };
  element('wizard-run').onclick=async()=>{
    if(busy||filling||finalBusy||!element('wizard-approve').checked){status('Approve the bounded step-assistance scope first.');return;}
    if(!await syncProfile())return;if(!profile){status('Connect your saved profile first.');return;}
    busy=true;filling=true;stopped=false;element('wizard-run').disabled=true;
    try{
      tab=await activeTab();invalidate();
      const useDocuments=element('wizard-upload-approve').checked;
      if(useDocuments&&(!documentPlan||documentPlan.expires_at<=Date.now()||documentPlan.tabId!==tab.id||documentPlan.url!==tab.url))throw Error('Upload preview changed or expired. Prepare a fresh preview for this step.');
      if(element('wizard-reloads').checked||element('wizard-reuse-answers').checked||useDocuments){
        if(!chrome.runtime?.sendMessage)throw Error('Background assistance is unavailable. Reload the extension.');
        showRun(await chrome.runtime.sendMessage({type:'roleatlas-wizard-start',tab_id:tab.id,approved:true,allow_history_rows:element('wizard-add-history').checked,allow_profile_choices:element('wizard-profile-choices').checked,reuse_approved_answers:element('wizard-reuse-answers').checked,...(useDocuments?{document_plan_token:documentPlan.token,upload_approved:true}:{})}));
        return;
      }
      await chrome.scripting.executeScript({target:{tabId:tab.id},files:['rules.js','controls.js','autofill.js','wizard.js']});
      status('Assisting supported steps. Stop remains available; no final submission.');
      let filled=0,steps=0,rowsAdded=0;const allowRows=element('wizard-add-history').checked,allowChoices=element('wizard-profile-choices').checked;
      for(let iteration=0;iteration<=5&&!stopped;iteration++){
        const active=await activeTab();if(active.id!==tab.id||active.url!==tab.url)throw Error('Application URL or active tab changed. Review manually.');
        if(!await syncProfile(true)){status('Saved profile changed or could not be refreshed. Step assistance paused; review the latest profile before restarting.');break;}if(stopped)break;
        const output=await chrome.scripting.executeScript({target:{tabId:tab.id},func:request=>RoleAtlasWizard.run(request),args:[{profile,approved:true,max_steps:1,single_step:steps<5,allow_history_rows:allowRows,max_history_rows:5-rowsAdded,allow_profile_choices:allowChoices}]});
        const result=output[0].result;filled+=result.filled;steps+=result.steps;rowsAdded+=result.rows_added||0;
        status(filled+' fields filled · '+rowsAdded+' history rows added · '+steps+' Next clicks · '+(stopped?'Stopped. Review the current employer page.':result.message)+(result.missing?.length?' Remaining: '+result.missing.join('; '):''));
        if(result.state!=='step_advanced'||steps>=5)break;
      }
    }catch(error){status(error.message+' Review the employer page; nothing is marked submitted.');}
    finally{busy=false;filling=backgroundBusy;element('wizard-run').disabled=backgroundBusy;element('wizard-approve').checked=false;element('wizard-add-history').checked=false;element('wizard-profile-choices').checked=false;element('wizard-reloads').checked=false;element('wizard-reuse-answers').checked=false;element('wizard-upload-approve').checked=false;element('wizard-upload-approve').disabled=true;documentPlan=null;invalidate();showProfile();}
  };
  questions.onclick=async()=>{if(backgroundBusy||busy||filling||finalBusy)return;const target=document.getElementById('answer-drafts');if(!target)return;target.open=true;target.scrollIntoView({block:'nearest'});await document.getElementById('answer-scan')?.onclick();};
  element('wizard-stop').onclick=async()=>{stopped=true;try{tab=await activeTab();if(chrome.runtime?.sendMessage)showRun(await chrome.runtime.sendMessage({type:'roleatlas-wizard-stop',tab_id:tab.id}));await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>globalThis.RoleAtlasWizard?.cancel()});status('Stop requested. Review any step already advanced.');}catch(error){status(error.message);}};
})();
