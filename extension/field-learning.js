(() => {
  const element=id=>document.getElementById(id);
  const status=text=>{element('learning-status').textContent=text;};
  function clear(){element('learning-questions').replaceChildren();}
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
    const title=document.createElement('h3');title.textContent='I need your help: '+field.label;
    const explanation=document.createElement('p');explanation.textContent=field.reason;
    box.append(title,explanation);
    if(!question.can_map&&!question.can_answer){const text=document.createElement('p');text.textContent='Please complete or review this on the employer page. Sensitive answers and unsupported controls are never learned or bypassed.';box.append(text);return box;}
    const approve=document.createElement('input');approve.type='checkbox';
    const consent=document.createElement('label');consent.append(approve,document.createTextNode(' I confirm this information/mapping is correct and approve saving it locally. Filling still needs a fresh preview and separate approval.'));
    const input=document.createElement('input');input.type='text';input.maxLength=300;input.setAttribute('aria-label','Your answer for '+field.label);
    const picker=document.createElement('select');picker.setAttribute('aria-label','Profile meaning of '+field.label);picker.add(new Option('Choose what this field means',''));
    for(const key of ApplyRules.keys)picker.add(new Option(ApplyRules.names[key],key));
    picker.value=question.suggested_key||'';
    if(question.can_map)box.append(picker);
    box.append(input,consent);
    async function act(button,action){
      if(!approve.checked){status('Please explicitly approve the correct information before saving.');return;}
      if(preview?.token!==token){status('This form preview changed. Scan again before teaching a field.');return;}
      button.disabled=true;
      try{await action();if(preview?.token===token||!preview?.token)element('preview').click();}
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
    if(question.can_map){
      const map=document.createElement('button');map.textContent='Remember this profile mapping for this employer';
      map.onclick=()=>act(map,async()=>{if(!picker.value)throw new Error('Choose the correct existing profile field.');await request('approve',{question_id:question.question_id,revision:question.revision,kind:'mapping',value:picker.value,approved:true});status('Mapping saved. It will appear as an unchecked proposal, not an automatic answer.');});box.append(map);
    }
    if(question.can_answer){
      const answer=document.createElement('button');answer.textContent='Remember my factual answer for this application only';
      answer.onclick=()=>act(answer,async()=>{await request('approve',{question_id:question.question_id,revision:question.revision,kind:'answer',value:input.value.trim(),approved:true});status('Answer saved for this exact question and application only. Review before filling.');});box.append(answer);
    }
    const link=document.createElement('a');link.href='http://127.0.0.1:8011/#profile';link.target='_blank';link.rel='noopener noreferrer';link.textContent='Edit my website profile instead';box.append(link);return box;
  }
  async function inspect(result){
    clear();let token=result.token;
    if(!token||!result.manual?.length){status('No unresolved fields in this preview. Review every proposed value before filling.');return;}
    if(!element('learning-enable').checked){status('Learning is off. Complete unresolved fields manually.');return;}
    if(!globalThis.RoleAtlasProfileSync?.connected()){status('Unresolved fields need your input. Connect automatic profile sync to get explicit questions and remember approved answers locally.');return;}
    status('Checking unresolved fields against your approved local knowledge…');
    try{
      const described=await invoke('describeLearning',{token});
      if(preview?.token!==token||described.status!=='unresolved')return;
      const observed=await request('observe',{job_url:result.url,fields:described.fields});
      if(preview?.token!==token||!element('learning-enable').checked)return;
      const rules=observed.questions.filter(item=>item.rule).map(item=>({field_id:item.field_id,...item.rule}));
      if(rules.length){const next=await invoke('applyLearning',{token,rules});if(preview?.token!==token||next.status!=='preview')return;renderPreview(next,false);token=next.token;result=next;}
      const questions=new Map(observed.questions.map(item=>[item.field_id,item]));
      const priority=field=>{const question=questions.get(field.id);return question?.can_update_profile&&profile.fields[question.suggested_key]===undefined?0:question?.can_map||question?.can_answer?1:2;};
      for(const field of [...result.manual||[]].sort((first,second)=>priority(first)-priority(second))){const question=questions.get(field.id);if(question)element('learning-questions').append(card(field,question,token));}
      status((result.manual?.length||0)+' fields need your input or manual handling. Approved mappings are employer-scoped; answers are application-specific. No model training or guesses.');
    }catch(error){if(preview?.token===token)status(error.message+' Existing profile matching still works; nothing was learned automatically.');}
  }
  element('learning-enable').onchange=()=>{chrome.storage.local?.set({roleatlasLearningEnabled:element('learning-enable').checked});invalidate();clear();status('Learning preference changed. Scan again; existing employer values are untouched.');};
  chrome.storage.local?.get('roleatlasLearningEnabled').then(saved=>{if(saved.roleatlasLearningEnabled===false)element('learning-enable').checked=false;}).catch(()=>{});
  globalThis.RoleAtlasLearning={inspect,clear};
})();
