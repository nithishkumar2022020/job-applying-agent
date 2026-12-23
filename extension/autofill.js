(() => {
  if(globalThis.WranglerApply?.api_version===20)return;
  globalThis.WranglerApply?.cancel?.();
  let plan=null, cancelled=false, busy=false;
  const visible=element=>{
    const rect=element.getBoundingClientRect();
    if(!element.getClientRects().length||rect.width<2||rect.height<2)return false;
    for(let parent=element;parent;parent=parent.parentElement){
      const style=getComputedStyle(parent);
      if(parent.hidden||parent.inert||parent.getAttribute('aria-hidden')==='true'||style.visibility==='hidden'||style.display==='none'||style.opacity==='0')return false;
    }
    return true;
  };
  const unavailable=element=>element.disabled||element.readOnly||element.matches(':disabled')||Boolean(element.closest('[aria-disabled=true]'));
  const safeOption=element=>!element.closest('a[href],input[type="submit"],input[type="image"],input[type="reset"]')&&(!element.closest('button')||element.closest('button').type==='button')&&!element.querySelector('a[href],button,input[type="submit"],input[type="image"],input[type="reset"]');
  function blocked(){
    if(!ApplyRules.supported(location.href))return 'Open a trusted HTTPS application form. Browser settings, local files and insecure pages are not supported.';
    if(document.visibilityState==='hidden')return 'Tab is not visible. Return to it and scan again.';
    const text=(document.body?.innerText||'').slice(0,60000).toLowerCase();
    if(/verify (?:that )?you are (?:a )?human|unusual traffic|access denied|too many requests|checking your browser|complete (?:the |this )?(?:captcha|security check)/.test(text))return 'Verification or rate-limit detected. Complete it yourself or wait; no bypass or retries are attempted.';
    if([...document.querySelectorAll('input[type=password]')].some(visible))return 'Login required. Sign in yourself, then scan again.';
    const challenge=[...document.querySelectorAll('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"]')].some(frame=>visible(frame)&&!globalThis.RoleAtlasControls?.passiveVerificationBadge?.(frame));
    const solved=[...document.querySelectorAll('[name="g-recaptcha-response"],[name="h-captcha-response"],[name="cf-turnstile-response"]')].some(element=>element.value);
    return challenge&&!solved?'Complete the CAPTCHA yourself. It is never solved or bypassed by this assistant.':null;
  }
  function labelText(label){
    const clone=label.cloneNode(true);
    clone.querySelectorAll('input,textarea,select,button,[role=listbox],[class*="__single-value"],[class$="-singleValue"]').forEach(element=>element.remove());
    return clone.textContent.trim().slice(0,500);
  }
  function describe(element){
    const labelledBy=(element.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean).map(id=>document.getElementById(id)?.textContent||'').join(' ').trim();
    let label=[...(element.labels||[])].map(labelText).join(' ').trim();
    if(!label&&!labelledBy&&!element.hasAttribute('aria-label')&&element.matches('form .form-group > input[type="text"]')){
      const key=element.id.match(/^applicant_lead_attributes\[(first_name|last_name|email|mobile)\]$/)?.[1];
      const wrapper=element.parentElement, labels=wrapper.querySelectorAll(':scope > label');
      if(key&&element.name==='applicant[lead_attributes['+key+']]'&&labels.length===1&&!labels[0].hasAttribute('for')&&visible(labels[0])&&wrapper.querySelectorAll('input,textarea,select').length===1){
        const caption=labelText(labels[0]);
        if(ApplyRules.matchField({label:caption}).key===(key==='mobile'?'phone':key))label=caption;
      }
    }
    const group=element.closest('fieldset,[role=group]');
    const section=element.closest('section');
    const heading=section?.querySelector(':scope > h2,:scope > h3');
    let nearby='';
    for(let parent=element.parentElement,depth=0;parent&&parent.tagName!=='FORM'&&depth<5;parent=parent.parentElement,depth++){
      const title=parent.querySelector(':scope > legend,:scope > h2,:scope > h3,:scope > h4,:scope > [role=heading]');
      if(title){nearby=title.textContent;break;}
    }
    let context=[group?.querySelector('legend')?.textContent,group?.getAttribute('aria-label'),heading?.textContent,nearby].filter(Boolean).join(' ').slice(0,500);
    let form=element.closest('form,[role="form"]');
    if(!form){
      const panel=element.closest('[role="tabpanel"]'),linked=panel?.getAttribute('aria-labelledby');
      const tabs=panel?.id&&linked?[...document.querySelectorAll('[role="tab"]')].filter(tab=>tab.id===linked&&tab.getAttribute('aria-controls')===panel.id&&tab.getAttribute('aria-selected')==='true'&&ApplyRules.normalize(tab.textContent)==='application'):[];
      if(tabs.length===1&&[...document.querySelectorAll('[id]')].filter(node=>node.id===panel.id||node.id===linked).length===2)form=panel;
    }
    if(!context&&ApplyRules.normalize(label||element.getAttribute('aria-label')||labelledBy)==='name'&&form&&!element.closest('fieldset,[role="group"],[data-automation-id^="workExperience"],[data-automation-id^="education"]')){
      const controls=[...form.querySelectorAll('input,textarea,select')].filter(node=>visible(node)&&!unavailable(node));
      const meanings=controls.map(node=>({node,label:[...node.labels||[]].map(labelText).join(' ').trim()||node.getAttribute('aria-label')||''}));
      const names=meanings.filter(item=>ApplyRules.normalize(item.label)==='name');
      if(names.length===1&&names[0].node===element&&form.querySelector('input[type="file"]')&&['email','phone'].every(key=>meanings.some(item=>ApplyRules.matchField({label:item.label,type:item.node.type}).key===key)))context='Candidate application contact details';
    }
    return {label,ariaLabel:element.getAttribute('aria-label')||'',labelledBy,placeholder:element.getAttribute('placeholder')||'',
      name:element.name||'',id:element.id||'',autocomplete:element.autocomplete||'',context,type:element.type||'',role:element.getAttribute('role')||'',
      constraints:['min','max','step','maxlength','pattern','required'].map(key=>element.getAttribute(key))};
  }
  const title=descriptor=>descriptor.label||descriptor.ariaLabel||descriptor.labelledBy||descriptor.placeholder||descriptor.name||descriptor.id||'Unlabelled field';
  const options=element=>[...element.options].map(option=>({value:option.value,text:option.textContent.trim(),disabled:option.disabled||Boolean(option.closest('optgroup')?.disabled)}));
  const optionChoice=(field,choices)=>ApplyRules.optionMatch(field.key,field.value,choices,{phone_country_code:field.choice_phone_country_code,state:field.choice_state,country:field.choice_country});
  function empty(element){
    if(element.getAttribute('role')==='combobox')return globalThis.RoleAtlasControls?.comboboxEmpty(element)??!element.value;
    if(element.type==='radio')return Boolean(globalThis.RoleAtlasControls?.radioGroup(element).length)&&!RoleAtlasControls.radioGroup(element).some(node=>node.checked);
    if(element.matches('button,[role="combobox"]')&&element.tagName!=='INPUT')return Boolean(globalThis.RoleAtlasControls?.dropdownEmpty(element));
    if(element.tagName==='SELECT'){
      const option=element.selectedOptions[0];
      return !option||option.disabled||element.value===''||/^(select|choose|please select)\b/.test(ApplyRules.normalize(option.textContent));
    }
    return !element.value;
  }
  function adapter(element){
    if(element.type==='radio'&&globalThis.RoleAtlasControls?.radioGroup(element).length)return 'radio';
    if(element.tagName==='BUTTON'&&element.type==='button'&&element.getAttribute('aria-haspopup')==='listbox'&&(element.getAttribute('aria-controls')||element.getAttribute('aria-owns')||element.parentElement?.matches('[data-automation-id^="formField-"]')))return 'dropdown';
    if(element.tagName==='SELECT'&&!element.multiple)return 'select';
    if(element.tagName==='TEXTAREA')return 'textarea';
    if(element.tagName==='INPUT'&&['text','email','tel','url','number','search','date','month'].includes(element.type)){
      const role=element.getAttribute('role');
      return role==='combobox'?(element.getAttribute('aria-multiselectable')==='true'||globalThis.RoleAtlasControls?.linkedList(element)?.getAttribute('aria-multiselectable')==='true'?null:'combobox'):!role||role==='textbox'?'input':null;
    }
    return null;
  }
  function historyScope(element){
    for(let root=element.parentElement;root&&root!==document.body;root=root.parentElement){
      const attribute=root.getAttribute('data-automation-id')||'';
      const heading=root.querySelector(':scope>legend,:scope>h2,:scope>h3,:scope>h4,:scope>[data-automation-id="sectionTitle"]')?.textContent.trim()||root.getAttribute('aria-label')||'';
      const match=attribute.match(/^(workExperience|education)[-_](\d+)$/i)||heading.match(/^(work experience|employment|education)(?: history)?\s*(\d+)$/i);
      if(match)return {root,kind:/education/i.test(match[1])?'education':'employment',index:Number(match[2])};
    }
    return null;
  }
  function historyGroups(){
    const groups=new Map();
    for(const element of [...document.querySelectorAll('input,textarea,select,button[aria-haspopup="listbox"]')].slice(0,300)){
      const scope=historyScope(element);if(scope)groups.set(scope.root,scope);
    }
    return [...groups.values()];
  }
  function recordCoverage(profile){
    const groups=historyGroups().filter(group=>visible(group.root)),result=[];
    for(const kind of ['employment','education']){
      const present=groups.filter(group=>group.kind===kind).map(group=>group.index);
      const addVisible=[...document.querySelectorAll('button')].some(button=>visible(button)&&new RegExp(kind==='employment'?'^add (?:work )?experience$':'^add education$','i').test(button.textContent.trim()));
      if(!present.length&&!addVisible)continue;
      const expected=(profile.records?.[kind]||[]).map((record,index)=>record.confirmed?index+1:null).filter(index=>index!==null);
      const missing=expected.filter(index=>!present.includes(index));
      result.push({kind,rendered_indices:present,missing_indices:missing});
    }
    return result;
  }
  function historyIdentityMismatch(scope,record,ignore=null){
    const aliases=scope.kind==='employment'?{company:['company','company name','employer','employer name'],title:['job title','position','position title','role']}:{institution:['school','school name','university','institution','college','school or university'],degree:['degree','degree received','qualification'],field_of_study:['field of study','major','discipline','specialization']};
    for(const control of scope.root.querySelectorAll('input,select,textarea,button[aria-haspopup="listbox"]')){
      const value=globalThis.RoleAtlasControls?.selectedDisplay(control)||(control.tagName==='BUTTON'?(RoleAtlasControls.dropdownEmpty(control)?'':control.textContent.trim()):control.value);
      if(control===ignore||!value||!visible(control)||control.disabled)continue;
      const label=ApplyRules.normalize(title(describe(control))),key=Object.keys(aliases).find(name=>aliases[name].includes(label));
      if(!key||!record[key])continue;
      if(control.tagName==='SELECT'){
        const chosen=ApplyRules.optionMatch(key,record[key],options(control));
        if(!empty(control)&&(!chosen||chosen.value!==control.value))return true;
      }else if(!ApplyRules.optionMatch(['degree','institution','field_of_study'].includes(key)?key:'record_value',record[key],[{value:'current',text:value}]))return true;
    }
    return false;
  }
  function historyProposal(field,scope,profile,groups){
    const entries=profile.records?.[scope.kind]||[],record=entries[scope.index-1];
    if(scope.index<1||groups.filter(group=>group.kind===scope.kind&&group.index===scope.index).length!==1)return {reason:'History section numbering is ambiguous; choose the record manually'};
    if(!record?.confirmed)return {reason:'No confirmed '+scope.kind+' history entry '+scope.index+'; add/confirm it in your website Profile'};
    if(historyIdentityMismatch(scope,record))return {reason:'Existing history row identity differs from the saved record; no fields in this row were changed'};
    const label=ApplyRules.normalize(field.label),element=field.element;
    const aliases=scope.kind==='employment'?{company:['company','company name','employer','employer name'],title:['job title','position','position title','role'],location:['location','work location'],city:['city'],state:['state','province'],country:['country'],description:['description','job description','responsibilities'],employment_type:['employment type','work type']}:{institution:['school','school name','university','institution','college','school or university'],degree:['degree','degree received','qualification'],field_of_study:['field of study','major','discipline','specialization'],location:['location'],gpa:['gpa','cgpa','grade point average'],gpa_scale:['gpa scale','grading scale']};
    let property=Object.keys(aliases).find(key=>aliases[key].includes(label)),component=null;
    const hint=ApplyRules.normalize([label,element.name,element.id,element.getAttribute('aria-label'),element.closest('[data-automation-id="startDate"],[data-automation-id="endDate"]')?.getAttribute('data-automation-id')].join(' '));
    if(/\b(start|from|begin)\b/.test(hint))property='start_month';
    if(/\b(end|to|finish)\b/.test(hint))property='end_month';
    if(['start_month','end_month'].includes(property)){
      if(element.type==='date')return {reason:'History stores month precision, not an exact day; supply the date explicitly'};
      component=element.type==='month'?'whole':/\byear\b/.test(hint)?'year':/\bmonth\b/.test(hint)?'month':null;
      if(!component&&/^MM\/YYYY$/i.test(element.placeholder?.trim()||''))component='month_year_slash';
      if(!component&&/^YYYY-MM$/i.test(element.placeholder?.trim()||''))component='whole';
      if(!component)return {reason:'History date format is unconfirmed; month/year components need explicit labels'};
    }
    if(!property&&/^(gpa|cgpa)\b/.test(label))property='gpa';
    let value=record[property];
    if(value===undefined||value==='')return {reason:'No confirmed value for '+field.label+' in history entry '+scope.index};
    if(component==='month')value=value.split('-')[1];
    if(component==='year')value=value.split('-')[0];
    if(component==='month_year_slash')value=value.slice(5)+'/'+value.slice(0,4);
    if(property==='employment_type')value={full_time:'Full-time',internship:'Internship',part_time:'Part-time',contract:'Contract'}[value];
    if(field.adapter==='select'&&component==='month'){
      const number=Number(value),name=['January','February','March','April','May','June','July','August','September','October','November','December'][number-1];
      const allowed=new Set([String(number),String(value),name?.toLowerCase(),name?.slice(0,3).toLowerCase()]);
      const choices=options(element).filter(option=>!option.disabled&&allowed.has(option.text.toLowerCase()));
      if(choices.length!==1)return {reason:'No unique month option for this history entry'};
      return {key:'record_value',value:String(value),optionValue:choices[0].value,optionText:choices[0].text,confidence:1,reason:'Confirmed '+scope.kind+' entry '+scope.index+' · '+record.id,review_required:false,source_record:{id:record.id,kind:scope.kind,index:scope.index},record_guard:record};
    }
    const key=['degree','institution','field_of_study','gpa','gpa_scale'].includes(property)?property:'record_value';
    const proposal=prepare(field,key,{fields:{[key]:String(value),...(record.gpa_scale?{gpa_scale:String(record.gpa_scale)}:{})}},{confidence:1,reason:'Confirmed '+scope.kind+' entry '+scope.index+' · '+record.id});
    if(proposal.key&&['input','textarea','select'].includes(field.adapter))proposal.review_required=false;
    return {...proposal,source_record:{id:record.id,kind:scope.kind,index:scope.index},record_guard:record};
  }
  function prepare(field,key,profile,match){
    if(profile.fields[key]===undefined&&match.alternatives)key=match.alternatives.find(candidate=>profile.fields[candidate]!==undefined)||key;
    const element=field.element, value=profile.fields[key];
    const choiceFacts=key==='country'&&/^\+\d{1,4}$/.test(profile.fields.phone_country_code||'')?{choice_phone_country_code:profile.fields.phone_country_code}:key==='city'&&profile.fields.state&&profile.fields.country?{choice_state:profile.fields.state,choice_country:profile.fields.country}:{};
    if(value===undefined)return {reason:'No verified profile value for '+ApplyRules.names[key]};
    if(!field.adapter)return {reason:'Upload, checkbox, ambiguous radio group, multiple selection or unsupported custom control; complete manually'};
    if(key==='gpa'){
      const explicit=field.label.match(/(?:out of|\/)\s*(\d+(?:\.\d+)?)/i);
      const scale=explicit?Number(explicit[1]):element.type==='number'&&element.max?Number(element.max):null;
      if(!profile.fields.gpa_scale||scale===null||scale!==Number(profile.fields.gpa_scale)||Number(value)>scale)return {reason:'GPA grading scale is missing or differs; choose the employer answer manually'};
    }
    if(key==='available_start_date'&&!/available|availability|earliest.*start/i.test(field.label))return {reason:'Availability date is not a job-history or education date; complete this date manually'};
    if(key==='available_start_date'&&element.type!=='date'&&!/yyyy-mm-dd/i.test(element.getAttribute('placeholder')||''))return {reason:'Date format is unconfirmed; use a native date field or an explicit YYYY-MM-DD text field'};
    if(element.type==='date'&&key!=='available_start_date')return {reason:'Date fields require an explicitly saved matching date, not a year or another profile value'};
    if(key==='notice_days'&&/months|weeks/.test(ApplyRules.normalize(field.label))&&Number(value)!==0)return {reason:'Notice-period units differ; do not guess a month/day conversion'};
    if(key==='notice_days'&&Number(value)!==0&&field.adapter!=='select'&&!/days?/.test(ApplyRules.normalize(field.label+' '+field.descriptor.name)))return {reason:'Notice-period units are unstated; choose the employer answer manually'};
    let output=value, transformation='';
    if(key==='phone'&&element.maxLength>0&&value.length>element.maxLength&&profile.fields.national_phone&&profile.fields.national_phone.length<=element.maxLength){
      output=profile.fields.national_phone;transformation='Used verified national phone digits to fit the field; check the country-code selector';
    }
    if(field.adapter==='dropdown')return {...choiceFacts,key,value,confidence:match.confidence,reason:match.reason+' · Linked menu is opened only after your fill approval; an exact unique option is required',review_required:true};
    if(field.adapter==='select'||field.adapter==='radio'){
      const choices=field.adapter==='radio'?RoleAtlasControls.radioGroup(element).map((node,index)=>({value:String(index),text:[...node.labels||[]].map(labelText).join(' ').trim()||node.getAttribute('aria-label')||'',disabled:!visible(node)||unavailable(node)})):options(element);
      const option=ApplyRules.optionMatch(key,value,choices,profile.fields);
      if(!option)return {reason:'No unique dropdown option matches your known value'};
      return {...choiceFacts,key,value:output,optionValue:option.value,optionText:option.text,confidence:match.confidence,reason:match.reason,review_required:match.confidence<.9||field.adapter==='radio'};
    }
    if(element.maxLength>=0&&output.length>element.maxLength)return {reason:'Known value exceeds field length; complete manually'};
    if(field.adapter!=='combobox'){
      const probe=document.createElement(field.adapter==='textarea'?'textarea':'input');
      if(field.adapter==='input')probe.type=element.type;
      for(const attribute of ['min','max','step','pattern','maxlength'])if(element.hasAttribute(attribute))probe.setAttribute(attribute,element.getAttribute(attribute));
      probe.value=output;
      if(!probe.checkValidity())return {reason:'Known value does not satisfy field format/range/step; never round experience'};
    }
    return {...choiceFacts,key,value:output,confidence:match.confidence,reason:match.reason+(transformation?' · '+transformation:''),review_required:match.confidence<.9||Boolean(transformation)||field.adapter==='combobox'||['gpa','gpa_scale','languages','available_start_date','current_employer','current_job_title'].includes(key)};
  }
  function signature(field){
    const scope=historyScope(field.element);
    return JSON.stringify([describe(field.element),scope?[scope.kind,scope.index]:null,field.element.getAttribute('aria-controls'),field.element.getAttribute('aria-owns'),field.element.getAttribute('aria-haspopup'),field.adapter==='select'?options(field.element):null,field.adapter==='radio'?RoleAtlasControls.radioGroup(field.element).map(node=>[describe(node),node.outerHTML,node.checked]):null]);
  }
  function fresh(field,dynamicLinks=false){
    const element=field.element;
    if(field.record_guard){const scope=historyScope(element);if(!scope||historyIdentityMismatch(scope,field.record_guard,element))return false;}
    let current=signature(field);
    if(dynamicLinks&&field.adapter==='combobox'){
      const parts=JSON.parse(current),original=JSON.parse(field.signature);parts[2]=original[2];parts[3]=original[3];current=JSON.stringify(parts);
    }
    return element.isConnected&&visible(element)&&!unavailable(element)&&current===field.signature;
  }
  function serialize(){
    const reasonCode=field=>field.key?'matched':historyScope(field.element)?'history_review':ApplyRules.matchField(field.descriptor).blocked?'needs_user':!field.adapter?'unsupported_control':/No verified profile value/.test(field.reason)?'missing_profile_value':plan.profile.fields[ApplyRules.matchField(field.descriptor).key]!==undefined||/unique|option|format|range|units|length|scale|grading/.test(field.reason)?'value_mismatch':'unmatched_label';
    const report={};for(const field of plan.fields){const code=reasonCode(field);report[code]=(report[code]||0)+1;}
    return {status:'preview',token:plan.token,url:plan.url,title:document.title,platform:globalThis.RoleAtlasControls?.platform(location.href,document)||'custom',report,
      fields:plan.fields.filter(field=>field.key).map(({element,signature,descriptor,record_guard,...field})=>({...field,required:element.required===true||element.getAttribute('aria-required')==='true'})),
      manual:plan.fields.filter(field=>!field.key).map(field=>{const scope=historyScope(field.element);return {id:field.id,label:field.label,required:field.element.required===true||field.element.getAttribute('aria-required')==='true',reason:field.reason,canMap:field.canMap,reason_code:reasonCode(field),...(scope?{history_scope:{kind:scope.kind,index:scope.index}}:{})};}),skipped:plan.skipped,
      message:'Matched labels, accessibility hints, field names and section context to your profile. Review mappings and dropdown choices; uncertain matches are unchecked. No page data is sent to an AI service. Employers may autosave entered values.'};
  }
  function preview(profile){
    if(busy)return {status:'handoff',message:'Filling is already in progress. Stop it before scanning again.',fields:[],manual:[]};
    plan=null;
    const issue=blocked();
    if(issue)return {status:'handoff',message:issue,fields:[],manual:[]};
    const validated=ApplyRules.validateProfile(profile), fields=[], skipped=[],history=historyGroups();
    const educationCounts=new Map();
    for(const element of [...document.querySelectorAll('input,textarea,select')].slice(0,300)){
      if(historyScope(element)||!visible(element)||unavailable(element))continue;
      const key=ApplyRules.matchField(describe(element)).key;
      if(['institution','degree','field_of_study'].includes(key))educationCounts.set(key,(educationCounts.get(key)||0)+1);
    }
    const grouped=new Set();
    for(const element of [...document.querySelectorAll('input,textarea,select,button[type="button"][aria-haspopup="listbox"]')].slice(0,300)){
      if(grouped.has(element)||!visible(element)||unavailable(element)||['hidden','submit','reset'].includes(element.type)||(element.type==='button'&&element.tagName!=='BUTTON'))continue;
      const descriptor=describe(element);
      if(element.type==='radio'&&globalThis.RoleAtlasControls){const group=RoleAtlasControls.radioGroup(element);group.forEach(node=>grouped.add(node));if(group.length){descriptor.label=RoleAtlasControls.groupLabel(element).trim();descriptor.context=descriptor.label;}}
      const label=title(descriptor);
      if(element.type==='radio'&&globalThis.RoleAtlasControls?.radioGroup(element).some(node=>node.checked)){skipped.push({label,reason:'Already selected; not changed'});continue;}
      if(!['checkbox','radio','file'].includes(element.type)&&!empty(element)){skipped.push({label,reason:'Already filled; not changed'});continue;}
      const field={id:crypto.randomUUID(),label,element,descriptor,adapter:adapter(element)};
      const match=ApplyRules.matchField(descriptor);
      const scope=historyScope(element);
      field.history_ambiguous=!scope&&(educationCounts.get(match.key)||0)>1;
      field.canMap=!scope&&!field.history_ambiguous&&Boolean(field.adapter)&&!match.blocked;
      const proposal=scope?historyProposal(field,scope,validated,history):field.history_ambiguous?{reason:'Multiple unnumbered education fields: record identity is ambiguous; complete these on the employer page'}:match.key?prepare(field,match.key,validated,match):{reason:match.reason};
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
  function describeLearning(request){
    if(busy||!plan||request?.token!==plan.token||Date.now()-plan.created>300000||plan.url!==location.href||blocked())return {status:'handoff',fields:[]};
    const manual=new Map(serialize().manual.map(field=>[field.id,field]));
    const fields=plan.fields.filter(field=>!field.key&&fresh(field)&&(field.element.type==='checkbox'?!field.element.checked:field.element.type==='file'?!field.element.files.length:empty(field.element))).slice(0,30).map(field=>({
      id:field.id,label:title(field.descriptor).slice(0,240),context:field.descriptor.context.slice(0,240),type:field.descriptor.type,role:field.descriptor.role,adapter:field.adapter||'',
      constraints:field.descriptor.constraints,options:field.adapter==='select'?options(field.element).slice(0,50).map(option=>option.text.slice(0,240)):[],reason_code:manual.get(field.id)?.reason_code||'unmatched_label',suggested_key:ApplyRules.matchField(field.descriptor).key||null,...(manual.get(field.id)?.history_scope?{history_scope:manual.get(field.id).history_scope}:{})
    }));
    return {status:'unresolved',fields};
  }
  function applyLearning(request){
    if(busy||!plan||request?.token!==plan.token||Date.now()-plan.created>300000||plan.url!==location.href||blocked())return {status:'handoff',fields:[],manual:[]};
    for(const rule of (request.rules||[]).slice(0,30)){
      const field=plan.fields.find(item=>item.id===rule.field_id);
      if(!field||field.key||field.history_ambiguous||historyScope(field.element)||!fresh(field)||!empty(field.element)||!field.adapter)continue;
      let proposal;
      if(rule.kind==='mapping'&&field.canMap&&ApplyRules.keys.includes(rule.key))proposal=prepare(field,rule.key,plan.profile,{confidence:1,reason:'Previously approved employer-specific profile mapping; review again'});
      if(rule.kind==='answer'&&typeof rule.answer==='string'&&rule.answer.length<=300&&!ApplyRules.blockedReason(field.descriptor)&&field.element.type!=='date'&&!/\b(gpa|cgpa|grade|grading|date|company|employer|why|describe|explain|essay|cover letter|tell us)\b/i.test(field.label+' '+field.descriptor.context)){
        proposal=prepare(field,'learned_answer',{fields:{...plan.profile.fields,learned_answer:rule.answer}},{confidence:1,reason:'Your explicitly approved answer for this exact question and application; review again'});
      }
      if(proposal?.key)Object.assign(field,proposal,{review_required:true,learned_rule_id:rule.id});
    }
    plan.token=crypto.randomUUID();plan.created=Date.now();return serialize();
  }
  async function performFill(request,attachments){
    if(busy||!plan||request.token!==plan.token||request.approved!==true||Date.now()-plan.created>300000||location.href!==plan.url)return {status:'handoff',message:'Preview expired, page changed or approval missing. Scan again.',filled:[]};
    const current=plan;plan=null;
    const selected=current.fields.filter(field=>field.key&&request.ids?.includes(field.id));
    if(!selected.length)return {status:'handoff',message:'No approved fields remain.',filled:[]};
    cancelled=false;busy=true;
    const filled=[],skipped=[],started=Date.now();
    const preventSubmit=event=>{event.preventDefault();event.stopImmediatePropagation();};
    document.addEventListener('submit',preventSubmit,true);
    const interrupted=()=>cancelled||attachments?.changed()||blocked()||location.href!==current.url||Date.now()-started>90000;
    try{
      for(const field of selected){
        if(interrupted())return {status:'handoff',message:'Stopped, page/verification changed or time limit reached. Review partial values.',filled,skipped};
        const element=field.element;
        if(!fresh(field)||!empty(element)){skipped.push(field.label+': changed or already filled');continue;}
        if(request.known_first){
          if(field.review_required||field.confidence<.9||!['input','textarea','select'].includes(field.adapter)){skipped.push(field.label+': needs individual review');continue;}
          if(document.activeElement?.matches('input,textarea,select,[contenteditable="true"]')){
            if(request.manual_trigger!==true)return {status:'handoff',message:'You are editing a field. Automatic filling paused without taking focus.',filled,skipped};
            if(document.activeElement===element){skipped.push(field.label+': currently being edited; not changed');continue;}
          }
        }else element.focus();
        if(field.adapter==='radio'){
          const group=RoleAtlasControls.radioGroup(element),choice=group[Number(field.optionValue)];
          if(choice&&visible(choice)&&!unavailable(choice)&&group.every(node=>!node.checked)){
            choice.click();if(choice.checked)filled.push(field.label);else skipped.push(field.label+': radio selection needs review');
          }else skipped.push(field.label+': radio options changed; select manually');
          continue;
        }
        if(field.adapter==='dropdown'){
          const parent=element.parentElement;
          const before=new Set(document.querySelectorAll('[role="listbox"]'));
          const ownedMenu=()=>{
            if(element.hasAttribute('aria-controls')||element.hasAttribute('aria-owns'))return RoleAtlasControls.linkedList(element);
            if(element.parentElement!==parent||!parent.matches('[data-automation-id^="formField-"]')||parent.querySelectorAll('[aria-haspopup="listbox"]').length!==1)return null;
            const added=[...document.querySelectorAll('[role="listbox"]')].filter(node=>!before.has(node));
            return added.length===1&&added[0]===element.nextElementSibling?added[0]:null;
          };
          element.click();
          let choice=null,box=null;
          for(let attempt=0;attempt<20&&!interrupted();attempt++){
            box=ownedMenu();
            if(box?.getAttribute('aria-multiselectable')==='true')break;
            const available=box?[...box.querySelectorAll('[role="option"]')].filter(node=>node.closest('[role="listbox"]')===box&&visible(node)):[];
            const match=optionChoice(field,available.map((node,index)=>({value:String(index),text:node.textContent.trim(),disabled:node.getAttribute('aria-disabled')==='true'||node.matches(':disabled')})));
            if(match){choice=available[Number(match.value)];break;}
            await new Promise(done=>setTimeout(done,100));
          }
          if(interrupted()||!fresh(field)||!empty(element))return {status:'handoff',message:'Dropdown or page changed. Review any partial values.',filled,skipped};
          if(choice?.isConnected&&ownedMenu()===box&&safeOption(choice)){
            choice.click();let confirmed=false;
            for(let wait=0;wait<10&&!interrupted();wait++){
              const displayed=element.getAttribute('aria-valuetext')||element.textContent.trim(),collapsed=element.getAttribute('aria-expanded')==='false'||!box.isConnected||!visible(box);
              if(element.isConnected&&visible(element)&&!unavailable(element)&&element.getAttribute('aria-invalid')!=='true'&&optionChoice(field,[{value:'chosen',text:displayed}])&&(collapsed||choice.getAttribute('aria-selected')==='true')){confirmed=true;break;}
              await new Promise(done=>setTimeout(done,60));
            }
            if(confirmed){RoleAtlasControls.rememberSelection(element);filled.push(field.label);}
            else skipped.push(field.label+': option clicked; verify selection manually');
          }else skipped.push(field.label+': no unique linked option; choose manually');
          continue;
        }
        if(field.adapter==='select'){
          Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(element,field.optionValue);
          element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}));
          if(element.value===field.optionValue&&element.checkValidity())filled.push(field.label);else skipped.push(field.label+': selection needs review');
          continue;
        }
        if(field.adapter==='combobox'){
          const original=JSON.parse(field.signature).slice(2,4);
          let linked=original.some(Boolean)?JSON.stringify(original):null;
          const stableLink=()=>{
            const values=[element.getAttribute('aria-controls'),element.getAttribute('aria-owns')],current=JSON.stringify(values);
            if(linked===null&&values.some(Boolean))linked=current;
            return linked===null||linked===current;
          };
          if(interrupted()||!fresh(field,true)||!stableLink())return {status:'handoff',message:'Autocomplete changed before typing. Review manually.',filled,skipped};
          Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(element,field.value);
          element.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:field.value}));
          let choice=null,box=null;
          for(let attempt=0;attempt<20&&!interrupted();attempt++){
            if(!fresh(field,true)||!stableLink()||element.value!==field.value)break;
            box=RoleAtlasControls.linkedList(element);
            if(box?.getAttribute('aria-multiselectable')==='true')break;
            const available=box?[...box.querySelectorAll('[role="option"]')].filter(node=>node.closest('[role="listbox"]')===box&&visible(node)):[];
            const match=optionChoice(field,available.map((node,index)=>({value:String(index),text:node.textContent.trim(),disabled:node.getAttribute('aria-disabled')==='true'||node.matches(':disabled')})));
            if(match){choice=available[Number(match.value)];break;}
            await new Promise(done=>setTimeout(done,100));
          }
          if(interrupted())return {status:'handoff',message:'Stopped while resolving autocomplete. No option was clicked.',filled,skipped};
          if(!choice?.isConnected||!fresh(field,true)||!stableLink()||element.value!==field.value||RoleAtlasControls.linkedList(element)!==box||!safeOption(choice)){skipped.push(field.label+': no unique stable linked option; choose manually');continue;}
          const available=[...box.querySelectorAll('[role="option"]')].filter(node=>node.closest('[role="listbox"]')===box&&visible(node));
          const exact=optionChoice(field,available.map((node,index)=>({value:String(index),text:node.textContent.trim(),disabled:node.getAttribute('aria-disabled')==='true'||node.matches(':disabled')})));
          if(!exact||available[Number(exact.value)]!==choice){skipped.push(field.label+': options changed before selection');continue;}
          choice.click();let confirmed=false;
          for(let wait=0;wait<10&&!interrupted();wait++){
            const collapsed=element.getAttribute('aria-expanded')==='false'||!box.isConnected||!visible(box);
            const display=RoleAtlasControls.selectedDisplay(element),displayMatch=optionChoice(field,[{value:'chosen',text:display}]);
            const typedMatch=optionChoice(field,[{value:'chosen',text:element.value}]);
            if(element.isConnected&&visible(element)&&!unavailable(element)&&element.getAttribute('aria-invalid')!=='true'&&collapsed&&(displayMatch||choice.getAttribute('aria-selected')==='true'&&typedMatch)){confirmed=true;break;}
            await new Promise(done=>setTimeout(done,60));
          }
          if(confirmed){RoleAtlasControls.rememberSelection(element);filled.push(field.label);}
          else skipped.push(field.label+': text entered or option clicked, but selection is unconfirmed');
          continue;
        }
        const prototype=field.adapter==='textarea'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
        const setter=Object.getOwnPropertyDescriptor(prototype,'value').set;
        let prefix='';
        for(const character of request.known_first||['number','date','month'].includes(element.type)?[field.value]:Array.from(field.value)){
          if(interrupted()||!fresh(field)||element.value!==prefix)return {status:'handoff',message:'Field or page changed; stopped safely. Check partially entered values.',filled,skipped};
          prefix+=character;setter.call(element,prefix);element.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:character}));
          if(!request.known_first)await new Promise(done=>setTimeout(done,35));
        }
        element.dispatchEvent(new Event('change',{bubbles:true}));
        if(fresh(field)&&element.value===field.value&&element.checkValidity())filled.push(field.label);
        else skipped.push(field.label+': validation needs manual review');
      }
      if(filled.length)await new Promise(resolve=>setTimeout(resolve,200));
      return {status:'review_required',filled,skipped,message:'Approved profile values entered. Review every field and rescan if new dependent fields appeared. Attach PDFs and submit manually, or use their separate approval panels where supported. No Apply, Next or Submit control was clicked while filling.'};
    }finally{busy=false;document.removeEventListener('submit',preventSubmit,true);}
  }
  async function fill(request){
    if(busy)return performFill(request);
    const attachments=globalThis.RoleAtlasControls?.watchAttachments?.();
    const result=await performFill(request,attachments);
    return attachments?.changed()?{...result,status:'handoff',unexpected_attachment:true,message:'An attachment appeared or changed during autofill. The employer or another extension may have restored a document. Stopped without removing it or submitting; review the employer page and its documents before continuing.'}:result;
  }
  function preflight(){
    const message=busy?'Filling is already in progress.':blocked();
    return message?{status:'handoff',message}:{status:'ready'};
  }
  function readback(profile){
    if(blocked()||busy)return [];
    const {fields}=ApplyRules.validateProfile(profile);
    const matches=new Map();
    for(const element of document.querySelectorAll('input,select,textarea,button[aria-haspopup="listbox"]')){
      if(!visible(element)||unavailable(element)||historyScope(element)||!adapter(element)||['radio','file'].includes(element.type))continue;
      const descriptor=describe(element), match=ApplyRules.matchField(descriptor);
      if(!match.key||match.confidence<.9||!Object.hasOwn(fields,match.key))continue;
      const key=match.key, expected=fields[key], control=adapter(element);
      const shown=control==='combobox'?RoleAtlasControls.selectedDisplay(element):control==='dropdown'?
        element.getAttribute('aria-valuetext')||element.textContent.trim():control==='select'?element.selectedOptions[0]?.textContent.trim():element.value;
      const valid=element.getAttribute('aria-invalid')!=='true'&&(!element.willValidate||element.validity.valid);
      const equal=control==='input'||control==='textarea'?shown===expected:
        Boolean(shown&&ApplyRules.optionMatch(key,expected,[{value:'displayed',text:shown}],fields));
      const entries=matches.get(key)||[];
      entries.push({key,label:title(descriptor),status:valid&&equal?'verified':shown?'not_verified':'empty'});
      matches.set(key,entries);
    }
    return [...matches.values()].flatMap(entries=>entries.length===1?entries:entries.map(entry=>({...entry,status:'ambiguous'})));
  }
  globalThis.WranglerApply={api_version:20,preflight,readback,preview,resolve,describeUnresolved,describeLearning,applyLearning,fill,recordCoverage,status:()=>({busy}),cancel:()=>{cancelled=true;return {status:'stopping'};}};
})();
