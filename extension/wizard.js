(() => {
  if(globalThis.RoleAtlasWizard)return;
  let busy=false,cancelled=false;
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
  function stage(){
    return JSON.stringify([...document.querySelectorAll('[aria-current="step"],h1,h2,h3,legend,input:not([type="hidden"]),select,textarea')].filter(visible).slice(0,200).map(element=>[element.tagName,element.id,element.name,element.type,element.matches('h1,h2,h3,legend,[aria-current="step"]')?element.textContent.slice(0,200):'']));
  }
  function inspect(){
    if(location.protocol!=='https:'||document.visibilityState!=='visible')return {state:'manual',reason:'Return to a visible HTTPS application.'};
    if([...document.querySelectorAll('input[type="password"]')].some(visible)||/verify (?:that )?you are (?:a )?human|access denied|too many requests|checking your browser|complete (?:the |this )?(?:captcha|security check)/i.test((document.body?.innerText||'').slice(0,60000)))return {state:'manual',reason:'Login/verification/access restriction needs your action; no bypass.'};
    if([...document.querySelectorAll('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"]')].some(visible))return {state:'manual',reason:'CAPTCHA needs manual handling.'};
    const controls=[...document.querySelectorAll('button,input[type="submit"],input[type="button"]')].filter(element=>visible(element)&&!element.disabled&&element.getAttribute('aria-disabled')!=='true');
    const finals=controls.filter(element=>finalLabel.test(label(element)));
    const next=controls.filter(element=>nextLabel.test(label(element))&&!finalLabel.test(label(element)));
    const container=next.length===1?(next[0].form||next[0].closest('[role="form"],[data-automation-id="applyFlow"],[data-automation-id="applyFlowPage"]')):null;
    const root=container||document;
    const nativeControls=container?.tagName==='FORM'?[...container.elements].filter(element=>element.matches('input,select,textarea')):[...root.querySelectorAll('input,select,textarea')];
    const missing=nativeControls.filter(element=>!element.disabled&&element.willValidate&&!element.validity.valid).map(element=>[...element.labels||[]].map(node=>node.textContent).join(' ').trim()||element.getAttribute('aria-label')||element.name||'Unlabelled required/invalid control');
    const custom=[...root.querySelectorAll('[aria-required="true"]')].filter(element=>visible(element)&&!element.matches('input,select,textarea')&&!element.getAttribute('aria-valuetext')&&(!element.value||element.getAttribute('aria-invalid')==='true'));
    if(!next.length)return {state:finals.length?'final_review':'manual',reason:finals.length?'Final application control found. Submission is left to you.':'No unambiguous supported Next step was found.',missing:[...missing,...custom.map(label)],final_labels:finals.map(label)};
    if(finals.length)return {state:'final_review',reason:'A final application control is already present; review and navigate manually.',missing,final_labels:finals.map(label)};
    if(next.length!==1||!container)return {state:'manual',reason:'Step container or Next control is ambiguous; navigate manually.',missing};
    if(!upcoming().length)return {state:'manual',reason:'No explicit upcoming wizard step proves that Continue is not final submission.',missing};
    if(missing.length||custom.length)return {state:'needs_input',reason:'Required answers, files, consent or unsupported widgets need your action.',missing:[...missing,...custom.map(label)]};
    if(container.tagName==='FORM'){
      try{if(new URL(next[0].getAttribute('formaction')||container.action||location.href,location.href).origin!==location.origin)return {state:'manual',reason:'Cross-origin step action requires manual navigation.'};}catch{return {state:'manual',reason:'Unrecognised form action.'};}
    }
    return {state:'next_available',button:next[0],reason:'Current native controls are valid and an explicit upcoming step exists.',missing:[]};
  }
  async function run(request){
    if(busy||request?.approved!==true)return {state:'manual',message:'Explicit step-assistance approval is required.',steps:0,filled:0};
    if(!globalThis.WranglerApply)return {state:'manual',message:'Load the local fill adapter first.',steps:0,filled:0};
    const profile=ApplyRules.validateProfile(request.profile),url=location.href,limit=Math.floor(Math.max(1,Math.min(8,Number(request.max_steps)||5)));
    let filled=0,steps=0;const events=[];busy=true;cancelled=false;const seen=new Set();
    try{
      for(let iteration=0;iteration<=limit;iteration++){
        if(cancelled||location.href!==url)return {state:'paused',message:'Stopped or application URL changed. Review the current page before resuming.',steps,filled,events};
        const before=inspect();
        if(before.state==='manual'&&!before.missing)return {state:'manual',message:before.reason,steps,filled,events};
        const scan=WranglerApply.preview(profile);
        if(!scan.token)return {state:'manual',message:scan.message,steps,filled,events};
        const ids=scan.fields.filter(field=>!field.review_required&&field.confidence>=.9&&['input','textarea','select'].includes(field.adapter)).map(field=>field.id);
        if(ids.length){
          const result=await WranglerApply.fill({token:scan.token,ids,approved:true,known_first:true,manual_trigger:true});filled+=result.filled?.length||0;
          if(result.status==='handoff')return {state:'paused',message:result.message,steps,filled,events};
        }
        const status=inspect();events.push({state:status.state,step:steps+1,filled});
        const gaps=(WranglerApply.recordCoverage?.(profile)||[]).filter(group=>group.missing_indices.length);
        if(gaps.length)return {state:'needs_input',message:'Confirmed history entries have no corresponding employer rows. Add those rows before continuing; no history was silently omitted.',missing:gaps.flatMap(group=>group.missing_indices.map(index=>group.kind+' entry '+index+' is not present on this step')),steps,filled,events};
        if(status.state!=='next_available')return {state:status.state,message:status.reason,missing:status.missing||[],final_labels:status.final_labels||[],steps,filled,events};
        if(steps>=limit)return {state:'paused',message:'Approved step limit reached. Review before starting another bounded run.',steps,filled,events};
        const shape=stage();
        if(seen.has(shape))return {state:'paused',message:'Repeated wizard step detected; no retry click.',steps,filled,events};
        seen.add(shape);
        const fresh=inspect();
        if(cancelled||location.href!==url||!status.button.isConnected||!visible(status.button)||fresh.state!=='next_available'||fresh.button!==status.button)return {state:'paused',message:'Step changed before navigation. Review manually.',steps,filled,events};
        status.button.click();steps++;
        let changed=false;
        for(let wait=0;wait<50;wait++){
          await new Promise(resolve=>setTimeout(resolve,100));
          if(cancelled||location.href!==url)break;
          if(stage()!==shape){changed=true;break;}
        }
        if(!changed)return {state:'paused',message:'The next step did not appear, or navigation changed the URL. No repeated click.',steps,filled,events};
        if(request.single_step===true)return {state:'step_advanced',message:'Next step opened; refresh the saved profile before filling it.',steps,filled,events};
      }
    }finally{busy=false;}
  }
  globalThis.RoleAtlasWizard={run,inspect:()=>{const {button,...status}=inspect();return status;},cancel:()=>{cancelled=true;globalThis.WranglerApply?.cancel();}};
})();
