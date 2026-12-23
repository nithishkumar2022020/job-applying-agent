"use strict";
(() => {
  const booleanValue=value=>{
    if(typeof value==='boolean')return value;
    if(/^(true|on|yes|checked)$/i.test(String(value)))return true;
    if(/^(false|off|no|unchecked)$/i.test(String(value)))return false;
    throw Error('Use an explicit true or false value for a checkbox.');
  };
  function choice(options,value){
    const exact=options.filter(option=>!option.disabled&&option.value===String(value));
    const matches=exact.length?exact:options.filter(option=>!option.disabled&&option.label.trim().toLowerCase()===String(value).trim().toLowerCase());
    if(matches.length!==1)throw Error('Choose one exact available dropdown option; ambiguous values are not guessed.');
    return matches[0].value;
  }
  let sequence=0;
  function label(element){
    const source=element.getAttribute('aria-label')||[...(element.labels||[])].map(item=>item.textContent).join(' ')||element.textContent||element.id;
    return String(source).replace(/\s+/g,' ').trim().slice(0,180);
  }
  function token(element){
    if(element.id)return element.id;
    const group=element.closest('#states,#categories,#modes');
    if(group&&element.type==='checkbox')return group.id+':'+element.value;
    if(!element.dataset.roleatlasControl)element.dataset.roleatlasControl='generated-'+(++sequence);
    return element.dataset.roleatlasControl;
  }
  function find(target){
    if(typeof target!=='string'||target.length>200)throw Error('Invalid website control reference.');
    const direct=document.getElementById(target);
    if(direct)return direct;
    const separator=target.indexOf(':');
    if(separator>0&&['states','categories','modes'].includes(target.slice(0,separator))){
      return [...document.getElementById(target.slice(0,separator)).querySelectorAll('input[type=checkbox]')].find(input=>input.value===target.slice(separator+1));
    }
    return [...document.querySelectorAll('[data-roleatlas-control]')].find(element=>element.dataset.roleatlasControl===target);
  }
  function manualReason(element){
    const text=label(element);
    if(['file','password','hidden'].includes(element.type))return 'This file, secret or hidden control requires direct user interaction.';
    if(/truth|confirmed|reviewed|consent|agree/i.test(element.id)||element.type==='checkbox'&&/\b(?:i confirm|i personally|i reviewed|i agree|consent|truthful)\b/i.test(text))return 'This is a personal confirmation or consent decision. Review and operate it yourself.';
    if(element.tagName==='BUTTON'&&(/approve|confirm|submit/i.test(element.id)||/\b(?:approve|confirm|submit|send (?:email|mail|message|application))\b/i.test(text)))return 'This approval/submission control requires a separate direct user decision.';
    return '';
  }
  function allowed(element){
    return Boolean(element&&element.matches('button,input,select,textarea,a[href]')&&!element.closest('#siteAssistant')&&element.id!=='siteAssistantLauncher'&&!element.closest('.icon-defs'));
  }
  function describe(element){
    return {target:token(element),label:label(element),tab:element.closest('.tab')?.id||null,
      type:element.tagName==='SELECT'?'select':element.tagName==='TEXTAREA'?'textarea':element.tagName==='A'?'link':element.type||'button',
      disabled:Boolean(element.disabled),manual_reason:manualReason(element),
      options:element.tagName==='SELECT'?[...element.options].map(option=>({value:option.value,label:option.label,disabled:option.disabled})):undefined,
      min:element.min||undefined,max:element.max||undefined,step:element.step||undefined};
  }
  function catalogue(){return [...document.querySelectorAll('button,input,select,textarea,a[href]')].filter(allowed).map(describe);}
  function snapshot(values,request='',activeTab=null){
    const words=String(request).toLowerCase().match(/[\p{L}\p{N}]+/gu)||[];
    const terms=[...new Set(words.filter(word=>word.length>2&&!['the','and','please','could','would','with','this','that','for','from'].includes(word)))];
    const score=value=>terms.reduce((total,term)=>total+(String(value).toLowerCase().includes(term)?1:0),0);
    const ranked=values.map((item,index)=>({item,index,score:score(item.label+' '+item.target+' '+(item.tab||''))*10+Number(item.tab===activeTab)})).sort((first,second)=>second.score-first.score||first.index-second.index);
    const result=[],targets=new Set();let bytes=2;
    for(const {item} of ranked){
      if(result.length>=160)break;
      if(typeof item.target!=='string'||item.target.length>200||targets.has(item.target))continue;
      const value={};
      for(const key of ['target','label','type','tab','disabled','manual_reason','min','max','step'])if(item[key]!==undefined)value[key]=item[key];
      if(Array.isArray(item.options)){
        const available=item.options.filter(option=>typeof option.value==='string'&&option.value.length<=200&&typeof option.label==='string'&&option.label.length<=200);
        const choices=available.map((option,index)=>({option,index,score:score(option.label+' '+option.value)})).sort((first,second)=>second.score-first.score||first.index-second.index);
        value.options=choices.slice(0,100).map(({option})=>({value:option.value,label:option.label,disabled:Boolean(option.disabled)}));
        value.options_total=item.options.length;
        value.options_truncated=value.options.length<value.options_total;
      }
      let size=new TextEncoder().encode(JSON.stringify(value)).length+1;
      while(bytes+size>24000&&value.options?.length){
        value.options.pop();value.options_truncated=true;
        size=new TextEncoder().encode(JSON.stringify(value)).length+1;
      }
      if(bytes+size>24000)continue;
      result.push(value);targets.add(item.target);bytes+=size;
    }
    return result;
  }
  function fingerprint(element){
    return JSON.stringify({tag:element.tagName,type:element.type,label:label(element),disabled:Boolean(element.disabled),
      value:element.type==='checkbox'||element.type==='radio'?element.checked:element.value,
      href:element.tagName==='A'?element.href:undefined,
      options:element.tagName==='SELECT'?[...element.options].map(option=>[option.value,option.label,option.disabled]):undefined});
  }
  function prepare(action){
    const element=find(action.target);
    if(!allowed(element))throw Error('This control is unavailable. Use Show controls to choose a current reference.');
    const description=describe(element);
    if(element.disabled)throw Error('This control is disabled. Complete its existing prerequisites first.');
    if(action.operation==='set'&&!element.matches('input,select,textarea'))throw Error('This control does not accept a value.');
    if(action.operation==='click'&&element.matches('input:not([type=button]):not([type=submit]),textarea,select'))throw Error('Use Set with an explicit value instead of an ambiguous click.');
    if(element.readOnly&&action.operation==='set')throw Error('This field is read-only.');
    if(action.operation==='set'&&!description.manual_reason){
      if(element.tagName==='SELECT')choice([...element.options].map(option=>({value:option.value,label:option.label,disabled:option.disabled})),action.value);
      if(element.type==='checkbox')booleanValue(action.value);
    }
    return {action,element,description,signature:fingerprint(element)};
  }
  function execute(prepared,reveal){
    const {action,element,description,signature}=prepared;
    if(!element.isConnected||find(action.target)!==element||fingerprint(element)!==signature)throw Error('The control or its value changed after preview. Create a fresh preview.');
    if(description.tab&&typeof reveal==='function')reveal(description.tab);
    if(description.manual_reason){element.scrollIntoView({block:'center'});return {state:'manual_required',message:description.manual_reason+' Control: '+description.label};}
    if(action.operation==='click'){
      if(element.tagName==='A'){
        const url=new URL(element.href);
        if(!['http:','https:'].includes(url.protocol))throw Error('Only ordinary HTTP(S) website links are supported.');
      }
      element.click();
      return {state:'dispatched',message:'Dispatched '+description.label+'. Its existing control owns validation and progress; downstream completion is not assumed.'};
    }
    const previous=element.value,previousChecked=element.checked;
    if(element.type==='checkbox')element.checked=booleanValue(action.value);
    else if(element.type==='radio')throw Error('Radio choices require a dedicated group mapping; select the option directly.');
    else if(element.tagName==='SELECT')element.value=choice([...element.options].map(option=>({value:option.value,label:option.label,disabled:option.disabled})),action.value);
    else {
      const value=String(action.value);
      if(element.type==='number'&&(value.trim()===''||!Number.isFinite(Number(value))))throw Error('Supply an explicit finite number in the units shown by the field.');
      if(element.type==='date'&&!/^\d{4}-\d{2}-\d{2}$/.test(value))throw Error('Use YYYY-MM-DD for this date field.');
      if(element.maxLength>=0&&value.length>element.maxLength)throw Error('This answer exceeds the control’s length limit.');
      element.value=value;
      if(value&&element.value!==value&&element.type!=='number'){element.value=previous;throw Error('This value cannot be represented exactly by the control.');}
    }
    if(element.checkValidity&&!element.checkValidity()){
      element.value=previous;element.checked=previousChecked;
      throw Error('Value fails the control’s required format, numeric range or step. No rounding or unit conversion was performed.');
    }
    element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}));
    return {state:'ui_applied',message:'Updated '+description.label+' in the website. This is a field edit, not a saved profile, submitted form or applied filter until its separate control succeeds.'};
  }
  const exported={booleanValue,choice,catalogue,snapshot,prepare,execute};
  if(typeof module!=='undefined')module.exports=exported;
  else globalThis.RoleAtlasSiteControls=exported;
})();
