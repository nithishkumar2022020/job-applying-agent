(() => {
  if(globalThis.WranglerApply?.api_version===3)return;
  globalThis.WranglerApply?.cancel?.();
  let plan=null, cancelled=false, busy=false;
  const visible=element=>{
    const rect=element.getBoundingClientRect();
    if(!element.getClientRects().length||rect.width<2||rect.height<2)return false;
    for(let parent=element;parent;parent=parent.parentElement){
      const style=getComputedStyle(parent);
      if(parent.hidden||parent.getAttribute('aria-hidden')==='true'||style.visibility==='hidden'||style.display==='none'||style.opacity==='0')return false;
    }
    return true;
  };
  const unavailable=element=>element.disabled||element.readOnly||element.matches(':disabled')||Boolean(element.closest('[aria-disabled=true]'));
  function blocked(){
    if(!ApplyRules.supported(location.href))return 'Open a trusted HTTPS application form. Browser settings, local files and insecure pages are not supported.';
    if(document.visibilityState==='hidden')return 'Tab is not visible. Return to it and scan again.';
    const text=(document.body?.innerText||'').slice(0,60000).toLowerCase();
    if(/verify (?:that )?you are (?:a )?human|unusual traffic|access denied|too many requests|checking your browser|complete (?:the |this )?(?:captcha|security check)/.test(text))return 'Verification or rate-limit detected. Complete it yourself or wait; no bypass or retries are attempted.';
    if([...document.querySelectorAll('input[type=password]')].some(visible))return 'Login required. Sign in yourself, then scan again.';
    const challenge=[...document.querySelectorAll('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"]')].some(visible);
    const solved=[...document.querySelectorAll('[name="g-recaptcha-response"],[name="h-captcha-response"],[name="cf-turnstile-response"]')].some(element=>element.value);
    return challenge&&!solved?'Complete the CAPTCHA yourself. It is never solved or bypassed by this assistant.':null;
  }
  function labelText(label){
    const clone=label.cloneNode(true);
    clone.querySelectorAll('input,textarea,select,button,[role=listbox]').forEach(element=>element.remove());
    return clone.textContent.trim().slice(0,500);
  }
  function describe(element){
    const labelledBy=(element.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean).map(id=>document.getElementById(id)?.textContent||'').join(' ').trim();
    const label=[...(element.labels||[])].map(labelText).join(' ').trim();
    const group=element.closest('fieldset,[role=group]');
    const section=element.closest('section');
    const heading=section?.querySelector(':scope > h2,:scope > h3');
    let nearby='';
    for(let parent=element.parentElement,depth=0;parent&&parent.tagName!=='FORM'&&depth<5;parent=parent.parentElement,depth++){
      const title=parent.querySelector(':scope > legend,:scope > h2,:scope > h3,:scope > h4,:scope > [role=heading]');
      if(title){nearby=title.textContent;break;}
    }
    const context=[group?.querySelector('legend')?.textContent,group?.getAttribute('aria-label'),heading?.textContent,nearby].filter(Boolean).join(' ').slice(0,500);
    return {label,ariaLabel:element.getAttribute('aria-label')||'',labelledBy,placeholder:element.getAttribute('placeholder')||'',
      name:element.name||'',id:element.id||'',autocomplete:element.autocomplete||'',context,type:element.type||'',role:element.getAttribute('role')||'',
      constraints:['min','max','step','maxlength','pattern','required'].map(key=>element.getAttribute(key))};
  }
  const title=descriptor=>descriptor.label||descriptor.ariaLabel||descriptor.labelledBy||descriptor.placeholder||descriptor.name||descriptor.id||'Unlabelled field';
  const options=element=>[...element.options].map(option=>({value:option.value,text:option.textContent.trim(),disabled:option.disabled||Boolean(option.closest('optgroup')?.disabled)}));
  function empty(element){
    if(element.tagName==='SELECT'){
      const option=element.selectedOptions[0];
      return !option||option.disabled||element.value===''||/^(select|choose|please select)\b/.test(ApplyRules.normalize(option.textContent));
    }
    return !element.value;
  }
  function adapter(element){
    if(element.tagName==='SELECT'&&!element.multiple)return 'select';
    if(element.tagName==='TEXTAREA')return 'textarea';
    if(element.tagName==='INPUT'&&['text','email','tel','url','number','search'].includes(element.type)){
      const role=element.getAttribute('role');
      return role==='combobox'?'combobox':!role||role==='textbox'?'input':null;
    }
    return null;
  }
  function prepare(field,key,profile,match){
    const element=field.element, value=profile.fields[key];
    if(value===undefined)return {reason:'No verified profile value for '+ApplyRules.names[key]};
    if(!field.adapter)return {reason:'Upload, checkbox/radio, multiple selection or unsupported custom control; complete manually'};
    if(key==='notice_days'&&/months|weeks/.test(ApplyRules.normalize(field.label))&&Number(value)!==0)return {reason:'Notice-period units differ; do not guess a month/day conversion'};
    if(key==='notice_days'&&Number(value)!==0&&field.adapter!=='select'&&!/days?/.test(ApplyRules.normalize(field.label+' '+field.descriptor.name)))return {reason:'Notice-period units are unstated; choose the employer answer manually'};
    let output=value, transformation='';
    if(key==='phone'&&element.maxLength>0&&value.length>element.maxLength&&profile.fields.national_phone&&profile.fields.national_phone.length<=element.maxLength){
      output=profile.fields.national_phone;transformation='Used verified national phone digits to fit the field; check the country-code selector';
    }
    if(field.adapter==='select'){
      const option=ApplyRules.optionMatch(key,value,options(element));
      if(!option)return {reason:'No unique dropdown option matches your known value'};
      return {key,value:output,optionValue:option.value,optionText:option.text,confidence:match.confidence,reason:match.reason,review_required:match.confidence<.9};
    }
    if(element.maxLength>=0&&output.length>element.maxLength)return {reason:'Known value exceeds field length; complete manually'};
    if(field.adapter!=='combobox'){
      const probe=document.createElement(field.adapter==='textarea'?'textarea':'input');
      if(field.adapter==='input')probe.type=element.type;
      for(const attribute of ['min','max','step','pattern','maxlength'])if(element.hasAttribute(attribute))probe.setAttribute(attribute,element.getAttribute(attribute));
      probe.value=output;
      if(!probe.checkValidity())return {reason:'Known value does not satisfy field format/range/step; never round experience'};
    }
    return {key,value:output,confidence:match.confidence,reason:match.reason+(transformation?' · '+transformation:''),review_required:match.confidence<.9||Boolean(transformation)||field.adapter==='combobox'};
  }
  function signature(field){
    return JSON.stringify([describe(field.element),field.adapter==='select'?options(field.element):null]);
  }
  function fresh(field){
    const element=field.element;
    return element.isConnected&&visible(element)&&!unavailable(element)&&signature(field)===field.signature;
  }
  function serialize(){
    return {status:'preview',token:plan.token,url:plan.url,title:document.title,
      fields:plan.fields.filter(field=>field.key).map(({element,signature,descriptor,...field})=>field),
      manual:plan.fields.filter(field=>!field.key).map(({id,label,reason,canMap})=>({id,label,reason,canMap})),skipped:plan.skipped,
      message:'Matched labels, accessibility hints, field names and section context to your profile. Review mappings and dropdown choices; uncertain matches are unchecked. No page data is sent to an AI service. Employers may autosave entered values.'};
  }
  function preview(profile){
    if(busy)return {status:'handoff',message:'Filling is already in progress. Stop it before scanning again.',fields:[],manual:[]};
    plan=null;
    const issue=blocked();
    if(issue)return {status:'handoff',message:issue,fields:[],manual:[]};
    const validated=ApplyRules.validateProfile(profile), fields=[], skipped=[];
    for(const element of [...document.querySelectorAll('input,textarea,select')].slice(0,300)){
      if(!visible(element)||unavailable(element)||['hidden','submit','button','reset'].includes(element.type))continue;
      const descriptor=describe(element), label=title(descriptor);
      if(!['checkbox','radio','file'].includes(element.type)&&!empty(element)){skipped.push({label,reason:'Already filled; not changed'});continue;}
      const field={id:crypto.randomUUID(),label,element,descriptor,adapter:adapter(element)};
      const match=ApplyRules.matchField(descriptor);
      field.canMap=Boolean(field.adapter)&&!match.blocked;
      const proposal=match.key?prepare(field,match.key,validated,match):{reason:match.reason};
      Object.assign(field,proposal);
      field.signature=signature(field);
      fields.push(field);
    }
    if([...document.querySelectorAll('iframe')].some(visible))skipped.push({label:'Embedded frame',reason:'Only this top-level page is scanned; framed forms may need manual completion'});
    plan={token:crypto.randomUUID(),url:location.href,created:Date.now(),profile:validated,fields,skipped};
    return serialize();
  }
  function resolve(request){
    if(busy||!plan||request.token!==plan.token||Date.now()-plan.created>300000||plan.url!==location.href||blocked())return {status:'handoff',message:'Page or preview changed; scan again.',fields:[],manual:[]};
    for(const mapping of (request.mappings||[]).slice(0,300)){
      const field=plan.fields.find(item=>item.id===mapping.id);
      if(!field?.canMap||!ApplyRules.keys.includes(mapping.key)||!fresh(field)||!empty(field.element))continue;
      const proposal=prepare(field,mapping.key,plan.profile,{confidence:1,reason:'You selected '+ApplyRules.names[mapping.key]+' from your verified profile'});
      delete field.key;delete field.optionValue;delete field.optionText;
      Object.assign(field,proposal);
    }
    plan.token=crypto.randomUUID();plan.created=Date.now();
    return serialize();
  }
  function describeUnresolved(request){
    if(busy||!plan||request?.token!==plan.token||Date.now()-plan.created>300000||plan.url!==location.href||blocked())return {status:'handoff',fields:[]};
    const fields=plan.fields.filter(field=>field.canMap&&!field.key&&fresh(field)&&empty(field.element)).slice(0,30).map(field=>{
      const descriptor=field.descriptor;
      return {id:field.id,label:title(descriptor).slice(0,500),context:descriptor.context.slice(0,500),name:descriptor.name.slice(0,240),
        autocomplete:descriptor.autocomplete.slice(0,100),type:descriptor.type.slice(0,30),placeholder:descriptor.placeholder.slice(0,500)};
    });
    return {status:'unresolved',fields};
  }
  async function fill(request){
    if(busy||!plan||request.token!==plan.token||request.approved!==true||Date.now()-plan.created>300000||location.href!==plan.url)return {status:'handoff',message:'Preview expired, page changed or approval missing. Scan again.',filled:[]};
    const current=plan;plan=null;
    const selected=current.fields.filter(field=>field.key&&request.ids?.includes(field.id));
    if(!selected.length)return {status:'handoff',message:'No approved fields remain.',filled:[]};
    cancelled=false;busy=true;
    const filled=[],skipped=[],started=Date.now();
    const preventSubmit=event=>{event.preventDefault();event.stopImmediatePropagation();};
    document.addEventListener('submit',preventSubmit,true);
    const interrupted=()=>cancelled||blocked()||location.href!==current.url||Date.now()-started>90000;
    try{
      for(const field of selected){
        if(interrupted())return {status:'handoff',message:'Stopped, page/verification changed or time limit reached. Review partial values.',filled,skipped};
        const element=field.element;
        if(!fresh(field)||!empty(element)){skipped.push(field.label+': changed or already filled');continue;}
        element.focus();
        if(field.adapter==='select'){
          Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(element,field.optionValue);
          element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}));
          if(element.value===field.optionValue&&element.checkValidity())filled.push(field.label);else skipped.push(field.label+': selection needs review');
          continue;
        }
        const prototype=field.adapter==='textarea'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
        const setter=Object.getOwnPropertyDescriptor(prototype,'value').set;
        let prefix='';
        for(const character of element.type==='number'?[field.value]:Array.from(field.value)){
          if(interrupted()||!fresh(field)||element.value!==prefix)return {status:'handoff',message:'Field or page changed; stopped safely. Check partially entered values.',filled,skipped};
          prefix+=character;setter.call(element,prefix);element.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:character}));
          await new Promise(done=>setTimeout(done,35));
        }
        element.dispatchEvent(new Event('change',{bubbles:true}));
        if(field.adapter==='combobox'){
          let choice=null;
          for(let attempt=0;attempt<20&&!interrupted();attempt++){
            const target=element.getAttribute('aria-controls')||element.getAttribute('aria-owns');
            const box=target?document.getElementById(target):null;
            const available=box?.getAttribute('role')==='listbox'?[...box.querySelectorAll('[role=option]')].filter(visible):[];
            const optionsList=available.map((option,index)=>({value:String(index),text:option.textContent.trim(),disabled:option.getAttribute('aria-disabled')==='true'}));
            const match=ApplyRules.optionMatch(field.key,field.value,optionsList);
            if(match){choice=available[Number(match.value)];break;}
            await new Promise(done=>setTimeout(done,100));
          }
          if(interrupted())return {status:'handoff',message:'Stopped while resolving dropdown. Review partial values.',filled,skipped};
          if(choice&&!choice.closest('a[href],button[type=submit],input[type=submit]')&&fresh(field)){
            choice.click();await new Promise(done=>setTimeout(done,100));
            if(choice.getAttribute('aria-selected')==='true')filled.push(field.label);else skipped.push(field.label+': option chosen; verify the displayed selection');
          }else skipped.push(field.label+': no unique linked dropdown option; choose manually');
        }else if(element.value===field.value&&element.checkValidity())filled.push(field.label);
        else skipped.push(field.label+': validation needs manual review');
      }
      return {status:'review_required',filled,skipped,message:'Approved profile values entered. Review every field and rescan if new dependent fields appeared. Upload documents and submit manually; no Apply, Next or Submit control was clicked.'};
    }finally{busy=false;document.removeEventListener('submit',preventSubmit,true);}
  }
  globalThis.WranglerApply={api_version:3,preview,resolve,describeUnresolved,fill,status:()=>({busy}),cancel:()=>{cancelled=true;return {status:'stopping'};}};
})();
