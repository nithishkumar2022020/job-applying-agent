(() => {
  const digest=async value=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))].map(part=>part.toString(16).padStart(2,'0')).join('');
  const normal=value=>String(value||'').trim().toLowerCase().replace(/\s+/g,' ');
  const running=record=>record&&['ready','executing','waiting'].includes(record.phase);
  function create(api,options={}){
    const flights=new Set(),pending=new Set(),halted=new Set(),starting=new Set(),writes=new Map(),documentPlans=new Map(),clock=options.now||Date.now,key=tabId=>'roleatlasWizard'+tabId;
    const read=async tabId=>(await api.storage.session.get(key(tabId)))[key(tabId)];
    async function write(record){
      const task=(writes.get(record.tab_id)||Promise.resolve()).catch(()=>{}).then(async()=>{
        if(running(record)&&halted.has(record.tab_id))return false;
        await api.storage.session.set({[key(record.tab_id)]:record});return true;
      });
      writes.set(record.tab_id,task);
      try{return await task;}finally{if(writes.get(record.tab_id)===task)writes.delete(record.tab_id);}
    }
    const summary=record=>record?{phase:record.phase,message:record.message||'',filled:record.filled,steps:record.clicks,rows_added:record.rows_added,approved_answers_filled:record.approved_answers_filled||0,documents_attached:record.documents_attached||0,uploads_attempted:record.uploads_attempted||0,missing:record.missing||[],ready_for_manual_review:record.phase==='finished'&&!record.missing?.length,running:running(record)}:{phase:'idle',running:false};
    async function pause(record,message){halted.add(record.tab_id);record.phase='paused';record.message=message;record.pending=null;await write(record);return summary(record);}
    async function active(tabId,origin){
      const [tab]=await api.tabs.query({active:true,lastFocusedWindow:true});
      if(tab?.id!==tabId)throw Error('Application tab is no longer active. Review before restarting.');
      const url=new URL(tab.url);
      if(url.protocol!=='https:'||url.port||url.username||url.password||origin&&url.origin!==origin)throw Error('Application origin changed or is unsupported. Review manually.');
      if(api.windows?.get&&!(await api.windows.get(tab.windowId)).focused)throw Error('Application window is not focused. Review before restarting.');
      if(!await api.permissions.contains({origins:[url.origin+'/*']}))throw Error('Browser access is not granted for this application.');
      const settings=await api.storage.local.get('roleatlasDisabledSites');
      if((settings.roleatlasDisabledSites||[]).includes(url.origin))throw Error('Assistant is disabled on this site.');
      return tab;
    }
    async function loadProfile(){
      if(options.profile)return options.profile();
      const saved=await api.storage.local.get('roleatlasConnection');
      if(!saved.roleatlasConnection?.token)throw Error('Connect the local profile service before starting reload-safe assistance.');
      const response=await fetch('http://127.0.0.1:8011/api/extension-sync/profile',{headers:{Authorization:'Bearer '+saved.roleatlasConnection.token,'X-RoleAtlas-Extension':api.runtime.id},credentials:'omit',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(5000)});
      if(!response.ok)throw Error('Saved profile unavailable. Start the backend or reconnect.');
      return response.json();
    }
    async function context(tabId){
      await api.scripting.executeScript({target:{tabId},files:['rules.js','controls.js','autofill.js','wizard.js']});
      const output=await api.scripting.executeScript({target:{tabId},func:()=>RoleAtlasWizard.navigationContext()});
      if(!output[0]?.result?.document_nonce)throw Error('Application context is unavailable. Review manually.');
      return output[0].result;
    }
    async function answerRequest(path,body){
      if(!/^\/api\/agent\/answers\/draft(?:\/[a-f0-9]{32})?$/.test(path))throw Error('Unsupported answer-service request.');
      if(options.request)return options.request(path,body);
      const saved=await api.storage.local.get('roleatlasConnection');
      if(!saved.roleatlasConnection?.token)throw Error('Connect the local profile service before reusing approved answers.');
      const response=await fetch('http://127.0.0.1:8011'+path,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+saved.roleatlasConnection.token,'X-RoleAtlas-Extension':api.runtime.id,...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{}),credentials:'omit',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000)});
      if(!response.ok)throw Error('Approved answers unavailable or changed. Review remaining questions manually.');
      return response.json();
    }
    async function documentRequest(action,body,binary=false){
      const paths={catalogue:'/api/extension-documents/catalogue',file:'/api/extension-documents/file',check:'/api/documents/approval-check'};
      if(!paths[action])throw Error('Unsupported document request.');
      if(options.documentRequest)return options.documentRequest(action,body,binary);
      const saved=await api.storage.local.get('roleatlasConnection');
      if(!saved.roleatlasConnection?.token)throw Error('Connect your local profile before preparing approved uploads.');
      const response=await fetch('http://127.0.0.1:8011'+paths[action],{method:'POST',headers:{Authorization:'Bearer '+saved.roleatlasConnection.token,'X-RoleAtlas-Extension':api.runtime.id,'Content-Type':'application/json'},body:JSON.stringify(body),credentials:'omit',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(20000)});
      if(!response.ok)throw Error('Document approval unavailable, changed or revoked. Review current PDFs on the website.');
      if(!binary)return response.json();
      const bytes=new Uint8Array(await response.arrayBuffer());
      if(!bytes.length||bytes.length>10*1024*1024)throw Error('Approved PDF exceeds the permitted size.');
      return Array.from(bytes);
    }
    async function documentPreview(message,tabId){
      if(flights.has(tabId)||running(await read(tabId)))throw Error('Stop the current run before preparing a new upload preview.');
      if(typeof message.approval_id!=='string'||message.approval_id.length>300)throw Error('Choose approved website documents first.');
      const tab=await active(tabId),profile=await loadProfile(),view=await context(tabId);
      const catalogue=await documentRequest('catalogue',{form_url:tab.url});
      const selected=catalogue.documents?.find(item=>!item.needs_binding&&item.receipt?.approval_id===message.approval_id);
      if(!selected)throw Error('Approve and bind the exact company/job documents to this form before preparing uploads.');
      await api.scripting.executeScript({target:{tabId},files:['attachment.js','document-runner.js']});
      const output=await api.scripting.executeScript({target:{tabId},func:receipt=>RoleAtlasDocumentRun.preview(receipt),args:[selected.receipt]});
      const result=output[0]?.result;
      if(result?.status!=='preview')throw Error(result?.message||'No supported PDF upload preview.');
      const current=await active(tabId);
      if(current.url!==tab.url||(await context(tabId)).document_nonce!==view.document_nonce)throw Error('Application changed during upload preview.');
      documentPlans.set(tabId,{...result,url_hash:await digest(tab.url),document_nonce:view.document_nonce,revision:profile.revision,receipt:selected.receipt,claimed:false});
      return {...result,company:selected.company,title:selected.title};
    }
    async function fillApprovedDocuments(record){
      const plan=documentPlans.get(record.tab_id);
      if(!plan||plan.token!==record.document_token||!plan.claimed||plan.expires_at<=clock()||plan.document_nonce!==record.document_nonce||plan.url_hash!==record.url_hash||plan.revision!==record.revision)throw Error('Upload preview expired or this page changed. Prepare a fresh exact-field preview.');
      for(const field of plan.fields){
        const tab=await sameApplication(record);
        const catalogue=await documentRequest('catalogue',{form_url:tab.url});
        const receipt=catalogue.documents?.find(item=>!item.needs_binding&&item.receipt?.approval_id===plan.receipt.approval_id)?.receipt;
        if(!receipt||JSON.stringify(receipt)!==JSON.stringify(plan.receipt))throw Error('Approved document metadata changed. Prepare a fresh preview.');
        const bytes=await documentRequest('file',{approval_id:receipt.approval_id,form_url:tab.url,variant:field.variant},true);
        await sameApplication(record);
        const prepared=await api.scripting.executeScript({target:{tabId:record.tab_id},func:request=>RoleAtlasDocumentRun.prepare(request),args:[{token:plan.token,variant:field.variant,receipt,bytes}]});
        const preview=prepared[0]?.result;
        if(preview?.status!=='preview')throw Error(preview?.message||'Approved PDF could not be prepared for the exact field.');
        const metadata=Object.fromEntries(['approval_id','variant','job_url','sha256','filename'].map(name=>[name,preview[name]]));
        const approval=await documentRequest('check',metadata);
        if(approval?.valid!==true)throw Error('Current backend document approval was denied.');
        const current=await loadProfile();if(current.revision!==record.revision)throw Error('Saved profile changed before upload.');
        await sameApplication(record);
        record=await read(record.tab_id);if(!running(record))return;
        if((record.uploads_attempted||0)>=2)throw Error('Approved upload attempt limit reached.');
        record.uploads_attempted=(record.uploads_attempted||0)+1;if(!await write(record))return;
        const uploaded=await api.scripting.executeScript({target:{tabId:record.tab_id},func:request=>RoleAtlasDocumentRun.attach(request),args:[{token:plan.token,variant:field.variant,attachment_token:preview.token,approved:true,approval}]});
        const result=uploaded[0]?.result;
        if(result?.status!=='attached_unconfirmed')throw Error(result?.message||'Upload result is unknown. No automatic retry.');
        record=await read(record.tab_id);if(!running(record))return;
        record.documents_attached=(record.documents_attached||0)+1;if(!await write(record))return;
      }
      documentPlans.delete(record.tab_id);record.document_token=null;await write(record);
    }
    async function sameApplication(record){
      const saved=await read(record.tab_id);
      if(halted.has(record.tab_id)||saved?.id!==record.id||saved.phase!=='executing'||clock()>record.expires)throw Error('Answer assistance was stopped or expired.');
      const tab=await active(record.tab_id,record.origin);
      if(await digest(tab.url)!==record.url_hash||(await context(record.tab_id)).document_nonce!==record.document_nonce)throw Error('Application changed while loading approved answers.');
      return tab;
    }
    async function fillApprovedAnswers(record){
      const tab=await sameApplication(record);
      await api.scripting.executeScript({target:{tabId:record.tab_id},files:['answer-runtime.js']});
      const scanned=await api.scripting.executeScript({target:{tabId:record.tab_id},func:()=>RoleAtlasAnswerRuntime.scan()});
      const scan=scanned[0]?.result;
      if(!scan?.fields?.length)return {filled:0};
      if(scan.url!==tab.url||!scan.token)throw Error('Unanswered-field scan changed. Review manually.');
      const draft=await answerRequest('/api/agent/answers/draft',{form_url:tab.url,fields:scan.fields,reuse_approved:true});
      if(!/^[a-f0-9]{32}$/.test(draft.id||''))throw Error('Invalid approved-answer response.');
      if(draft.url!==tab.url)throw Error('Answer draft belongs to a different application.');
      if(!draft.answers?.some(answer=>answer.state==='approved'&&answer.review_required===false&&answer.requires_fresh_review!==true))return {filled:0};
      const current=await loadProfile();if(current.revision!==record.revision)throw Error('Saved profile changed while loading approved answers.');
      await sameApplication(record);
      const fresh=await answerRequest('/api/agent/answers/draft/'+draft.id);
      if(fresh.url!==tab.url)throw Error('Approved answer application changed.');
      if(!fresh.answers?.some(answer=>answer.state==='approved'&&answer.review_required===false&&answer.requires_fresh_review!==true))return {filled:0};
      await sameApplication(record);
      const output=await api.scripting.executeScript({target:{tabId:record.tab_id},func:request=>RoleAtlasAnswerRuntime.fill(request),args:[{token:scan.token,draft:{url:fresh.url,answers:fresh.answers.filter(answer=>answer.state==='approved'&&answer.review_required===false&&answer.requires_fresh_review!==true)},approved:true}]});
      const result=output[0]?.result;
      if(!Array.isArray(result?.filled))throw Error('Approved-answer fill did not return a result. Review manually.');
      return {filled:result.filled.length,stopped:result.status!=='review_required'||result.unexpected_attachment===true,message:result.message||'Approved-answer filling stopped. Review the employer page before continuing.'};
    }
    async function arrival(record,tab,view){
      const next=record.pending;
      if(!next)throw Error('Navigation checkpoint is missing. No step will be replayed.');
      const currentHash=await digest(tab.url),sameDocument=view.document_nonce===next.document_nonce;
      if(sameDocument?currentHash!==record.url_hash:!next.url_hash||currentHash!==next.url_hash)throw Error('Navigation did not match the approved application step. Review manually.');
      if(await digest(normal(view.current_step))!==next.step_hash)throw Error('The expected application step is not confirmed. Review manually.');
      record.url_hash=currentHash;record.document_nonce=view.document_nonce;record.pending=null;record.phase='ready';
      if(!await write(record))throw Error('Assistance was stopped. Review manually.');
    }
    async function pump(tabId){
      if(flights.has(tabId)){pending.add(tabId);return;}
      flights.add(tabId);
      try{
        for(let attempt=0;attempt<6;attempt++){
          let record=await read(tabId);if(!running(record))return;
          if(clock()>record.expires)return await pause(record,'Run approval expired. Review before restarting.');
          try{
            const tab=await active(tabId,record.origin);
            if(tab.status==='loading')return;
            if(record.phase==='executing')return await pause(record,'Execution was interrupted before a navigation checkpoint. No action was replayed.');
            const current=await loadProfile();
            if(!current.profile||current.revision!==record.revision)throw Error('Saved profile changed or is unavailable. Review before restarting.');
            const view=await context(tabId);
            if(record.phase==='waiting')await arrival(record,tab,view);
            else if(await digest(tab.url)!==record.url_hash||record.document_nonce&&record.document_nonce!==view.document_nonce)throw Error('Application changed outside an approved Next step. Review manually.');
            record.document_nonce=view.document_nonce;record.phase='executing';if(!await write(record))return;
            if(record.allow_answers||record.document_token){
              const prepared=await api.scripting.executeScript({target:{tabId},func:request=>RoleAtlasWizard.run(request),args:[{profile:current.profile,approved:true,max_steps:1,prepare_only:true,allow_history_rows:record.allow_rows,max_history_rows:5-record.rows_added,...(record.allow_choices?{allow_profile_choices:true}:{})}]});
              const preparation=prepared[0]?.result;
              if(preparation?.state!=='prepared')throw Error(preparation?.message||'Known-field preparation could not finish. Review manually.');
              record=await read(tabId);if(!running(record))return;
              record.filled+=Number(preparation.filled)||0;record.rows_added+=Number(preparation.rows_added)||0;
              record.missing=(preparation.missing||[]).map(value=>String(value).slice(0,300)).slice(0,20);
              if(record.rows_added>5)throw Error('History-row safety budget exceeded. Review manually.');
              if(!await write(record))return;
              if(preparation.blocking_widget)return await pause(record,'Finish or close the open dropdown before entering further answers or uploads.');
              const answered=record.allow_answers?await fillApprovedAnswers(record):{filled:0};
              record=await read(tabId);if(!running(record))return;
              record.filled+=answered.filled;record.approved_answers_filled=(record.approved_answers_filled||0)+answered.filled;
              if(!await write(record))return;
              if(answered.stopped)return await pause(record,answered.message);
              if(record.document_token){await fillApprovedDocuments(record);record=await read(tabId);if(!running(record))return;}
              const latest=await loadProfile();if(latest.revision!==record.revision)throw Error('Saved profile changed before navigation. Review before restarting.');
              await sameApplication(record);
            }
            const output=await api.scripting.executeScript({target:{tabId},func:request=>RoleAtlasWizard.run(request),args:[{profile:current.profile,approved:true,max_steps:1,single_step:true,allow_history_rows:record.allow_rows,max_history_rows:5-record.rows_added,checkpoint_id:record.id,allow_next:record.clicks<5,...(record.allow_choices?{allow_profile_choices:true}:{})}]});
            const result=output[0]?.result;if(!result)throw Error('Page execution ended without a result. No click will be replayed.');
            record=await read(tabId);if(!running(record))return;
            if(record.phase!=='waiting'){record.filled+=Number(result.filled)||0;record.rows_added+=Number(result.rows_added)||0;}
            if(record.rows_added>5)throw Error('History-row safety budget exceeded. Review manually.');
            record.missing=(result.missing||[]).map(value=>String(value).slice(0,300)).slice(0,20);
            if(result.state==='step_advanced'){
              if(record.phase!=='waiting')throw Error('Step advanced without a saved checkpoint. Review manually.');
              await arrival(record,await active(tabId,record.origin),await context(tabId));
              continue;
            }
            record.phase=result.state==='final_review'?'finished':'paused';record.pending=null;record.message=result.message||'Review the application manually.';
            if(result.state==='final_review'&&record.missing.length)record.message='Final Submit is visible, but '+record.missing.length+' required answers or confirmations remain. Review them before submitting.';
            await write(record);return summary(record);
          }catch(error){
            record=await read(tabId);if(!running(record))return;
            if(record.phase==='waiting'){
              try{
                const tab=await active(tabId,record.origin);
                if(tab.status==='loading')return;
                await arrival(record,tab,await context(tabId));continue;
              }catch(arrivalError){return await pause(record,arrivalError.message);}
            }
            try{
              const tab=await active(tabId,record.origin);
              if(await digest(tab.url)===record.url_hash){
                const inspected=await api.scripting.executeScript({target:{tabId},func:()=>RoleAtlasWizard.inspect()});
                if(Array.isArray(inspected[0]?.result?.missing))record.missing=inspected[0].result.missing.map(value=>String(value).slice(0,300)).slice(0,20);
              }
            }catch{}
            return await pause(record,error.message);
          }
        }
        const record=await read(tabId);if(running(record))return await pause(record,'Bounded assistance limit reached. Review before restarting.');
      }finally{
        flights.delete(tabId);
        if(pending.delete(tabId)){
          const record=await read(tabId);
          if(record?.phase==='waiting')void pump(tabId).catch(()=>{});
        }
      }
    }
    async function trusted(message,sender){
      if(sender.id!==api.runtime.id)return false;
      let url;try{url=new URL(sender.url);}catch{return false;}
      if(url.origin!==new URL(api.runtime.getURL('popup.html')).origin||url.pathname!=='/popup.html')return false;
      if(sender.tab){
        if(sender.tab.id!==message.tab_id||!globalThis.RoleAtlasSiteAccess)return false;
        return (await RoleAtlasSiteAccess.validate({nonce:url.searchParams.get('panel')},sender,api)).valid;
      }
      return true;
    }
    async function checkpoint(message,sender){
      const tabId=sender.tab?.id;
      if(sender.id!==api.runtime.id||sender.frameId!==0||!flights.has(tabId))return {accepted:false};
      const record=await read(tabId);
      if(record?.phase!=='executing'||record.id!==message.session_id||record.document_nonce!==message.document_nonce||record.clicks>=5||clock()>record.expires)return {accepted:false};
      if(!Number.isInteger(message.filled)||message.filled<0||message.filled>300||!Number.isInteger(message.rows_added)||message.rows_added<0||message.rows_added>5-record.rows_added)return {accepted:false};
      const tab=await active(tabId,record.origin);
      if(sender.url!==tab.url||await digest(tab.url)!==record.url_hash||!normal(message.next_step)||String(message.next_step).length>300)return {accepted:false};
      let urlHash=null;
      if(message.next_url){
        const url=new URL(message.next_url);
        if(url.protocol!=='https:'||url.origin!==record.origin||url.username||url.password||url.port)return {accepted:false};
        urlHash=await digest(url.href);
      }
      record.pending={document_nonce:message.document_nonce,url_hash:urlHash,step_hash:await digest(normal(message.next_step))};
      record.clicks++;record.filled+=message.filled;record.rows_added+=message.rows_added;record.phase='waiting';record.message='Waiting for the approved next step.';
      return {accepted:await write(record)};
    }
    async function handle(message,sender){
      if(message.type==='roleatlas-wizard-checkpoint')return checkpoint(message,sender);
      if(!await trusted(message,sender))return {error:'Untrusted assistant request.'};
      const tabId=message.tab_id;
      if(!Number.isInteger(tabId))return {error:'Invalid application tab.'};
      if(message.type==='roleatlas-wizard-document-preview')return documentPreview(message,tabId);
      if(message.type==='roleatlas-wizard-status'){
        let record=await read(tabId);
        if(running(record)&&clock()>record.expires){await pause(record,'Run approval expired. Review before restarting.');record=await read(tabId);}
        if(record?.phase==='executing'&&!flights.has(tabId)){await pause(record,'Execution was interrupted. No action was replayed.');record=await read(tabId);}
        return summary(record);
      }
      if(message.type==='roleatlas-wizard-stop'){
        halted.add(tabId);
        documentPlans.delete(tabId);
        const record=await read(tabId);if(!record)return summary(record);
        await pause(record,'Stopped. Review any facts saved or step already advanced.');
        try{await api.scripting.executeScript({target:{tabId},func:()=>globalThis.RoleAtlasWizard?.cancel()});}catch{}
        return summary(await read(tabId));
      }
      if(message.type!=='roleatlas-wizard-start'||message.approved!==true)return {error:'Explicit bounded assistance approval is required.'};
      if(starting.has(tabId)||flights.has(tabId))return {error:'An approved run is already active. Stop it before starting another.'};
      starting.add(tabId);halted.delete(tabId);
      try{
        if(running(await read(tabId)))return {error:'An approved run is already active. Stop it before starting another.'};
        const tab=await active(tabId),current=await loadProfile();
        if(halted.has(tabId))return {error:'Start was stopped. Review manually.'};
        if(!current.profile||!/^[a-f0-9]{64}$/.test(current.revision||''))return {error:'A current paired profile revision is required.'};
        const urlHash=await digest(tab.url),documentToken=message.document_plan_token||null;
        if(documentToken||message.upload_approved){
          const plan=documentPlans.get(tabId);
          if(message.upload_approved!==true||!plan||plan.claimed||plan.token!==documentToken||plan.expires_at<=clock()||plan.revision!==current.revision||plan.url_hash!==urlHash||plan.document_nonce!==(await context(tabId)).document_nonce)return {error:'Fresh exact-field PDF preview and separate upload approval are required.'};
          plan.claimed=true;
        }
        const record={id:crypto.randomUUID(),tab_id:tabId,window_id:tab.windowId,origin:new URL(tab.url).origin,url_hash:urlHash,revision:current.revision,expires:clock()+900000,phase:'ready',filled:0,clicks:0,rows_added:0,approved_answers_filled:0,documents_attached:0,uploads_attempted:0,document_token:documentToken,allow_rows:message.allow_history_rows===true,allow_answers:message.reuse_approved_answers===true,allow_choices:message.allow_profile_choices===true,message:'Starting bounded assistance.'};
        if(!await write(record))return {error:'Start was stopped. Review manually.'};void pump(tabId).catch(()=>{});return summary(record);
      }finally{starting.delete(tabId);}
    }
    async function updated(tabId,change){if(change.status!=='complete')return;const record=await read(tabId);if(record?.phase==='waiting')await pump(tabId);}
    async function suspendOthers(keep){
      const saved=await api.storage.session.get(null);
      for(const [name,record] of Object.entries(saved)){
        if(!name.startsWith('roleatlasWizard')||!running(record)||keep(record))continue;
        await pause(record,'Application tab or window lost focus. Review before restarting.');
        try{await api.scripting.executeScript({target:{tabId:record.tab_id},func:()=>globalThis.RoleAtlasWizard?.cancel()});}catch{}
      }
    }
    async function removed(tabId){halted.add(tabId);pending.delete(tabId);documentPlans.delete(tabId);await (writes.get(tabId)||Promise.resolve()).catch(()=>{});await api.storage.session.remove(key(tabId));}
    return {handle,updated,read,summary,running:async tabId=>running(await read(tabId)),removed,activated:tabId=>suspendOthers(record=>record.tab_id===tabId),focusChanged:windowId=>suspendOthers(record=>record.window_id===windowId)};
  }
  globalThis.RoleAtlasWizardRunner={create};
  if(typeof module!=='undefined')module.exports=globalThis.RoleAtlasWizardRunner;
})();
