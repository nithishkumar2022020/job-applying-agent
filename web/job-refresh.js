"use strict";
(() => {
  const workflow='https://github.com/nithishkumar2022020/job-applying-agent/actions/workflows/pages.yml';
  const panel=document.createElement('section');
  panel.className='job-refresh';
  panel.setAttribute('aria-label','Job updates and manual discovery');
  panel.innerHTML='<div class="toolbar"><button id="refreshJobsNow" type="button">Refresh published jobs</button><a id="runCloudSearch" class="secondary" target="_blank" rel="noopener noreferrer" href="'+workflow+'">Run a new cloud search ↗</a><a id="openLocalSearch" href="http://127.0.0.1:8011/#sources" target="_blank" rel="noopener noreferrer">Search on this laptop ↗</a></div><p id="jobRefreshStatus" role="status"></p>';
  document.querySelector('.feed-toolbar').after(panel);
  let busy=false, message='';
  function sync(){
    $('refreshJobsNow').textContent=busy?'Refreshing…':state.live?(state.running?'Searching…':'Search jobs now'):'Refresh published jobs';
    $('refreshJobsNow').disabled=busy||(state.live&&state.running);
    $('runCloudSearch').hidden=state.live;
    $('openLocalSearch').hidden=state.live;
    if(message){$('jobRefreshStatus').textContent=message;return;}
    const checked=state.payload.scan?.finished_at;
    $('jobRefreshStatus').textContent=state.live?'Search runs on your local backend; follow progress in Source activity. Last scan: '+factDate(checked):'Published snapshot · last scan: '+factDate(checked)+'. Refresh downloads the latest published data, not a new search. To search again, open Run a new cloud search, sign into GitHub and choose Run workflow on main. Cloud updates require a successful deployment.';
  }
  async function published(){
    const stamp=Date.now();
    const payload=await publicJson('data/jobs.json?refresh='+stamp);
    if(!payload||!Array.isArray(payload.jobs)||!payload.counts)throw new Error('Published jobs file is invalid; the previous results are retained.');
    const previous=state.payload.scan?.finished_at;
    state.payload=payload;state.registry=payload.registry||[];
    let directoryError=false;
    try{state.directory=await publicJson('data/employers.json?refresh='+stamp);setupCompanies();}catch{directoryError=true;}
    renderSummary();renderJobs();renderSaved();
    const checked=payload.scan?.finished_at;
    message=(checked&&checked!==previous?'Updated published job data. Last scan: '+factDate(checked):'Latest published data loaded. No newer scan is published yet; use Run a new cloud search for fresh discovery.')+(directoryError?' Company directory refresh failed; previous directory retained.':'');
  }
  $('refreshJobsNow').onclick=async()=>{
    if(busy||(state.live&&state.running))return;
    busy=true;message='';sync();
    try{
      if(state.live){
        await api('/api/discovery/start',{method:'POST'});
        await poll();
        message='Employer discovery requested. Follow source-by-source progress and failures in Source activity; listings appear as sources finish.';
        toast('Job search started. Open Source activity for progress.');
      }else await published();
    }catch(error){message='Refresh/search failed: '+error.message+' Previous results are retained. Check Source activity or the GitHub workflow for errors.';}
    finally{busy=false;sync();}
  };
  sync();
  setInterval(sync,4000);
  setInterval(async()=>{
    if(state.live||busy||document.hidden)return;
    busy=true;sync();
    try{await published();}catch(error){message='Published update check failed: '+error.message+' Previous results are retained.';}
    finally{busy=false;sync();}
  },300000);
})();
