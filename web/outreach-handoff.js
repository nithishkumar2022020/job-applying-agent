(() => {
  const keys=['application_id','job_id','source_revision','company','title','posting_url'];
  const queryKeys=new Set('job_id jobid gh_jid requisitionid requisition_id reqid job id pid jid jobreqid jobpostingid positionid lang locale page'.split(' '));
  function text(value,label,maximum){
    if(typeof value!=='string'||!value||value!==value.trim()||value.length>maximum||/[\x00-\x1f\x7f]/.test(value))throw Error('A public '+label+' is needed before opening outreach.');
    return value;
  }
  function postingUrl(value){
    text(value,'listing URL',2000);
    let parsed;try{parsed=new URL(value);}catch{throw Error('This listing needs a valid public HTTPS employer URL.');}
    if(!value.startsWith('https://')||parsed.protocol!=='https:'||parsed.username||parsed.password||parsed.hash||parsed.port&&parsed.port!=='443'||!parsed.hostname.includes('.')||/[\d.]$/.test(parsed.hostname)&&/^[\d.]+$/.test(parsed.hostname)||parsed.hostname.includes(':')||/(?:^|\.)(?:localhost|local|internal|invalid|lan|home|corp|intranet|localdomain|arpa|onion)$/.test(parsed.hostname))throw Error('Outreach needs a public HTTPS listing URL without private hosts, credentials, ports or fragments.');
    const names=new Set();
    if([...parsed.searchParams].length>8)throw Error('Use a public listing URL without private or tracking parameters.');
    for(const [name,part] of parsed.searchParams){
      if(names.has(name.toLowerCase())||!queryKeys.has(name.toLowerCase())||!/^[A-Za-z0-9_-]{1,120}$/.test(part))throw Error('Use a public listing URL without private or tracking parameters.');
      names.add(name.toLowerCase());
    }
    let path=parsed.pathname;
    try{for(let count=0;count<5;count++){const decoded=decodeURIComponent(path);if(decoded===path)break;path=decoded;}}catch{throw Error('The listing URL contains an unsupported encoded path.');}
    if(/[%@\\\s\x00-\x1f\x7f]/.test(path)||/(?:^|[\/;=])(?:token|secret|password|session|auth|api[-_]?key|signature|email|profile|resume|answers?)(?:[\/;=]|$)/i.test(path))throw Error('Do not transfer private or credential-bearing listing paths.');
    return value;
  }
  async function hash(value){
    if(!globalThis.crypto?.subtle)throw Error('This browser cannot prepare the private local outreach link.');
    return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))].map(part=>part.toString(16).padStart(2,'0')).join('');
  }
  const RESUMEMAKER_ORIGIN='http://localhost:5173';
  const CORRESPOND_ORIGIN='http://127.0.0.1:8021';
  function normalizeLocalUiOrigin(rawOrigin){
    if(!rawOrigin)return RESUMEMAKER_ORIGIN;
    let parsed;try{parsed=new URL(rawOrigin);}catch{throw Error('Use a local http://localhost or http://127.0.0.1 origin for ResumeMaker.');}
    if(parsed.protocol!=='http:'||!['localhost','127.0.0.1'].includes(parsed.hostname)||parsed.username||parsed.password||parsed.pathname!=='/'||parsed.search||parsed.hash)throw Error('ResumeMaker handoff target must be a clean loopback origin.');
    return parsed.origin;
  }
  async function buildSnapshotAndFragment(job){
    if(!job||typeof job!=='object'||job.active!==true||job.status==='excluded')throw Error('Choose an active, relevant listing before preparing outreach.');
    const jobId=text(job.id,'job identifier',100);
    if(!/^[A-Za-z0-9_-]+$/.test(jobId))throw Error('This legacy job identifier needs review before an outreach handoff.');
    const company=text(job.company,'company name',200),title=text(job.title,'role title',200),url=postingUrl(job.apply_url);
    const identity=await hash(jobId),revision=await hash(JSON.stringify([jobId,company,title,url]));
    const snapshot={application_id:'selection_'+identity.slice(0,24),job_id:jobId,source_revision:Number.parseInt(revision.slice(0,12),16),company,title,posting_url:url};
    const fragment=encodeURIComponent(JSON.stringify(snapshot));
    if(fragment.length>11000)throw Error('This public job selection is too large for a reviewed local handoff link.');
    return {snapshot,fragment};
  }
  async function prepare(job){
    const {snapshot,fragment}=await buildSnapshotAndFragment(job);
    return {snapshot,url:CORRESPOND_ORIGIN+'/#application-handoff='+fragment,resumeMakerUrl:RESUMEMAKER_ORIGIN+'/#application-handoff='+fragment};
  }
  async function prepareResumeMaker(job,targetOrigin=RESUMEMAKER_ORIGIN){
    const origin=normalizeLocalUiOrigin(targetOrigin);
    const {snapshot,fragment}=await buildSnapshotAndFragment(job);
    return {snapshot,url:origin+'/#application-handoff='+fragment};
  }
  const handoff={prepare,prepareResumeMaker,keys,RESUMEMAKER_ORIGIN,CORRESPOND_ORIGIN};
  globalThis.RoleAtlasOutreachHandoff=handoff;
  if(typeof module!=='undefined')module.exports=handoff;
})();
