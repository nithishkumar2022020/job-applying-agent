(() => {
  if(globalThis.RoleAtlasAttachment?.api_version===2)return;
  globalThis.RoleAtlasAttachment?.cancel?.();
  let inventory=[], plan=null, timer=null, generation=0;
  const handoff=message=>({status:'handoff',message:message+' Attach manually; nothing is marked submitted.'});
  const cancelFinal=()=>globalThis.RoleAtlasSubmission?.cancel();
  function jobUrl(value){
    const url=new URL(value);
    if(!ApplyRules.supported(value))throw new Error('Unsupported job URL.');
    url.hash='';url.pathname=url.pathname.replace(/\/+$/,'');
    if(['jobs.lever.co','jobs.ashbyhq.com'].includes(url.hostname))url.pathname=url.pathname.replace(/\/apply$/,'');
    const tracking=new Set(['source','ref','referrer','trid','oga','lever-source','lever-origin']);
    const pairs=[...url.searchParams].filter(([key])=>!key.toLowerCase().startsWith('utm_')&&!tracking.has(key.toLowerCase()));
    url.search=new URLSearchParams(pairs.filter((pair,index)=>pairs.findIndex(other=>other[0]===pair[0]&&other[1]===pair[1])===index).sort((first,second)=>first[0]<second[0]?-1:first[0]>second[0]?1:first[1]<second[1]?-1:first[1]>second[1]?1:0)).toString();
    return url.href;
  }
  function cancel(){generation++;plan=null;clearTimeout(timer);cancelFinal();return {status:'cancelled'};}
  function blocked(){
    if(window.top!==window||!globalThis.ApplyRules?.supported(location.href)||document.visibilityState!=='visible')return 'Only a visible, supported HTTPS top-level application is allowed.';
    if(globalThis.WranglerApply&&globalThis.WranglerApply.status?.().busy!==false)return 'Stop filling before attaching.';
    const text=(document.body?.innerText||'').toLowerCase();
    if(/verify (?:that )?you are (?:a )?human|unusual traffic|access denied|too many requests|rate.?limit|checking your browser|captcha|security (?:check|challenge)|\b(?:sign in|log in) (?:to|before) (?:continue|apply|submit)\b/.test(text)||
      document.querySelector('input[type="password"],[name="g-recaptcha-response"],[name="h-captcha-response"],[name="cf-turnstile-response"],.g-recaptcha,.h-captcha,.cf-turnstile'))return 'Login, challenge or rate limit detected; no bypass.';
    return null;
  }
  function rendered(element){
    const rect=element.getBoundingClientRect();if(rect.width<2||rect.height<2||!element.getClientRects().length)return false;
    for(let parent=element;parent;parent=parent.parentElement){const style=getComputedStyle(parent);if(parent.hidden||parent.inert||parent.getAttribute('aria-hidden')==='true'||style.display==='none'||style.visibility!=='visible'||Number(style.opacity)===0||style.pointerEvents==='none')return false;}
    return true;
  }
  function label(field){
    const linked=(field.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean).map(id=>document.getElementById(id)?.textContent||'').join(' ').trim();
    return (linked||field.getAttribute('aria-label')||[...field.labels||[]].map(node=>node.textContent).join(' ')).trim().slice(0,500);
  }
  function usable(field){
    if(!(field instanceof HTMLInputElement)||field.type!=='file'||!field.isConnected||field.getRootNode()!==document||field.multiple||field.webkitdirectory||field.hasAttribute('role')||!label(field)||field.files.length||field.value||field.disabled||field.matches(':disabled')||field.closest('[disabled],[aria-disabled="true"],[inert]'))return false;
    if(field.id&&[...document.querySelectorAll('[id]')].filter(node=>node.id===field.id).length!==1)return false;
    if(field.hidden||field.closest('[hidden],[aria-hidden="true"]'))return false;
    const container=field.form||field.closest('[role="form"]');
    if(container&&(container.querySelector('iframe,frame')||[...container.querySelectorAll('*')].some(node=>node.shadowRoot)))return false;
    for(let parent=field;parent;parent=parent.parentElement){
      if(parent.localName.includes('-'))return false;
    }
    const pdfLabel=/\b(?:resume|cv|curriculum vitae|cover[ -]?letter)\b/i;
    const linked=container&&rendered(container)&&pdfLabel.test(label(field))&&[...field.labels||[]].some(node=>node.control===field&&rendered(node)&&pdfLabel.test(node.textContent)&&node.querySelectorAll('input[type="file"]').length<=1);
    if(!rendered(field)&&!linked)return false;
    const accept=field.accept.toLowerCase().split(',').map(value=>value.trim()).filter(Boolean);
    return !accept.length||accept.some(value=>['.pdf','application/pdf','application/*','*/*'].includes(value));
  }
  function signature(field){return JSON.stringify([field.outerHTML,label(field),(field.form||field.closest('[role="form"]'))?.outerHTML,field.form?.action,rendered(field)?'native':'linked_native',[...field.labels||[]].map(node=>node.outerHTML)]);}
  async function validate(request){
    const receipt=request?.receipt;
    if(receipt?.schema_version!==1||typeof receipt.approval_id!=='string'||!receipt.approval_id.trim()||receipt.approval_id.length>300||typeof receipt.job_url!=='string'||jobUrl(receipt.job_url)!==jobUrl(location.href))throw new Error('Receipt or canonical job URL does not match.');
    if(!Array.isArray(request.bytes)||!request.bytes.length||request.bytes.length>10*1024*1024||request.bytes.some(value=>!Number.isInteger(value)||value<0||value>255)||typeof request.filename!=='string'||!request.filename.toLowerCase().endsWith('.pdf'))throw new Error('Choose a PDF smaller than 10 MB.');
    const bytes=new Uint8Array(request.bytes);
    if(new TextDecoder().decode(bytes.slice(0,5))!=='%PDF-')throw new Error('Not a PDF file.');
    const sha256=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(value=>value.toString(16).padStart(2,'0')).join('');
    const variants=['resume','cover_letter'];
    for(const variant of variants){
      const item=receipt.files?.[variant];
      if(!item||typeof item.filename!=='string'||!Number.isSafeInteger(item.bytes)||item.bytes<=0||typeof item.sha256!=='string'||!(/^[a-fA-F0-9]{64}$/).test(item.sha256))throw new Error('Receipt must contain resume and cover_letter inventory.');
    }
    const matching=variants.filter(variant=>{const item=receipt.files[variant];return item.filename===request.filename&&item.bytes===bytes.length&&item.sha256===sha256;});
    if(matching.length!==1)throw new Error('PDF filename, exact bytes or hash do not uniquely match the receipt.');
    return {bytes,approval_id:receipt.approval_id,variant:matching[0],job_url:receipt.job_url,sha256,filename:request.filename};
  }
  function scan(){
    cancel();inventory=[];
    const issue=blocked();if(issue)return handoff(issue);
    inventory=[...document.querySelectorAll('input[type="file"]')].filter(usable).map(field=>({field,id:crypto.randomUUID(),signature:signature(field)}));
    if(!inventory.length)return handoff('No supported empty native PDF field with a visible control/label was found.');
    return {status:'fields',fields:inventory.map(({field,id})=>({id,label:label(field),adapter:rendered(field)?'native_file':'linked_native_file'})),message:'Choose one empty native PDF field, visible directly or linked to a visible resume/cover-letter label. Custom or occupied uploads require manual handling.'};
  }
  async function preview(request){
    cancel();const expected=generation;
    try{
      const issue=blocked();if(issue)return handoff(issue);
      const entry=inventory.find(item=>item.id===request?.field_id);
      if(!entry||!usable(entry.field)||signature(entry.field)!==entry.signature)return handoff('Upload field changed; scan again.');
      const documentFile=await validate(request);
      if(expected!==generation||blocked()||!usable(entry.field)||signature(entry.field)!==entry.signature)return handoff('Page or field changed during hashing.');
      const token=crypto.randomUUID(),expires_at=Date.now()+120000;
      plan={...entry,...documentFile,token,expires_at,started:performance.now(),url:location.href};
      timer=setTimeout(cancel,120000);
      return {status:'preview',token,expires_at,field_label:label(entry.field),...Object.fromEntries(['approval_id','variant','job_url','sha256','filename'].map(key=>[key,documentFile[key]])),message:'Review this exact PDF and native field. Attachment can trigger employer autosave; it is not submission.'};
    }catch(error){return handoff(error.message);}
  }
  async function attach(request){
    const current=plan;cancel();const expected=generation;
    try{
      if(request?.approved!==true||!current||request.token!==current.token)return handoff('Fresh explicit attachment approval is required.');
      const valid=()=>expected===generation&&Date.now()<current.expires_at&&performance.now()-current.started<120000&&location.href===current.url&&!blocked()&&usable(current.field)&&signature(current.field)===current.signature;
      if(!valid())return handoff('Attachment preview changed or expired.');
      const approval=request.approval;
      if(approval?.valid!==true||!['approval_id','variant','job_url','sha256','filename'].every(key=>approval[key]===current[key]))return handoff('Backend approval check denied or mismatched.');
      const sha256=[...new Uint8Array(await crypto.subtle.digest('SHA-256',current.bytes))].map(value=>value.toString(16).padStart(2,'0')).join('');
      if(!valid()||sha256!==current.sha256)return handoff('File, field or application changed.');
      const transfer=new DataTransfer();transfer.items.add(new File([current.bytes],current.filename,{type:'application/pdf'}));
      cancelFinal();
      current.field.files=transfer.files;
      current.field.dispatchEvent(new Event('input',{bubbles:true}));
      current.field.dispatchEvent(new Event('change',{bubbles:true}));
      return {status:'attached_unconfirmed',message:'PDF attached to the native field; employer processing is unconfirmed. Review it yourself. No submission click or submitted record was made.'};
    }catch{return handoff('Native upload failed; review the employer page before any manual action.');}
    finally{cancelFinal();}
  }
  globalThis.RoleAtlasAttachment={api_version:2,scan,preview,attach,cancel};
})();
