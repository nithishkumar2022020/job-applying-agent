(() => {
  if(globalThis.RoleAtlasSubmission?.api_version===3)return;
  globalThis.RoleAtlasSubmission?.cancel?.();
  let plan=null, observer=null, timer=null;
  const labels=new Set(['submit application','submit my application','send application']);
  const warning='Inspect every field, attachment and consent yourself before approving. Unchecked attestations are never changed. Custom widgets need manual review. Employers may autosave values before submission.';
  const handoff=message=>({status:'handoff',message});
  const secure=url=>{
    try{
      const parsed=new URL(url);
      return parsed.protocol==='https:'&&!parsed.username&&!parsed.password&&
        (!globalThis.ApplyRules||globalThis.ApplyRules.supported(url));
    }catch{return false;}
  };
  const visible=element=>{
    const rect=element.getBoundingClientRect();
    if(!element.getClientRects().length||rect.width<2||rect.height<2)return false;
    for(let parent=element;parent;parent=parent.parentElement){
      const style=getComputedStyle(parent);
      if(parent.hidden||parent.inert||parent.getAttribute('aria-hidden')==='true'||
        style.display==='none'||style.visibility!=='visible'||Number(style.opacity)===0)return false;
    }
    return true;
  };
  const enabled=element=>!element.disabled&&!element.matches(':disabled')&&
    !element.closest('[disabled],[aria-disabled="true"],[inert]')&&getComputedStyle(element).pointerEvents!=='none';
  const label=element=>element.tagName==='INPUT'?element.value:element.textContent.trim();
  const action=({button,form})=>button.hasAttribute('formaction')?button.formAction:form.action;
  const eligible=()=>[...document.querySelectorAll('button,input[type="submit"]')].filter(element=>
    element.type==='submit'&&element.form instanceof HTMLFormElement&&element.closest('form')===element.form&&
    labels.has(label(element).replace(/\s+/g,' ').trim().toLowerCase())&&visible(element)&&enabled(element));
  function blocked(){
    if(window.top!==window||!secure(location.href))return 'Only a parent-approved trusted HTTPS top-level page is supported.';
    if(document.visibilityState!=='visible')return 'Return to the visible application tab and preview again.';
    if(globalThis.WranglerApply){
      try{
        if(globalThis.WranglerApply.status?.().busy!==false)return 'Stop the fill runtime before submission.';
      }catch{return 'Fill runtime state is unavailable; review manually.';}
    }
    const text=(document.body?.innerText||'').toLowerCase();
    if(/verify (?:that )?you are (?:a )?human|unusual traffic|access denied|too many requests|rate.?limit|checking your browser|captcha|security (?:check|challenge)/.test(text)||
      document.querySelector('[name="g-recaptcha-response"],[name="h-captcha-response"],[name="cf-turnstile-response"],.g-recaptcha,.h-captcha,.cf-turnstile'))return 'CAPTCHA, challenge or rate limit detected. Review manually; no bypass or retry.';
    if([...document.querySelectorAll('input[type="password"]')].some(visible)||/\b(?:sign in|log in) (?:to|before) (?:continue|apply|submit)\b/.test(text))return 'Login required. Sign in yourself, then preview again.';
    if(document.querySelector('iframe,frame')||[...document.querySelectorAll('*')].some(element=>element.shadowRoot))return 'Frames and shadow DOM are unsupported; submit manually.';
    return null;
  }
  function inspect(){
    const issue=blocked();
    if(issue)return {issue};
    const buttons=eligible();
    if(buttons.length!==1)return {issue:'Exactly one visible enabled final application button inside an HTML form is required. Otherwise submit manually.'};
    const button=buttons[0], form=button.form, controls=[...form.elements];
    const target=action({button,form});
    if(!secure(form.action)||!secure(target)||new URL(form.action).origin!==location.origin||new URL(target).origin!==location.origin||
      form.method==='dialog'||button.formMethod==='dialog'||form.noValidate||button.formNoValidate||
      button.hasAttribute('aria-labelledby')||(button.hasAttribute('aria-label')&&button.getAttribute('aria-label')!==label(button)))return {issue:'Submission target, validation override or button label is unsupported; review manually.'};
    if(form.querySelector('[contenteditable]:not([contenteditable="false"]),[role="combobox"],[role="listbox"],[role="checkbox"],[role="radio"],[role="switch"],[role="slider"]')||
      [...form.querySelectorAll('*')].some(element=>element.localName.includes('-')))return {issue:'Custom widgets cannot be validated safely. Review and submit manually.'};
    if(controls.some(element=>element.willValidate&&!element.validity.valid))return {issue:'HTML form validation is incomplete. Correct fields yourself and preview again.'};
    return {button,form,controls};
  }
  function snapshot({form,button,controls}){
    const ancestors=[];
    for(let parent=form.parentElement;parent;parent=parent.parentElement)ancestors.push([...parent.attributes].map(attribute=>[attribute.name,attribute.value]));
    return JSON.stringify([form.outerHTML,form.action,form.method,button.outerHTML,button.formAction,button.formMethod,ancestors,
      controls.map(element=>[element.outerHTML,element.value,element.checked,element.disabled,
        element.options?[...element.options].map(option=>[option.value,option.selected,option.disabled]):null,
        element.files?[...element.files].map(file=>[file.name,file.size,file.type,file.lastModified,file.webkitRelativePath]):null])]);
  }
  function cancel(){
    plan=null;
    observer?.disconnect();observer=null;
    clearTimeout(timer);timer=null;
    document.removeEventListener('input',changed,true);
    document.removeEventListener('change',changed,true);
    return {status:'cancelled'};
  }
  function changed(event){
    if(plan&&(event.target.form===plan.form||plan.form.contains(event.target)))cancel();
  }
  function preview(){
    cancel();
    try{
      const current=inspect();
      if(current.issue)return handoff(current.issue);
      const token=crypto.randomUUID(), expires_at=Date.now()+60000;
      plan={...current,token,url:location.href,started:performance.now(),expires_at,
        snapshot:snapshot(current),nodes:[current.form,...current.form.querySelectorAll('*'),...current.controls],
        files:current.controls.filter(element=>element.files).map(element=>({element,files:[...element.files]}))};
      observer=new MutationObserver(cancel);
      observer.observe(document.documentElement,{subtree:true,attributes:true,childList:true,characterData:true});
      document.addEventListener('input',changed,true);
      document.addEventListener('change',changed,true);
      timer=setTimeout(cancel,60000);
      return {status:'preview',token,expires_at,expires_in_seconds:60,button_label:label(current.button),form_action:action(current),control_count:current.controls.length,message:warning};
    }catch{cancel();return handoff('Unable to inspect the form safely. Review and submit manually.');}
  }
  function submit(request){
    const current=plan, dirty=Boolean(observer?.takeRecords().length);
    cancel();
    if(request?.approved!==true||!current||request.token!==current.token||dirty||
      Date.now()>=current.expires_at||performance.now()-current.started>=60000||location.href!==current.url)return handoff('Explicit approval is missing or the preview changed/expired. Preview and inspect again.');
    try{
      const fresh=inspect();
      if(fresh.issue)return handoff(fresh.issue);
      const nodes=[fresh.form,...fresh.form.querySelectorAll('*'),...fresh.controls];
      if(fresh.button!==current.button||fresh.form!==current.form||nodes.length!==current.nodes.length||
        nodes.some((node,index)=>node!==current.nodes[index])||snapshot(fresh)!==current.snapshot||
        current.files.some(entry=>entry.element.files.length!==entry.files.length||[...entry.element.files].some((file,index)=>file!==entry.files[index])))return handoff('Form, values, attachment, consent or button changed. Preview and inspect again.');
    }catch{return handoff('Unable to recheck the form safely. Review and submit manually.');}
    try{HTMLElement.prototype.click.call(current.button);}
    catch{return {status:'submission_attempted_unconfirmed',message:'One approved click was attempted but raised an error. No confirmation is inferred. Check the employer site yourself; no retry.'};}
    return {status:'submission_attempted_unconfirmed',message:'One approved final-button click was attempted. No confirmation is inferred and nothing is marked submitted. Check the employer site yourself; no retry.'};
  }
  globalThis.RoleAtlasSubmission={api_version:3,preview,submit,cancel};
})();
