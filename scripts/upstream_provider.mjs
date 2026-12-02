import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {isIP} from 'node:net';

export function publicProviderPolicy(filename,root,seen=new Set()) {
  filename=path.resolve(filename);
  if(!filename.startsWith(path.resolve(root)+path.sep))throw Error('Provider dependency outside pinned sources');
  if(seen.has(filename))return;seen.add(filename);
  const source=fs.readFileSync(filename,'utf8');
  if(/(?:from\s*|import\s*\(\s*|import\s*)['"](?:playwright[^'"]*|puppeteer[^'"]*|(?:node:)?(?:child_process|https?|http2|worker_threads)|undici)['"]/.test(source)||/['"][^'"]*\/_browser\.mjs['"]/.test(source))throw Error('Provider needs browser/alternate transport review; no automatic execution');
  for(const match of source.matchAll(/(?:from\s*|import\s*\(\s*|import\s*)['"](\.[^'"]+\.mjs)['"]/g)){
    const dependency=path.resolve(path.dirname(filename),match[1]);
    if(path.basename(dependency)==='_http.mjs')continue;
    publicProviderPolicy(dependency,root,seen);
  }
}

export function robotsRules(text,agent='roleatlas') {
  const groups=[];let current=null,seenRule=false;
  for(const raw of text.split(/\r?\n/)) {
    const line=raw.split('#')[0],separator=line.indexOf(':');if(separator<0)continue;
    const key=line.slice(0,separator).trim().toLowerCase(),value=line.slice(separator+1).trim();
    if(key==='user-agent'){if(!current||seenRule){current={agents:[],rules:[],delay:0};groups.push(current);seenRule=false;}current.agents.push(value.toLowerCase());}
    else if(current){seenRule=true;if(['allow','disallow'].includes(key)&&value)current.rules.push({allow:key==='allow',path:value});if(key==='crawl-delay'&&Number.isFinite(Number(value)))current.delay=Math.max(current.delay,Number(value));}
  }
  const matching=groups.filter(group=>group.agents.some(value=>value!=='*'&&agent.toLowerCase().includes(value)));
  const selected=matching.length?matching:groups.filter(group=>group.agents.includes('*'));
  return {delay:Math.max(2,...selected.map(group=>group.delay)),allowed:url=>{
    const target=new URL(url),requestPath=target.pathname+target.search;let winner=null;
    for(const rule of selected.flatMap(group=>group.rules)){
      const expression='^'+rule.path.split('*').map(part=>part.replace(/[.+?^${}()|[\]\\]/g,'\\$&')).join('.*').replace(/\\\$$/,'$');
      if(new RegExp(expression).test(requestPath)&&(!winner||rule.path.length>winner.path.length||rule.path.length===winner.path.length&&rule.allow))winner=rule;
    }
    return !winner||winner.allow;
  }};
}

export async function runProvider(input) {
  if(!input||!input.root||!/^[a-z0-9][a-z0-9-]{0,60}$/.test(input.provider)||input.provider==='local-parser')throw Error('Unsupported provider identifier');
  const entry=input.entry||{};
  if(entry.parser||entry.transport==='browser'||entry.retriever==='playwright')throw Error('Browser/auth/parser sources remain review-only');
  const root=path.resolve(input.root),directory=path.join(root,'seeder/sources');
  publicProviderPolicy(path.join(directory,'providers',input.provider+'.mjs'),directory);
  const transport=await import(pathToFileURL(path.join(directory,'providers/_http.mjs')));
  const guard=await import(pathToFileURL(path.join(directory,'providers/_ip-guard.mjs')));
  const allowed=new Set(input.allowed_hosts||[]),nativeFetch=globalThis.fetch;
  const budget=Math.max(1,Math.min(20,Number(input.max_requests)||8));
  let attempted=0,blocked=false,stopReason='';const hosts=new Map(),errors=[];
  function check(url){const host=url.hostname.replace(/^\[|\]$/g,'');if(url.protocol!=='https:'||url.username||url.password||url.port||!allowed.has(url.hostname)||host==='localhost'||isIP(host)&&guard.isBlockedAddress(host))throw Object.assign(Error('Unreviewed/private request host'),{status:403});}
  const raw=(url,options)=>guard.providerFetchContext.run({url:String(url),targetHost:new URL(url).hostname},()=>nativeFetch(url,options));
  async function hostPolicy(url){
    if(hosts.has(url.origin))return hosts.get(url.origin);
    const pending=(async()=>{
      const response=await raw(url.origin+'/robots.txt',{redirect:'error',headers:{'User-Agent':'RoleAtlas/1.0'},signal:AbortSignal.timeout(10000)});
      if(response.status===404)return {rules:robotsRules(''),next:0};
      if(!response.ok)throw Object.assign(Error('Robots unavailable'),{status:403});
      const text=await response.text();if(text.length>500000)throw Error('Robots response too large');
      return {rules:robotsRules(text),next:Date.now()+2000};
    })();hosts.set(url.origin,pending);return pending;
  }
  globalThis.fetch=async(inputRequest,options={})=>{
    const url=new URL(typeof inputRequest==='string'||inputRequest instanceof URL?String(inputRequest):inputRequest.url);check(url);
    if(blocked||attempted>=budget)throw Object.assign(Error(stopReason||'Request budget exhausted; partial scan retained'),{status:403});
    attempted++;
    const headers=new Headers(options.headers||{});
    if(headers.has('authorization')||headers.has('cookie'))throw Object.assign(Error('Authenticated requests are not enabled'),{status:403});
    const policy=await hostPolicy(url);
    if(!policy.rules.allowed(url)||policy.rules.delay>60)throw Object.assign(Error('Robots restriction'),{status:403});
    const scheduled=Math.max(Date.now(),policy.next);policy.next=scheduled+policy.rules.delay*1000;
    await new Promise(resolve=>setTimeout(resolve,Math.max(0,scheduled-Date.now())));
    headers.set('User-Agent','RoleAtlas/1.0 (+public-employer-discovery)');
    try{
      const response=await raw(inputRequest,{...options,headers,redirect:'error',signal:options.signal||AbortSignal.timeout(15000)});
      if([401,403,429].includes(response.status)){blocked=true;throw Object.assign(Error('Source access restriction; no bypass/retry'),{status:403});}
      if(!response.ok){errors.push('http_'+response.status);throw Object.assign(Error('Public endpoint unavailable'),{status:403});}
      const chunks=[];let size=0;const reader=response.body?.getReader();
      if(reader)for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>12_000_000){await reader.cancel();throw Error('Response size budget exceeded');}chunks.push(value);}
      return new Response(Buffer.concat(chunks.map(chunk=>Buffer.from(chunk))),{status:response.status,headers:response.headers});
    }catch(error){errors.push(error.message.includes('restriction')?'access_restricted':'request_failed');throw error;}
  };
  const guardedFetch=globalThis.fetch;
  globalThis.fetch=async(...args)=>{try{return await guardedFetch(...args);}catch(error){blocked=true;stopReason=stopReason||error.message;if(!errors.length)errors.push('request_or_robots_restriction');throw Object.assign(Error(stopReason),{status:403});}};
  try{
    const module=await import(pathToFileURL(path.join(directory,'providers',input.provider+'.mjs')));
    if(module.default?.id!==input.provider||typeof module.default.fetch!=='function')throw Error('Provider contract mismatch');
    const provider=module.default;
    const ctx=transport.makeHttpCtx();ctx.maxPages=Math.max(1,Math.min(5,Number(input.max_pages)||2));ctx.budgetMs=35000;
    const resolved={...entry,name:entry.company||entry.name,careers_url:entry.careers_url||entry.url,keywords:[]};
    const jobs=await provider.fetch(resolved,ctx);
    if(!Array.isArray(jobs))throw Error('Invalid provider response');
    const reported=typeof jobs.total_reported==='number'?jobs.total_reported:null;
    const complete=!blocked&&!jobs.truncated&&!jobs.workdayTruncated&&!errors.length&&(reported!==null?jobs.length===reported:provider.complete===true&&jobs.length>0);
    return {provider:input.provider,jobs:jobs.slice(0,2000),coverage:{complete:complete&&jobs.length<=2000,total_reported:reported,raw_count:jobs.length,requests:attempted,budget,errors,scope:'bounded_public_board'}};
  }finally{globalThis.fetch=nativeFetch;}
}

if(process.argv[1]&&path.resolve(process.argv[1])===path.resolve(new URL(import.meta.url).pathname)){
  const original=console.log;console.log=()=>{};console.warn=()=>{};console.error=()=>{};
  try{const input=JSON.parse(fs.readFileSync(0,'utf8'));original(JSON.stringify(await runProvider(input)));}
  catch(error){original(JSON.stringify({error:error.message,code:error.status||null}));process.exitCode=1;}
}
