(() => {
  const element=id=>document.getElementById(id);
  const status=text=>{element('learning-status').textContent=text;};
  function clear(){for(const id of ['learning-questions','learning-optional','learning-handoffs'])element(id)?.replaceChildren();for(const id of ['optional-questions','control-handoffs'])if(element(id))element(id).hidden=true;}
  function historyQuestions(fields){
    const groups=new Map();
    for(const field of fields){
      const scope=field.history_scope;if(!scope)continue;
      const key=scope.kind+':'+scope.index;
      if(!groups.has(key))groups.set(key,[]);groups.get(key).push(field);
    }
    for(const fields of groups.values()){
      const scope=fields[0].history_scope,required=fields.some(field=>field.required),box=document.createElement('div');box.className='manual-field';
      const heading=document.createElement('h3');heading.textContent=(required?'Required: ':'Optional: ')+(scope.kind==='employment'?'Work history':'Education history')+' entry '+scope.index;
      const text=document.createElement('p');text.textContent='Please add or confirm this numbered record in your website Profile. It is not a global current-employer or contact answer. Saved confirmed records sync automatically; existing employer answers remain unchanged.';
      const details=document.createElement('ul');
      for(const field of fields){const item=document.createElement('li');item.textContent=field.label+': '+field.reason;details.append(item);}
      const link=document.createElement('a');link.href='http://127.0.0.1:8011/#profile';link.target='_blank';link.rel='noopener noreferrer';link.textContent='Review work & education history';
      box.append(heading,text,details,link);element(required?'learning-questions':'learning-optional').append(box);
    }
  }
  function outline(result){
    historyQuestions(result.manual||[]);
    for(const field of result.manual||[]){
      if(field.history_scope)continue;
      const box=document.createElement('div');box.className='manual-field';
      const missing=['missing_profile_value','unmatched_label'].includes(field.reason_code);
      const heading=document.createElement('h3');heading.textContent=missing?(field.required?'Required: ':'Optional: ')+field.label:'Review control: '+field.label;
      const text=document.createElement('p');text.textContent=missing?'Please provide this on the employer page, or connect your profile to explicitly save it for reuse.':field.reason+' Complete this control on the employer page.';
      box.append(heading,text);element(missing?(field.required?'learning-questions':'learning-optional'):'learning-handoffs').append(box);
    }
    element('optional-questions').hidden=!element('learning-optional').children.length;
    element('control-handoffs').hidden=!element('learning-handoffs').children.length;
  }
  async function request(path,body){
    if(!globalThis.RoleAtlasProfileSync?.connected())throw new Error('Connect automatic profile sync first.');
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),7000);
    try{
      const response=await fetch('http://127.0.0.1:8011/api/learning/'+path,{method:'POST',headers:{'Content-Type':'application/json',...RoleAtlasProfileSync.headers()},body:JSON.stringify(body),credentials:'omit',redirect:'error',cache:'no-store',signal:controller.signal});
      if(!response.ok){const error=await response.json().catch(()=>({}));throw new Error(error.detail||'Local learning unavailable. Scan again or complete this field manually.');}
      return await response.json();
    }finally{clearTimeout(timer);}
  }
  function card(field,question,token){
    const box=document.createElement('div');box.className='manual-field';
    const title=document.createElement('h3');title.textContent=(field.required?'Required: ':'Optional: ')+field.label;
    const explanation=document.createElement('p');explanation.textContent=field.reason;
    box.append(title,explanation);
    if(!question.can_map&&!question.can_answer){const text=document.createElement('p');text.textContent='Please complete or review this on the employer page. Sensitive answers and unsupported controls are never learned or bypassed.';box.append(text);return box;}
    const approve=document.createElement('input');approve.type='checkbox';
    const consent=document.createElement('label');consent.append(approve,document.createTextNode(' I confirm this fact or mapping and approve saving it locally. Compatible profile facts may fill under my known-fields-first setting; other proposals still need review.'));
    const input=document.createElement('input');input.type='text';input.maxLength=300;input.setAttribute('aria-label','Your answer for '+field.label);
    const picker=document.createElement('select');picker.setAttribute('aria-label','Profile meaning of '+field.label);picker.add(new Option('Choose what this field means',''));
    for(const key of ApplyRules.keys)picker.add(new Option(ApplyRules.names[key],key));
    picker.value=question.suggested_key||'';
    const missingProfile=question.suggested_key&&profile.fields[question.suggested_key]===undefined&&question.can_update_profile;
    if(question.can_map&&!missingProfile)box.append(picker);
    box.append(input,consent);
    async function act(button,action){
      if(!approve.checked){status('Please explicitly approve the correct information before saving.');return;}
      if(preview?.token!==token){status('This form preview changed. Scan again before teaching a field.');return;}
      button.disabled=true;
      try{await action();if(preview?.token===token||!preview?.token)element(element('known-first')?.checked?'assist-start':'preview').click();}
      catch(error){status(error.message);button.disabled=false;}
    }
    const known=question.suggested_key;
    if(known&&profile.fields[known]===undefined&&question.can_update_profile){
      input.placeholder='Missing '+(ApplyRules.names[known]||known)+' — enter it explicitly';
      input.type=known==='email'?'email':['linkedin','github','portfolio'].includes(known)?'url':known==='available_start_date'?'date':['gpa','gpa_scale','notice_days','full_time_months','graduation_year'].includes(known)?'number':'text';
      if(input.type==='number'){input.min='0';input.step=['gpa','gpa_scale'].includes(known)?'any':'1';}
      const save=document.createElement('button');save.textContent='Save missing detail to my website profile';
      save.onclick=()=>act(save,async()=>{if(!input.checkValidity()||!input.value.trim()){input.reportValidity();throw new Error('Enter this missing detail in the stated format.');}await request('profile-value',{question_id:question.question_id,key:known,value:input.value.trim(),profile_revision:RoleAtlasProfileSync.revision(),approved:true});await syncProfile();status('Missing detail saved to your website. Review a new preview.');});box.append(save);
    }
    if(question.can_map&&!missingProfile){
      const map=document.createElement('button');map.textContent='Remember this profile mapping for this employer';
      map.onclick=()=>act(map,async()=>{if(!picker.value)throw new Error('Choose the correct existing profile field.');await request('approve',{question_id:question.question_id,revision:question.revision,kind:'mapping',value:picker.value,approved:true});status('Mapping saved. It will appear as an unchecked proposal, not an automatic answer.');});box.append(map);
    }
    if(question.can_answer&&!missingProfile){
      const answer=document.createElement('button');answer.textContent='Remember my factual answer for this application only';
      answer.onclick=()=>act(answer,async()=>{await request('approve',{question_id:question.question_id,revision:question.revision,kind:'answer',value:input.value.trim(),approved:true});status('Answer saved for this exact question and application only. Review before filling.');});box.append(answer);
    }
    const link=document.createElement('a');link.href='http://127.0.0.1:8011/#profile';link.target='_blank';link.rel='noopener noreferrer';link.textContent='Edit my website profile instead';box.append(link);return box;
  }
  async function inspect(result){
    clear();let token=result.token;
    if(!token||!result.manual?.length){status('No unresolved fields in this preview. Review every proposed value before filling.');return;}
    if(!element('learning-enable').checked){outline(result);status('Learning is off. Required answers and manual controls are listed separately.');return;}
    if(!globalThis.RoleAtlasProfileSync?.connected()){outline(result);status('Known details were handled first. Connect profile sync to remember explicit answers; you can complete these fields on the employer page now.');return;}
    status('Checking unresolved fields against your approved local knowledge…');
    try{
      const described=await invoke('describeLearning',{token});
      if(preview?.token!==token||described.status!=='unresolved')return;
      const observed=await request('observe',{job_url:result.url,fields:described.fields});
      if(preview?.token!==token||!element('learning-enable').checked)return;
      const rules=observed.questions.filter(item=>item.rule).map(item=>({field_id:item.field_id,...item.rule}));
      if(rules.length){const next=await invoke('applyLearning',{token,rules});if(preview?.token!==token||next.status!=='preview')return;renderPreview(next,false);token=next.token;result=next;}
      const questions=new Map(observed.questions.map(item=>[item.field_id,item]));
      historyQuestions(result.manual||[]);
      const priority=field=>{const question=questions.get(field.id);return question?.can_update_profile&&profile.fields[question.suggested_key]===undefined?0:question?.can_map||question?.can_answer?1:2;};
      for(const field of [...result.manual||[]].sort((first,second)=>Number(Boolean(second.required))-Number(Boolean(first.required))||priority(first)-priority(second))){
        if(field.history_scope)continue;
        const question=questions.get(field.id);
        if(question&&(question.can_update_profile||question.can_map||question.can_answer)&&['missing_profile_value','unmatched_label'].includes(field.reason_code)){
          element(field.required?'learning-questions':'learning-optional').append(card(field,question,token));
        }else{
          const note=document.createElement('p');note.textContent=field.label+': '+field.reason+' Complete or review this control on the employer page.';element('learning-handoffs').append(note);
        }
      }
      element('optional-questions').hidden=!element('learning-optional').children.length;
      element('control-handoffs').hidden=!element('learning-handoffs').children.length;
      status('Known details were handled first. Required answers are above; optional questions and unsupported controls are separate. Saved mappings are employer-scoped; answers are application-specific.');
    }catch(error){if(preview?.token===token){clear();outline(result);status(error.message+' Existing profile matching still works; nothing was learned automatically.');}}
  }
  element('learning-enable').onchange=()=>{chrome.storage.local?.set({roleatlasLearningEnabled:element('learning-enable').checked});invalidate();clear();status('Learning preference changed. Scan again; existing employer values are untouched.');};
  chrome.storage.local?.get('roleatlasLearningEnabled').then(saved=>{if(saved.roleatlasLearningEnabled===false)element('learning-enable').checked=false;}).catch(()=>{});
  globalThis.RoleAtlasLearning={inspect,clear};
})();
