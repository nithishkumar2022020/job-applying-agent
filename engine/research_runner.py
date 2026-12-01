"""Durable bounded research orchestration shared by API and scheduler."""
import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from engine.alerts import AlertStore
from engine.continuous import DiscoveryLease, environment
from engine.discovery import assessment_fingerprint
from engine.employers import company_key
from engine.events import EventLog
from engine.job_evidence import parse_date
from engine.research_verifier import ResearchVerifier
from engine.research_workspace import ResearchWorkspace
from engine.search_provider import GeminiSearchProvider, SearchQuotaExceeded, SearchUnavailable, gate, settings


class ResearchEngine:
    def __init__(self, base, store, profile, provider_factory=GeminiSearchProvider, verifier_factory=ResearchVerifier,
                 power=environment, courtesy=time.sleep, clock=None):
        self.base, self.store, self.profile = base, store, profile
        self.provider_factory, self.verifier_factory = provider_factory, verifier_factory
        self.power, self.courtesy = power, courtesy
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.workspace, self.logs = ResearchWorkspace(store), EventLog(store)
        self.task = None
        self.stopping = False
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS research_attempts (
                    run_id TEXT NOT NULL, query_id TEXT NOT NULL, day TEXT NOT NULL,
                    state TEXT NOT NULL, data TEXT, PRIMARY KEY(run_id,query_id));
                CREATE TABLE IF NOT EXISTS research_quota_stop (day TEXT PRIMARY KEY);
            ''')
        previous = store.meta('adaptive_progress') or {}
        if previous.get('running'):
            self.update(running=False, action='interrupted', error='Service restarted; completed searches will not repeat. Pending work can resume.')

    @property
    def running(self):
        return bool(self.task and not self.task.done())

    def update(self, **values):
        progress = self.store.meta('adaptive_progress') or {}
        progress.update(values, updated_at=self.clock().isoformat())
        self.store.meta('adaptive_progress', progress)

    def quota(self):
        day = self.clock().astimezone(ZoneInfo('Asia/Kolkata')).date().isoformat()
        with self.store.connect() as connection:
            count = connection.execute('SELECT COUNT(*) FROM research_attempts WHERE day=?', (day,)).fetchone()[0]
            stopped = connection.execute('SELECT 1 FROM research_quota_stop WHERE day=?', (day,)).fetchone() is not None
        return dict(day=day, attempted=count, remaining=max(0, 12-count), limit=12, provider_exhausted=stopped)

    def observe_pilot(self, clock=None, force=False):
        clock = clock or self.clock()
        pilot = self.store.meta('adaptive_pilot') or dict(status='observing', started_at=clock.isoformat(),
                                                        review_after=(clock+timedelta(days=7)).isoformat(), days={})
        day = clock.astimezone(ZoneInfo('Asia/Kolkata')).date().isoformat()
        previous = parse_date(pilot.get('days', {}).get(day, {}).get('observed_at'))
        if not force and previous and (clock-previous).total_seconds() < 600:
            return pilot
        with self.store.connect() as connection:
            attempted = connection.execute('SELECT COUNT(*) FROM research_attempts WHERE day=?', (day,)).fetchone()[0]
            received = connection.execute("SELECT COUNT(*) FROM research_attempts WHERE day=? AND state='received'", (day,)).fetchone()[0]
            rows = connection.execute('SELECT data FROM research_runs').fetchall()
        runs = [json.loads(row[0]) for row in rows]
        def observed_today(value):
            parsed = parse_date(value)
            return bool(parsed and parsed.astimezone(ZoneInfo('Asia/Kolkata')).date().isoformat() == day)
        completed = sum(observed_today(run.get('execution', {}).get('finished_at')) for run in runs)
        history = self.store.meta('scan_history') or []
        scans = sum(entry.get('status') == 'complete' and observed_today(entry.get('finished_at')) for entry in history)
        health = self.store.meta('sources') or {}
        pilot.setdefault('days', {})[day] = dict(observed_at=clock.isoformat(), provider_attempts=attempted,
                                                successful_provider_responses=received, completed_research_runs=completed,
                                                completed_feed_scans=scans, sources_needing_attention=sum(item.get('status') in ('partial', 'error') for item in health.values()),
                                                search_gate_ready=gate(settings(self.store), clock)['ready'])
        if clock >= datetime.fromisoformat(pilot['review_after']):
            pilot['status'] = 'ready_for_review'
        self.store.meta('adaptive_pilot', pilot)
        return pilot

    def status(self):
        config = settings(self.store)
        return dict(settings=config, gate=gate(config, self.clock()), quota=self.quota(),
                    progress=self.store.meta('adaptive_progress') or dict(running=False, action='idle'),
                    next_run=(self.store.meta('adaptive_schedule') or {}).get('next_run'),
                    pilot=self.store.meta('adaptive_pilot') or dict(status='not_started'))

    def attempt(self, run_id, query_id):
        with self.store.connect() as connection:
            row = connection.execute('SELECT state,data FROM research_attempts WHERE run_id=? AND query_id=?', (run_id, query_id)).fetchone()
        return dict(state=row[0], data=json.loads(row[1]) if row[1] else None) if row else None

    def reserve(self, run_id, query_id):
        day = self.quota()['day']
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            daily = connection.execute('SELECT COUNT(*) FROM research_attempts WHERE day=?', (day,)).fetchone()[0]
            total = connection.execute('SELECT COUNT(*) FROM research_attempts WHERE run_id=?', (run_id,)).fetchone()[0]
            stopped = connection.execute('SELECT 1 FROM research_quota_stop WHERE day=?', (day,)).fetchone()
            if daily >= 12 or total >= 12 or stopped:
                raise SearchQuotaExceeded('Daily or run request budget exhausted; scheduled feeds continue')
            connection.execute('INSERT INTO research_attempts VALUES (?,?,?,?,NULL)', (run_id, query_id, day, 'in_flight'))

    def response(self, run_id, query_id, response):
        with self.store.connect() as connection:
            connection.execute('UPDATE research_attempts SET state=?,data=? WHERE run_id=? AND query_id=?',
                               ('received', json.dumps(response), run_id, query_id))

    async def start(self, run_id=None, power=None):
        if self.running:
            raise SearchUnavailable('Adaptive research is already running')
        readiness = gate(settings(self.store), self.clock())
        if not readiness['ready']:
            raise SearchUnavailable('; '.join(readiness['reasons']))
        power = power or await asyncio.to_thread(self.power)
        if not power.get('ac') or not power.get('online'):
            raise SearchUnavailable('Research waits for charger and confirmed network connectivity')
        if self.quota()['provider_exhausted'] or not self.quota()['remaining']:
            raise SearchQuotaExceeded('API research is stopped for today; ordinary feeds continue')
        profile = self.profile()
        run = self.workspace.get_run(run_id) if run_id else None
        if run and run['profile_fingerprint'] != assessment_fingerprint(profile):
            raise SearchUnavailable('Profile changed; create a new run')
        lease = DiscoveryLease(self.store.path)
        if not lease.acquire():
            raise SearchUnavailable('Discovery or employer research is busy; wait for it to finish')
        try:
            run = run or self.workspace.create_run(profile)
            self.workspace.set_execution(run['id'], mode='automatic', state='running')
            self.update(running=True, action='starting', run_id=run['id'], employer='', error=None, checked=0)
            self.store.meta('adaptive_schedule', dict(next_run=(self.clock()+timedelta(days=1)).isoformat()))
            self.observe_pilot()
            self.task = asyncio.create_task(asyncio.to_thread(self.execute, run['id'], profile, lease))
        except Exception:
            lease.release()
            raise
        return dict(started=True, run_id=run['id'])

    async def tick(self, clock, power):
        if self.running or not settings(self.store)['enabled']:
            return
        readiness = gate(settings(self.store), clock)
        if not readiness['ready']:
            reason = '; '.join(readiness['reasons'])
            if (self.store.meta('adaptive_progress') or {}).get('error') != reason:
                self.update(running=False, action='blocked', error=reason)
                self.logs.write(reason, 'warning', 'research')
            return
        latest = self.workspace.latest_run()
        resumable = bool(latest and latest.get('execution', {}).get('mode') == 'automatic'
                         and latest['execution'].get('state') in ('running', 'interrupted', 'waiting', 'quota_wait'))
        due = (self.store.meta('adaptive_schedule') or {}).get('next_run')
        if not resumable and due and datetime.fromisoformat(due) > clock:
            return
        if self.quota()['provider_exhausted'] or not self.quota()['remaining']:
            return
        try:
            await self.start(latest['id'] if resumable else None, power)
        except SearchUnavailable as error:
            self.update(running=False, action='waiting', error=str(error))

    def execute(self, run_id, profile, lease):
        completed = False
        try:
            provider = self.provider_factory(settings(self.store))
            verifier = self.verifier_factory(self.base, self.store)
            catalogue = json.loads((self.base / 'config/employers.json').read_text())['employers']
            companies = {company_key(item['name']): item for item in catalogue}
            while True:
                run = self.workspace.get_run(run_id)
                if self.stopping:
                    self.workspace.set_execution(run_id, state='interrupted')
                    self.update(action='interrupted', error='Service stopping; unfinished work is retained for catch-up')
                    break
                if assessment_fingerprint(self.profile()) != run['profile_fingerprint']:
                    raise SearchUnavailable('Profile changed; remaining work paused. Create a new run.')
                readiness = gate(settings(self.store), self.clock())
                power = self.power()
                if not readiness['ready'] or not power.get('ac') or not power.get('online'):
                    self.workspace.set_execution(run_id, state='waiting')
                    self.update(action='paused', error='Paused by settings, charger/network change or expired free eligibility')
                    break
                candidate = next((item for item in run['candidates'] if item['status'] == 'pending'), None)
                if candidate:
                    self.update(action='verifying', employer=candidate['company'])
                    self.courtesy(2)
                    result = verifier.verify(candidate, profile)
                    self.workspace.record_result(run_id, candidate['id'], result)
                    self.update(checked=(self.store.meta('adaptive_progress') or {}).get('checked', 0)+1)
                    self.logs.write(candidate['company'] + ' · ' + result['status'] + ': ' + result['reason'], category='research', run_id=run_id)
                    continue
                query = next((item for item in run['queries'] if item['status'] == 'pending'), None)
                if len(run['candidates']) >= 30:
                    for query in run['queries']:
                        if query['status'] == 'pending':
                            self.workspace.query_state(run_id, query['id'], 'deferred', error='Thirty-candidate run budget reached; not searched')
                    completed = True
                    break
                if query:
                    self.update(action='searching', employer='', query_id=query['id'])
                    prior = self.attempt(run_id, query['id'])
                    if prior and prior['state'] == 'in_flight':
                        self.workspace.query_state(run_id, query['id'], 'failed', error='Interrupted request has unknown outcome; counted and not repeated')
                        continue
                    if prior:
                        response = prior['data']
                    else:
                        self.reserve(run_id, query['id'])
                        try:
                            result = provider.search(query['query'])
                            response = dict(items=result.items, citations=result.citations, queries=result.queries,
                                            suggestions=result.suggestions, rejected=result.rejected)
                            self.response(run_id, query['id'], response)
                        except SearchUnavailable as error:
                            self.workspace.query_state(run_id, query['id'], 'failed', error=str(error))
                            if isinstance(error, SearchQuotaExceeded):
                                with self.store.connect() as connection:
                                    connection.execute('INSERT OR IGNORE INTO research_quota_stop VALUES (?)', (self.quota()['day'],))
                            raise
                    items = []
                    for item in response['items']:
                        employer = companies.get(company_key(item['company']))
                        items.append(dict(query_id=query['id'], title=item['title'], company=employer['name'] if employer else item['company'],
                                          employer_id=employer['id'] if employer else '', url=item['url'], discovery_note='Actual grounded search citation; eligibility requires employer verification'))
                    remaining = 30-len(run['candidates'])
                    self.workspace.import_results(run_id, items[:remaining])
                    self.workspace.query_state(run_id, query['id'], 'complete', search_queries=response['queries'], citations=response['citations'],
                                               suggestions=response['suggestions'], rejected_urls=response['rejected'], deferred_results=max(0,len(items)-remaining))
                    self.update(last_success=self.clock().isoformat())
                    continue
                if run['round'] >= 3:
                    completed = True
                    break
                self.workspace.next_round(run_id, profile)
            if completed:
                self.workspace.set_execution(run_id, state='completed', finished_at=self.clock().isoformat())
                self.update(action='completed', last_success=self.clock().isoformat(), error=None)
        except SearchUnavailable as error:
            self.workspace.set_execution(run_id, state='quota_wait' if isinstance(error, SearchQuotaExceeded) else 'blocked')
            self.update(action='blocked', error=str(error))
            self.logs.write(str(error), 'warning', 'research', run_id=run_id)
        except Exception:
            self.workspace.set_execution(run_id, state='interrupted')
            self.update(action='interrupted', error='Research interrupted; persisted results are retained. Private error details omitted.')
            self.logs.write('Adaptive research interrupted; see persisted progress and retry after resolving the configuration or source issue', 'error', 'research', run_id=run_id)
        finally:
            try:
                AlertStore(self.store).observe(self.store.snapshot(profile))
                self.observe_pilot(force=True)
            finally:
                self.update(running=False)
                lease.release()
