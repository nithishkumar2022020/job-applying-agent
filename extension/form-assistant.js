(() => {
  if(globalThis.RoleAtlasFormDetector)return;
  let observer=null,timer=null,notice=null,last='',stopped=false;
  const landmarks='form,[role="form"],[data-automation-id="applyFlow"],[data-automation-id="applyFlowPage"],[data-automation-id="applicationPage"],[data-automation-id="jobApplicationPage"]';
  const visible=element=>{const bounds=element.getBoundingClientRect();return bounds.width>1&&bounds.height>1&&bounds.top<innerHeight&&bounds.bottom>0&&getComputedStyle(element).visibility!=='hidden'&&!element.closest('[hidden],[inert],[aria-hidden="true"]');};
  function application() {
    if(window.top!==window||document.visibilityState!=='visible'||[...document.querySelectorAll('input[type="password"]')].some(visible))return false;
    for(const container of [...document.querySelectorAll(landmarks)].slice(0,30)){
      const fields=[...container.querySelectorAll('input:not([type="hidden"]),textarea,select')].filter(visible);
      if(fields.length<2)continue;
      const text=[...container.querySelectorAll('h1,h2,h3,legend,label,button')].slice(0,80).map(element=>element.textContent.slice(0,150)).join(' ');
      if(container.hasAttribute('data-automation-id')||/resume|curriculum vitae|job application|submit application|work experience|education history/i.test(text)||container.querySelector('input[type="file"]')&&/apply|application/i.test(document.title))return true;
    }
    return false;
  }
  function show() {
    if(notice?.isConnected)return;
    notice=document.createElement('div');notice.id='roleatlas-form-assistant';notice.setAttribute('role','status');
    Object.assign(notice.style,{position:'fixed',bottom:'20px',right:'20px',zIndex:'2147483647',maxWidth:'min(360px,90vw)'});
    const root=notice.attachShadow({mode:'closed'});
    const box=document.createElement('div');box.style.cssText='padding:16px;border-radius:12px;background:#202428;color:#f0f2f3;box-shadow:0 8px 28px #0005;font:14px/1.5 system-ui';
    const text=document.createElement('p');text.textContent='RoleAtlas found an application form. Review your saved details in the assistant; nothing is filled or submitted automatically.';
    const open=document.createElement('button');open.textContent='Open assistant';open.onclick=()=>chrome.runtime.sendMessage({type:'roleatlas-open-assistant'}).then(result=>{if(!result?.opened)text.textContent='Your browser blocked automatic opening. Click the RoleAtlas toolbar icon. No answers were changed.';}).catch(()=>{text.textContent='Reload this page after updating the extension, or use its toolbar icon.';});
    const dismiss=document.createElement('button');dismiss.textContent='Dismiss';dismiss.onclick=()=>notice.remove();
    box.append(text,open,dismiss);root.append(box);document.documentElement.append(notice);
  }
  async function detect() {
    if(stopped||!application())return;
    const shape=[...document.querySelectorAll(landmarks)].slice(0,30).flatMap(root=>[...root.querySelectorAll('h1,h2,legend,input,select')]).slice(0,80).map(node=>[node.tagName,node.type||'',node.name||'',node.matches('h1,h2,legend')?node.textContent.slice(0,120):'']);
    const signature=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(shape))))].map(value=>value.toString(16).padStart(2,'0')).join('');
    const key=location.href+signature;if(last===key||stopped)return;
    last=key;show();
    try {await chrome.runtime.sendMessage({type:'roleatlas-form-detected',form_signature:signature});}catch{}
  }
  function schedule(){if(stopped)return;clearTimeout(timer);timer=setTimeout(detect,300);}
  function stop(){if(stopped)return;stopped=true;observer?.disconnect();clearTimeout(timer);notice?.remove();document.removeEventListener('visibilitychange',schedule);window.removeEventListener('scroll',schedule);globalThis.RoleAtlasFormDetector=null;}
  chrome.runtime.onMessage?.addListener(message=>{if(message?.type==='roleatlas-disable-detector')stop();});
  observer=new MutationObserver(schedule);observer.observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden','aria-hidden','style']});
  document.addEventListener('visibilitychange',schedule);window.addEventListener('scroll',schedule,{passive:true});
  globalThis.RoleAtlasFormDetector={stop};schedule();
})();
