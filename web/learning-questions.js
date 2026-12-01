(() => {
  const assistant=document.getElementById('assistant');if(!assistant)return;
  const panel=document.createElement('section');panel.className='surface';
  const heading=document.createElement('h2');heading.textContent='Questions the application agent needs you to answer';
  const help=document.createElement('p');help.textContent='The extension asks for missing details and approved corrections. Mappings stay employer-specific; factual answers stay tied to one application. Unsupported and sensitive questions remain manual. No field values are harvested from employer pages.';
  const refresh=document.createElement('button');refresh.textContent='Refresh learning queue';const status=document.createElement('p');status.setAttribute('role','status');const list=document.createElement('div');
  panel.append(heading,help,refresh,status,list);assistant.append(panel);
  async function load(){
    try{
      const response=await fetch('/api/learning/questions',{cache:'no-store',credentials:'omit',redirect:'error'});if(!response.ok)throw Error('Use the local dashboard with its backend running.');
      const result=await response.json();list.replaceChildren();
      for(const question of result.questions){
        const row=document.createElement('article'),title=document.createElement('h3'),text=document.createElement('p');title.textContent=question.metadata.label;text.textContent=question.host+' · '+question.reason.replaceAll('_',' ')+' · '+question.status+' · observed '+question.seen+' times';row.append(title,text);
        for(const id of question.rule_ids){const forget=document.createElement('button');forget.textContent='Forget approved rule';forget.onclick=async()=>{if(!confirm('Forget this approved rule? Future forms will ask you again.'))return;const response=await fetch('/api/learning/forget',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rule_id:id,approved:true}),cache:'no-store'});if(response.ok)load();else status.textContent='Could not forget this rule; refresh and try again.';};row.append(forget);}
        list.append(row);
      }
      status.textContent=result.questions.length+' recent questions. Respond in the extension for the exact form; edit known information in Profile. Automatic learning never confirms a submitted application.';
    }catch(error){status.textContent=error.message;}
  }
  refresh.onclick=load;load();
})();
