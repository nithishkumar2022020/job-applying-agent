(() => {
  if(globalThis.RoleAtlasReviewedChoice?.api_version===1)return;
  const plans=new WeakMap(),dynamic=new Set(['aria-expanded','aria-controls','aria-owns','aria-activedescendant']);
  const presentation=new Set(['aria-valuetext']);
  let busy=false;
  const text=node=>node.textContent.trim().replace(/\s+/g,' ');
  const attributes=(node,committed=false)=>[...node.attributes].filter(attribute=>!dynamic.has(attribute.name)&&!(committed&&presentation.has(attribute.name))).map(attribute=>[attribute.name,attribute.value]).sort(([left],[right])=>left.localeCompare(right));
  function visible(element){
    if(!element?.isConnected||!element.getClientRects().length)return false;
    const rect=element.getBoundingClientRect();
    if(rect.width<2||rect.height<2)return false;
    for(let parent=element;parent;parent=parent.parentElement){
      const style=getComputedStyle(parent);
      if(parent.hidden||parent.inert||parent.getAttribute('aria-hidden')==='true'||style.display==='none'||style.visibility!=='visible'||Number(style.opacity)===0)return false;
    }
    return true;
  }
  const disabled=element=>element.matches(':disabled')||element.disabled||element.readOnly||Boolean(element.closest('[aria-disabled="true"],[aria-readonly="true"],[inert]'));
  function wrapper(element){return element.closest('[class*="__control"],[class$="-control"]');}
  function usable(element){
    if(!(element instanceof HTMLInputElement)||element.ownerDocument!==document||element.getRootNode()!==document||element.type!=='text'||element.getAttribute('role')!=='combobox'||!visible(element)||disabled(element)||element.multiple||element.hasAttribute('multiple')||element.closest('a,button,[role="button"],[role="link"],[aria-multiselectable="true"]'))return false;
    const control=wrapper(element);
    return !control||control.querySelectorAll('input[role="combobox"]').length===1;
  }
  function vacant(element){
    const control=wrapper(element);
    if(control&&[...control.querySelectorAll('[class*="__multi-value"],[class$="-multiValue"],[class*="__single-value"],[class$="-singleValue"]')].some(node=>text(node)))return false;
    return RoleAtlasControls.comboboxEmpty(element)&&!RoleAtlasControls.selectedDisplay(element);
  }
  function labelText(label){
    const clone=label.cloneNode(true);
    clone.querySelectorAll('input,textarea,select,button,[role="listbox"],[class*="__single-value"],[class$="-singleValue"],[class*="__multi-value"],[class$="-multiValue"]').forEach(node=>node.remove());
    return text(clone);
  }
  function labels(element){
    return [...element.labels||[],...(element.getAttribute('aria-labelledby')||'').trim().split(/\s+/).filter(Boolean).map(identifier=>{
      const matches=[...document.querySelectorAll('[id]')].filter(node=>node.id===identifier);
      if(matches.length!==1)throw Error('The field label is missing or ambiguous.');
      return matches[0];
    })];
  }
  function signature(element,committed=false){
    const form=element.form;
    return JSON.stringify([attributes(element,committed),labels(element).map(labelText),form?[form.getAttribute('action'),form.action,form.getAttribute('method'),form.method,form.getAttribute('target'),form.getAttribute('enctype')]:null]);
  }
  function capture(element){
    return {element,url:location.href,parent:element.parentElement,control:wrapper(element),form:element.form,labels:labels(element),signature:signature(element),committedSignature:signature(element,true),created:Date.now()};
  }
  function checked(state,guard,committed=false){
    if(typeof guard!=='function'||guard()!==true)throw Error('The caller safety guard stopped this choice.');
    const element=state.element;
    if(location.href!==state.url||!usable(element)||element.parentElement!==state.parent||wrapper(element)!==state.control||element.form!==state.form||Date.now()-state.created>300000)throw Error('The field or page changed. Review it again.');
    const currentLabels=labels(element);
    if(currentLabels.length!==state.labels.length||currentLabels.some((label,index)=>label!==state.labels[index])||signature(element,committed)!==(committed?state.committedSignature:state.signature))throw Error('The field metadata changed. Review it again.');
    if(!committed&&!vacant(element))throw Error('An existing answer or selected value will not be overwritten.');
  }
  const linkValues=element=>[element.getAttribute('aria-controls'),element.getAttribute('aria-owns')];
  function linkIdentifier(values){
    const identifiers=values.filter(value=>value?.trim()).map(value=>value.trim().split(/\s+/).filter(Boolean));
    if(identifiers.some(items=>items.length!==1)||new Set(identifiers.flat()).size>1)throw Error('The menu association is ambiguous.');
    return identifiers[0]?.[0]||null;
  }
  function ownedList(element){
    const identifier=linkIdentifier(linkValues(element));
    if(!identifier)return null;
    const matches=[...document.querySelectorAll('[id]')].filter(node=>node.id===identifier);
    if(matches.length>1||matches.length===1&&matches[0].getAttribute('role')!=='listbox')throw Error('The linked listbox identity is ambiguous.');
    const owners=[...document.querySelectorAll('[aria-controls],[aria-owns]')].filter(node=>linkValues(node).some(value=>(value||'').trim().split(/\s+/).includes(identifier)));
    if(owners.length!==1||owners[0]!==element)throw Error('The listbox is not uniquely owned by this field.');
    const box=RoleAtlasControls.linkedList(element);
    if(matches.length===1&&box!==matches[0])throw Error('The linked listbox changed.');
    return box;
  }
  function phase(state,guard){
    const element=state.element;
    let values=linkValues(element),locked=linkIdentifier(values)?JSON.stringify(values):null,failed=false,committed=false,box=null;
    const pending=[];
    const observer=new MutationObserver(records=>pending.push(...records));
    observer.observe(element,{attributes:true,attributeOldValue:true});
    function check(){
      checked(state,guard,committed);
      const records=[...pending.splice(0),...observer.takeRecords()];
      for(let index=0;index<records.length;index++){
        const record=records[index],name=record.attributeName;
        if(!dynamic.has(name)&&!(committed&&presentation.has(name)))failed=true;
        if(!['aria-controls','aria-owns'].includes(name))continue;
        const following=records.slice(index+1).find(item=>item.attributeName===name);
        values[name==='aria-controls'?0:1]=following?following.oldValue:element.getAttribute(name);
        const identifier=linkIdentifier(values),current=JSON.stringify(values);
        if(committed&&!identifier)continue;
        if(locked===null&&identifier)locked=current;
        else if(locked!==null&&current!==locked)failed=true;
      }
      if(failed)throw Error('The field or menu association changed during this operation.');
      const current=JSON.stringify(linkValues(element));
      if(!(committed&&!linkIdentifier(linkValues(element)))&&locked!==null&&current!==locked)throw Error('The menu association changed.');
      const currentBox=ownedList(element);
      if(box&&currentBox&&currentBox!==box)throw Error('The menu was replaced during this operation.');
      if(currentBox&&visible(currentBox))box=currentBox;
      return currentBox;
    }
    return {check,commit:()=>{committed=true;},close:()=>observer.disconnect()};
  }
  function safeOption(option){
    if(option.matches('a,area,input,select,textarea,form,iframe,object,embed,details,summary,[role="link"],[role="button"],[contenteditable="true"]')||option.closest('a,label,summary,[role="link"],[contenteditable="true"]'))return false;
    const button=option.closest('button');
    if(button&&(button!==option||!button.hasAttribute('type')||button.type!=='button'))return false;
    if(option.parentElement?.closest('[role="button"]'))return false;
    return !option.querySelector('a,area,button,input,select,textarea,form,label,summary,iframe,object,embed,[role="button"],[role="link"],[contenteditable="true"],[onclick],[onmousedown],[onpointerdown],[tabindex]');
  }
  function options(box){
    if(box.getAttribute('aria-multiselectable')==='true'||box.querySelector('[role="listbox"]'))throw Error('Nested or multi-select menus need manual completion.');
    const nodes=[...box.querySelectorAll('[role="option"]')];
    if(nodes.length>50)throw Error('This menu exceeds the 50-option review limit.');
    if(!nodes.length)return null;
    const items=nodes.map(node=>{
      if(node.closest('[role="listbox"]')!==box||!visible(node)||disabled(node)||!safeOption(node)||node.getAttribute('aria-selected')==='true')throw Error('Hidden, disabled, occupied or actionable options need manual completion.');
      const value=text(node);
      if(!value)throw Error('An option has no reviewable text.');
      return {node,text:value,disabled:false};
    });
    if(new Set(items.map(item=>item.text)).size!==items.length)throw Error('Duplicate option text is ambiguous.');
    return items;
  }
  const optionSignature=items=>JSON.stringify(items.map(item=>[item.text,item.disabled]));
  const preventSubmit=event=>{event.preventDefault();event.stopImmediatePropagation();};
  async function pause(operation,deadline){
    operation.check();
    await new Promise(resolve=>setTimeout(resolve,Math.max(0,Math.min(30,deadline-Date.now()))));
    operation.check();
  }
  async function open(state,operation,deadline){
    let box=operation.check();
    if(!box||!visible(box)){
      state.element.focus({preventScroll:true});
      box=operation.check();
      if(!box||!visible(box)){
        state.element.click();
        operation.check();
      }
    }
    while(Date.now()<deadline){
      box=operation.check();
      if(box&&visible(box)){
        const items=options(box);
        if(items)return {box,items};
      }
      await pause(operation,deadline);
    }
    throw Error('No finite owned menu appeared within the review time limit.');
  }
  async function preview(element,request={}){
    if(busy)return {status:'manual',message:'Another reviewed choice is in progress.'};
    let operation;
    busy=true;
    document.addEventListener('submit',preventSubmit,true);
    try{
      if(!globalThis.RoleAtlasControls||typeof request.guard!=='function')throw Error('A controls adapter and caller safety guard are required.');
      if(request.guard()!==true||!usable(element))throw Error('This is not an available native text combobox.');
      const state=capture(element),deadline=Date.now()+1400;
      checked(state,request.guard);
      operation=phase(state,request.guard);
      const menu=await open(state,operation,deadline);
      operation.check();
      const current=options(menu.box);
      if(!current||current.length!==menu.items.length||current.some((item,index)=>item.node!==menu.items[index].node)||optionSignature(current)!==optionSignature(menu.items))throw Error('The options changed while opening the menu.');
      const plan=Object.freeze(Object.create(null));
      plans.set(plan,{state,box:menu.box,link:JSON.stringify(linkValues(element)),options:optionSignature(current),used:false});
      return {status:'preview',options:current.map(item=>item.text),plan,message:'Menu opened for review and may remain open. No text or answer was entered.'};
    }catch(error){return {status:'manual',message:error instanceof Error?error.message:'Review this choice manually.'};}
    finally{operation?.close();document.removeEventListener('submit',preventSubmit,true);busy=false;}
  }
  async function fill(plan,answer,request={}){
    const saved=plan&&typeof plan==='object'?plans.get(plan):null;
    if(busy||!saved||saved.used||request.approved!==true||typeof request.guard!=='function')return {filled:false,message:'A current local plan, explicit approval and safety guard are required.'};
    let operation;
    busy=true;saved.used=true;
    document.addEventListener('submit',preventSubmit,true);
    try{
      const {state}=saved,deadline=Date.now()+1400;
      checked(state,request.guard);
      if(visible(saved.box)&&(JSON.stringify(linkValues(state.element))!==saved.link||ownedList(state.element)!==saved.box))throw Error('The open reviewed menu association changed. Review it again.');
      if(typeof answer!=='string'||!JSON.parse(saved.options).some(item=>item[0]===answer))throw Error('Choose one exact reviewed option.');
      operation=phase(state,request.guard);
      const menu=await open(state,operation,deadline);
      operation.check();
      const current=options(menu.box);
      if(!current||optionSignature(current)!==saved.options||current.length!==menu.items.length||current.some((item,index)=>item.node!==menu.items[index].node))throw Error('The reviewed options changed. Review the menu again.');
      const matches=current.filter(item=>item.text===answer);
      if(matches.length!==1)throw Error('There is no unique exact reviewed answer.');
      const choice=matches[0].node;
      operation.commit();choice.click();
      while(Date.now()<deadline){
        operation.check();
        const collapsed=(!menu.box.isConnected||!visible(menu.box))&&state.element.getAttribute('aria-expanded')!=='true';
        const display=RoleAtlasControls.selectedDisplay(state.element);
        const selected=display?display===answer:choice.getAttribute('aria-selected')==='true'&&state.element.value===answer;
        if(state.element.getAttribute('aria-invalid')!=='true'&&collapsed&&selected){
          RoleAtlasControls.rememberSelection(state.element);
          return {filled:true,message:'Approved choice selected. Review the application; no navigation or submission was attempted.'};
        }
        await pause(operation,deadline);
      }
      return {filled:false,message:'The option was clicked once, but a committed selection was not verified. Review it manually.'};
    }catch(error){return {filled:false,message:error instanceof Error?error.message:'Selection needs manual review.'};}
    finally{operation?.close();document.removeEventListener('submit',preventSubmit,true);busy=false;}
  }
  globalThis.RoleAtlasReviewedChoice={api_version:1,preview,fill};
})();
