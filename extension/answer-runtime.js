(() => {
  if(globalThis.RoleAtlasAnswerRuntime)return;
  let plan=null,busy=false,cancelled=false;
  const protectedText=/\b(password|captcha|otp|consent|agree|salary|compensation|ctc|gender|sex|race|ethnicity|religion|disability|veteran|birth|citizenship|visa|authori[sz]ation|passport|aadhaa?r|reference|referee|emergency|guardian|mother|father|spouse|manager|supervisor|criminal|conviction|sponsor\w*|work permit|right to work|attest|certif\w*|declar\w*|relocat\w*|signature|ssn|pan|tax|identity|disclos\w*)\b/i;
  function safe(){return location.protocol==='https:'&&document.visibilityState==='visible'&&!document.querySelector('input[type="password"]')&&!/verify (?:that )?you are (?:a )?human|unusual traffic|access denied|too many requests|complete (?:the |this )?(?:captcha|security check)/i.test((document.body?.innerText||'').slice(0,60000))&&![...document.querySelectorAll('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"]')].some(visible);}
  function visible(element){const rect=element.getBoundingClientRect();for(let parent=element;parent;parent=parent.parentElement){const style=getComputedStyle(parent);if(parent.hidden||parent.inert||parent.getAttribute('aria-hidden')==='true'||style.display==='none'||style.visibility==='hidden'||style.opacity==='0')return false;}return rect.width>1&&rect.height>1;}
  function metadata(element){
    const labelled=(element.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>document.getElementById(id)?.textContent||'').join(' ');
    const label=[...element.labels||[]].map(node=>{const clone=node.cloneNode(true);clone.querySelectorAll('input,textarea,select,button').forEach(control=>control.remove());return clone.textContent;}).join(' ').trim()||element.getAttribute('aria-label')||labelled||element.placeholder||'';
    const context=element.closest('fieldset')?.querySelector('legend')?.textContent||'';
    return {label:label.slice(0,500),context:context.slice(0,500),type:element.tagName==='TEXTAREA'?'textarea':'text',required:element.required||element.getAttribute('aria-required')==='true',options:[],max_length:element.maxLength>=0?Math.min(element.maxLength,2000):2000};
  }
  function fingerprint(element){return JSON.stringify([metadata(element),element.getAttribute('pattern'),element.getAttribute('minlength'),element.name,element.type,element.getAttribute('autocomplete')]);}
  function scan(){
    if(busy||globalThis.WranglerApply?.status().busy||!safe())return {status:'manual',message:'Return to a visible application after login/verification or the current fill finishes.',fields:[]};
    const fields=[];
    for(const element of [...document.querySelectorAll('textarea,input:not([type]),input[type="text"]')].slice(0,300)){
      if(!visible(element)||element.value||element.disabled||element.readOnly||element.closest('[aria-disabled="true"]'))continue;
      const info=metadata(element);
      if(!info.label||!info.max_length||protectedText.test(info.label+' '+info.context))continue;
      if(globalThis.ApplyRules?.matchField({...info,name:element.name||'',autocomplete:element.autocomplete||''}).key)continue;
      fields.push({element,id:crypto.randomUUID(),info,signature:fingerprint(element)});if(fields.length>=30)break;
    }
    plan={token:crypto.randomUUID(),url:location.href,created:Date.now(),fields};
    return {status:'scanned',token:plan.token,url:plan.url,fields:fields.map(field=>({id:field.id,...field.info}))};
  }
  async function fill(request){
    if(busy||!safe()||!plan||request?.token!==plan.token||request.approved!==true||request.draft?.url!==plan.url||plan.url!==location.href||Date.now()-plan.created>300000)return {status:'manual',filled:[],message:'Approval or page changed. Scan and review answers again.'};
    const current=plan;plan=null;busy=true;cancelled=false;const filled=[],skipped=[];
    const prevent=event=>{event.preventDefault();event.stopImmediatePropagation();};document.addEventListener('submit',prevent,true);
    try{
      for(const item of request.draft.answers||[]){
        if(item.state!=='approved'||item.review_required!==false)continue;
        const field=current.fields.find(field=>field.id===item.field.id);if(!field)continue;
        const element=field.element,value=item.answer;
        if(cancelled||!safe()||location.href!==current.url)break;
        if(!element.isConnected||!visible(element)||element.value||element.disabled||element.readOnly||fingerprint(element)!==field.signature||protectedText.test(field.info.label+' '+field.info.context)||typeof value!=='string'||!value.trim()||value.length>field.info.max_length){skipped.push(field.info.label);continue;}
        const probe=element.cloneNode();probe.removeAttribute('id');probe.value=value;
        if(!probe.checkValidity()){skipped.push(field.info.label);continue;}
        element.focus();Object.getOwnPropertyDescriptor(element.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype,'value').set.call(element,value);
        element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}));
        await new Promise(resolve=>setTimeout(resolve,60));
        if(element.isConnected&&element.value===value&&element.checkValidity())filled.push(field.info.label);else skipped.push(field.info.label);
      }
      return {status:'review_required',filled,skipped,message:'Approved text answers entered. Review the employer page. No Next, Apply or Submit was clicked.'};
    }finally{busy=false;document.removeEventListener('submit',prevent,true);}
  }
  globalThis.RoleAtlasAnswerRuntime={scan,fill,cancel:()=>{cancelled=true;}};
})();
