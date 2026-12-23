(() => {
  if(globalThis.RoleAtlasApplicationEntry?.api_version===1)return;
  let plan=null,proof=null,attempted=false;
  const visible=node=>{
    if(!node?.isConnected||!node.getClientRects().length)return false;
    const rect=node.getBoundingClientRect();if(rect.width<2||rect.height<2)return false;
    for(let parent=node;parent;parent=parent.parentElement){const style=getComputedStyle(parent);if(parent.hidden||parent.inert||parent.getAttribute('aria-hidden')==='true'||style.display==='none'||style.visibility!=='visible'||Number(style.opacity)===0||style.pointerEvents==='none')return false;}
    return true;
  };
  const label=node=>(node.getAttribute('aria-label')||node.textContent||node.value||'').trim().replace(/\s+/g,' ');
  const headings=()=>JSON.stringify([document.title,[...document.querySelectorAll('h1')].map(node=>node.textContent.trim())]);
  const fields=target=>[...target.querySelectorAll('input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select')];
  const empty=target=>fields(target).filter(node=>node.matches('input:not([type="file"]):not([type="checkbox"]):not([type="radio"]),textarea')).every(node=>!String(node.value||'').trim());
  const handoff=message=>({status:'handoff',message});
  function blocked(){
    if(location.protocol!=='https:'||window.top!==window||document.visibilityState!=='visible')return 'Only a visible HTTPS top-level application is supported.';
    if(/verify (?:that )?you are (?:a )?human|access denied|too many requests|checking your browser|complete (?:the |this )?(?:captcha|security check)/i.test(document.body?.innerText||''))return 'Access verification needs manual action; no form-opening attempt.';
    return null;
  }
  function candidates(){
    return [...document.querySelectorAll('a[href^="#"]')].filter(anchor=>visible(anchor)&&!anchor.hasAttribute('download')&&['','_self'].includes(anchor.getAttribute('target')||'')&&!anchor.closest('form,[role="form"],[disabled],[aria-disabled="true"]')&&/^(?:apply now|apply for this job|start application)$/i.test(label(anchor))).map(anchor=>{
      let identifier;try{identifier=decodeURIComponent(anchor.getAttribute('href').slice(1));}catch{return null;}
      if(!identifier||identifier.length>128)return null;
      const matching=[...document.querySelectorAll('[id]')].filter(node=>node.id===identifier);
      if(matching.length!==1)return null;
      const target=matching[0],controls=fields(target);
      if(controls.length<2||target.querySelector('input[type="password"]'))return null;
      const email=controls.filter(node=>node.type==='email'||/email/i.test(node.name+' '+node.id+' '+[...node.labels||[]].map(item=>item.textContent).join(' ')));
      const names=controls.filter(node=>/first.?name|full.?name|given.?name/i.test(node.name+' '+node.id+' '+node.getAttribute('autocomplete')+' '+[...node.labels||[]].map(item=>item.textContent).join(' ')));
      if(email.length!==1||names.length!==1||email[0]===names[0]||!target.querySelector('button[type="submit"],input[type="submit"]'))return null;
      return {anchor,target,identifier};
    }).filter(Boolean);
  }
  function preview(){
    plan=null;
    const issue=blocked();if(issue)return handoff(issue);
    const found=candidates();
    if(found.some(item=>visible(item.target)))return {status:'not_needed',message:'Application is already visible; no entry click.'};
    if(!found.length)return {status:'not_needed',message:'No supported declarative form opener; existing filling rules remain in control.'};
    if(found.length!==1)return handoff('Multiple application entry links need manual selection.');
    if([...document.querySelectorAll('button,input[type="submit"]')].some(node=>visible(node)&&/submit|send application|complete application|finish/i.test(label(node))))return handoff('A final application control is already visible. Opening another form is not approved.');
    if(attempted)return handoff('An entry click was already attempted in this document. Inspect manually; no retry.');
    const current=found[0];
    if(!empty(current.target))return handoff('The hidden application already contains answers; open and review it manually.');
    plan={...current,token:crypto.randomUUID(),url:location.href,headings:headings(),anchor_html:current.anchor.outerHTML,expires:Date.now()+60000};
    return {status:'preview',token:plan.token,label:label(current.anchor),target_id:current.identifier,message:'Only opens this empty same-document application section; no values, upload or submission.'};
  }
  async function open(request){
    const current=plan;plan=null;
    if(request?.approved!==true||!current||request.token!==current.token||Date.now()>=current.expires||location.href!==current.url||headings()!==current.headings||blocked())return handoff('Entry approval is missing, changed or expired. No click.');
    const fresh=candidates();
    if(fresh.length!==1||fresh[0].anchor!==current.anchor||fresh[0].target!==current.target||visible(current.target)||current.anchor.outerHTML!==current.anchor_html||!empty(current.target))return handoff('Entry link or application contents changed. Review manually.');
    attempted=true;
    current.anchor.click();
    for(let count=0;count<30;count++){
      await new Promise(resolve=>setTimeout(resolve,100));
      const expected=new URL(current.url);expected.hash=encodeURIComponent(current.identifier);
      if(![current.url,expected.href].includes(location.href)||headings()!==current.headings||!current.target.isConnected)return handoff('Opening changed the application identity or URL. Inspect manually; no retry.');
      if(visible(current.target)){
        proof={target:current.target,approved_url:current.url,opened_url:location.href,headings:headings()};
        return {status:'opened',url:location.href,target_id:current.identifier,message:'Empty application section opened; no fields or final control were touched.'};
      }
    }
    return handoff('Application section did not become visible. No repeated click.');
  }
  function allows(approvedUrl,currentUrl){return Boolean(proof&&proof.approved_url===approvedUrl&&proof.opened_url===currentUrl&&location.href===currentUrl&&proof.headings===headings()&&visible(proof.target));}
  globalThis.RoleAtlasApplicationEntry={api_version:1,preview,open,allows,cancel:()=>{plan=null;}};
})();
