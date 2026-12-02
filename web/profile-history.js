(() => {
  const target=document.getElementById('profile');if(!target)return;
  const panel=document.createElement('section');panel.className='surface';panel.id='historyEditor';
  panel.innerHTML='<h2>Work &amp; education history</h2><p>Order entries to match numbered application sections: entry 1 fills section 1. Confirm each factual record once. Unconfirmed/missing records stay empty, and internships never increase your full-time experience total. Dates keep month precision; no day is invented.</p><button id="historyReload" class="secondary">Load saved history</button><div id="historyRows"></div><button id="historyAddWork" class="secondary">Add work / internship</button><button id="historyAddEducation" class="secondary">Add education</button><button id="historySave" disabled>Save history &amp; sync extension</button><p id="historyStatus" role="status"></p>';
  target.append(panel);const element=id=>document.getElementById(id);let records={employment:[],education:[]},baseline=null;
  async function get(){const response=await fetch('/api/profile',{cache:'no-store'});if(!response.ok)throw Error('Use the private local dashboard with the backend running.');return {profile:await response.json(),etag:response.headers.get('ETag')};}
  function render(){
    element('historyRows').replaceChildren();
    for(const kind of ['employment','education'])records[kind].forEach((record,index)=>{
      const group=document.createElement('fieldset');group.className='surface';const legend=document.createElement('legend');legend.textContent=(kind==='employment'?'Work':'Education')+' entry '+(index+1);group.append(legend);
      const names=kind==='employment'?['company','title','location','city','state','country','description','start_month','end_month']:['institution','degree','field_of_study','location','start_month','end_month','gpa','gpa_scale'];
      for(const name of names){
        const label=document.createElement('label');label.textContent=name.replaceAll('_',' ');const input=document.createElement(name==='description'?'textarea':'input');input.name=name;input.value=record[name]??'';
        if(name.endsWith('_month'))input.type='month';if(name.startsWith('gpa')){input.type='number';input.min=name==='gpa_scale'?'0.01':'0';input.step='any';}
        input.maxLength=name==='description'?2000:300;
        input.oninput=()=>{if(name.startsWith('gpa')){if(input.value==='')delete record[name];else record[name]=Number(input.value);}else record[name]=input.value;record.confirmed=false;check.checked=false;};label.append(input);group.append(label);
      }
      if(kind==='employment'){
        const typeLabel=document.createElement('label');typeLabel.textContent='Employment type';const select=document.createElement('select');
        for(const [value,title] of [['','Unconfirmed'],['full_time','Full-time'],['internship','Internship'],['part_time','Part-time'],['contract','Contract']])select.add(new Option(title,value));select.value=record.employment_type||'';
        select.onchange=()=>{record.employment_type=select.value;record.confirmed=false;check.checked=false;};typeLabel.append(select);group.append(typeLabel);
        const current=document.createElement('input');current.type='checkbox';current.checked=record.current===true;current.onchange=()=>{record.current=current.checked;record.confirmed=false;check.checked=false;};const currentLabel=document.createElement('label');currentLabel.append(current,document.createTextNode(' I currently work in this role (leave end month blank)'));group.append(currentLabel);
      }
      const check=document.createElement('input');check.type='checkbox';check.checked=record.confirmed===true;check.onchange=()=>record.confirmed=check.checked;
      const approve=document.createElement('label');approve.append(check,document.createTextNode(' I confirm this record is factual and approve using it in this numbered application section.'));group.append(approve);
      for(const [caption,offset] of [['Move up',-1],['Move down',1]]){const button=document.createElement('button');button.type='button';button.className='secondary';button.textContent=caption;button.disabled=index+offset<0||index+offset>=records[kind].length;button.onclick=()=>{[records[kind][index],records[kind][index+offset]]=[records[kind][index+offset],records[kind][index]];render();};group.append(button);}
      const remove=document.createElement('button');remove.type='button';remove.className='secondary';remove.textContent='Remove entry';remove.onclick=()=>{records[kind].splice(index,1);render();};group.append(remove);element('historyRows').append(group);
    });
  }
  element('historyReload').onclick=async()=>{try{const latest=await get();records=structuredClone(latest.profile.application_history||{employment:[],education:[]});records.employment||=[];records.education||=[];baseline=JSON.stringify(latest.profile.application_history||{});render();element('historySave').disabled=false;element('historyStatus').textContent='Loaded private history. Edits remain local until Save.';}catch(error){element('historyStatus').textContent=error.message;}};
  for(const [id,kind] of [['historyAddWork','employment'],['historyAddEducation','education']])element(id).onclick=()=>{if(baseline===null){element('historyStatus').textContent='Load saved history before adding entries.';return;}if(records[kind].length>=20)return;records[kind].push({id:crypto.randomUUID(),confirmed:false});render();};
  element('historySave').onclick=async()=>{
    element('historySave').disabled=true;
    try{
      const latest=await get();if(JSON.stringify(latest.profile.application_history||{})!==baseline)throw Error('History changed elsewhere. Load saved history before saving to avoid overwriting it.');
      latest.profile.application_history=records;
      const response=await fetch('/api/profile',{method:'POST',headers:{'Content-Type':'application/json','If-Match':latest.etag},body:JSON.stringify(latest.profile)});const result=await response.json();if(!response.ok)throw Error(result.detail||'History save failed');
      baseline=JSON.stringify(records);
      if(typeof state!=='undefined'){const editor=document.getElementById('profileEditor'),dirty=editor&&state.profile&&editor.value!==JSON.stringify(state.profile,null,2);if(!dirty){state.profile=structuredClone(latest.profile);state.profileRevision=response.headers.get('ETag');if(editor)editor.value=JSON.stringify(state.profile,null,2);}}
      element('historyStatus').textContent='History saved. Paired extensions load it automatically. Existing employer answers remain untouched.';
    }catch(error){element('historyStatus').textContent=error.message;}finally{element('historySave').disabled=false;}
  };
})();
