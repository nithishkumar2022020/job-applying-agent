(() => {
  const target=document.getElementById('action-slot');if(!target)return;
  let busy=false,tab=null,stopped=false;
  const panel=document.createElement('details');panel.id='wizard-assistant';panel.innerHTML='<summary>Assist through supported application steps</summary><p>Fill compatible saved facts, then use Next only when required native fields are valid and an explicit upcoming wizard step exists. Stops for missing answers, uploads, consent, unsupported controls, URL changes or final review. Maximum five Next clicks. Does not add/delete history rows or click final Submit.</p><label><input id="wizard-approve" type="checkbox">I approve entering saved facts and advancing these supported steps. The employer may autosave them. Final submission stays mine.</label><button id="wizard-run" class="secondary">Complete supported steps</button><button id="wizard-stop" class="quiet">Stop step assistance</button><p id="wizard-status" role="status"></p>';
  target.after(panel);const element=id=>document.getElementById(id),status=text=>element('wizard-status').textContent=text;
  element('wizard-run').onclick=async()=>{
    if(busy||filling||finalBusy||!element('wizard-approve').checked){status('Approve the bounded step-assistance scope first.');return;}
    if(!await syncProfile())return;if(!profile){status('Connect your saved profile first.');return;}
    busy=true;filling=true;stopped=false;element('wizard-run').disabled=true;
    try{
      tab=await activeTab();invalidate();
      await chrome.scripting.executeScript({target:{tabId:tab.id},files:['rules.js','controls.js','autofill.js','wizard.js']});
      status('Assisting supported steps. Stop remains available; no final submission.');
      let filled=0,steps=0;
      for(let iteration=0;iteration<=5&&!stopped;iteration++){
        const active=await activeTab();if(active.id!==tab.id||active.url!==tab.url)throw Error('Application URL or active tab changed. Review manually.');
        if(!await syncProfile(true)){status('Saved profile changed or could not be refreshed. Step assistance paused; review the latest profile before restarting.');break;}if(stopped)break;
        const output=await chrome.scripting.executeScript({target:{tabId:tab.id},func:request=>RoleAtlasWizard.run(request),args:[{profile,approved:true,max_steps:1,single_step:steps<5}]});
        const result=output[0].result;filled+=result.filled;steps+=result.steps;
        status(filled+' fields filled · '+steps+' Next clicks · '+(stopped?'Stopped. Review the current employer page.':result.message)+(result.missing?.length?' Remaining: '+result.missing.join('; '):''));
        if(result.state!=='step_advanced'||steps>=5)break;
      }
    }catch(error){status(error.message+' Review the employer page; nothing is marked submitted.');}
    finally{busy=false;filling=false;element('wizard-run').disabled=false;element('wizard-approve').checked=false;invalidate();showProfile();}
  };
  element('wizard-stop').onclick=async()=>{stopped=true;if(!tab)return;try{await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>globalThis.RoleAtlasWizard?.cancel()});status('Stop requested. Review any step already advanced.');}catch(error){status(error.message);}};
})();
