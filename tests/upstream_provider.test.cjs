const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');

test('robots longest rule, wildcard, agent-specific groups and courtesy delay',async()=>{
  const {robotsRules}=await import('../scripts/upstream_provider.mjs');
  const policy=robotsRules('User-agent: *\nDisallow: /private\nAllow: /private/jobs\nCrawl-delay: 4');
  assert.equal(policy.allowed('https://example.invalid/private/contact'),false);
  assert.equal(policy.allowed('https://example.invalid/private/jobs'),true);
  assert.equal(policy.delay,4);
  assert.equal(robotsRules('User-agent: *\nDisallow: /\nUser-agent: RoleAtlas\nAllow: /jobs').allowed('https://example.invalid/jobs'),true);
  assert.equal(robotsRules('User-agent: *\nDisallow: /*?secret=*$').allowed('https://example.invalid/jobs?secret=1'),false);
});

test('bounded upstream adapter enforces robots, host, auth, completeness and no retry on 429',async()=>{
  const {runProvider}=await import('../scripts/upstream_provider.mjs');
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'roleatlas-provider-'));
  const directory=path.join(root,'seeder/sources/providers');fs.mkdirSync(directory,{recursive:true});
  fs.writeFileSync(path.join(directory,'_http.mjs'),'export const makeHttpCtx=()=>({fetchJson:async(url,options)=>await (await fetch(url,options)).json()});');
  fs.writeFileSync(path.join(directory,'_ip-guard.mjs'),'export const providerFetchContext={run:(_,fn)=>fn()};export const isBlockedAddress=()=>true;');
  fs.writeFileSync(path.join(directory,'fixture.mjs'),`export default {id:'fixture',complete:true,fetch:async(entry,ctx)=>{const data=await ctx.fetchJson(entry.api,entry.options||{});const jobs=data.jobs||[];if(data.total!==undefined)jobs.total_reported=data.total;return jobs;}};`);
  const original=global.fetch;let calls=[];
  async function run({api='https://public.example.invalid/jobs',robots='',status=200,jobs=[{title:'Engineer'}],total,options}={}){
    calls=[];global.fetch=async(url)=>{calls.push(String(url));return String(url).endsWith('/robots.txt')?new Response(robots,{status:404}):new Response(JSON.stringify({jobs,total}),{status});};
    if(robots)global.fetch=async(url)=>{calls.push(String(url));return String(url).endsWith('/robots.txt')?new Response(robots):new Response(JSON.stringify({jobs,total}),{status});};
    return runProvider({root,provider:'fixture',entry:{api,options},allowed_hosts:['public.example.invalid','127.0.0.1'],max_requests:1});
  }
  try{
    assert.equal((await run()).coverage.complete,true);
    assert.equal((await run({jobs:[]})).coverage.complete,false);
    assert.equal((await run({jobs:[],total:0})).coverage.complete,true);
    assert.equal((await run({total:2})).coverage.complete,false);
    await assert.rejects(run({status:429}),/restriction/);assert.equal(calls.length,2);
    await assert.rejects(run({robots:'User-agent: *\nDisallow: /'}),/Robots/);assert.equal(calls.length,1);
    await assert.rejects(run({api:'https://127.0.0.1/jobs'}),/private/);assert.equal(calls.length,0);
    await assert.rejects(run({api:'https://evil.invalid/jobs'}),/Unreviewed/);assert.equal(calls.length,0);
    await assert.rejects(run({options:{headers:{Authorization:'Bearer fixture'}}}),/Authenticated/);assert.equal(calls.length,0);
    await assert.rejects(runProvider({root,provider:'local-parser',entry:{}}),/Unsupported/);
    await assert.rejects(runProvider({root,provider:'fixture',entry:{transport:'browser'}}),/review-only/);
    fs.writeFileSync(path.join(directory,'fixture.mjs'),"import {chromium} from 'playwright';export default {};");
    await assert.rejects(run(),/transport review/);assert.equal(calls.length,0);
  }finally{global.fetch=original;fs.rmSync(root,{recursive:true,force:true});}
});

test('pinned numeric matching is compared, not adopted when it rounds or guesses units',()=>{
  const vm=require('node:vm');const context=vm.createContext({console});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../extension/vendor/career-agent-core.js'),'utf8'),context);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../extension/rules.js'),'utf8'),context);
  const upstream=context.CareerAgentCore.pickOption;
  const ours=(value,labels)=>context.ApplyRules.optionMatch('full_time_years',value,labels.map((text,index)=>({text,value:String(index)})));
  assert.equal(upstream(['0 years','1-2 years'],{text:'0.5',num:.5}),0);
  assert.equal(ours('0.5',['0 years','1-2 years']),null);
  assert.equal(upstream(['0-1 years','1-2 years'],{text:'1',num:1}),1);
  assert.equal(ours('1',['0-1 years','1-2 years']),null);
  assert.equal(upstream(['100000-200000'],{text:'1.5',num:1.5}),0);
  assert.equal(ours('1.5',['100000-200000']),null);
  assert.equal(upstream(['0-2 years','3-5 years'],{text:'0.5',num:.5}),0);
  assert.equal(ours('0.5',['0-2 years','3-5 years']).value,'0');
});
