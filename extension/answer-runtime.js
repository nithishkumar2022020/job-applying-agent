(() => {
  if(globalThis.RoleAtlasAnswerRuntime?.api_version===8)return;
  globalThis.RoleAtlasAnswerRuntime?.cancel();
  let plan=null,busy=false,scanning=false,cancelled=false,sequence=0;
  const compensationText=/\b(salary|compensation|ctc|cost to company)\b/i;
  const authorizationText=/\b(sponsor\w*|work permit|right to work|authori[sz]ed to work|legally (?:eligible|able|permitted|authori[sz]ed) to work|work authori[sz]ation|able\s+to\s+legally\s+work)\b/i;
  const authorizationTerms=/\b(visa|authori[sz]ation|sponsor\w*|work permit|right to work)\b/gi;
  const protectedText=/\b(password|captcha|otp|consent|agree|gender|sex|race|ethnicity|religion|disability|veteran|birth|citizenship|visa|authori[sz]ation|passport|aadhaa?r|reference|referee|emergency|guardian|mother|father|spouse|manager|supervisor|criminal|conviction|sponsor\w*|work permit|right to work|attest|certif\w*|declar\w*|relocat\w*|signature|ssn|pan|tax|identity|disclos\w*|bank account|account number|routing number|swift code|ifsc|iban|credit card|debit card|upi)\b/i;
  const unrelatedFinancial=/\b(bank|account|routing|swift|ifsc|iban|credit|debit|upi|partner|household|family)\b/i;
  const radios=element=>globalThis.RoleAtlasControls?.radioGroup(element)||[];
  const empty=element=>element.getAttribute('role')==='combobox'?(globalThis.RoleAtlasControls?.comboboxEmpty(element)??false):element.type==='radio'?(radios(element).length>1&&!radios(element).some(node=>node.checked)):element.tagName==='SELECT'?(!element.selectedOptions[0]||!element.value||element.selectedOptions[0].disabled||/^(?:select|choose|please select)\b/i.test(element.selectedOptions[0].textContent.trim())):!element.value;
  function safe(){return location.protocol==='https:'&&document.visibilityState==='visible'&&!document.querySelector('input[type="password"]')&&!/verify (?:that )?you are (?:a )?human|unusual traffic|access denied|too many requests|complete (?:the |this )?(?:captcha|security check)/i.test((document.body?.innerText||'').slice(0,60000))&&![...document.querySelectorAll('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"]')].some(frame=>visible(frame)&&!globalThis.RoleAtlasControls?.passiveVerificationBadge?.(frame));}
  function visible(element){const rect=element.getBoundingClientRect();for(let parent=element;parent;parent=parent.parentElement){const style=getComputedStyle(parent);if(parent.hidden||parent.inert||parent.getAttribute('aria-hidden')==='true'||style.display==='none'||style.visibility==='hidden'||style.opacity==='0')return false;}return rect.width>1&&rect.height>1;}
  const unavailable=element=>element.disabled||element.readOnly||element.matches(':disabled')||Boolean(element.closest('[inert],[aria-disabled="true"]'));
  const radioLabel=element=>[...element.labels||[]].map(node=>node.textContent).join(' ').trim()||element.getAttribute('aria-label')||'';
  function policy(info,scope){
    const text=info.label+' '+info.context,financial=compensationText.test(text),authorization=authorizationText.test(text);
    if(financial&&authorization)return false;
    if(authorization)return scope.include_work_authorization===true&&['text','textarea','select','radio'].includes(info.type)&&!protectedText.test(text.replace(authorizationTerms,''));
    if(protectedText.test(text))return false;
    if(financial)return scope.include_compensation===true&&!unrelatedFinancial.test(text)&&info.type!=='radio';
    return !['select','number','radio'].includes(info.type);
  }
  function metadata(element){
    if(element.type==='radio'){
      const group=radios(element),label=globalThis.RoleAtlasControls?.groupLabel(element).trim()||'';
      return {label:label.slice(0,500),context:'',type:'radio',required:group.some(node=>node.required||node.getAttribute('aria-required')==='true'),options:group.map(radioLabel),max_length:2000};
    }
    const labelled=(element.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>document.getElementById(id)?.textContent||'').join(' ');
    const label=[...element.labels||[]].map(node=>{const clone=node.cloneNode(true);clone.querySelectorAll('input,textarea,select,button').forEach(control=>control.remove());return clone.textContent;}).join(' ').trim()||element.getAttribute('aria-label')||labelled||element.placeholder||'';
    const context=element.closest('fieldset')?.querySelector('legend')?.textContent||'';
    return {label:label.slice(0,500),context:context.slice(0,500),type:element.tagName==='TEXTAREA'?'textarea':element.tagName==='SELECT'?'select':element.type==='number'?'number':'text',required:element.required||element.getAttribute('aria-required')==='true',options:element.tagName==='SELECT'?[...element.options].filter(option=>!option.disabled&&!option.closest('optgroup')?.disabled&&option.value&&!/^(?:select|choose|please select)\b/i.test(option.textContent.trim())).map(option=>option.textContent.trim()):[],max_length:element.maxLength>=0?Math.min(element.maxLength,2000):2000};
  }
  function fingerprint(element,dynamicLinks=false){return JSON.stringify([metadata(element),element.getAttribute('pattern'),element.getAttribute('minlength'),element.id,element.name,element.type,element.form?.id,element.form?.action,element.form?.method,element.getAttribute('autocomplete'),...['role','aria-haspopup','aria-autocomplete','aria-controls','aria-owns','list','min','max','step'].map(name=>dynamicLinks&&['aria-controls','aria-owns'].includes(name)?null:element.getAttribute(name)),element.tagName==='SELECT'?[...element.options].map(option=>[option.value,option.textContent,option.disabled,option.closest('optgroup')?.disabled]):null,element.type==='radio'?radios(element).map(node=>[node.id,node.value,radioLabel(node),node.disabled,visible(node),node.checked,node.required,node.getAttribute('onclick')]):null]);}
  async function scan(request={}){
    if(busy||scanning||globalThis.WranglerApply?.status().busy||!safe())return {status:'manual',message:'Return to a visible application after login/verification or the current fill finishes.',fields:[]};
    const fields=[],issues=[],grouped=new Set(),expected=++sequence,url=location.href;scanning=true;cancelled=false;plan=null;
    const guard=()=>sequence===expected&&!cancelled&&!busy&&safe()&&location.href===url;
    try{
    for(const element of [...document.querySelectorAll('textarea,input:not([type]),input[type="text"],input[type="number"],input[type="radio"],select')].slice(0,300)){
      if(!guard())return {status:'manual',message:'Scan stopped or application changed. Scan and review again.',fields:[]};
      if(grouped.has(element))continue;
      const members=element.type==='radio'?radios(element):[];
      if(element.type==='radio'){
        members.forEach(node=>grouped.add(node));
        if(members.length<2||members.length>10||members.some(node=>!visible(node)||unavailable(node)||node.getAttribute('role')&&node.getAttribute('role')!=='radio'))continue;
      }
      if(!visible(element)||!empty(element)||unavailable(element)||element.multiple)continue;
      const widget=element.matches('input[role="combobox"]');
      if(!widget&&(element.getAttribute('role')&&element.getAttribute('role')!==(element.type==='radio'?'radio':'textbox')||['aria-haspopup','list','aria-autocomplete','aria-controls','aria-owns'].some(name=>element.hasAttribute(name)))||widget&&element.hasAttribute('list'))continue;
      const info=metadata(element);
      if(!info.label||!info.max_length||info.options.length>50||!policy(info,request))continue;
      if(globalThis.ApplyRules?.matchField({...info,name:element.name||'',autocomplete:element.autocomplete||''}).key)continue;
      let choice=null;
      if(widget){
        if(!compensationText.test(info.label+' '+info.context)&&!authorizationText.test(info.label+' '+info.context))continue;
        const preview=await globalThis.RoleAtlasReviewedChoice?.preview(element,{guard});
        if(!guard())return {status:'manual',message:'Scan stopped or application changed. Scan and review again.',fields:[]};
        if(preview?.status!=='preview'){issues.push({label:info.label,reason:preview?.message||'This dropdown requires manual completion.'});continue;}
        choice=preview.plan;info.type='select';info.options=preview.options;
      }
      fields.push({element,members,choice,id:crypto.randomUUID(),info,signature:fingerprint(element,Boolean(choice))});if(fields.length>=30)break;
    }
    if(!guard())return {status:'manual',message:'Scan stopped or application changed. Scan and review again.',fields:[]};
    plan={token:crypto.randomUUID(),url,created:Date.now(),fields,include_compensation:request.include_compensation===true,include_work_authorization:request.include_work_authorization===true};
    return {status:'scanned',token:plan.token,url:plan.url,expires_at:plan.created+300000,fields:fields.map(field=>({id:field.id,...field.info})),issues,...(!fields.length&&issues.length?{message:issues.map(item=>item.label+': '+item.reason).join('; ')}:{})};
    }finally{scanning=false;}
  }
  async function performFill(request,attachments){
    if(busy||!safe()||!plan||request?.token!==plan.token||request.approved!==true||request.draft?.url!==plan.url||plan.url!==location.href||Date.now()-plan.created>300000)return {status:'manual',filled:[],message:'Approval or page changed. Scan and review answers again.'};
    const current=plan;plan=null;busy=true;cancelled=false;const filled=[],skipped=[];
    const prevent=event=>{event.preventDefault();event.stopImmediatePropagation();};document.addEventListener('submit',prevent,true);
    try{
      for(const item of request.draft.answers||[]){
        if(item.state!=='approved'||item.review_required!==false)continue;
        const field=current.fields.find(field=>field.id===item.field.id);if(!field)continue;
        const element=field.element,value=item.answer;
        if(cancelled||attachments?.changed()||!safe()||location.href!==current.url)break;
        const sensitive=compensationText.test(field.info.label+' '+field.info.context)||authorizationText.test(field.info.label+' '+field.info.context);
        if(!element.isConnected||!visible(element)||!empty(element)||unavailable(element)||fingerprint(element,Boolean(field.choice))!==field.signature||!policy(field.info,current)||sensitive&&(item.requires_fresh_review!==true||!/^candidate_confirmed_/.test(item.approval_source||''))||typeof value!=='string'||!value.trim()||value.length>field.info.max_length){skipped.push(field.info.label);continue;}
        if(field.choice){
          const result=await globalThis.RoleAtlasReviewedChoice?.fill(field.choice,value,{approved:true,guard:()=>!cancelled&&!attachments?.changed()&&busy&&safe()&&location.href===current.url});
          if(result?.filled)filled.push(field.info.label);else skipped.push(field.info.label+': '+(result?.message||'Complete this dropdown manually.'));
          continue;
        }
        if(element.type==='radio'){
          const members=radios(element),matches=members.filter(node=>radioLabel(node)===value);
          if(members.length!==field.members.length||members.some((node,index)=>node!==field.members[index]||!node.isConnected||!visible(node)||unavailable(node))||matches.length!==1){skipped.push(field.info.label);continue;}
          const choice=matches[0];choice.focus();choice.click();
          await new Promise(resolve=>setTimeout(resolve,60));
          if(choice.isConnected&&choice.checked&&members.filter(node=>node.checked).length===1)filled.push(field.info.label);else skipped.push(field.info.label);
          continue;
        }
        let output=value;
        if(element.tagName==='SELECT'){
          const matches=[...element.options].filter(option=>!option.disabled&&!option.closest('optgroup')?.disabled&&option.value&&option.textContent.trim()===value);
          if(matches.length!==1){skipped.push(field.info.label);continue;}output=matches[0].value;
        }
        const probe=element.cloneNode(true);probe.removeAttribute('id');probe.value=output;
        if(!probe.checkValidity()){skipped.push(field.info.label);continue;}
        element.focus();Object.getOwnPropertyDescriptor(element.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:element.tagName==='SELECT'?HTMLSelectElement.prototype:HTMLInputElement.prototype,'value').set.call(element,output);
        element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}));
        await new Promise(resolve=>setTimeout(resolve,60));
        if(element.isConnected&&element.value===output&&element.checkValidity())filled.push(field.info.label);else skipped.push(field.info.label);
      }
      if(filled.length)await new Promise(resolve=>setTimeout(resolve,200));
      return {status:'review_required',filled,skipped,message:'Approved answers entered. Review the employer page. No Next, Apply or Submit was clicked.'};
    }finally{busy=false;document.removeEventListener('submit',prevent,true);}
  }
  async function fill(request){
    if(busy)return performFill(request);
    const attachments=globalThis.RoleAtlasControls?.watchAttachments?.();
    const result=await performFill(request,attachments);
    return attachments?.changed()?{...result,status:'manual',unexpected_attachment:true,message:'An attachment appeared or changed during answer filling. Review documents restored by the employer or another extension. Nothing was removed or submitted.'}:result;
  }
  globalThis.RoleAtlasAnswerRuntime={api_version:8,scan,fill,cancel:()=>{cancelled=true;sequence++;plan=null;}};
})();
