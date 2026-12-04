(() => {
  if(globalThis.RoleAtlasDocumentRun?.api_version===3)return;
  globalThis.RoleAtlasDocumentRun?.cancel();
  let plan=null;
  const patterns={resume:/\b(?:resume|cv|curriculum vitae)\b/i,cover_letter:/\bcover[ -]?letter\b/i};
  const pageStamp=()=>JSON.stringify([document.title,[...document.querySelectorAll('h1')].map(node=>node.textContent)]);
  const stamp=field=>JSON.stringify([field.outerHTML,[...field.labels||[]].map(label=>label.textContent),field.getAttribute('aria-label'),field.getAttribute('aria-labelledby'),field.form?.id,field.form?.action,field.form?.method,RoleAtlasAttachment.contextStamp(field)]);
  function cancel(){plan=null;globalThis.RoleAtlasAttachment?.cancel();}
  function valid(token){return plan&&plan.token===token&&plan.url===location.href&&plan.page_stamp===pageStamp()&&Date.now()<plan.expires_at&&document.visibilityState==='visible';}
  function preview(receipt){
    cancel();if(typeof globalThis.RoleAtlasAttachment?.applicationScope!=='function'||typeof RoleAtlasAttachment.contextStamp!=='function'||typeof RoleAtlasAttachment.matchesApprovedRole!=='function')return {status:'handoff',message:'Reload the updated native document adapter before preparing uploads.'};
    const scan=RoleAtlasAttachment.scan();
    if(scan.status!=='fields')return scan;
    const entries=[];
    for(const variant of ['resume','cover_letter']){
      const other=variant==='resume'?'cover_letter':'resume';
      const matching=scan.fields.filter(field=>patterns[variant].test(field.label)&&!patterns[other].test(field.label));
      if(matching.length>1)return {status:'handoff',message:'Multiple '+variant+' upload fields need individual review; no bundle approval.'};
      if(!matching.length)continue;
      const found=matching[0],field=found.dom_id&&document.getElementById(found.dom_id),metadata=receipt?.files?.[variant];
      const scope=field&&RoleAtlasAttachment.applicationScope(field);
      if(!field||!metadata||!scope||field.form?.target&&!['_self'].includes(field.form.target))return {status:'handoff',message:'Bundled uploads need uniquely identified native fields in one explicit form or application dialog. Use individual upload review.'};
      if(!RoleAtlasAttachment.matchesApprovedRole(field,receipt))return {status:'handoff',message:'The visible role differs from these approved PDFs. Review the correct job and documents.'};
      entries.push({variant,field,label:found.label,stamp:stamp(field),scope,used:false,metadata});
    }
    if(!entries.length)return {status:'handoff',message:'No unambiguous empty resume or cover-letter fields. Existing files are never replaced.'};
    if(entries.some(entry=>entry.scope!==entries[0].scope))return {status:'handoff',message:'Upload fields belong to different forms or dialogs. Review them individually.'};
    plan={token:crypto.randomUUID(),url:location.href,page_stamp:pageStamp(),expires_at:Date.now()+120000,receipt:JSON.stringify(receipt),entries};
    return {status:'preview',token:plan.token,expires_at:plan.expires_at,fields:entries.map(entry=>({variant:entry.variant,label:entry.label,...entry.metadata})),message:'Approve these exact PDFs and current native fields. Employer autosave may occur; this does not approve submission or future-page uploads.'};
  }
  async function prepare(request){
    if(!valid(request?.token)||JSON.stringify(request.receipt)!==plan.receipt)return {status:'handoff',message:'Document bundle changed or expired. Preview again.'};
    const entry=plan.entries.find(entry=>entry.variant===request.variant&&!entry.used);
    if(!entry||!entry.field.isConnected||RoleAtlasAttachment.applicationScope(entry.field)!==entry.scope||stamp(entry.field)!==entry.stamp)return {status:'handoff',message:'Approved upload field or role context changed or was already attempted. No automatic retry.'};
    const scan=RoleAtlasAttachment.scan();
    const matching=(scan.fields||[]).filter(field=>field.dom_id===entry.field.id&&field.label===entry.label);
    if(matching.length!==1)return {status:'handoff',message:'Approved native field is no longer available. Review manually.'};
    const result=await RoleAtlasAttachment.preview({field_id:matching[0].id,filename:entry.metadata.filename,bytes:request.bytes,receipt:request.receipt});
    if(result.status!=='preview')return result;
    if(result.variant!==entry.variant||result.filename!==entry.metadata.filename||result.sha256!==entry.metadata.sha256){RoleAtlasAttachment.cancel();return {status:'handoff',message:'Prepared PDF does not match the approved field/variant.'};}
    entry.attachment_token=result.token;return result;
  }
  async function attach(request){
    if(request?.approved!==true||!valid(request?.token))return {status:'handoff',message:'Explicit current document-bundle approval is required.'};
    const entry=plan.entries.find(entry=>entry.variant===request.variant&&!entry.used);
    if(!entry||!entry.field.isConnected||RoleAtlasAttachment.applicationScope(entry.field)!==entry.scope||stamp(entry.field)!==entry.stamp)return {status:'handoff',message:'Approved upload field or role context changed or was already attempted. No retry.'};
    if(request.attachment_token!==entry.attachment_token||!entry.attachment_token||request.approval?.variant!==entry.variant||request.approval?.filename!==entry.metadata.filename||request.approval?.sha256!==entry.metadata.sha256)return {status:'handoff',message:'Attachment token or PDF metadata belongs to a different approved field.'};
    entry.used=true;
    return RoleAtlasAttachment.attach({token:request.attachment_token,approved:true,approval:request.approval});
  }
  globalThis.RoleAtlasDocumentRun={api_version:3,preview,prepare,attach,cancel};
})();
