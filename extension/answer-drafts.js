(() => {
  const target=document.getElementById('question-slot');if(!target)return;
  const stylesheet=document.createElement('link');stylesheet.rel='stylesheet';stylesheet.href='answer-drafts.css';document.head.append(stylesheet);
  let scan=null,draft=null,tab=null,busy=false,generation=0,cancellation=Promise.resolve();const edits=new Map();
  const panel=document.createElement('details');panel.id='answer-drafts';
  panel.innerHTML='<summary>Review remaining answers</summary><p>Local, factual drafts from saved profile details and confirmed resume/project facts. No paid model calls. Review every answer; missing facts need your input. Compensation and work-authorisation need separate opt-in and fresh review. Consent, demographic decisions and unsupported controls stay manual.</p><button id="answer-scan" class="secondary">Draft remaining supported fields</button><p id="answer-status" role="status"></p><div id="answer-cards"></div><label><input id="answer-fill-approve" type="checkbox">I reviewed the approved answers and this exact application. Enter only these empty fields; the employer may autosave them.</label><button id="answer-fill" class="secondary" disabled>Fill reviewed answers</button><button id="answer-stop" class="quiet">Stop answer filling</button><button id="answer-forget" class="quiet">Forget this application’s answers</button>';
  const compensation=document.createElement('label');compensation.innerHTML='<input id="answer-include-compensation" type="checkbox">Include compensation fields for separate review. Use only my saved amounts/preferences; require fresh approval for each field. Never invent a single expected amount from a range.';panel.querySelector('#answer-scan').before(compensation);
  const authorization=document.createElement('label');authorization.innerHTML='<input id="answer-include-authorization" type="checkbox">Include work-authorisation and sponsorship fields for separate review. Use country-scoped saved facts only; never infer permission for another country. Review every choice before entering it.';panel.querySelector('#answer-scan').before(authorization);
  const disclosure=document.createElement('p');disclosure.textContent='With either scope enabled, scanning may open supported dropdowns to read their choices. It does not type a query, select an answer or navigate.';panel.querySelector('#answer-scan').before(disclosure);
  target.append(panel);const element=id=>document.getElementById(id),status=text=>{element('answer-status').textContent=text;};
  async function request(path,body){if(!globalThis.RoleAtlasProfileSync?.connected())throw Error('Connect your saved profile in Settings first.');const response=await fetch('http://127.0.0.1:8011/api/agent/answers/'+path,{method:body?'POST':'GET',headers:{...RoleAtlasProfileSync.headers(),...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{}),cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(10000)});const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Local answer service unavailable');return data;}
  async function current(){const active=await activeTab();if(!tab||active.id!==tab.id||active.url!==tab.url)throw Error('Application changed; scan the new page.');return active;}
  async function runtime(action,arg=null){await current();const result=await chrome.scripting.executeScript({target:{tabId:tab.id},func:(action,arg)=>globalThis.RoleAtlasAnswerRuntime[action](arg),args:[action,arg]});await current();return result[0].result;}
  function lockCards(locked){element('answer-cards').querySelectorAll('input,textarea,select,button').forEach(control=>control.disabled=locked);element('answer-fill-approve').disabled=locked;if(locked){element('answer-fill-approve').checked=false;element('answer-fill').disabled=true;}}
  const bridge=globalThis.RoleAtlasAnswerBridgeUI?.create({target:panel,request,current,snapshot:()=>({draft,scan,tab,generation,editing:edits.size>0}),busy:()=>busy||filling||finalBusy,lock:lockCards,replace:updated=>{draft=updated;render();},stop:()=>element('answer-stop').click()});
  function reset(){bridge?.cancel();generation++;scan=null;draft=null;edits.clear();element('answer-cards').replaceChildren();element('answer-fill-approve').checked=false;element('answer-fill').disabled=true;bridge?.refresh();}
  function unchanged(expected){if(generation!==expected){reset();throw Error('Answer scope changed. Review any partially entered values and scan again.');}}
  element('answer-include-compensation').onchange=()=>{reset();cancellation=tab?runtime('cancel').catch(()=>{}):Promise.resolve();};
  element('answer-include-authorization').onchange=element('answer-include-compensation').onchange;
  function render(){
    element('answer-cards').replaceChildren();element('answer-fill-approve').checked=false;element('answer-fill').disabled=true;
    for(const item of draft.answers){
      const card=document.createElement('div');card.className='manual-field';const label=document.createElement('b');label.textContent=item.field.label;
      const reason=document.createElement('p');reason.textContent=item.reason;card.append(label,reason);
      if(item.state==='manual'){element('answer-cards').append(card);continue;}
      const structured=['select','radio'].includes(item.field.type),input=document.createElement(structured?'select':'textarea');
      if(structured){input.add(new Option('Choose the exact employer option',''));for(const option of item.field.options||[])input.add(new Option(option,option));}
      else{input.rows=4;input.maxLength=item.field.max_length;input.placeholder=item.question||'Enter your truthful answer';}
      input.value=edits.get(item.field.id)??item.answer??'';input.setAttribute('aria-label','Draft answer: '+item.field.label);
      const evidence=document.createElement('p');evidence.textContent=(item.fact_ids||[]).map(id=>draft.context.facts.find(fact=>fact.id===id)?.text||'').filter(Boolean).join(' · ')||'Your explicit answer; no supporting fact is assumed.';
      const check=document.createElement('input');check.type='checkbox';check.checked=item.state==='approved'&&!edits.has(item.field.id);const approval=document.createElement('label');approval.append(check,document.createTextNode(item.requires_fresh_review?' I confirm this sensitive answer for this exact field and current scan only. Do not automatically reuse it.':item.rememberable===false?' I confirm this answer for this exact field only. Identical question labels prevent safe automatic reuse.':' I confirm this answer is factual and approve remembering it for this question/application.'));
      const approve=document.createElement('button');approve.className='secondary';approve.textContent=item.state==='approved'?'Update approved answer':'Approve this answer';
      input.oninput=()=>{edits.set(item.field.id,input.value);check.checked=false;element('answer-fill-approve').checked=false;element('answer-fill').disabled=true;};
      if(structured)input.onchange=input.oninput;
      approve.onclick=async()=>{
        if(busy||bridge?.locked||!check.checked||!input.value.trim()){status('Enter a truthful answer and explicitly confirm it first.');return;}busy=true;const expected=generation;
        status('Approving this answer…');
        try{await current();draft=await request('approve',{draft_id:draft.id,revision:draft.revision,field_id:item.field.id,answer:input.value,truth_confirmed:true});unchanged(expected);edits.delete(item.field.id);render();status('Answer approved. Review the remaining answers, then approve entering them.');}catch(error){status(error.message);}finally{busy=false;bridge?.refresh();}
      };
      card.append(input,evidence,approval,approve);element('answer-cards').append(card);
    }
    for(const issue of scan?.issues||[]){const card=document.createElement('div');card.className='manual-field';const label=document.createElement('b');label.textContent='Complete control manually: '+issue.label;const reason=document.createElement('p');reason.textContent=issue.reason;card.append(label,reason);element('answer-cards').append(card);}
    bridge?.refresh();
  }
  element('answer-scan').onclick=async()=>{
    if(busy||filling||finalBusy)return;busy=true;reset();const expected=generation,includeCompensation=element('answer-include-compensation').checked,includeAuthorization=element('answer-include-authorization').checked;status('Scanning remaining supported fields…');
    try{
      await cancellation;unchanged(expected);
      await RoleAtlasProfileSync.check();tab=await activeTab();
      await chrome.scripting.executeScript({target:{tabId:tab.id},files:['rules.js','controls.js','reviewed-choice.js','answer-runtime.js']});scan=await runtime('scan',{include_compensation:includeCompensation,include_work_authorization:includeAuthorization});unchanged(expected);
      if(!scan.fields?.length){status(scan.message||'No eligible empty text fields. Other controls remain in the existing review panels.');return;}
      draft=await request('draft',{form_url:scan.url,fields:scan.fields,...(includeCompensation?{include_compensation:true}:{}),...(includeAuthorization?{include_work_authorization:true}:{})});await current();unchanged(expected);render();status(draft.answers.filter(item=>item.state==='proposed').length+' factual drafts · '+draft.answers.filter(item=>item.state==='missing').length+' questions need your input'+(scan.issues?.length?' · '+scan.issues.length+' controls require manual completion':'')+'. Nothing filled yet.');
    }catch(error){reset();status(error.message);}finally{busy=false;bridge?.refresh();}
  };
  element('answer-fill-approve').onchange=()=>{element('answer-fill').disabled=Boolean(bridge?.locked)||edits.size>0||!element('answer-fill-approve').checked||!draft?.answers.some(item=>item.state==='approved');};
  element('answer-fill').onclick=async()=>{
    if(busy||bridge?.locked||filling||finalBusy||edits.size||!scan||!draft||!element('answer-fill-approve').checked)return;busy=true;filling=true;element('answer-fill').disabled=true;const expected=generation;
    try{await current();await RoleAtlasProfileSync.check();const fresh=await request('draft/'+draft.id);unchanged(expected);clearFinalApproval();clearAttachmentApproval();const result=await runtime('fill',{token:scan.token,draft:{url:fresh.url,answers:fresh.answers.filter(answer=>answer.state==='approved'&&answer.review_required===false)},approved:true});unchanged(expected);reset();invalidate();status(result.filled.length+' answers filled · '+(result.skipped?.length||0)+' need review. '+result.message);}
    catch(error){reset();status(error.message+' Nothing was submitted.');}finally{busy=false;filling=false;}
  };
  element('answer-stop').onclick=async()=>{reset();try{const pending=runtime('cancel');cancellation=pending.catch(()=>{});await pending;status('Stop requested. Check any partially entered answer.');}catch(error){status('Stop could not be confirmed: '+error.message+' Check any partially entered answer before scanning again.');}};
  element('answer-forget').onclick=async()=>{if(busy||!tab)return;try{await current();await request('forget',{form_url:tab.url});reset();status('Remembered text answers for this application removed. Employer values were not changed.');}catch(error){status(error.message);}};
})();
