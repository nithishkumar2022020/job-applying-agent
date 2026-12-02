(() => {
  const target=document.getElementById('question-slot');if(!target)return;
  const stylesheet=document.createElement('link');stylesheet.rel='stylesheet';stylesheet.href='answer-drafts.css';document.head.append(stylesheet);
  let scan=null,draft=null,tab=null,busy=false;const edits=new Map();
  const panel=document.createElement('details');panel.id='answer-drafts';
  panel.innerHTML='<summary>Draft remaining text answers</summary><p>Local, factual drafts from saved profile details and confirmed resume/project facts. No paid model calls. Review every answer; missing facts need your input. Sensitive decisions and unsupported controls stay manual.</p><button id="answer-scan" class="secondary">Draft unanswered text fields</button><p id="answer-status" role="status"></p><div id="answer-cards"></div><label><input id="answer-fill-approve" type="checkbox">I reviewed the approved answers and this exact application. Enter only these empty fields; the employer may autosave them.</label><button id="answer-fill" class="secondary" disabled>Fill reviewed text answers</button><button id="answer-stop" class="quiet">Stop answer filling</button><button id="answer-forget" class="quiet">Forget this application’s text answers</button>';
  target.append(panel);const element=id=>document.getElementById(id),status=text=>{element('answer-status').textContent=text;};
  async function request(path,body){if(!globalThis.RoleAtlasProfileSync?.connected())throw Error('Connect your saved profile in Settings first.');const response=await fetch('http://127.0.0.1:8011/api/agent/answers/'+path,{method:body?'POST':'GET',headers:{...RoleAtlasProfileSync.headers(),...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{}),cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(10000)});const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Local answer service unavailable');return data;}
  async function current(){const active=await activeTab();if(!tab||active.id!==tab.id||active.url!==tab.url)throw Error('Application changed; scan the new page.');return active;}
  async function runtime(action,arg){await current();const result=await chrome.scripting.executeScript({target:{tabId:tab.id},func:(action,arg)=>globalThis.RoleAtlasAnswerRuntime[action](arg),args:[action,arg]});await current();return result[0].result;}
  function reset(){scan=null;draft=null;edits.clear();element('answer-cards').replaceChildren();element('answer-fill-approve').checked=false;element('answer-fill').disabled=true;}
  function render(){
    element('answer-cards').replaceChildren();element('answer-fill-approve').checked=false;element('answer-fill').disabled=true;
    for(const item of draft.answers){
      const card=document.createElement('div');card.className='manual-field';const label=document.createElement('b');label.textContent=item.field.label;
      const reason=document.createElement('p');reason.textContent=item.reason;card.append(label,reason);
      if(item.state==='manual'){element('answer-cards').append(card);continue;}
      const input=document.createElement('textarea');input.rows=4;input.maxLength=item.field.max_length;input.value=edits.get(item.field.id)??item.answer??'';input.placeholder=item.question||'Enter your truthful answer';input.setAttribute('aria-label','Draft answer: '+item.field.label);
      const evidence=document.createElement('p');evidence.textContent=(item.fact_ids||[]).map(id=>draft.context.facts.find(fact=>fact.id===id)?.text||'').filter(Boolean).join(' · ')||'Your explicit answer; no supporting fact is assumed.';
      const check=document.createElement('input');check.type='checkbox';check.checked=item.state==='approved'&&!edits.has(item.field.id);const approval=document.createElement('label');approval.append(check,document.createTextNode(item.rememberable===false?' I confirm this answer for this exact field only. Identical question labels prevent safe automatic reuse.':' I confirm this answer is factual and approve remembering it for this question/application.'));
      const approve=document.createElement('button');approve.className='secondary';approve.textContent=item.state==='approved'?'Update approved answer':'Approve this answer';
      input.oninput=()=>{edits.set(item.field.id,input.value);check.checked=false;element('answer-fill-approve').checked=false;element('answer-fill').disabled=true;};
      approve.onclick=async()=>{
        if(busy||!check.checked||!input.value.trim()){status('Enter a truthful answer and explicitly confirm it first.');return;}busy=true;
        try{await current();draft=await request('approve',{draft_id:draft.id,revision:draft.revision,field_id:item.field.id,answer:input.value,truth_confirmed:true});edits.delete(item.field.id);render();status('Answer approved. Review the remaining answers, then approve entering them.');}catch(error){status(error.message);}finally{busy=false;}
      };
      card.append(input,evidence,approval,approve);element('answer-cards').append(card);
    }
  }
  element('answer-scan').onclick=async()=>{
    if(busy||filling||finalBusy)return;busy=true;reset();status('Scanning remaining plain text fields…');
    try{
      await RoleAtlasProfileSync.check();tab=await activeTab();
      await chrome.scripting.executeScript({target:{tabId:tab.id},files:['rules.js','answer-runtime.js']});scan=await runtime('scan');
      if(!scan.fields?.length){status(scan.message||'No eligible empty text fields. Other controls remain in the existing review panels.');return;}
      draft=await request('draft',{form_url:scan.url,fields:scan.fields});await current();render();status(draft.answers.filter(item=>item.state==='proposed').length+' factual drafts · '+draft.answers.filter(item=>item.state==='missing').length+' questions need your input. Nothing filled yet.');
    }catch(error){reset();status(error.message);}finally{busy=false;}
  };
  element('answer-fill-approve').onchange=()=>{element('answer-fill').disabled=edits.size>0||!element('answer-fill-approve').checked||!draft?.answers.some(item=>item.state==='approved');};
  element('answer-fill').onclick=async()=>{
    if(busy||filling||finalBusy||edits.size||!scan||!draft||!element('answer-fill-approve').checked)return;busy=true;filling=true;element('answer-fill').disabled=true;
    try{await current();await RoleAtlasProfileSync.check();const fresh=await request('draft/'+draft.id);clearFinalApproval();clearAttachmentApproval();const result=await runtime('fill',{token:scan.token,draft:fresh,approved:true});reset();invalidate();status(result.filled.length+' answers filled · '+(result.skipped?.length||0)+' need review. '+result.message);}
    catch(error){reset();status(error.message+' Nothing was submitted.');}finally{busy=false;filling=false;}
  };
  element('answer-stop').onclick=async()=>{try{await runtime('cancel');status('Stop requested. Check any partially entered answer.');}catch(error){status(error.message);}};
  element('answer-forget').onclick=async()=>{if(busy||!tab)return;try{await current();await request('forget',{form_url:tab.url});reset();status('Remembered text answers for this application removed. Employer values were not changed.');}catch(error){status(error.message);}};
})();
