"use strict";
const $ = id => document.getElementById(id);
const local = ["localhost","127.0.0.1"].includes(location.hostname);
const backend = local ? location.origin : localStorage.getItem("wrangler_discovery_backend") || "";
let previousJobsVisit=null;
try {previousJobsVisit=localStorage.getItem('roleatlas_jobs_last_visit');localStorage.setItem('roleatlas_jobs_last_visit',new Date().toISOString());} catch {}
function discoveredSinceVisit(job){return Boolean(previousJobsVisit&&job.first_seen_at&&Number.isFinite(Date.parse(previousJobsVisit))&&Date.parse(job.first_seen_at)>Date.parse(previousJobsVisit));}
const labels = {product:"Product companies",mnc:"MNCs & established firms",fintech:"Fintech",private_equity:"Private markets",mid_size:"Mid-sized companies",public_sector:"Public sector & research",small:"Small companies",startup:"Startups & scale-ups",unknown:"Unclassified"};
const modeLabels = {onsite:"On-site",hybrid:"Hybrid",unknown:"Unconfirmed · review only",remote:"Remote"};
const coverageLabels = {live_feed:"Checked employer feed",partial:"Partial coverage",source_error:"Source needs attention",ready:"Ready to scan",manual:"Manual coverage needed",research:"Research queue"};
const northStates = ["Delhi","Haryana","Uttar Pradesh","Chandigarh","Punjab","Rajasthan","Uttarakhand","Himachal Pradesh","Jammu and Kashmir","Ladakh"];
const archivedJobs=new Map(),unavailableSaved=new Set();
const appliedJobs=RoleAtlasAppliedJobs.create({getItem:key=>localStorage.getItem(key),setItem:(key,value)=>localStorage.setItem(key,value)});
let showAppliedJobs=false,refreshingApplications=false;
async function refreshAppliedJobs() {
  if(!state.live||refreshingApplications)return;
  refreshingApplications=true;
  try {
    const results=await Promise.allSettled([api('/api/workspace/applications'),api('/api/applications?limit=200')]);
    for(const result of results)if(result.status==='fulfilled'&&Array.isArray(result.value))appliedJobs.ingest(result.value);
    if(state.filters)renderJobs();
  } finally {refreshingApplications=false;}
}
async function markJobApplied(id,button) {
  const job=availableJobs().find(value=>value.id===id);
  if(!job||appliedJobs.has(job))return;
  if(!confirm('Have you actually submitted this application to '+job.company+'? Opening or filling a form is not submission. This records your confirmation only.'))return;
  button.disabled=true;
  try {
    if(state.live) {
      const options=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      const workspace=await api('/api/workspace/applications',options({job_id:id}));
      await api('/api/workspace/applications/'+encodeURIComponent(workspace.id)+'/events',options({revision:workspace.revision,event:'user_confirmed_submitted',confirmed:true,note:'I confirm that I submitted this application on the employer site; recorded using Mark applied.'}));
      appliedJobs.ingest([{job,status:'user_attested_submitted'}]);
    } else appliedJobs.mark(job);
    renderJobs();renderSaved();
    if($('jobDialog').open&&dialogJobId===id)showJob(id);
    toast(state.live?'Applied status saved to application history. Hidden from search by default.':'Applied status saved in this browser only. Hidden from search by default.');
  } catch(error) {toast('Could not save applied status: '+error.message);}
  finally {if(button.isConnected)button.disabled=false;}
}
let loadingSaved=false;
function availableJobs(){return [...new Map([...archivedJobs.values(),...state.payload.jobs].map(job=>[job.id,job])).values()];}
function resolveSavedAliases(){for(const job of availableJobs())for(const alias of job.aliases||[])if(alias!==job.id&&state.saved.has(alias)){state.saved.delete(alias);state.saved.add(job.id);}persistSaved();}
const state = {live:false,payload:{jobs:[],counts:{},sources:{},scan:{}},directory:{employers:[],counts:{}},registry:[],profile:null,filters:null,shown:20,companyShown:30,companyFilters:{query:"",industry:"all",coverage:"all"},tab:"jobs",saved:new Set(),companyScope:null,previewId:null,fetching:false,refreshing:false,running:false,coverage:{},lastScan:null,fullData:false,toastTimer:null};
try {state.saved = new Set(JSON.parse(localStorage.getItem("roleatlas_saved") || "[]").filter(value => typeof value === "string"));} catch {}
document.documentElement.dataset.theme = localStorage.getItem("roleatlas_jobboard_theme") === "dark" ? "dark" : "light";
function icon(name, className="") {return '<svg aria-hidden="true" class="' + className + '"><use href="#i-' + name + '"/></svg>';}
function esc(value) {return String(value ?? "").replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));}
function safeUrl(value) {try {const url = new URL(value); return ["https:","http:"].includes(url.protocol) ? url.href : "";} catch {return "";}}
function formatDate(value) {if (!value) return "Not checked yet"; const date = new Date(value); return Number.isNaN(date.getTime()) ? "Date unavailable" : new Intl.DateTimeFormat("en-IN",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Kolkata"}).format(date) + " IST";}
function factDate(value) {return value?formatDate(value):"Unknown / not supplied";}
function checkedDate(value) {if (!value) return "Not checked"; const days = Math.floor((Date.now()-new Date(value).getTime())/86400000); return days <= 0 ? "Checked today" : days === 1 ? "Checked yesterday" : Number.isFinite(days) ? "Checked " + days + " days ago" : "Date unavailable";}
function initials(name) {return String(name || "?").split(/[\s.&]+/).filter(Boolean).slice(0,2).map(part => part[0].toUpperCase()).join("");}
function companyMark(name) {const tone = Array.from(String(name)).reduce((sum,char) => sum+char.charCodeAt(0),0)%5; return '<span class="company-mark" data-tone="' + tone + '" aria-hidden="true">' + esc(initials(name)) + '</span>';}
function toast(text) {clearTimeout(state.toastTimer); $("toast").textContent = text; $("toast").hidden = false; state.toastTimer = setTimeout(() => $("toast").hidden = true,6500);}
async function api(path, options={}) {
  if (!backend) throw new Error("A local backend is required for this action.");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(),20000);
  try {
    const response = await fetch(backend.replace(/\/$/,"")+path,{cache:"no-store",...options,signal:controller.signal});
    if (!response.ok) {let result;try {result=await response.json();} catch {} throw new Error(typeof result?.detail === "string" ? result.detail : result?.detail?.message || "Request failed (HTTP " + response.status + ")");}
    if(path==='/api/profile'&&response.headers.get('ETag'))state.profileRevision=response.headers.get('ETag');
    return await response.json();
  } finally {clearTimeout(timer);}
}
async function publicJson(path) {const response = await fetch(path,{cache:"no-store"}); if (!response.ok) throw new Error("No published "+path.split("/").pop()+" snapshot is available yet."); return await response.json();}
function revealSurface(element) {
  if(!element||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
  element.animate([{opacity:.65,transform:'translateY(7px)'},{opacity:1,transform:'translateY(0)'}],{duration:230,easing:'cubic-bezier(.2,.8,.2,1)'});
}
function showTab(tab, updateHash=true) {
  if (!["jobs","employers","saved","assistant","applications","sources","profile"].includes(tab)) tab="jobs";
  state.tab=tab;
  document.querySelector('.rail').classList.remove('expanded');
  $("mobileMenu").setAttribute('aria-expanded','false');
  document.querySelectorAll(".tab").forEach(section => section.hidden=section.id!==tab);
  document.querySelectorAll(".main-nav [data-tab]").forEach(button => {const active=button.dataset.tab===tab;button.classList.toggle("active",active);if(active)button.setAttribute("aria-current","page");else button.removeAttribute("aria-current");});
  $("pageLabel").textContent={jobs:"Find jobs",employers:"Companies",saved:"Saved jobs",assistant:"Apply assistant",applications:"Applications",sources:"Discovery activity",profile:"Your profile"}[tab];
  if(updateHash) history.replaceState(null,"","#"+tab);
  if(tab==="saved") renderSaved();
  if(tab==="employers") renderCompanies();
  if(tab==='sources'&&window.RoleAtlasLogs)window.RoleAtlasLogs.refresh(true);
  if(tab==="jobs"&&jobMapView&&jobView==='map')renderJobs();
  window.scrollTo({top:0,behavior:"instant"});
  revealSurface($(tab));
}
function renderChecks(id, values, selected, names={}) {
  $(id).innerHTML=values.map(value=>'<label><input type="checkbox" value="'+esc(value)+'" '+(selected(value)?"checked":"")+'><span>'+esc(names[value]||value)+'</span></label>').join("");
}
function selected(id) {return Array.from($(id).querySelectorAll("input:checked"),input=>input.value);}
function setupFilters() {
  renderChecks("categories",state.payload.categories||Object.keys(labels),()=>true,labels);
  const states=[...new Set([...(state.payload.states||[]),...state.payload.jobs.flatMap(job=>job.states||[]),"India · state unconfirmed"])].sort();
  const preferences=state.profile?.career_details||state.payload.search_preferences||{};
  const excluded=preferences.excluded_states||["Telangana","Andhra Pradesh"];
  const workTypes=(preferences.preferred_work_types||["Hybrid","Onsite"]).map(value=>value.toLowerCase().replace(/[- ]/g,""));
  renderChecks("states",states,value=>!excluded.includes(value));
  renderChecks("modes",["onsite","hybrid","unknown","remote"],value=>value==="unknown"||workTypes.includes(value),modeLabels);
  $("assessment").value="candidates";$("query").value="";$("heroLocation").value="all";$("sort").value="priority";
  const maximum=String(preferences.maximum_required_years??1);
  $("experienceFilter").value=Array.from($("experienceFilter").options).some(option=>option.value===maximum)?maximum:"1";
  $("unknownExperience").checked=true;$("unknownSalary").checked=true;$("salaryException").checked=true;$("stateSearch").value="";
  $('roleTrack').value='all';$('confirmedFit').checked=false;$('freshnessFilter').value='all';
  state.companyScope=null;
  applyFilters();
}
function pendingFilters() {$("filterStatus").textContent="Selections changed · click Apply filters";$("stateCount").textContent=selected("states").length;}
async function applyFilters() {
  if($("assessment").value==="all"&&!state.fullData) {
    if(!state.live){toast("Excluded listing records require your local backend.");return;}
    try {state.payload=await api("/api/jobs?include_excluded=true");state.fullData=true;} catch(error){toast(error.message);return;}
  }
  state.filters={query:$("query").value.trim().toLowerCase(),categories:selected("categories"),states:selected("states"),modes:selected("modes"),status:$("assessment").value,region:$("heroLocation").value,experience:$("experienceFilter").value,unknownExperience:$("unknownExperience").checked,unknownSalary:$("unknownSalary").checked,salaryException:$("salaryException").checked};
  Object.assign(state.filters,{track:$('roleTrack').value,confirmedFit:$('confirmedFit').checked,freshness:$('freshnessFilter').value});
  state.shown=20;jobMapView.city=null;jobMapView.shown=12;renderJobs();$("stateCount").textContent=state.filters.states.length;
  revealSurface(jobView==='map'?$('mapPanel'):document.querySelector('.job-feed'));
}
function filteredJobs() {
  if(!state.filters)return [];
  const filters=state.filters;
  const result=state.payload.jobs.filter(job=>{
    if(!showAppliedJobs&&appliedJobs.has(job))return false;
    const states=job.states?.length?job.states:["India · state unconfirmed"];
    const status=filters.status==="all"||(filters.status==="candidates"?job.status!=="excluded":job.status===filters.status);
    const matchCompany=!state.companyScope||job.company.toLowerCase()===state.companyScope.toLowerCase();
    const text=[job.title,job.company,job.description,...(job.matched_skills||[])].join(" ").toLowerCase();
    const experience=job.minimum_years===null||job.minimum_years===undefined?filters.unknownExperience:filters.experience==="all"||job.minimum_years<=Number(filters.experience);
    const floor=state.profile?.career_details?.minimum_ctc_inr??state.payload.search_preferences?.minimum_ctc_inr??500000;
    const salaryKnown=typeof job.annual_salary_inr==="number"&&Number.isFinite(job.annual_salary_inr);
    const salary=salaryKnown?(job.annual_salary_inr>=floor||(job.salary_floor_exempt&&filters.salaryException)):filters.unknownSalary;
    const evidenceFit=(!filters.confirmedFit||job.office_experience_confirmed)&&(filters.track==='all'||job.match_track===filters.track);
    const freshness=filters.freshness==='all'||(filters.freshness==='verified'?job.freshness?.status==='verified':job.freshness?.status!=='verified');
    return status&&evidenceFit&&freshness&&matchCompany&&filters.categories.includes(job.category)&&filters.modes.includes(job.work_mode)&&states.some(value=>filters.states.includes(value))&&
      (filters.region!=="north"||states.some(value=>northStates.includes(value)))&&experience&&salary&&(!filters.query||text.includes(filters.query));
  });
  if($("sort").value==="fit")result.sort((first,second)=>second.score-first.score);
  if($("sort").value==="recent")result.sort((first,second)=>String(second.last_checked).localeCompare(String(first.last_checked)));
  return result;
}
function jobCard(job) {
  const saved=state.saved.has(job.id);
  const applied=appliedJobs.has(job);
  const salary=typeof job.annual_salary_inr==='number'?'Published lower bound: ₹'+job.annual_salary_inr.toLocaleString('en-IN')+' / year':job.salary_text&&!job.salary_text.startsWith("{")?job.salary_text:"Pay unverified / not disclosed";
  const review=job.status==="shortlisted"?"Evidence checks passed":job.status==="excluded"?"Outside current preferences":"Needs a closer look";
  const notes=[...(job.reasons||[]),...(job.warnings||[])];
  const important=notes.find(note=>/Mixed locations/.test(note))||notes.find(note=>/Stretch:/.test(note))||notes.find(note=>/arrangement/.test(note))||notes[0]||"Verify the employer's latest listing before applying.";
  const experience=job.minimum_years===null||job.minimum_years===undefined?"Experience unconfirmed":job.minimum_years===0?"Entry-level requirement":job.minimum_years+"+ years stated";
  return '<article class="job '+(state.previewId===job.id?'is-selected':'')+'" data-job="'+esc(job.id)+'"><div class="job-head">'+companyMark(job.company)+'<div class="company-meta"><div class="company-name">'+esc(job.company)+'</div><div class="company-type">'+esc(labels[job.category]||job.category)+'</div></div><button class="save-job '+(saved?"saved":"")+'" data-save="'+esc(job.id)+'" aria-label="'+(saved?"Unsave":"Save")+' '+esc(job.title)+'" aria-pressed="'+saved+'">'+icon("bookmark")+'</button></div>'+
    '<button class="job-title" data-details="'+esc(job.id)+'">'+esc(job.title)+'</button><div class="job-meta"><span>'+icon("location")+esc(job.location)+'</span><span>'+icon("building")+esc(modeLabels[job.work_mode]||"Work mode unconfirmed")+'</span><span>'+icon("clock")+esc(experience)+'</span></div>'+
    '<div class="job-meta"><span>'+esc(salary)+'</span></div>'+(applied?'<span class="badge mint">Applied · recorded</span>':'')+(discoveredSinceVisit(job)?'<span class="badge">Discovered since your last visit</span>':'')+'<p class="match-track">'+esc(job.inclusion_reason||'Review employer requirements')+'</p><div class="skill-pills">'+(job.matched_skills||[]).slice(0,5).map(skill=>"<span>"+esc(skill)+"</span>").join("")+(!(job.matched_skills||[]).length?"<span>Graduate technical route</span>":"")+'</div>'+
    (job.active===false?'<p class="record-warning">Closed / archived: '+esc(job.closure_reason||'No longer in the active feed')+'</p>':job.freshness?.status&&job.freshness.status!=='verified'?'<p class="record-warning">'+(job.details_status==='deferred'?'Listing metadata only · description still needed':'Cached or unverified details · needs a recheck')+'</p>':'')+
    '<div class="job-evidence">'+icon("help")+'<p><b>'+review+'.</b> '+esc(important)+(notes.length>1?' <span>+'+(notes.length-1)+' checks in details.</span>':'')+'</p><span class="badge '+(job.status==="shortlisted"?"mint":job.status==="excluded"?"red":"amber")+'">'+(job.status==="shortlisted"?"Verified":"Review")+'</span></div>'+
    (job.user_feedback?.hidden?'<p class="record-warning">Hidden by your feedback: '+esc(job.user_feedback.reason)+'</p>':'')+
    '<div class="job-tools"><button class="text-button" data-ask-job="'+esc(job.id)+'">Ask assistant</button>'+(job.user_feedback?.hidden?'<button class="text-button" data-restore-job="'+esc(job.id)+'">Restore listing</button>':'<button class="text-button" data-irrelevant-job="'+esc(job.id)+'">Not relevant</button>')+'</div>'+
    '<div class="job-footer"><span>'+esc(checkedDate(job.freshness?.last_verified_at||job.last_checked))+' · Employer source</span>'+(!applied?'<button class="text-button" data-mark-applied="'+esc(job.id)+'">Mark applied</button>':'')+'<button class="text-button" data-preview="'+esc(job.id)+'">Quick view</button>'+(safeUrl(job.apply_url)?'<a class="apply" href="'+esc(safeUrl(job.apply_url))+'" target="_blank" rel="noopener noreferrer">'+(applied||job.active===false?'View original listing':'Apply on company site')+'</a>':'')+'</div></article>';
}
function empty(title,text,action="") {return '<div class="empty-state">'+icon("search")+'<h3>'+esc(title)+'</h3><p>'+esc(text)+'</p>'+action+'</div>';}
function renderJobs() {
  resolveSavedAliases();
  const jobs=filteredJobs();
  if(!jobs.some(job=>job.id===state.previewId))state.previewId=jobs[0]?.id||null;
  $("resultHeading").textContent=state.companyScope?state.companyScope+" opportunities":"Opportunities for you";
  $("resultsMeta").textContent=jobs.length+" "+(jobs.length===1?"opportunity":"opportunities")+" with your applied filters"+(previousJobsVisit?' · '+jobs.filter(discoveredSinceVisit).length+' discovered since your last visit':'');
  $("filterStatus").textContent=jobs.length+" results · filters applied";
  const chips=[state.filters?.experience!=="all"?"Up to "+state.filters?.experience+" year required":null,"India",state.filters?.region==="north"?"North India preferred":null,state.filters?.modes.includes("remote")?null:"No remote",state.filters?.query?'"'+state.filters.query+'"':null,state.companyScope].filter(Boolean);
  $("appliedChips").innerHTML=chips.map(chip=>'<span class="applied-chip">'+esc(chip)+'</span>').join("");
  $("results").innerHTML=jobs.slice(0,state.shown).map(jobCard).join("")||empty("A clearer search starts here.",state.payload.jobs.length?"No current leads match these filters. Try a broader selection or check discovery coverage. No results are invented.":"No saved opportunities are available yet. Refresh employer discovery using the local backend, or load a published snapshot.",'<button class="secondary" data-open-tab="sources">View discovery activity</button>');
  $("more").hidden=jobs.length<=state.shown;
  if(jobView==='map')jobMapView.update(jobs,state.filters?.states);
  if(state.tab==="saved")renderSaved();
}
let jobView='list';
const jobMapView=new RoleAtlasMap.JobMap({card:jobCard});
function setJobView(view) {
  jobView=view;
  document.querySelector('.jobs-layout').classList.toggle('map-mode',view==='map');
  $('mapPanel').hidden=view!=='map';
  for(const name of ['list','map']){$(name+'View').classList.toggle('active',name===view);$(name+'View').setAttribute('aria-pressed',String(name===view));}
  renderJobs();
  revealSurface(view==='map'?$('mapPanel'):document.querySelector('.job-feed'));
}
$('listView').onclick=()=>setJobView('list');
$('mapView').onclick=()=>setJobView('map');
function persistSaved() {localStorage.setItem("roleatlas_saved",JSON.stringify([...state.saved]));$("savedCount").textContent=state.saved.size;}
function toggleSaved(id) {
  if(state.saved.has(id))state.saved.delete(id);else state.saved.add(id);
  persistSaved();renderJobs();renderSaved();
  if($("jobDialog").open){const button=$("dialogBody").querySelector("[data-save]");if(button){const saved=state.saved.has(id);button.setAttribute("aria-pressed",String(saved));button.innerHTML=icon("bookmark")+(saved?"Saved":"Save job");}}
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches)document.querySelectorAll('[data-save]').forEach(button=>{
    if(button.dataset.save===id)button.animate([{transform:'scale(.9)'},{transform:'scale(1.12)'},{transform:'scale(1)'}],{duration:250,easing:'ease-out'});
  });
}
function renderSaved() {
  resolveSavedAliases();
  const jobs=availableJobs().filter(job=>state.saved.has(job.id));
  const known=new Set(jobs.map(job=>job.id)),missing=[...state.saved].filter(id=>!known.has(id));
  const placeholders=missing.map(id=>'<div class="saved-unavailable"><h3>Saved listing unavailable</h3><p>'+(!state.live?'Not in this published snapshot; not proof the job closed. Connect your local backend to look up the original record.':unavailableSaved.has(id)?'No record could be resolved. This is not proof the job closed.':'Looking up the saved employer record…')+'</p><button class="text-button" data-unsave="'+esc(id)+'">Remove bookmark</button></div>').join('');
  $("savedResults").innerHTML=jobs.map(jobCard).join("")+placeholders||empty("Make room for the right move.","Save an opportunity from the jobs feed. Saved records remain browser-local.",'<button class="secondary" data-open-tab="jobs">Explore opportunities</button>');
  $("savedCount").textContent=state.saved.size;
  if(state.live&&missing.some(id=>!unavailableSaved.has(id))&&!loadingSaved)loadSavedRecords(missing.filter(id=>!unavailableSaved.has(id)));
}
async function loadSavedRecords(ids){loadingSaved=true;try{for(let start=0;start<ids.length;start+=4)await Promise.all(ids.slice(start,start+4).map(async id=>{try{const job=await api('/api/jobs/'+encodeURIComponent(id));archivedJobs.set(job.id,job);}catch{unavailableSaved.add(id);}}));}finally{loadingSaved=false;renderSaved();}}
let dialogTrigger=null,dialogJobId=null;
async function showJob(id,trigger=document.activeElement) {
  let job=availableJobs().find(item=>item.id===id||(item.aliases||[]).includes(id));
  if(!job&&state.live){try{job=await api('/api/jobs/'+encodeURIComponent(id));archivedJobs.set(job.id,job);resolveSavedAliases();}catch(error){toast(error.message);return;}}
  if(!job){toast('This saved listing is unavailable in the current snapshot; it is not necessarily closed.');return;}
  id=job.id;
  if(!$('jobDialog').open)dialogTrigger=trigger;
  dialogJobId=id;
  const link=safeUrl(job.apply_url),saved=state.saved.has(id);
  const notes=[...(job.reasons||[]),...(job.warnings||[])];
  const extensionHost=link&&new URL(link).protocol==='https:'&&!["job-boards.greenhouse.io","boards.greenhouse.io","jobs.lever.co","jobs.ashbyhq.com"].some(host=>new URL(link).hostname.startsWith(host+'.'));
  $("dialogBody").innerHTML='<div class="dialog-company">'+companyMark(job.company)+'<div><h3>'+esc(job.company)+'</h3><p>'+esc(labels[job.category]||job.category)+'</p></div></div><h2 id="dialogTitle" class="dialog-title">'+esc(job.title)+'</h2>'+
    '<dl class="dialog-details"><div><dt>Location</dt><dd>'+esc(job.location)+'</dd></div><div><dt>Work arrangement</dt><dd>'+esc(modeLabels[job.work_mode]||"Unconfirmed")+'</dd></div><div><dt>Published compensation</dt><dd>'+esc(job.salary_text&&!job.salary_text.startsWith("{")?job.salary_text:"Unpublished / not verified")+'</dd></div><div><dt>Stated minimum experience</dt><dd>'+esc(job.minimum_years===null||job.minimum_years===undefined?"Not confirmed":job.minimum_years+" years")+'</dd></div></dl>'+
    '<div class="dialog-section"><h3>How this relates to your profile</h3><div class="skill-pills">'+(job.matched_skills||[]).map(skill=>"<span>"+esc(skill)+"</span>").join("")+'</div><ul>'+notes.map(note=>"<li>"+esc(note)+"</li>").join("")+'</ul><p class="field-hint">This is evidence-based keyword screening, not an eligibility guarantee. Six months full-time experience is assessed separately from internship experience.</p></div>'+
    (job.source_error?'<div class="dialog-section"><span class="badge amber">Cached listing</span><p class="field-hint">The latest source check failed. This job has not been reconfirmed: '+esc(job.source_error)+'</p></div>':'')+
    (job.active===false?'<div class="dialog-section record-warning"><h3>Closed / archived</h3><p>'+esc(job.closure_reason||'No longer active in the employer feed')+'</p></div>':'')+
    (job.coverage_warning?'<div class="dialog-section"><h3>Source coverage limitation</h3><p>'+esc(job.coverage_warning)+'</p></div>':'')+
    '<div class="dialog-section"><h3>Verification history</h3><p>Published: '+esc(factDate(job.posted_at))+' · First discovered: '+esc(factDate(job.first_seen_at))+'</p><p>Listing last seen: '+esc(factDate(job.last_seen_at))+' · Details last checked: '+esc(factDate(job.freshness?.last_verified_at))+'</p><p class="field-hint">Unknown dates are not treated as new. Experience/office checks do not verify salary or every eligibility condition.</p></div>'+
    '<div class="dialog-section"><details class="evidence-details"><summary>Source-backed evidence ('+(job.evidence||[]).length+')</summary>'+(job.evidence||[]).map(item=>'<div class="evidence-item"><b>'+esc(item.field.replace(/_/g,' '))+(item.value!==null?' · '+esc(item.value):'')+'</b><blockquote>'+esc(item.excerpt)+'</blockquote><a href="'+esc(safeUrl(item.source_url))+'" target="_blank" rel="noopener noreferrer">Employer source</a><span> · '+esc(item.origin)+'</span></div>').join('')+'</details></div>'+
    (state.live&&job.active&&job.status!=='excluded'?'<div class="dialog-section"><div class="toolbar"><button class="secondary" data-prepare-documents="'+esc(job.id)+'">Prepare resume + cover-letter PDFs</button><button data-open-application="'+esc(job.id)+'">Open application workspace</button></div><p class="field-hint">Review facts and both PDFs before separately approving attachment and submission. Track attempts separately from confirmed outcomes.</p></div>':'')+
    (job.active&&job.status!=='excluded'?'<div class="dialog-section"><h3>Company outreach</h3><div data-outreach-slot><span class="field-hint">Preparing public job metadata…</span></div><p class="field-hint">Opens the separate local Correspond workspace. Review the selected job and official recruiting source before drafting. No profile, answers or documents are transferred; no email is sent.</p></div>':'')+
    '<div class="dialog-section"><h3>Full employer description</h3><div class="description">'+descriptionMarkup(job)+'</div></div>'+
    ((job.origins||[]).length>1?'<div class="dialog-section"><h3>Combined source records</h3>'+job.origins.map(origin=>'<p>'+esc(origin.source)+' · '+esc(origin.active?'Active record':'Archived record')+'</p>').join('')+'</div>':'')+
    '<div class="dialog-section"><h3>Source & next step</h3><p class="field-hint">'+esc(job.source)+' · '+esc(formatDate(job.last_checked))+'</p><p class="field-hint">'+(extensionHost?"This host is eligible for supervised extension preview. Open the actual application form, review proposed fields and approve before filling.":"This host is manual-only in the current extension. Use the official application page.")+' Opening or draft-filling a page never marks it submitted.</p></div><div class="dialog-actions">'+(link?'<a class="apply" href="'+esc(link)+'" target="_blank" rel="noopener noreferrer">Open employer listing</a>':'<span>Application link unavailable</span>')+'<button class="secondary" data-save="'+esc(id)+'" aria-pressed="'+saved+'">'+icon("bookmark")+(saved?"Saved":"Save job")+'</button></div>';
  const appliedAction=document.createElement(appliedJobs.has(job)?'p':'button');
  if(appliedJobs.has(job)) {appliedAction.className='badge mint';appliedAction.textContent='Applied · recorded (not independent portal verification)';}
  else {appliedAction.className='secondary';appliedAction.dataset.markApplied=job.id;appliedAction.textContent='Mark applied';}
  $('dialogBody').querySelector('.dialog-actions').append(appliedAction);
  const assistantAction=document.createElement('button');assistantAction.className='secondary';assistantAction.dataset.askJob=job.id;assistantAction.textContent='Ask assistant about this job';
  $('dialogBody').querySelector('.dialog-actions').append(assistantAction);
  if(!$('jobDialog').open)$("jobDialog").showModal();
  document.body.classList.add('dialog-open');
  const outreachSlot=$('dialogBody').querySelector('[data-outreach-slot]');
  if(outreachSlot){
    Promise.resolve().then(()=>{if(!globalThis.RoleAtlasOutreachHandoff)throw Error('Reload the updated page to prepare an outreach link.');return RoleAtlasOutreachHandoff.prepare(job);}).then(prepared=>{
      if(!outreachSlot.isConnected||dialogJobId!==id)return;
      const bar=document.createElement('div');bar.className='toolbar';
      if(prepared.resumeMakerUrl){
        const rmAnchor=document.createElement('a');rmAnchor.className='apply';rmAnchor.textContent='Open in ResumeMaker';rmAnchor.href=prepared.resumeMakerUrl;rmAnchor.target='_blank';rmAnchor.rel='noopener noreferrer';bar.append(rmAnchor);
      }
      const anchor=document.createElement('a');anchor.className='secondary';anchor.textContent='Draft company outreach';anchor.href=prepared.url;anchor.target='_blank';anchor.rel='noopener noreferrer';bar.append(anchor);
      outreachSlot.replaceChildren(bar);
    }).catch(error=>{if(outreachSlot.isConnected)outreachSlot.textContent=error.message;});
  }
}
function descriptionMarkup(job){let previous='';return (job.description_sections||[]).map(section=>{const heading=section.heading!==previous?'<h4>'+esc(section.heading)+'</h4>':'';previous=section.heading;return heading+'<p>'+esc(section.text)+'</p>';}).join('')||esc(job.description||'Description unavailable. Open the employer listing to verify requirements.');}
function statsMarkup(values) {return values.map(([number,label])=>'<div><strong>'+esc(number??"—")+'</strong><span>'+esc(label)+'</span></div>').join("");}
function renderSummary() {
  const counts=state.payload.counts||{},directory=state.directory.counts||{};
  $("counts").innerHTML=statsMarkup([[counts.candidates,"Potential review leads"],[directory.total,"Employers catalogued"],[directory.live_feeds,"Checked employer feeds"],[counts.shortlisted,"Shortlisted leads"]]);
  const screening=state.payload.screening||{};
  $('screeningSummary').textContent=(counts.candidates??0)+' review leads from '+Number(counts.found||0).toLocaleString('en-IN')+' stored listings · see screening';
  $('screeningBreakdown').innerHTML=(screening.exclusions||[]).map(item=>'<span>'+esc(item.label)+': <b>'+Number(item.count||0).toLocaleString('en-IN')+'</b></span>').join('')+'<span>Sources currently failing: <b>'+Number(screening.source_failures||0)+'</b></span>';
  $("employerStats").innerHTML=statsMarkup([[directory.total,"Employers in the directory"],[directory.live_feeds,"Checked live feeds"],[directory.ready,"Feeds ready to scan"],[(directory.manual||0)+(directory.research||0),"Manual / research-only employers"]]);
  $("navJobCount").textContent=counts.candidates??"—";$("navEmployerCount").textContent=directory.total??"—";
  const scan=state.payload.scan||{};
  $("lastUpdated").textContent=scan.finished_at?"Last discovery: "+formatDate(scan.finished_at):scan.started_at?"Discovery running · "+(scan.completed||0)+"/"+scan.total+" feeds":"No discovery scan recorded yet";
  $("scanHeading").textContent=scan.status==="running"?"Job discovery in progress":scan.status==="complete"?"Last discovery completed":scan.status==="stopped"?"Discovery paused safely":"Discovery status";
  $("scanStatus").textContent=scan.started_at?[(scan.completed||0)+"/"+scan.total+" feeds checked",(scan.fetched||0).toLocaleString("en-IN")+" raw listings fetched",(scan.failed||0)+" source failures",counts.candidates+" review leads",formatDate(scan.finished_at||scan.started_at)].join(" · "):"No scan recorded. Jobs are saved independently of applications.";
  $("scanProgress").max=scan.total||1;$("scanProgress").value=scan.completed||0;
  $("scanHistory").innerHTML=(state.payload.history||[]).slice(-5).reverse().map(run=>'<div class="application-row"><div><h3>'+esc(run.scope==="selected_feeds"?"Selected-feed recheck":"Full configured-feed scan")+'</h3><p>'+esc(formatDate(run.started_at))+' · '+run.completed+'/'+run.total+' feeds · '+run.failed+' failures · '+run.fetched+' fetched</p></div><span class="badge">'+esc(run.status)+'</span></div>').join("")||'<p class="field-hint">No previous run records yet.</p>';
  renderCoverage();renderSources();
}
function renderCoverage() {
  const progress=state.coverage||{};
  $("coverageStatus").textContent=progress.total?"Employer research: "+progress.status+" · "+progress.completed+"/"+progress.total+" companies · "+(progress.boards_found||0)+" new linked feeds"+(progress.current?" · "+progress.current:""):"Employer research checks official career pages separately from job matching. A catalogue entry is not a vacancy.";
  $("expandCoverage").disabled=!state.live||state.running||progress.status==="running";
  $("stop").disabled=!state.live||(!state.running&&progress.status!=="running");
}
function setupCompanies() {
  if(!$("companyCoverage").querySelector('[value="partial"]'))$("companyCoverage").add(new Option("Partial coverage","partial"));
  const existing=$("companyIndustry").value;
  $("companyIndustry").innerHTML='<option value="all">All industries</option>'+(state.directory.industries||[]).map(industry=>'<option value="'+esc(industry)+'">'+esc(industry)+'</option>').join("");
  if([...$("companyIndustry").options].some(option=>option.value===existing))$("companyIndustry").value=existing;
  renderCompanies();
}
function renderCompanies() {
  const filter=state.companyFilters;
  const employers=state.directory.employers.filter(company=>(filter.industry==="all"||company.industry===filter.industry)&&(filter.coverage==="all"||company.coverage===filter.coverage)&&(filter.india!=="observed"||company.india_hiring_status==="listings_observed")&&(!filter.query||[company.name,company.industry,labels[company.category]].join(" ").toLowerCase().includes(filter.query)));
  $("companyResultCount").textContent=employers.length+" employers · ordered by research priority";
  $("companyGrid").innerHTML=employers.slice(0,state.companyShown).map(company=>{
    const career=safeUrl(company.career_url),home=safeUrl(company.homepage),status=coverageLabels[company.coverage]||"Research queue";
    const size=company.employee_count&&company.employee_count_source?Number(company.employee_count).toLocaleString("en-IN")+" employees (sourced)":"Employee scale unverified";
    return '<article class="company-card">'+companyMark(company.name)+'<h3>'+esc(company.name)+'</h3><div class="industry">'+esc(company.industry)+'</div><div class="coverage-row"><span class="badge '+(company.coverage==="live_feed"?"mint":company.coverage==="source_error"?"amber":"")+'">'+esc(status)+'</span><span class="badge">Tier '+company.priority_tier+'</span>'+(company.india_hiring_status==="listings_observed"?'<span class="badge mint">India listings observed</span>':'')+'</div><p>'+esc(size)+'. '+(company.coverage==="live_feed"?esc(company.candidate_count||0)+" current profile review leads.":esc(company.verification_note||company.note||"India vacancies still need checking."))+'</p><div class="company-actions">'+((career||home)?'<a href="'+esc(career||home)+'" target="_blank" rel="noopener noreferrer">'+(career?"Official career entry":"Company website")+'</a>':'')+(company.candidate_count?'<button class="text-button" data-company="'+esc(company.name)+'">View '+company.candidate_count+' leads</button>':'<span>Not a vacancy claim</span>')+'</div></article>';
  }).join("")||empty("No companies in this view.","Try a broader industry or coverage selection.");
  $("moreCompanies").hidden=employers.length<=state.companyShown;
}
function renderSources() {
  const query=$("sourceQuery").value.trim().toLowerCase(),checks=state.payload.sources||{};
  const names=[...new Set([...state.registry.map(source=>source.name),...Object.keys(checks)])].filter(name=>name.toLowerCase().includes(query));
  $("sourceList").innerHTML=names.map(name=>{
    const source=state.registry.find(item=>item.name===name)||{},check=checks[name]||{};
    const url=safeUrl(source.homepage||check.homepage);
    const status=check.status==="ok"?"Checked":check.status==="partial"?"Partial coverage":check.status==="error"?"Needs attention":source.enabled?"Ready to scan":"Manual / optional";
    const coverage=check.coverage;
    const completeness=coverage?'<p>'+esc(coverage.scope||"Declared scope unavailable")+' · Listings '+(coverage.listings_complete?"complete":"partial")+' · Details '+(coverage.details_complete?"complete":"partial")+' · '+Number(coverage.fetched_details||0)+' details fetched · '+Number(coverage.reused_details||0)+' cached descriptions retained · '+Number(coverage.deferred||0)+' detail checks deferred</p>':"";
    return '<div class="source"><div class="source-head"><h3>'+esc(name)+'</h3><span class="badge '+(check.status==="ok"?"mint":["error","partial"].includes(check.status)?"amber":"")+'">'+status+'</span></div><p>'+esc(labels[source.category||check.category]||"Other")+(check.fetched!==undefined?" · "+check.fetched+" listings fetched":"")+(check.checked_at?" · "+esc(formatDate(check.checked_at)):"")+'</p>'+completeness+'<p class="'+(check.error?"source-warning":"")+'">'+esc(check.error||source.note||"No source notes recorded")+'</p>'+(url?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">View source</a>':'')+'</div>';
  }).join("")||'<p class="field-hint">No source checks in this view.</p>';
}
function renderProfile(profile) {
  state.profile=profile;$("profileEditor").value=JSON.stringify(profile,null,2);
  const personal=profile.personal||{},career=profile.career_details||{},experience=profile.skills_and_experience||{},education=profile.education||{};
  const values={profFirst:personal.first_name,profLast:personal.last_name,profFull:personal.full_name,profEmail:personal.email,profPhone:personal.phone,profLinkedin:profile.socials?.linkedin,profGithub:profile.socials?.github,profMonths:experience.full_time_months??(experience.total_years_experience===undefined?"":experience.total_years_experience*12),profNotice:career.current_notice_period_days,profYear:education.graduation_year,profSalary:career.minimum_ctc_inr,profDegree:education.field_of_study,profSkills:(experience.skills||[]).join(", ")};
  Object.assign(values,{profMiddle:personal.middle_name,profPhoneCode:personal.phone_country_code,profLanguages:(personal.languages||[]).join(', '),profAddress1:personal.address_line1,profAddress2:personal.address_line2,profCity:personal.city,profState:personal.state,profCountry:personal.country,profPostal:personal.postal_code,profPortfolio:profile.socials?.portfolio,profInstitution:education.institution,profQualification:education.degree,profGpa:education.gpa,profGpaScale:education.gpa_scale,profAvailable:career.available_start_date,profEmploymentStatus:profile.employment?.status,profEmployer:profile.employment?.current_employer,profJobTitle:profile.employment?.current_job_title});
  for(const [id,value]of Object.entries(values))$(id).value=value??"";
  $("candidateName").textContent=personal.full_name||"Candidate workspace";$("candidateAvatar").textContent=initials(personal.full_name||"NK");
  renderSearchPreferences({maximum_required_years:career.maximum_required_years,minimum_ctc_inr:career.minimum_ctc_inr,salary_floor_exempt_categories:career.salary_floor_exempt_categories});
  $("profileSummary").innerHTML=[["Full-time experience",(experience.full_time_months??6)+" months"],["Internship","Tracked separately"],["Notice period",career.current_notice_period_days===0?"Immediate":(career.current_notice_period_days??"Unknown")+" days"],["Minimum target",career.minimum_ctc_inr?"₹"+Number(career.minimum_ctc_inr).toLocaleString("en-IN")+" / year":"Unknown"],["Work arrangement",(career.preferred_work_types||[]).join(" · ")],["Excluded states",(career.excluded_states||[]).join(", ")]].map(([label,value])=>'<div><span>'+esc(label)+'</span><b>'+esc(value)+'</b></div>').join("");
  $("profileForm").querySelectorAll("input,textarea,select").forEach(input=>input.disabled=false);
  for(const id of ["saveProfile","saveAdvanced","profileEditor","exportApplyProfile"])$(id).disabled=false;
  $("profileConnectionHelp").hidden=true;
}
async function loadPrivateProfile() {
  if(!backend)return;
  try {
    renderProfile(await api("/api/profile"));
    $("profileStatus").textContent="Private profile ready. Edit your details, then Save profile.";
  } catch(error) {
    $("profileStatus").textContent="Private profile unavailable: "+error.message;
  }
}
function renderSearchPreferences(preferences) {
  if(!preferences||!Object.keys(preferences).length)return;
  const context=Array.from(document.querySelectorAll('.search-context>span:not(.context-separator)'));
  if(context[2])context[2].textContent='0–'+(preferences.maximum_required_years??1)+' year required experience';
  if(context[3])context[3].textContent='Flexible pay at MNCs / product companies · unpublished pay included';
}
function setConnection(text,offline=false) {$("connection").textContent=text;$("connection").classList.toggle("offline",offline);}
async function refreshJobs() {
  if(!state.live||state.fetching)return;
  state.fetching=true;
  try {state.payload=await api("/api/jobs"+(state.fullData?"?include_excluded=true":""));renderSummary();if(!state.filters)setupFilters();else renderJobs();renderSaved();}
  catch(error){setConnection("Backend unavailable · saved view",true);$("scanStatus").textContent=error.message;}
  finally{state.fetching=false;}
}
async function refreshDirectory() {
  if(!state.live)return;
  try {state.directory=await api("/api/employers");setupCompanies();renderSummary();}catch(error){$("companyResultCount").textContent=error.message;}
}
async function poll() {
  if(!state.live||state.refreshing)return;
  state.refreshing=true;
  try {
    const [status,coverage]=await Promise.all([api("/api/status"),api("/api/coverage")]);
    const wasRunning=state.running;state.running=status.is_running;state.coverage=coverage;
    setConnection(state.running?"Local workspace · "+status.current_mode.replace(/_/g," "):"Local workspace · connected");
    $("scan").disabled=state.running;renderCoverage();
    const scanFinished=wasRunning&&!state.running;
    if(state.running||scanFinished)await refreshJobs();
    if(coverage.status==="running"||scanFinished)await refreshDirectory();
    if(window.RoleAtlasAlerts)await window.RoleAtlasAlerts.refresh();
  } catch(error){setConnection("Backend offline · saved view",true);}
  finally{state.refreshing=false;}
}
async function initialize() {
  const appliedToggle=document.createElement('label');
  appliedToggle.className='check-line';
  appliedToggle.innerHTML='<input type="checkbox" id="showAppliedJobs">Show applied jobs';
  $('appliedChips').before(appliedToggle);
  $('showAppliedJobs').onchange=()=>{showAppliedJobs=$('showAppliedJobs').checked;renderJobs();};
  persistSaved();showTab(location.hash.slice(1)||"jobs",false);
  const profileReady=loadPrivateProfile();
  if(backend) {
    try {
      const status=await api("/api/status");
      const [payload,registry,directory,coverage]=await Promise.all([api("/api/jobs"),api("/api/discovery/sources"),api("/api/employers"),api("/api/coverage")]);
      state.live=true;state.payload=payload;state.registry=registry.sources;state.directory=directory;state.coverage=coverage;state.running=status.is_running;
      setConnection("Local workspace · connected");
      for(const id of ["downloadExtension","exportApplyProfile"])$(id).disabled=false;
      $("assistantStatus").textContent="Local downloads ready. Install the extension, review your profile and preview one application at a time.";
      $("backendUrl").value=backend;
      try{
        const history=await api("/api/applications");
        $("applicationList").classList.remove("empty-state","compact-state");
        $("applicationList").innerHTML=history.map(item=>'<div class="application-row"><div><h3>'+esc(item.job_title)+'</h3><p>'+esc(item.company_name)+'</p></div><span class="badge">'+esc(item.status)+'</span></div>').join("")||empty("No submitted applications recorded.","Found and draft-filled jobs live in discovery, not in submission history.");
      }catch(error){$("applicationList").textContent=error.message;}
    }catch(error){state.live=false;setConnection("Snapshot mode · backend offline",true);}
  }
  if(!state.live) {
    setConnection("Published snapshot · read-only",true);
    try{state.payload=await publicJson("data/jobs.json");state.registry=state.payload.registry||[];}catch(error){$("scanStatus").textContent=error.message;}
    try{state.directory=await publicJson("data/employers.json");}catch(error){$("companyResultCount").textContent=error.message;}
    $("scan").disabled=true;$("expandCoverage").disabled=true;
    $("assessment").querySelector('[value="all"]').disabled=true;
    $("assessment").querySelector('[value="all"]').textContent="Excluded · local only";
    $("backendUrl").value=backend;
  }
  await profileReady;
  if(!state.profile) {
    $("profileForm").querySelectorAll("input,textarea").forEach(input=>input.disabled=true);
    $("profileConnectionHelp").hidden=false;
    if(!backend)$("profileStatus").textContent="This public snapshot is read-only. Open your local dashboard below to edit and export your private profile.";
    $("profileSummary").textContent="A public snapshot never contains your contact details.";
  }
  if(!state.live)renderSearchPreferences(state.payload.search_preferences);
  await refreshAppliedJobs();
  setupCompanies();renderSummary();setupFilters();renderSaved();
  setInterval(refreshAppliedJobs,30000);
  window.addEventListener('focus',refreshAppliedJobs);
  window.addEventListener('roleatlas-application-updated',refreshAppliedJobs);
  window.addEventListener('storage',event=>{if(event.key==='roleatlas_applied_jobs_v1'){appliedJobs.sync();renderJobs();renderSaved();}});
  if(state.live){await poll();connectLogs();setInterval(poll,8000);setInterval(()=>{if(!state.running)refreshJobs();},60000);}
  if(state.live&&window.RoleAtlasLogs)window.RoleAtlasLogs.refresh(true);
  if(location.hash.startsWith('#job/'))await showJob(decodeURIComponent(location.hash.slice(5)));
}
function connectLogs() {
  if(!state.live)return;
  const socket=new WebSocket(backend.replace(/^http/,"ws")+"/ws/logs");
  socket.onmessage=event=>{
    try{const entry=JSON.parse(event.data);if(window.RoleAtlasLogs){window.RoleAtlasLogs.refresh();return;}$("logs").textContent=($("logs").textContent+"\n"+entry.message).slice(-35000);}catch{}
  };
  socket.onclose=()=>setTimeout(connectLogs,15000);
}
document.addEventListener("click",event=>{
  const markApplied=event.target.closest('[data-mark-applied]');if(markApplied){markJobApplied(markApplied.dataset.markApplied,markApplied);return;}
  const unsave=event.target.closest('[data-unsave]');if(unsave){state.saved.delete(unsave.dataset.unsave);persistSaved();renderSaved();return;}
  const nav=event.target.closest("[data-tab],[data-open-tab]");
  if(nav){showTab(nav.dataset.tab||nav.dataset.openTab);return;}
  const save=event.target.closest("[data-save]");if(save){toggleSaved(save.dataset.save);return;}
  const details=event.target.closest("[data-details]");if(details){showJob(details.dataset.details);return;}
  const application=event.target.closest('[data-open-application]');if(application){window.dispatchEvent(new CustomEvent('roleatlas-open-application',{detail:{jobId:application.dataset.openApplication}}));return;}
  const preview=event.target.closest('[data-preview]');if(preview){showJob(preview.dataset.preview);return;}
  const company=event.target.closest("[data-company]");
  if(company){state.companyScope=company.dataset.company;$("query").value="";applyFilters();showTab("jobs");return;}
  const selection=event.target.closest("[data-select]");
  if(selection){$(selection.dataset.select).querySelectorAll("input").forEach(input=>input.checked=selection.dataset.checked==="true");pendingFilters();}
  const row=event.target.closest('article[data-job]');
  if(row&&!event.target.closest('button,a,input,select,textarea,label,summary,[contenteditable],[role="button"],[role="link"]')) {
    const textSelection=window.getSelection();
    if(textSelection?.toString()&&(row.contains(textSelection.anchorNode)||row.contains(textSelection.focusNode)))return;
    showJob(row.dataset.job,row.querySelector('[data-details]'));
  }
});
$("jobSearch").onsubmit=event=>{event.preventDefault();applyFilters();};
$("applyFilters").onclick=applyFilters;$("resetFilters").onclick=setupFilters;$("sort").onchange=renderJobs;
$("filterPanel").addEventListener("change",pendingFilters);
$("heroLocation").onchange=pendingFilters;
$("query").oninput=pendingFilters;
$("stateSearch").oninput=()=>{$("states").querySelectorAll("label").forEach(label=>label.hidden=!label.textContent.toLowerCase().includes($("stateSearch").value.toLowerCase()));};
$("mobileFilters").onclick=()=>{$("filterPanel").classList.toggle("open");$("mobileFilters").setAttribute("aria-expanded",String($("filterPanel").classList.contains("open")));};
$("more").onclick=()=>{state.shown+=20;renderJobs();};
$("closeDialog").onclick=()=>$("jobDialog").close();
$("jobDialog").addEventListener("click",event=>{
  if(event.target!==$('jobDialog'))return;
  const bounds=$('jobDialog').getBoundingClientRect();
  if(event.clientX<bounds.left||event.clientX>bounds.right||event.clientY<bounds.top||event.clientY>bounds.bottom)$('jobDialog').close();
});
$('jobDialog').addEventListener('close',()=>{
  document.body.classList.remove('dialog-open');
  const visible=element=>element?.isConnected&&element.getClientRects().length>0;
  const target=visible(dialogTrigger)?dialogTrigger:Array.from(document.querySelectorAll('[data-preview]')).find(button=>button.dataset.preview===dialogJobId&&visible(button))||document.querySelector('.main-nav [aria-current="page"]');
  target?.focus({preventScroll:true});
});
$("themeToggle").onclick=()=>{const theme=document.documentElement.dataset.theme==="dark"?"light":"dark";document.documentElement.dataset.theme=theme;localStorage.setItem("roleatlas_jobboard_theme",theme);jobMapView.setTheme(theme);$('themeToggle').setAttribute('aria-label','Switch to '+(theme==='dark'?'light':'dark')+' mode');};
$("profileShortcut").onclick=()=>showTab("profile");$("editPreferences").onclick=()=>showTab("profile");
$("mobileMenu").onclick=()=>{const expanded=document.querySelector('.rail').classList.toggle('expanded');$("mobileMenu").setAttribute('aria-expanded',String(expanded));};
$("helpButton").onclick=()=>toast("Search public employers, review every evidence gap, then open the official listing. Nothing submits without you.");
$("sourceQuery").oninput=renderSources;
$("applyCompanyFilters").onclick=()=>{state.companyFilters={query:$("companyQuery").value.trim().toLowerCase(),industry:$("companyIndustry").value,coverage:$("companyCoverage").value,india:$("companyIndia").value};state.companyShown=30;renderCompanies();};
$("companyQuery").addEventListener("keydown",event=>{if(event.key==="Enter")$("applyCompanyFilters").click();});
$("moreCompanies").onclick=()=>{state.companyShown+=30;renderCompanies();};
$("scan").onclick=async()=>{
  $("scan").disabled=true;
  try{await api("/api/discovery/start",{method:"POST"});toast("Employer discovery started. New jobs appear as sources finish.");await poll();}
  catch(error){toast(error.message);$("scan").disabled=!state.live;}
};
$("expandCoverage").onclick=async()=>{
  if(!state.live)return;
  try{await api("/api/coverage/start",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({limit:40})});toast("Researching the next 40 official employer pages. This does not apply or send messages.");showTab("sources");await poll();}
  catch(error){toast(error.message);}
};
$("stop").onclick=async()=>{try{const result=await api("/api/stop",{method:"POST"});toast(result.message+"; current public requests will finish safely.");await poll();}catch(error){toast(error.message);}};
function numeric(id) {if($(id).value.trim()==="")throw new Error("Please enter a value for "+$(id).closest("label").childNodes[0].textContent.trim());const value=Number($(id).value);if(!Number.isFinite(value)||value<0)throw new Error("Numeric profile values must be finite and non-negative.");return value;}
async function saveProfile(profile) {
  await api("/api/profile",{method:"POST",headers:{"Content-Type":"application/json",...(state.profileRevision?{'If-Match':state.profileRevision}:{})},body:JSON.stringify(profile)});
  renderProfile(profile);$("profileStatus").textContent="Profile saved. Paired extensions load these details automatically—no export needed. Existing listings are re-assessed; run discovery to refresh employer data.";toast("Profile updated.");await refreshJobs();
}
$("profileForm").onsubmit=async event=>{
  event.preventDefault();if(!state.profile)return;
  try{
    const profile=structuredClone(state.profile);
    profile.personal={...profile.personal,first_name:$("profFirst").value.trim(),middle_name:$("profMiddle").value.trim(),last_name:$("profLast").value.trim(),full_name:$("profFull").value.trim(),email:$("profEmail").value.trim(),phone:$("profPhone").value.trim(),phone_country_code:$("profPhoneCode").value.trim(),languages:$("profLanguages").value.split(',').map(item=>item.trim()).filter(Boolean),address_line1:$("profAddress1").value.trim(),address_line2:$("profAddress2").value.trim(),city:$("profCity").value.trim(),state:$("profState").value.trim(),country:$("profCountry").value.trim(),postal_code:$("profPostal").value.trim()};
    profile.socials={...profile.socials,linkedin:$("profLinkedin").value.trim(),github:$("profGithub").value.trim(),portfolio:$("profPortfolio").value.trim()};
    const months=numeric("profMonths");
    profile.skills_and_experience={...profile.skills_and_experience,full_time_months:months,total_years_experience:months/12,skills:$("profSkills").value.split(",").map(item=>item.trim()).filter(Boolean)};
    profile.career_details={...profile.career_details,current_notice_period_days:numeric("profNotice"),minimum_ctc_inr:numeric("profSalary"),available_start_date:$("profAvailable").value};
    const optionalNumber=id=>$(id).value.trim()===''?null:numeric(id);
    profile.education={...profile.education,graduation_year:numeric("profYear"),field_of_study:$("profDegree").value.trim(),degree:$("profQualification").value.trim(),institution:$("profInstitution").value.trim(),gpa:optionalNumber('profGpa'),gpa_scale:optionalNumber('profGpaScale')};
    profile.employment={...profile.employment,status:$("profEmploymentStatus").value,current_employer:$("profEmployer").value.trim(),current_job_title:$("profJobTitle").value.trim()};
    await saveProfile(profile);
  }catch(error){$("profileStatus").textContent=error.message;toast(error.message);}
};
$("saveAdvanced").onclick=async()=>{try{await saveProfile(JSON.parse($("profileEditor").value));}catch(error){$("profileStatus").textContent=error.message;toast(error.message);}};
$("connect").onclick=()=>{
  const url=$("backendUrl").value.trim().replace(/\/$/,"");
  if(url&&!safeUrl(url)){toast("Use a valid HTTP(S) backend URL.");return;}
  if(url)localStorage.setItem("wrangler_discovery_backend",url);else localStorage.removeItem("wrangler_discovery_backend");location.reload();
};
function downloadBlob(blob,filename){const url=URL.createObjectURL(blob),link=document.createElement("a");link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);}
async function downloadAssistant(path,filename) {
  if(!state.live&&!(path==="/api/apply-assistant/profile"&&state.profile)){toast("Open the local backend to download this file.");return;}
  try{const response=await fetch(backend+path,{cache:"no-store"});if(!response.ok)throw new Error("Download failed: HTTP "+response.status);downloadBlob(await response.blob(),filename);$("assistantStatus").textContent="Downloaded "+filename+". Keep any private profile file off public repositories.";toast("Download ready.");}
  catch(error){$("assistantStatus").textContent=error.message;toast(error.message);}
}
$("downloadExtension").onclick=()=>downloadAssistant("/api/apply-assistant/extension","review-and-fill.zip");
$("exportApplyProfile").onclick=()=>{if(confirm("Have you reviewed your profile? This creates a private local JSON file with your name, contact details, education, full-time experience and notice period. Never publish it; import it only into the reviewed extension."))downloadAssistant("/api/apply-assistant/profile","private-apply-profile.json");};
$("exportDirectory").onclick=()=>{
  const columns=["name","category","industry","priority_tier","homepage","career_url","coverage","candidate_count","employee_count","verification_status"];
  function csv(value){let text=String(value??"");if(/^[=+@\-\t\r]/.test(text))text="'"+text;return '"'+text.replace(/"/g,'""')+'"';}
  const rows=[columns,...state.directory.employers.map(company=>columns.map(key=>company[key]))];
  downloadBlob(new Blob(["\uFEFF"+rows.map(row=>row.map(csv).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}),"roleatlas-employer-directory.csv");toast("Employer research list exported. It is not a list of confirmed vacancies.");
};
window.addEventListener("hashchange",()=>showTab(location.hash.slice(1),false));
initialize().catch(error=>{setConnection("Workspace needs attention",true);toast(error.message);$("results").innerHTML=empty("The workspace couldn't finish loading.",error.message);});
