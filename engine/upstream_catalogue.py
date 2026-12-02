"""Original upstream source candidates, kept separate from verified feeds/jobs."""
import hashlib
import json
import re
import shutil
import subprocess
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from engine.upstream_source import BASE, source_root
from engine.company_feeds import Job, SourceResult, clean_text
from engine.geography import locate_cities
from engine.events import EventLog

CATALOGUES=('providers.json','providers-enumerated.json','providers-seeded.json','providers-seeded-review.json')
API_HOSTS={'greenhouse':['boards-api.greenhouse.io'],'lever':['api.lever.co'],'ashby':['api.ashbyhq.com'],'smartrecruiters':['api.smartrecruiters.com'],'zwayam':['public.zwayam.com']}


def key(value):return re.sub(r'[^a-z0-9]','',value.lower())


class UpstreamCatalogue:
    def __init__(self,store,base=BASE):
        self.store,self.base=store,Path(base)
        with store.connect() as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS upstream_candidates (id TEXT PRIMARY KEY,company TEXT,provider TEXT,tier TEXT,entry TEXT,provenance TEXT,priority INTEGER,state TEXT,report TEXT)')
            connection.execute('CREATE INDEX IF NOT EXISTS upstream_company ON upstream_candidates(company COLLATE NOCASE)')
    def import_catalogue(self):
        root=source_root(self.base);manifest=json.loads((self.base/'third_party/career_agent/PROVENANCE.json').read_text())
        if self.store.meta('upstream_catalogue_commit')==manifest['commit']:return self.stats()
        employers=json.loads((self.base/'config/employers.json').read_text())['employers'];known={key(item['name']):item for item in employers}
        combined={};counts={}
        for filename in CATALOGUES:
            entries=json.loads((root/'seeder'/filename).read_text());counts[filename]=len(entries)
            for index,entry in enumerate(entries):
                company=str(entry.get('company') or entry.get('name') or 'Unverified source');provider=str(entry.get('provider') or '')
                target=entry.get('api') or entry.get('api_url') or entry.get('careers_url') or entry.get('url') or ''
                identifier=hashlib.sha256(json.dumps([company.casefold(),provider,target],sort_keys=True).encode()).hexdigest()
                provenance=dict(repository=manifest['repository'],commit=manifest['commit'],file='seeder/'+filename,index=index,licence='AGPL-3.0')
                if identifier in combined:combined[identifier]['provenance'].append(provenance);continue
                existing=known.get(key(company));priority=existing['priority_tier'] if existing else 8
                if existing and existing['category'] in ('mnc','product'):priority=1
                tier='curated' if filename=='providers.json' else 'enumerated' if filename=='providers-enumerated.json' else 'seeded_review' if 'review' in filename else 'seeded'
                if tier.startswith('seeded'):priority+=5
                module=(root/'seeder/sources/providers'/str(provider+'.mjs'))
                state='unverified' if re.fullmatch('[a-z0-9][a-z0-9-]{0,60}',provider) and module.is_file() and provider!='local-parser' else 'manual_gap'
                if entry.get('transport')=='browser' or entry.get('retriever')=='playwright' or entry.get('parser'):state='requires_browser_review'
                combined[identifier]=dict(id=identifier,company=company,provider=provider,tier=tier,entry=entry,provenance=[provenance],priority=priority,state=state)
        with self.store.connect() as connection:
            connection.executemany('INSERT INTO upstream_candidates VALUES (?,?,?,?,?,?,?,?,NULL) ON CONFLICT(id) DO UPDATE SET provenance=excluded.provenance,priority=excluded.priority',[(item['id'],item['company'],item['provider'],item['tier'],json.dumps(item['entry']),json.dumps(item['provenance']),item['priority'],item['state']) for item in combined.values()])
        self.store.meta('upstream_catalogue_commit',manifest['commit']);self.store.meta('upstream_catalogue_input_counts',counts)
        return self.stats()
    def stats(self):
        with self.store.connect() as connection:
            states=dict(connection.execute('SELECT state,COUNT(*) FROM upstream_candidates GROUP BY state').fetchall())
            providers=connection.execute('SELECT COUNT(DISTINCT provider) FROM upstream_candidates WHERE provider!=""').fetchone()[0]
            names=connection.execute('SELECT COUNT(DISTINCT LOWER(company)) FROM upstream_candidates').fetchone()[0]
        return dict(source_candidates=sum(states.values()),company_name_strings=names,provider_families=providers,states=states,input_counts=self.store.meta('upstream_catalogue_input_counts') or {},note='Unverified catalogue hints, not active feeds or suitable vacancies')
    def listing(self,query='',state='',offset=0,limit=50):
        conditions=['1=1'];values=[]
        if query:conditions.append('(company LIKE ? OR provider LIKE ?)');values.extend(['%'+query[:100]+'%']*2)
        if state:conditions.append('state=?');values.append(state)
        with self.store.connect() as connection:
            rows=connection.execute('SELECT id,company,provider,tier,provenance,priority,state,report,entry FROM upstream_candidates WHERE '+' AND '.join(conditions)+' ORDER BY priority,company LIMIT ? OFFSET ?',(*values,max(1,min(100,limit)),max(0,offset))).fetchall()
        result=[]
        for row in rows:
            entry=json.loads(row[8]);links=[]
            for field in ('careers_url','url','api','api_url'):
                value=entry.get(field)
                if not isinstance(value,str):continue
                try:parsed=urlsplit(value)
                except ValueError:continue
                if parsed.scheme=='https' and parsed.hostname and not parsed.username and not parsed.password and value not in links:links.append(value)
            result.append(dict(id=row[0],company=row[1],provider=row[2],tier=row[3],provenance=json.loads(row[4]),priority=row[5],state=row[6],report=json.loads(row[7]) if row[7] else None,source_links=links))
        return result
    def candidate(self,identifier):
        with self.store.connect() as connection:row=connection.execute('SELECT company,provider,entry,state FROM upstream_candidates WHERE id=?',(identifier,)).fetchone()
        if not row:raise ValueError('Unknown catalogue candidate')
        return dict(company=row[0],provider=row[1],entry=json.loads(row[2]),state=row[3])
    def source(self,identifier,allowed_hosts=None):
        candidate=self.candidate(identifier);entry=candidate['entry'];hosts=set(allowed_hosts or [])
        employers=json.loads((self.base/'config/employers.json').read_text())['employers']
        employer=next((item for item in employers if key(item['name'])==key(candidate['company'])),{})
        for field in ('api','api_url','careers_url','url'):
            if isinstance(entry.get(field),str):
                parsed=urlsplit(entry[field])
                if parsed.scheme=='https' and parsed.hostname and not parsed.username:hosts.add(parsed.hostname)
        hosts.update(API_HOSTS.get(candidate['provider'],[]))
        return dict(name=candidate['company']+' · upstream '+candidate['provider'],company=candidate['company'],kind='career_agent_provider',category=employer.get('category','unknown'),provider=candidate['provider'],entry=entry,allowed_hosts=sorted(hosts),coverage_scope='upstream_india',catalogue_id=identifier,max_requests=8,max_pages=2,enabled=False,activation_status='unverified',provenance=dict(repository='https://github.com/koteshrv/career-agent',commit=json.loads((self.base/'third_party/career_agent/PROVENANCE.json').read_text())['commit'],catalogue_id=identifier,licence='AGPL-3.0'))
    def probe(self,identifier):
        source=self.source(identifier)
        log=EventLog(self.store)
        log.write('Starting bounded public upstream source probe; ownership is still unverified',category='discovery',source=source['company'])
        try:
            result=fetch_upstream_provider(source,self.base)
            report=dict(checked_at=datetime.now(timezone.utc).isoformat(),listings=len(result.jobs),complete=result.listings_complete,details_complete=result.details_complete,errors=result.errors,ownership_verified=False,activation_requires_review=True)
            state='retrieval_verified' if result.jobs or result.listings_complete else 'unresolved'
        except Exception as error:
            state='access_or_connector_gap';report=dict(checked_at=datetime.now(timezone.utc).isoformat(),error=str(error)[:300],ownership_verified=False,activation_requires_review=True)
        with self.store.connect() as connection:connection.execute('UPDATE upstream_candidates SET state=?,report=? WHERE id=?',(state,json.dumps(report),identifier))
        log.write('Source probe '+state+'; catalogue results do not imply suitable vacancies',level='info' if state=='retrieval_verified' else 'warning',category='discovery',source=source['company'],details=dict(status=state,fetched=report.get('listings',0),completed=report.get('complete',False)))
        return dict(state=state,report=report)


