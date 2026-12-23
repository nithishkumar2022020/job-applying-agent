(() => {
  if(globalThis.RoleAtlasWizard?.api_version===14)return;
  globalThis.RoleAtlasWizard?.cancel();
  let busy=false,cancelled=false;const documentNonce=crypto.randomUUID();
  const visible=element=>{const rect=element.getBoundingClientRect();for(let parent=element;parent;parent=parent.parentElement){const style=getComputedStyle(parent);if(parent.hidden||parent.inert||parent.getAttribute('aria-hidden')==='true'||style.visibility==='hidden'||style.display==='none'||style.opacity==='0')return false;}return rect.width>1&&rect.height>1;};
  const label=element=>(element.getAttribute('aria-label')||element.innerText||element.value||'').trim().replace(/\s+/g,' ');
  const nextLabel=/^(?:next(?: step)?|save (?:and|&) continue|continue|next: [^.!?]+)$/i;
  const finalLabel=/\b(?:submit|send application|complete application|finish|payment|purchase|accept offer)\b/i;
  function upcoming(){
    const explicit=[...document.querySelectorAll('[data-automation-id="progressBarIncompleteStep"]')].filter(visible);
    if(explicit.length)return explicit.map(label);
    const current=document.querySelector('[aria-current="step"]');
    if(!current)return [];
    const group=current.closest('ol,ul,[role="tablist"],[data-automation-id="progressBar"]');
    if(!group)return [];
    const items=[...group.querySelectorAll('li,[role="tab"],[data-automation-id="progressBarStep"]')];
    const index=items.findIndex(item=>item===current||item.contains(current));
    return index>=0?items.slice(index+1).filter(visible).map(label):[];
  }
  function navigationContext(){
    const steps=[...document.querySelectorAll('[aria-current="step"],[data-automation-id="progressBarActiveStep"]')].filter(visible);
    return {document_nonce:documentNonce,current_step:steps.length===1?label(steps[0]):''};
  }
  function nativeNextUrl(button){
    const form=button.form;
    if(!form||button.type!=='submit'||(button.getAttribute('formmethod')||form.method).toLowerCase()!=='post'||!form.getAttribute('action')&& !button.getAttribute('formaction')||!['','_self'].includes(button.getAttribute('formtarget')||form.target||''))return null;
    try{const url=new URL(button.getAttribute('formaction')||form.action,location.href);return url.origin===location.origin&&url.protocol==='https:'&&!url.username&&!url.password&&!url.port?url.href:null;}catch{return null;}
  }
  function ariaMissing(element,controls){
    if(element.getAttribute('aria-required')!=='true')return false;
    if(element.type==='checkbox')return !element.checked;
    if(element.type==='radio')return !controls.some(control=>control.type==='radio'&&control.name&&control.name===element.name&&control.form===element.form&&control.checked);
    if(element.type==='file')return !element.files?.length;
    if(element.getAttribute('role')==='combobox')return !globalThis.RoleAtlasControls?.selectionConfirmed(element);
    return !String(element.value||'').trim();
  }
  function validationOwner(element){
    if(!element.matches('input[type="text"]')||!element.required||element.id||element.name||element.labels?.length||element.getAttribute('aria-label')||element.getAttribute('aria-labelledby'))return element;
    const shell=element.closest('.select-shell'),comboboxes=shell?[...shell.querySelectorAll('input[role="combobox"]')]:[],proxies=shell?[...shell.querySelectorAll('input[required]')]:[];
    return comboboxes.length===1&&proxies.length===1&&proxies[0]===element&&comboboxes[0].form===element.form?comboboxes[0]:element;
  }
  function controlLabel(element){
    const group=element.type==='radio'?globalThis.RoleAtlasControls?.groupLabel(element):'';
    const labels=[...element.labels||[]].map(node=>{const clone=node.cloneNode(true);clone.querySelectorAll('input,textarea,select,button,[role="listbox"]').forEach(control=>control.remove());return clone.textContent.trim();}).filter(Boolean).join(' ');
    const linked=(element.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>document.getElementById(id)?.textContent.trim()||'').filter(Boolean).join(' ');
    const name=group||labels||element.getAttribute('aria-label')||linked||freshteamCaption(element)||element.name||'Unlabelled required/invalid control';
    return element.type==='file'&&globalThis.RoleAtlasControls?.persistedAttachment(element)?name+' (employer-saved attachment detected; verify manually)':name;
  }
  function freshteamCaption(element){
    const wrapper=element.closest('.form-group,.resume-upload');
    if(!wrapper?.closest('#applicant-form')||[...wrapper.querySelectorAll('input:not([type="hidden"]),select,textarea')].filter(control=>control.type!=='file'||element.type==='file').length!==1)return '';
    const captions=[...wrapper.querySelectorAll('label')].filter(visible);
    if(captions.length===1)return captions[0].textContent.trim();
    return element.type==='file'&&wrapper.matches('.resume-upload')&&/\b(?:resume|résumé|cv)\b/i.test(wrapper.innerText)?wrapper.innerText.trim():'';
  }
  function requiredChecklist(root,nativeControls){
    const fields=[], seen=new Set();
    for(const element of nativeControls){
      if(element.disabled||element.matches(':disabled,[type="hidden"]'))continue;
      const caption=freshteamCaption(element);
      if(!visible(element)&&!element.willValidate&&!(caption&&visible(element.closest('.resume-upload'))))continue;
      const invalid=element.willValidate&&!element.validity.valid||element.getAttribute('aria-invalid')==='true'||ariaMissing(element,nativeControls);
      const required=element.required||element.getAttribute('aria-required')==='true'||/\*\s*$/.test(caption);
      if(!required&&!invalid)continue;
      const owner=validationOwner(element);
      const group=element.type==='radio'&&globalThis.RoleAtlasControls?.radioGroup(element);
      const identity=group?.length?group[0]:owner;
      if(seen.has(identity))continue;
      seen.add(identity);
      const pending=element.type==='radio'?!(group?.length?group:[element]).some(control=>control.checked):
        element.type==='checkbox'?!element.checked:element.type==='file'?!element.files?.length:
        !String(element.value||'').trim()||element.matches('select')&&/^(?:[-\s]*choose|[-\s]*select)\b/i.test(element.selectedOptions[0]?.textContent||'');
      fields.push({label:controlLabel(owner),kind:element.type==='file'?'document':element.type==='checkbox'?'checkbox':'answer',status:invalid||required&&pending?'needs_action':'present'});
    }
    for(const element of root.querySelectorAll('[aria-required="true"]:not(input,select,textarea)')){
      if(visible(element)&&!element.matches(':disabled,[aria-disabled="true"]'))fields.push({label:controlLabel(element),kind:'widget',status:globalThis.RoleAtlasControls?.selectionConfirmed(element)?'present':'needs_action'});
    }
    return fields;
  }
  function stage(){
    return JSON.stringify([...document.querySelectorAll('[aria-current="step"],h1,h2,h3,legend,input:not([type="hidden"]),select,textarea')].filter(visible).slice(0,200).map(element=>[element.tagName,element.id,element.name,element.type,element.matches('h1,h2,h3,legend,[aria-current="step"]')?element.textContent.slice(0,200):'']));
  }
  const stepScope=element=>element.form||element.closest('[role="form"],[data-automation-id="applyFlow"],[data-automation-id="applyFlowPage"]');
  function readinessRoot(){
    const scopes=[...new Set([...document.querySelectorAll('button,input[type="submit"],input[type="button"]')].filter(element=>visible(element)&&(nextLabel.test(label(element))||finalLabel.test(label(element)))).map(stepScope).filter(Boolean))];
    return scopes.length===1?scopes[0]:document.body;
  }
  function processing(root){
    return Boolean(root?.closest('[aria-busy="true"]')||[...root?.querySelectorAll('[aria-busy="true"]')||[]].some(visible));
  }
  function stepValues(root){
    const controls=root.tagName==='FORM'?[...root.elements]:[...root.querySelectorAll('input,select,textarea')];
    return JSON.stringify(controls.map(element=>[element.value,element.checked,element.disabled,element.validity?.valid,element.files?[...element.files].map(file=>[file.name,file.size,file.lastModified]):null]));
  }
  async function settle(url){
    const root=readinessRoot(),started=performance.now();let version=0,lastChange=started,settledVersion=null,values=stepValues(root);
    const changed=()=>{version++;lastChange=performance.now();};
    const observer=new MutationObserver(changed);
    observer.observe(root,{attributes:true,childList:true,characterData:true,subtree:true});
    for(let parent=root.parentElement;parent;parent=parent.parentElement)observer.observe(parent,{attributes:true});
    const input=event=>{if(root.contains(event.target)||event.target.form===root)changed();};
    document.addEventListener('input',input,true);document.addEventListener('change',input,true);
    const guard={disconnect:()=>{observer.disconnect();document.removeEventListener('input',input,true);document.removeEventListener('change',input,true);},current:()=>{
      if(observer.takeRecords().length)changed();
      return root.isConnected&&readinessRoot()===root&&settledVersion===version&&values===stepValues(root)&&!processing(root);
    }};
    try{
      while(performance.now()-started<2500){
        if(cancelled||location.href!==url||document.visibilityState!=='visible'||!root.isConnected||readinessRoot()!==root){guard.disconnect();return {message:'Application changed or assistance stopped while waiting for employer validation. No Next click.'};}
        const currentValues=stepValues(root);if(currentValues!==values){values=currentValues;changed();}
        if(!processing(root)&&performance.now()-started>=400&&performance.now()-lastChange>=300){settledVersion=version;return guard;}
        await new Promise(resolve=>setTimeout(resolve,50));
      }
      guard.disconnect();return {message:'Employer validation or conditional fields did not settle. Review the page before restarting; no Next click.'};
    }catch(error){guard.disconnect();throw error;}
  }
  async function addHistoryRows(profile,budget){
    let added=0;
    while(!cancelled){
      const coverage=WranglerApply.recordCoverage?.(profile)||[],gap=coverage.find(group=>group.missing_indices.length);
      if(!gap)return {added};
      if(added>=budget)return {added,reason:'Approved history-row limit reached. Review before adding more rows.'};
      const records=profile.records?.[gap.kind]||[],present=gap.rendered_indices.slice().sort((left,right)=>left-right),next=present.length+1;
      if(present.some((index,position)=>index!==position+1)||gap.missing_indices[0]!==next||!records.slice(0,next).every(record=>record.confirmed))return {added,reason:'History order is ambiguous or an earlier record is unconfirmed. Add and review rows manually.'};
      const identity=gap.kind==='employment'?'workExperienceSection':'educationSection';
      const sections=[...document.querySelectorAll('[data-automation-id="'+identity+'"]')].filter(visible);
      if(sections.length!==1)return {added,reason:'No unique supported history section was found. Add rows manually.'};
      const section=sections[0],form=section.closest('form,[role="form"]'),labelPattern=gap.kind==='employment'?/^add (?:work )?experience$/i:/^add education$/i;
      const buttons=[...section.querySelectorAll('button')].filter(button=>visible(button)&&button.type==='button'&&!button.disabled&&button.getAttribute('aria-disabled')!=='true'&&labelPattern.test(label(button)));
      const rowPattern=gap.kind==='employment'?/^workExperience[-_]\d+$/i:/^education[-_]\d+$/i;
      const rows=[...document.querySelectorAll('[data-automation-id]')].filter(node=>rowPattern.test(node.getAttribute('data-automation-id'))&&visible(node));
      const state=inspect();
      if(!form||buttons.length!==1||rows.length!==present.length||rows.some(row=>!section.contains(row))||!['next_available','needs_input'].includes(state.state))return {added,reason:'History controls or navigation scope are ambiguous. Add rows manually.'};
      const url=location.href,button=buttons[0],signature=JSON.stringify(coverage);
      if(cancelled||!button.isConnected||!visible(button)||JSON.stringify(WranglerApply.recordCoverage(profile))!==signature)return {added,reason:'History changed before adding a row. Review manually.'};
      button.click();added++;
      let changed=false;
      for(let wait=0;wait<30;wait++){
        await new Promise(resolve=>setTimeout(resolve,100));
        if(cancelled||location.href!==url)return {added,reason:'Stopped or application URL changed while adding history. Review the page.'};
        const current=WranglerApply.recordCoverage(profile),group=current.find(item=>item.kind===gap.kind);
        if(JSON.stringify(current)!==signature){
          const expected=[...present,next];
          const others=coverage.filter(item=>item.kind!==gap.kind),newOthers=current.filter(item=>item.kind!==gap.kind);
          const newRows=[...section.querySelectorAll('[data-automation-id]')].filter(node=>rowPattern.test(node.getAttribute('data-automation-id'))&&visible(node));
          if(!section.isConnected||!group||JSON.stringify(group.rendered_indices.slice().sort((left,right)=>left-right))!==JSON.stringify(expected)||JSON.stringify(others)!==JSON.stringify(newOthers)||newRows.length!==expected.length)return {added,reason:'Unexpected history-row changes. No retry; review manually.'};
          changed=true;break;
        }
      }
      if(!changed)return {added,reason:'Added row did not appear with a supported numbered identity. No repeated click.'};
    }
    return {added,reason:'Step assistance was stopped.'};
  }
  function inspect(){
    if(location.protocol!=='https:'||document.visibilityState!=='visible')return {state:'manual',reason:'Return to a visible HTTPS application.'};
    if([...document.querySelectorAll('input[type="password"]')].some(visible)||/verify (?:that )?you are (?:a )?human|access denied|too many requests|checking your browser|complete (?:the |this )?(?:captcha|security check)/i.test((document.body?.innerText||'').slice(0,60000)))return {state:'manual',reason:'Login/verification/access restriction needs your action; no bypass.'};
    if([...document.querySelectorAll('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"]')].some(frame=>visible(frame)&&!globalThis.RoleAtlasControls?.passiveVerificationBadge?.(frame)))return {state:'manual',reason:'CAPTCHA needs manual handling.'};
    const controls=[...document.querySelectorAll('button,input[type="submit"],input[type="button"]')].filter(element=>visible(element)&&!element.disabled&&element.getAttribute('aria-disabled')!=='true');
    const finals=controls.filter(element=>finalLabel.test(label(element)));
    const next=controls.filter(element=>nextLabel.test(label(element))&&!finalLabel.test(label(element)));
    const container=next.length===1?stepScope(next[0]):finals.length===1?stepScope(finals[0]):null;
    const root=container||document;
    const nativeControls=container?.tagName==='FORM'?[...container.elements].filter(element=>element.matches('input,select,textarea')):[...root.querySelectorAll('input,select,textarea')];
    const missing=[...new Set([...nativeControls.filter(element=>!element.disabled&&(element.willValidate&&!element.validity.valid||element.getAttribute('aria-invalid')==='true'||ariaMissing(element,nativeControls))).map(validationOwner)].map(controlLabel).concat(requiredChecklist(root,nativeControls).filter(field=>field.kind!=='widget'&&field.status==='needs_action').map(field=>field.label)))];
    const custom=[...root.querySelectorAll('[aria-required="true"]')].filter(element=>visible(element)&&!element.disabled&&element.getAttribute('aria-disabled')!=='true'&&!element.matches('input,select,textarea')&&!globalThis.RoleAtlasControls?.selectionConfirmed(element));
    const openWidgets=[...root.querySelectorAll('[role="combobox"],[aria-haspopup="listbox"]')].filter(element=>visible(element)&&globalThis.RoleAtlasControls?.linkedList(element)&&visible(RoleAtlasControls.linkedList(element)));
    if(processing(container||document.body))return {state:'needs_input',processing:true,reason:'Employer validation or processing is still in progress. No navigation while busy.',missing:[...missing,...custom.map(controlLabel),'Employer processing is still in progress']};
    if(openWidgets.length)return {state:'needs_input',open_widget:true,reason:'Finish or close the open dropdown before continuing; no navigation through a popup.',missing:[...missing,...custom.map(controlLabel),...openWidgets.map(element=>controlLabel(element)+' — dropdown remains open')]};
    if(!next.length)return {state:finals.length?'final_review':'manual',reason:finals.length?'Final application control found. Submission is left to you.':'No unambiguous supported Next step was found.',missing:[...missing,...custom.map(controlLabel)],final_labels:finals.map(label)};
    if(finals.length)return {state:'final_review',reason:'A final application control is already present; review and navigate manually.',missing:[...missing,...custom.map(controlLabel)],final_labels:finals.map(label)};
    if(next.length!==1||!container)return {state:'manual',reason:'Step container or Next control is ambiguous; navigate manually.',missing};
    if(!upcoming().length)return {state:'manual',reason:'No explicit upcoming wizard step proves that Continue is not final submission.',missing};
    if(missing.length||custom.length)return {state:'needs_input',reason:'Required answers, files, consent or unsupported widgets need your action.',missing:[...missing,...custom.map(controlLabel)]};
    if(container.tagName==='FORM'){
      try{if(new URL(next[0].getAttribute('formaction')||container.action||location.href,location.href).origin!==location.origin)return {state:'manual',reason:'Cross-origin step action requires manual navigation.'};}catch{return {state:'manual',reason:'Unrecognised form action.'};}
    }
    return {state:'next_available',button:next[0],reason:'Current native controls are valid and an explicit upcoming step exists.',missing:[]};
  }
  async function run(request){
    if(busy||request?.approved!==true)return {state:'manual',message:'Explicit step-assistance approval is required.',steps:0,filled:0};
    if(!globalThis.WranglerApply)return {state:'manual',message:'Load the local fill adapter first.',steps:0,filled:0};
    const profile=ApplyRules.validateProfile(request.profile),url=location.href,limit=Math.floor(Math.max(1,Math.min(8,Number(request.max_steps)||5)));
    let filled=0,steps=0,rowsAdded=0,readiness=null;const events=[];busy=true;cancelled=false;const seen=new Set();
    const rowBudget=Math.floor(Math.max(0,Math.min(5,Number(request.max_history_rows)||0)));
    const choiceKeys=new Set(['country','state','city','degree','institution','field_of_study','phone_country_code']);
    const knownField=field=>!field.review_required&&field.confidence>=.9&&['input','textarea','select'].includes(field.adapter);
    const knownChoice=field=>request.allow_profile_choices===true&&field.confidence>=.9&&['combobox','dropdown'].includes(field.adapter)&&(choiceKeys.has(field.key)||field.source_record);
    const attempted=new Set(),attemptKey=field=>JSON.stringify([field.key,field.label,field.adapter,field.source_record||null]);
    const unattempted=field=>!attempted.has(attemptKey(field));
    const reserve=fields=>{fields.forEach(field=>attempted.add(attemptKey(field)));return fields.map(field=>field.id);};
    async function fillKnown(){
      const scan=WranglerApply.preview(profile);
      if(!scan.token)return {state:'manual',message:scan.message,steps,filled,rows_added:rowsAdded,events};
      const ids=reserve(scan.fields.filter(field=>knownField(field)&&unattempted(field)));
      if(ids.length){
        const result=await WranglerApply.fill({token:scan.token,ids,approved:true,known_first:true,manual_trigger:true});filled+=result.filled?.length||0;
        if(result.status==='handoff')return {state:'paused',message:result.message,steps,filled,rows_added:rowsAdded,events};
      }
      if(request.allow_profile_choices===true){
        const choices=WranglerApply.preview(profile);
        const ids=reserve((choices.fields||[]).filter(field=>knownChoice(field)&&unattempted(field)));
        if(ids.length){
          const result=await WranglerApply.fill({token:choices.token,ids,approved:true,manual_trigger:true});filled+=result.filled?.length||0;
          if(result.status==='handoff')return {state:'paused',message:result.message,steps,filled,rows_added:rowsAdded,events};
        }
      }
      return null;
    }
    try{
      for(let iteration=0;iteration<=limit;iteration++){
        readiness?.disconnect();readiness=null;
        attempted.clear();
        if(cancelled||location.href!==url)return {state:'paused',message:'Stopped or application URL changed. Review the current page before resuming.',steps,filled,rows_added:rowsAdded,events};
        const before=inspect();
        if(before.state==='manual'&&!before.missing)return {state:'manual',message:before.reason,steps,filled,rows_added:rowsAdded,events};
        if(before.processing){
          readiness=await settle(url);
          if(readiness.message)return {state:'paused',message:readiness.message,missing:inspect().missing||[],steps,filled,rows_added:rowsAdded,events};
          readiness.disconnect();readiness=null;
        }
        const failure=await fillKnown();if(failure)return failure;
        if(request.allow_history_rows===true){
          const addition=await addHistoryRows(profile,rowBudget-rowsAdded);rowsAdded+=addition.added;
          if(addition.added&&!addition.reason){const failure=await fillKnown();if(failure)return failure;}
          if(addition.reason)return {state:'needs_input',message:addition.reason,steps,filled,rows_added:rowsAdded,events};
        }
        for(let followup=0;followup<=3;followup++){
          readiness=await settle(url);
          if(readiness.message)return {state:'paused',message:readiness.message,missing:inspect().missing||[],steps,filled,rows_added:rowsAdded,events};
          const pending=WranglerApply.preview(profile).fields?.filter(field=>unattempted(field)&&(knownField(field)||knownChoice(field)))||[];
          if(!pending.length)break;
          if(followup===3)return {state:'needs_input',message:'Known fields keep appearing or remain unconfirmed after bounded rechecks. Review them before restarting.',missing:pending.map(field=>field.label),steps,filled,rows_added:rowsAdded,events};
          readiness.disconnect();readiness=null;
          const previousFilled=filled,failure=await fillKnown();if(failure)return failure;
          if(filled===previousFilled){
            readiness=await settle(url);
            if(readiness.message)return {state:'paused',message:readiness.message,missing:inspect().missing||[],steps,filled,rows_added:rowsAdded,events};
            break;
          }
        }
        const status=inspect();events.push({state:status.state,step:steps+1,filled,rows_added:rowsAdded});
        if(request.prepare_only===true)return {state:'prepared',message:'Known facts filled. No navigation attempted.',blocking_widget:status.open_widget===true,missing:status.missing||[],steps,filled,rows_added:rowsAdded,events};
        const gaps=(WranglerApply.recordCoverage?.(profile)||[]).filter(group=>group.missing_indices.length);
        if(gaps.length)return {state:'needs_input',message:'Confirmed history entries have no corresponding employer rows. Add those rows before continuing; no history was silently omitted.',missing:gaps.flatMap(group=>group.missing_indices.map(index=>group.kind+' entry '+index+' is not present on this step')),steps,filled,rows_added:rowsAdded,events};
        if(status.state!=='next_available')return {state:status.state,message:status.reason,missing:status.missing||[],final_labels:status.final_labels||[],steps,filled,rows_added:rowsAdded,events};
        if(request.allow_next===false)return {state:'paused',message:'Approved Next-click budget reached. Current facts filled; review before restarting.',steps,filled,rows_added:rowsAdded,events};
        if(steps>=limit)return {state:'paused',message:'Approved step limit reached. Review before starting another bounded run.',steps,filled,rows_added:rowsAdded,events};
        const shape=stage();
        if(seen.has(shape))return {state:'paused',message:'Repeated wizard step detected; no retry click.',steps,filled,rows_added:rowsAdded,events};
        seen.add(shape);
        if(request.checkpoint_id){
          const checkpoint=typeof request.checkpoint==='function'?request.checkpoint:globalThis.chrome?.runtime?.sendMessage?.bind(globalThis.chrome.runtime);
          if(!checkpoint)return {state:'paused',message:'Navigation checkpoint service is unavailable. No Next click.',steps,filled,rows_added:rowsAdded,events};
          const receipt=await checkpoint({type:'roleatlas-wizard-checkpoint',session_id:request.checkpoint_id,document_nonce:documentNonce,next_step:upcoming()[0],next_url:nativeNextUrl(status.button),filled,rows_added:rowsAdded});
          if(receipt?.accepted!==true)return {state:'paused',message:'Navigation checkpoint was not accepted. No Next click.',steps,filled,rows_added:rowsAdded,events};
        }
        const fresh=inspect();
        if(cancelled||location.href!==url||!readiness.current()||!status.button.isConnected||!visible(status.button)||fresh.state!=='next_available'||fresh.button!==status.button)return {state:'paused',message:'Step changed before navigation. Review manually.',missing:fresh.missing||[],steps,filled,rows_added:rowsAdded,events};
        status.button.click();steps++;readiness.disconnect();readiness=null;
        let changed=false;
        for(let wait=0;wait<50;wait++){
          await new Promise(resolve=>setTimeout(resolve,100));
          if(cancelled||location.href!==url)break;
          if(stage()!==shape){changed=true;break;}
        }
        if(!changed)return {state:'paused',message:'The next step did not appear, or navigation changed the URL. No repeated click.',steps,filled,rows_added:rowsAdded,events};
        if(request.single_step===true)return {state:'step_advanced',message:'Next step opened; refresh the saved profile before filling it.',steps,filled,rows_added:rowsAdded,events};
      }
    }finally{readiness?.disconnect?.();busy=false;}
  }
  function checklist(){
    const {button,...step}=inspect();
    const candidates=[...document.querySelectorAll('form,[role="form"]')].filter(form=>visible(form)&&form.querySelector('input:not([type="hidden"]),select,textarea'));
    const freshteam=document.querySelector('#applicant-form');
    const root=freshteam&&visible(freshteam)&&freshteam.querySelector('form')?freshteam:candidates.length===1?candidates[0]:null;
    if(!root||!step.missing)return {ready:false,fields:[],reason:step.reason};
    const fields=requiredChecklist(root,[...root.querySelectorAll('input,select,textarea')]);
    return {ready:fields.length>0&&!step.missing.length&&fields.every(field=>field.status==='present')&&!step.processing&&!step.open_widget,fields,reason:step.reason};
  }
  globalThis.RoleAtlasWizard={api_version:14,run,navigationContext,checklist,inspect:()=>{const {button,...status}=inspect();return status;},cancel:()=>{cancelled=true;globalThis.WranglerApply?.cancel();globalThis.RoleAtlasAnswerRuntime?.cancel();globalThis.RoleAtlasDocumentRun?.cancel();globalThis.RoleAtlasAttachment?.cancel();}};
})();
