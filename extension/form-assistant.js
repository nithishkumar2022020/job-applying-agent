(() => {
  if(globalThis.RoleAtlasFormDetector||window.top!==window)return;
  let timer,notice,summary,frame,root,last='',stopped=false,inflight=false,passes=0,expanded=false,minimised=false,pageLocation=location.href;
  const landmarks='form,[role="form"],[data-automation-id="applyFlow"],[data-automation-id="applyFlowPage"],[data-automation-id="applicationPage"],[data-automation-id="jobApplicationPage"]';
  const visible=node=>{const bounds=node.getBoundingClientRect();return bounds.width>1&&bounds.height>1&&getComputedStyle(node).visibility!=='hidden'&&!node.closest('[hidden],[inert],[aria-hidden="true"]');};
  function careers(){return /career|recruit|jobs|myworkdayjobs|greenhouse|lever\\.co|ashbyhq|smartrecruiters|taleo|successfactors/i.test(location.hostname+location.pathname+' '+document.title)||[...document.querySelectorAll('h1,h2,a')].slice(0,120).some(node=>/^(careers|open positions|job openings|apply for this job|join our team)$/i.test(node.textContent.trim()));}
  function application(){
    if([...document.querySelectorAll('input[type="password"]')].some(visible))return false;
    return [...document.querySelectorAll(landmarks)].slice(0,30).some(container=>{
      const fields=[...container.querySelectorAll('input:not([type="hidden"]),textarea,select,[role="combobox"]')].filter(visible);
      const text=[...container.querySelectorAll('h1,h2,h3,legend,label,button')].slice(0,80).map(node=>node.textContent.slice(0,150)).join(' ');
      if(/sign in|log in|create (?:an )?account/i.test(text)&&!/job application|submit application/i.test(text))return false;
      if(/contact us|subscribe|newsletter|job alerts|search jobs/i.test(text)&&!/job application|submit application/i.test(text))return false;
      return fields.length>0&&(container.hasAttribute('data-automation-id')||/resume|curriculum vitae|job application|submit application|work experience|education history/i.test(text)||/application|applyForm/i.test(container.id)||fields.length>1&&/\/(?:apply|application)(?:\/|\?|$)/i.test(location.pathname));
    });
  }
  function show(){
    if(notice?.isConnected)return;
    notice=document.createElement('aside');notice.id='roleatlas-form-assistant';notice.setAttribute('aria-label','RoleAtlas application assistant');
    notice.style.cssText='position:fixed;bottom:16px;right:16px;z-index:2147483647;width:min(400px,calc(100vw - 32px));max-height:calc(100vh - 32px)';
    root=notice.attachShadow({mode:'closed'});
    const style=document.createElement('style');style.textContent='*{box-sizing:border-box}.shell{font:13px/1.5 system-ui;color:#25292d;background:white;border:1px solid #d5dadd;border-radius:14px;box-shadow:0 10px 35px #0002;overflow:hidden}header{display:flex;align-items:center;gap:8px;padding:10px 12px}button{font:inherit;border:0;cursor:pointer;background:#a3442d;color:white;border-radius:8px;padding:8px 10px}button.quiet{background:transparent;color:#626a71;margin-left:auto}p{margin:0;padding:0 12px 10px;color:#626a71}iframe{display:block;width:100%;height:min(550px,calc(100vh - 125px));border:0;border-top:1px solid #e5e8e9}[hidden]{display:none!important}';
    const box=document.createElement('div');box.className='shell';const header=document.createElement('header');
    const launcher=document.createElement('button');launcher.textContent='RoleAtlas · Open assistant';launcher.setAttribute('aria-expanded','false');
    launcher.onclick=async()=>{if(expanded){expanded=false;minimised=true;frame.hidden=true;launcher.setAttribute('aria-expanded','false');return;}await send({type:'roleatlas-open-assistant'},true);launcher.setAttribute('aria-expanded',String(expanded));};
    const pause=document.createElement('button');pause.className='quiet';pause.textContent='×';pause.setAttribute('aria-label','Pause assistant for this page');pause.onclick=()=>{globalThis.WranglerApply?.cancel?.();stop();};
    header.append(launcher,pause);summary=document.createElement('p');summary.setAttribute('role','status');summary.textContent='Saved facts first. Unknown answers and submission stay yours.';
    frame=document.createElement('iframe');frame.title='RoleAtlas application assistant';frame.hidden=true;frame.referrerPolicy='no-referrer';
    box.append(header,summary,frame);root.append(style,box);document.documentElement.append(notice);
  }
  async function send(message,open=false){
    try{
      const result=await chrome.runtime.sendMessage(message);
      if(result?.disabled){stop();return;}
      if(!result?.available&&!result?.panel_url)return false;
      show();
      if(Number.isInteger(result.filled))summary.textContent=result.filled+' fields filled · '+(result.required||0)+' scanned required fields need attention'+(result.unsupported?' · '+result.unsupported+' controls need review':'')+' · Documents and final review are separate';
      else if(result.message)summary.textContent=result.message;
      if(result.panel_url?.startsWith(chrome.runtime.getURL('popup.html')+'?panel=')&&(open||!minimised)){
        frame.src=result.panel_url;frame.hidden=false;expanded=true;
        root.querySelector('button').setAttribute('aria-expanded','true');
      }
      return true;
    }catch{if(summary)summary.textContent='Extension updated or unavailable. Reload this employer page; the toolbar assistant is also available.';}
  }
  async function detect(){
    if(stopped||inflight||document.visibilityState!=='visible'||!document.hasFocus())return;
    if(pageLocation!==location.href){pageLocation=location.href;last='';passes=0;minimised=false;}
    const form=application();if(!form&&!careers())return;
    if(!form){if(last!=='careers'){last='careers';await send({type:'roleatlas-careers-detected'});}return;}
    const shape=[...document.querySelectorAll(landmarks)].slice(0,30).flatMap(container=>[...container.querySelectorAll('h1,h2,legend,input,textarea,select,[role="combobox"]')]).slice(0,100).map(node=>[node.tagName,node.type||'',node.name||'',node.id||'',node.required||false,node.getAttribute('aria-label')||'',node.matches('h1,h2,legend')?node.textContent.slice(0,160):[...node.labels||[]].map(label=>label.textContent.trim()).join(' ').slice(0,160)]);
    inflight=true;
    try{
      const signature=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(shape))))].map(value=>value.toString(16).padStart(2,'0')).join('');
      const key=location.href+signature;if(last===key)return;
      if(passes>=12){if(summary)summary.textContent='Automatic rescan limit reached. Use Review fields in the assistant to continue manually.';return;}
      last=key;passes++;if(!await send({type:'roleatlas-form-detected',form_signature:signature}))last='';
    }finally{inflight=false;}
  }
  function schedule(){if(!stopped){clearTimeout(timer);timer=setTimeout(detect,450);}}
  function stop(){stopped=true;observer.disconnect();clearTimeout(timer);notice?.remove();document.removeEventListener('visibilitychange',schedule);window.removeEventListener('popstate',schedule);window.removeEventListener('focus',schedule);globalThis.RoleAtlasFormDetector=null;}
  const observer=new MutationObserver(records=>{if(records.some(record=>record.target!==notice&&!notice?.contains(record.target)))schedule();});
  observer.observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden','aria-hidden','style','aria-required','required','name','disabled']});
  chrome.runtime.onMessage?.addListener(message=>{
    if(message?.type==='roleatlas-disable-detector'){globalThis.WranglerApply?.cancel?.();stop();}
    if(message?.type==='roleatlas-known-preference'&&summary){summary.textContent=message.enabled?'Saved details fill first on detected forms. Unknown answers and submission stay yours.':'Automatic filling paused. Use Fill saved details for a deliberate pass.';if(!message.enabled)globalThis.WranglerApply?.cancel?.();}
    if(message?.type==='roleatlas-assistant-progress'&&summary)summary.textContent=message.filled+' fields filled · '+message.required+' scanned required fields need attention · Documents and final review are separate';
  });
  document.addEventListener('visibilitychange',schedule);window.addEventListener('popstate',schedule);window.addEventListener('focus',schedule);
  globalThis.RoleAtlasFormDetector={stop};schedule();
})();