def fetch_upstream_provider(source,base=BASE):
    base=Path(base);root=source_root(base)
    node=os.environ.get('ROLEATLAS_NODE_BINARY') or shutil.which('node') or next((path for path in ('/opt/homebrew/bin/node','/usr/local/bin/node') if Path(path).is_file()),None)
    if not node:raise ValueError('Install Node.js 20+ and npm ci for upstream connectors')
    request=dict(root=str(root),provider=source['provider'],entry=source['entry'],allowed_hosts=source['allowed_hosts'],max_requests=source.get('max_requests',8),max_pages=source.get('max_pages',2))
    environment={name:value for name,value in os.environ.items() if name in ('PATH','LANG','TMPDIR','SYSTEMROOT')}
    environment.update(CRAWLER_MODE='selfhost',CAREERAGENT_USER_AGENT='RoleAtlas/1.0')
    try:result=subprocess.run([node,str(base/'scripts/upstream_provider.mjs')],input=json.dumps(request),capture_output=True,text=True,timeout=55,env=environment,cwd=base)
    except subprocess.TimeoutExpired:raise ValueError('Upstream provider time budget exhausted; cached records retained') from None
    if len(result.stdout)>20_000_000:raise ValueError('Provider output exceeded bounds')
    try:data=json.loads(result.stdout)
    except ValueError:raise ValueError('Upstream provider returned no valid source envelope; install npm dependencies') from None
    if result.returncode or data.get('error'):raise ValueError('Upstream connector: '+str(data.get('error') or 'failed')[:200])
    from engine.job_evidence import description_sections
    jobs=[];invalid=0
    for item in data.get('jobs',[])[:2000]:
        if not isinstance(item,dict):invalid+=1;continue
        url=item.get('url','')
        if not isinstance(url,str):invalid+=1;continue
        try:parsed=urlsplit(url)
        except ValueError:invalid+=1;continue
        location=clean_text(item.get('location',''));title=clean_text(item.get('title',''))
        if not title or not location or parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:invalid+=1;continue
        if not (re.search(r'\bindia\b',location,re.I) or locate_cities(location)):continue
        posted=None
        if isinstance(item.get('postedAt'),(int,float)):
            try:posted=datetime.fromtimestamp(item['postedAt']/1000,timezone.utc).isoformat()
            except (ValueError,OverflowError,OSError):pass
        raw_description=item.get('description','');description=clean_text(raw_description)
        jobs.append(Job(source=source['name'],source_kind='career_agent_provider',external_id=str(item.get('id') or url),title=title,company=source['company'],location=location,description=description,description_sections=description_sections(raw_description),apply_url=url,posted_at=posted,details_status='available' if description else 'deferred',employment_type=clean_text(item.get('employmentType','')),work_mode=clean_text(item.get('workMode',''))))
    coverage=data.get('coverage',{});deferred=sum(not job.description for job in jobs)
    errors=list(coverage.get('errors',[]))
    if invalid:errors.append(str(invalid)+' malformed or geography-unknown records; absent cached jobs must be retained')
    return SourceResult(jobs,listings_complete=coverage.get('complete') is True and not errors,details_complete=not deferred,coverage_scope='upstream_india',discovered_count=coverage.get('raw_count',len(data.get('jobs',[]))),fetched_detail_count=len(jobs)-deferred,deferred_count=deferred,errors=errors)
