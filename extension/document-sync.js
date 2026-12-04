(() => {
  const target=document.getElementById('attachment-panel');if(!target)return;
  let tab=null,documents=[],busy=false,generation=0;
  const panel=document.createElement('section');panel.id='approved-document-sync';
  panel.innerHTML='<h3>Use your approved website PDFs</h3><p>Approve resume and cover-letter PDFs on the local website once, then load them here directly. No downloads, receipt exports or file pickers. Upload still needs your approval for the exact employer field.</p><button id="document-sync-find" class="secondary">Find approved PDFs for this application</button><label>Approved document set<select id="document-sync-draft"><option value="">Find current approved PDFs first</option></select></label><label>PDF variant<select id="document-sync-variant"><option value="resume">Resume</option><option value="cover_letter">Cover letter</option></select></label><label><input id="document-sync-bind" type="checkbox">If this form URL differs from the listing, I checked this is the exact same company and role shown above. Bind these approved documents only to this application.</label><button id="document-sync-load" class="secondary" disabled>Load approved PDF &amp; preview upload</button><p id="document-sync-status" role="status"></p>';
  target.querySelector('summary')?.after(panel);if(!panel.isConnected)target.prepend(panel);
  const element=id=>document.getElementById(id),status=text=>element('document-sync-status').textContent=text;
  async function call(path,body,binary=false){
    if(!globalThis.RoleAtlasProfileSync?.connected())throw Error('Connect your extension to the local website first. No model key is needed.');
    const response=await fetch('http://127.0.0.1:8011/api/extension-documents/'+path,{method:'POST',headers:{'Content-Type':'application/json',...RoleAtlasProfileSync.headers()},body:JSON.stringify(body),credentials:'omit',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(20000)});
    if(!response.ok){const error=await response.json().catch(()=>({}));throw Error(typeof error.detail==='string'?error.detail:'Approved document service unavailable');}
    if(binary){const bytes=new Uint8Array(await response.arrayBuffer());if(!bytes.length||bytes.length>10*1024*1024)throw Error('Approved PDF exceeds the permitted size');return bytes;}
    return response.json();
  }
  async function current(){const active=await activeTab();if(!tab||active.id!==tab.id||active.url!==tab.url)throw Error('Application changed. Find approved PDFs again.');return active;}
  function invalidateChoice(){generation++;element('document-sync-bind').checked=false;clearAttachmentApproval();clearFinalApproval();document.dispatchEvent(new Event('roleatlas-documents-changed'));}
  for(const id of ['attachment-pdf','attachment-receipt','attachment-field'])element(id).addEventListener('change',()=>generation++);
  element('document-sync-draft').onchange=invalidateChoice;element('document-sync-variant').onchange=invalidateChoice;
  element('document-sync-find').onclick=async()=>{
    if(busy||filling||finalBusy)return;busy=true;element('document-sync-load').disabled=true;invalidateChoice();documents=[];
    const select=element('document-sync-draft');select.replaceChildren(new Option('Choose an approved document set',''));
    try{
      await RoleAtlasProfileSync.check();tab=await activeTab();const result=await call('catalogue',{form_url:tab.url});await current();documents=result.documents;
      for(const document of documents)select.add(new Option(document.company+' · '+document.title+(document.needs_binding?' · confirm URL binding':document.binding==='candidate_confirmed'?' · previously confirmed same-job binding':' · exact URL match'),document.draft_id));
      const exact=documents.filter(document=>!document.needs_binding);if(exact.length===1)select.value=exact[0].draft_id;
      element('document-sync-load').disabled=!documents.length;
      status(documents.length?result.note:(result.stale_approvals?'Existing approvals are stale. Review updated facts/job/PDFs on the website.':'No current approved PDFs. Prepare and approve both documents for this job on the local website first.'));
    }catch(error){status(error.message);}finally{busy=false;}
  };
  element('document-sync-load').onclick=async()=>{
    if(busy||filling||finalBusy)return;
    const selected=documents.find(document=>document.draft_id===element('document-sync-draft').value),variant=element('document-sync-variant').value;
    if(!selected){status('Choose the approved document set for this employer and role.');return;}
    if(selected.needs_binding&&!element('document-sync-bind').checked){status('Confirm this is the exact same company and role before binding a different application URL.');return;}
    busy=true;element('document-sync-load').disabled=true;const expected=generation;
    const unchanged=()=>{if(generation!==expected)throw Error('Document selection changed while loading; start a fresh preview.');};
    try{
      await current();await RoleAtlasProfileSync.check();await cancelAttachment();clearFinalApproval();
      const receipt=selected.needs_binding?(await call('bind',{draft_id:selected.draft_id,form_url:tab.url,approved:true})).receipt:selected.receipt;
      const metadata=receipt?.files?.[variant];if(!metadata)throw Error('Approved PDF metadata unavailable; refresh the document list.');
      const bytes=await call('file',{approval_id:receipt.approval_id,form_url:tab.url,variant},true);await current();unchanged();
      const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(value=>value.toString(16).padStart(2,'0')).join('');
      if(hash!==metadata.sha256||bytes.length!==metadata.bytes||new TextDecoder().decode(bytes.slice(0,5))!=='%PDF-')throw Error('Approved PDF failed integrity checks. Nothing attached.');
      unchanged();
      const pdfTransfer=new DataTransfer();pdfTransfer.items.add(new File([bytes],metadata.filename,{type:'application/pdf'}));
      const receiptTransfer=new DataTransfer();receiptTransfer.items.add(new File([JSON.stringify(receipt)],'document-approval.json',{type:'application/json'}));
      element('attachment-pdf').files=pdfTransfer.files;element('attachment-receipt').files=receiptTransfer.files;
      await element('attachment-scan').onclick();await current();unchanged();
      const options=[...element('attachment-field').options].filter(option=>option.value);
      if(!options.length){status('Approved PDF loaded, but no supported empty native upload field was detected. '+element('attachment-status').textContent+' No upload occurred.');return;}
      const pattern=variant==='resume'?/\b(?:resume|cv|curriculum vitae)\b/i:/\bcover[ -]?letter\b/i;
      const other=variant==='resume'?/\bcover[ -]?letter\b/i:/\b(?:resume|cv|curriculum vitae)\b/i;
      const matching=options.filter(option=>pattern.test(option.textContent)&&!other.test(option.textContent));
      if(matching.length!==1){status('PDF loaded securely. Choose the matching native upload field and click Preview PDF attachment; no upload occurred.');return;}
      element('attachment-field').value=matching[0].value;await element('attachment-field').onchange();await current();unchanged();
      await element('attachment-preview').onclick();
      status(attachmentPreview?.token?'Approved PDF and receipt loaded directly. Review the upload preview below, then approve attaching it. Nothing submitted.':'Approved PDF loaded, but no supported upload preview is ready. Check the upload panel’s handoff message; unsupported widgets still need manual handling.');
    }catch(error){clearAttachmentApproval();status(error.message+' No automatic upload retry.');}
    finally{busy=false;element('document-sync-load').disabled=!documents.length;}
  };
  globalThis.RoleAtlasDocumentSync={forWizard:async()=>{
    if(busy||filling||finalBusy)throw Error('Stop the current action before preparing approved PDFs.');
    if(!element('document-sync-draft').value)await element('document-sync-find').onclick();
    if(!element('document-sync-draft').value){target.open=true;throw Error('Choose the exact approved company/job document set in the PDF panel, then preview uploads again.');}
    busy=true;
    try{
      await current();await RoleAtlasProfileSync.check();
      const result=await call('catalogue',{form_url:tab.url});
      const selected=result.documents.find(document=>document.draft_id===element('document-sync-draft').value);
      if(!selected)throw Error('Selected document approval is stale. Review current PDFs on the website.');
      if(selected.needs_binding&&!element('document-sync-bind').checked){target.open=true;throw Error('Confirm this form is the exact same company and role in the PDF panel before binding.');}
      const receipt=selected.needs_binding?(await call('bind',{draft_id:selected.draft_id,form_url:tab.url,approved:true})).receipt:selected.receipt;
      await current();return {approval_id:receipt.approval_id};
    }finally{busy=false;}
  }};
})();
