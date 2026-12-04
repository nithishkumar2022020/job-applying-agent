(() => {
  if(globalThis.RoleAtlasControls?.api_version===8){if(typeof module!=='undefined')module.exports=globalThis.RoleAtlasControls;return;}
  const hosts = [
    [/(^|\.)myworkdayjobs\.com$|(^|\.)myworkdaysite\.com$/, 'workday'],
    [/(^|\.)oraclecloud\.com$/, 'oracle'],
    [/(^|\.)successfactors\.(com|eu)$|(^|\.)sapsf\.(com|eu)$|(^|\.)jobs2web\.com$/, 'successfactors'],
    [/(^|\.)smartrecruiters\.com$/, 'smartrecruiters'],
    [/(^|\.)greenhouse\.io$/, 'greenhouse'], [/(^|\.)lever\.co$/, 'lever'],
    [/(^|\.)ashbyhq\.com$/, 'ashby'], [/(^|\.)icims\.com$/, 'icims'],
    [/(^|\.)peoplestrong\.com$/, 'peoplestrong'], [/(^|\.)darwinbox\.(in|com)$/, 'darwinbox'],
    [/(^|\.)keka\.com$/, 'keka'], [/(^|\.)eightfold\.ai$/, 'eightfold']
  ];
  function platform(url, root) {
    try {
      const host = new URL(url).hostname.toLowerCase();
      for (const [pattern, name] of hosts) if (pattern.test(host)) return name;
    } catch {}
    const markers = [['[data-automation-id]', 'workday'], ['oj-input-text,oj-select-single', 'oracle'],
      ['.ph-apply-form,[data-ph-id]', 'phenom'], ['spl-input,spl-select', 'smartrecruiters']];
    for (const [selector, name] of markers) if (root.querySelector(selector)) return name;
    return 'custom';
  }
  function linkedList(element) {
    const identifiers = (element.getAttribute('aria-controls') || element.getAttribute('aria-owns') || '').trim().split(/\s+/).filter(Boolean);
    if (identifiers.length !== 1) return null;
    const matches = [...element.getRootNode().querySelectorAll('[id]')].filter(node => node.id === identifiers[0]);
    return matches.length === 1 && matches[0].getAttribute('role') === 'listbox' ? matches[0] : null;
  }
  function dropdownEmpty(element) {
    const current = element.getAttribute('aria-valuetext');
    if (current?.trim()) return false;
    return /^(?:select|choose|please select)\b/i.test(element.textContent.trim()) || !element.textContent.trim();
  }
  const selections=new WeakMap();
  function selectedDisplay(element){
    const explicit=element.getAttribute('aria-valuetext')?.trim();
    if(explicit&&!/^(?:select|choose|please select)\b/i.test(explicit))return explicit;
    if(!element.matches('input[role="combobox"]'))return '';
    const control=element.closest('[class*="__control"],[class$="-control"]');
    const inputs=control?[...control.querySelectorAll('input[role="combobox"]')]:[];
    if(inputs.length!==1||inputs[0]!==element)return '';
    const values=[...control.querySelectorAll('[class*="__single-value"],[class$="-singleValue"]')].filter(node=>{
      if(!node.getClientRects().length||!node.textContent.trim()||/^(?:select|choose|please select)\b/i.test(node.textContent.trim()))return false;
      for(let parent=node;parent;parent=parent.parentElement){const style=getComputedStyle(parent);if(parent.hidden||parent.getAttribute('aria-hidden')==='true'||style.visibility!=='visible'||style.display==='none'||style.opacity==='0')return false;}
      return true;
    });
    return values.length===1?values[0].textContent.trim():'';
  }
  function comboboxEmpty(element){
    const control=element.closest('[class*="__control"],[class$="-control"]');
    if(control&&[...control.querySelectorAll('[class*="__multi-value"],[class$="-multiValue"]')].some(node=>node.getClientRects().length&&node.textContent.trim()))return false;
    return !element.value?.trim()&&!selectedDisplay(element);
  }
  function rememberSelection(element){
    selections.set(element,{url:location.href,role:element.getAttribute('role'),value:element.value||'',text:element.tagName==='BUTTON'?element.textContent.trim():'',display:selectedDisplay(element)});
  }
  function selectionConfirmed(element){
    if(!element.isConnected||element.getAttribute('aria-invalid')==='true')return false;
    if(selectedDisplay(element))return true;
    const saved=selections.get(element);
    return Boolean(saved&&saved.url===location.href&&saved.role===element.getAttribute('role')&&saved.value===(element.value||'')&&saved.text===(element.tagName==='BUTTON'?element.textContent.trim():'')&&saved.display===selectedDisplay(element));
  }
  function radioGroup(element) {
    if (!element.name || element.type !== 'radio') return [];
    const group = element.closest('fieldset,[role="radiogroup"]');
    if (!group) return [];
    const members = [...element.getRootNode().querySelectorAll('input[type="radio"]')].filter(node => node.name === element.name && node.form === element.form);
    return members.length >= 2 && members.every(node => node.closest('fieldset,[role="radiogroup"]') === group) ? members : [];
  }
  function groupLabel(element) {
    const group = element.closest('fieldset,[role="radiogroup"]');
    if (!group) return '';
    const linked = (group.getAttribute('aria-labelledby') || '').split(/\s+/).map(id => element.getRootNode().getElementById(id)?.textContent || '').join(' ').trim();
    return linked || group.getAttribute('aria-label') || group.querySelector(':scope > legend')?.textContent || '';
  }
  function passiveVerificationBadge(frame){
    try{
      const url=new URL(frame.getAttribute('src')||'',location.href);
      return url.protocol==='https:'&&!url.username&&!url.password&&!url.port&&['www.google.com','www.recaptcha.net','recaptcha.net'].includes(url.hostname)&&/^\/recaptcha\/(?:api2|enterprise)\/anchor$/.test(url.pathname)&&url.searchParams.getAll('size').length===1&&url.searchParams.get('size')==='invisible';
    }catch{return false;}
  }
  function persistedAttachment(field,scope=field.closest('form,[role="form"],dialog,[role="dialog"],[role="tabpanel"]')||document.body){
    return [...scope.querySelectorAll('button,[role="button"]')].some(control=>{
      const caption=(control.getAttribute('aria-label')||control.textContent||'').trim()||(control.getAttribute('title')||'').trim();
      if(!/^(?:remove|delete) (?:file|resume|cv|cover[ -]letter)$/i.test(caption)||!control.getClientRects().length)return false;
      for(let node=control;node;node=node.parentElement){const style=getComputedStyle(node);if(node.hidden||node.inert||node.getAttribute('aria-hidden')==='true'||style.display==='none'||style.visibility!=='visible'||Number(style.opacity)===0)return false;}
      for(let group=control.parentElement;group&&scope.contains(group);group=group.parentElement){
        const fields=[...group.querySelectorAll('input[type="file"]')];
        if(fields.length)return fields.includes(field);
        if(group===scope)break;
      }
      return false;
    });
  }
  function watchAttachments(){
    const snapshot=()=>({files:new Set([...document.querySelectorAll('input[type="file"]')].flatMap(node=>[...node.files||[]])),removals:[...document.querySelectorAll('button,[role="button"]')].filter(node=>{
      const label=(node.getAttribute('aria-label')||node.textContent||'').trim()||(node.getAttribute('title')||'').trim();
      return /^(?:remove|delete) (?:file|resume|cv|cover[ -]letter)$/i.test(label)&&node.getClientRects().length&&getComputedStyle(node).visibility!=='hidden';
    }).length});
    const baseline=snapshot();let detected=false;
    return {changed:()=>{const current=snapshot();detected=detected||current.removals>baseline.removals||[...current.files].some(file=>!baseline.files.has(file));return detected;}};
  }
  const controls = {api_version:8,platform, linkedList, dropdownEmpty, comboboxEmpty,selectedDisplay,rememberSelection,selectionConfirmed,radioGroup, groupLabel,passiveVerificationBadge,persistedAttachment,watchAttachments};
  globalThis.RoleAtlasControls = controls;
  if (typeof module !== 'undefined') module.exports = controls;
})();
