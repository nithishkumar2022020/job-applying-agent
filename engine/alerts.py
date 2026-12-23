import json
import secrets
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from engine.events import EventLog
from engine.job_feedback import JobFeedback

IST = ZoneInfo('Asia/Kolkata')


def strong_match(job):
    return bool(job.get('active') and job.get('status') != 'excluded' and job.get('office_experience_confirmed')
                and job.get('freshness', {}).get('status') == 'verified'
                and job.get('match_track') in ('genai_stack', 'graduate_technical')
                and all('salary' in warning.lower() for warning in job.get('warnings', [])))


def delivery_time(clock):
    local = (clock + timedelta(minutes=5)).astimezone(IST)
    if local.hour >= 22:
        local = (local + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
    elif local.hour < 8:
        local = local.replace(hour=8, minute=0, second=0, microsecond=0)
    return local.astimezone(timezone.utc).isoformat()


class AlertStore:
    def __init__(self, store):
        self.store = store
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS alert_jobs (id TEXT PRIMARY KEY, strong INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT UNIQUE NOT NULL, data TEXT NOT NULL,
                    created_at TEXT NOT NULL, read_at TEXT, digested_at TEXT,
                    delivery_at TEXT NOT NULL, state TEXT NOT NULL, token TEXT, lease_until TEXT);
                CREATE INDEX IF NOT EXISTS alerts_delivery ON alerts(state,delivery_at);
            ''')

    def observe(self, snapshot, clock=None):
        feedback = JobFeedback(self.store).state()
        snapshot = {**snapshot, 'jobs': [job for job in snapshot['jobs'] if not JobFeedback.effect(job, feedback)['hidden']]}
        clock = clock or datetime.now(timezone.utc)
        initialized = self.store.meta('alerts_baselined')
        known_sources = set(self.store.meta('alert_sources') or [])
        added = 0
        successful = {name for name, check in snapshot.get('sources', {}).items() if check.get('status') in ('ok', 'partial')}
        with self.store.connect() as connection:
            for job in snapshot['jobs']:
                if job.get('status') == 'excluded' or not job.get('active'):
                    continue
                aliases = list(dict.fromkeys([job['id'], *job.get('aliases', [])]))
                previous = connection.execute('SELECT strong FROM alert_jobs WHERE id IN (' + ','.join('?' for _ in aliases) + ')', aliases).fetchall()
                fit = strong_match(job)
                connection.executemany('INSERT OR REPLACE INTO alert_jobs VALUES (?,?)', [(alias, int(fit)) for alias in aliases])
                if not initialized or (previous and (any(row[0] for row in previous) or not fit)):
                    continue
                backfill = job['source'] not in known_sources
                kind = 'strong' if fit and not backfill else 'review'
                event = ('fit:' if previous else 'lead:') + job['id']
                data = dict(kind=kind, job_id=job['id'], title=job['title'], company=job['company'],
                            body=('Newly discovered employer lead' if not previous else 'Experience and office fit now confirmed')
                                 + (' · source backfill' if backfill else '')
                                 + (' · pay unverified' if job.get('annual_salary_inr') is None else ''),
                            warnings=job.get('warnings', []))
                result = connection.execute('INSERT OR IGNORE INTO alerts(event,data,created_at,delivery_at,state) VALUES (?,?,?,?,?)',
                                   (event, json.dumps(data), clock.isoformat(), delivery_time(clock), 'pending' if kind == 'strong' else 'inbox'))
                added += result.rowcount
        self.store.meta('alerts_baselined', True)
        self.store.meta('alert_sources', sorted(known_sources | successful))
        if not initialized or added:
            EventLog(self.store).write('Existing leads baselined silently' if not initialized else 'New alert updates saved to the private inbox; OS delivery not implied', category='alerts', details=dict(count=added))

    def digest(self, clock=None):
        clock = clock or datetime.now(timezone.utc)
        local = clock.astimezone(IST)
        if local.hour < 9:
            return
        day = local.date().isoformat()
        if self.store.meta('alert_digest_day') == day:
            return
        with self.store.connect() as connection:
            rows = connection.execute("SELECT id,data FROM alerts WHERE state='inbox' AND digested_at IS NULL ORDER BY id").fetchall()
            if rows:
                items = [dict(json.loads(row[1]), alert_id=row[0]) for row in rows]
                data = dict(kind='digest', title=f'{len(items)} leads to review', body='Uncertain or backfilled leads; eligibility is not guaranteed.', items=items)
                deliver = clock
                if local.hour >= 22:
                    deliver = datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), IST).replace(hour=8).astimezone(timezone.utc)
                connection.execute('INSERT OR IGNORE INTO alerts(event,data,created_at,delivery_at,state) VALUES (?,?,?,?,?)',
                                   ('digest:' + day, json.dumps(data), clock.isoformat(), deliver.isoformat(), 'pending'))
                connection.executemany('UPDATE alerts SET digested_at=? WHERE id=?', [(clock.isoformat(), row[0]) for row in rows])
        self.store.meta('alert_digest_day', day)
        if rows:
            EventLog(self.store).write('Daily review digest queued', category='alerts', details=dict(count=len(rows)))

    def listing(self, before=None, limit=30):
        with self.store.connect() as connection:
            rows = connection.execute('SELECT id,data,created_at,read_at,state FROM alerts WHERE id<? ORDER BY id DESC LIMIT ?',
                                      (before or 9223372036854775807, limit)).fetchall()
            unread = connection.execute('SELECT COUNT(*) FROM alerts WHERE read_at IS NULL').fetchone()[0]
        return dict(items=[dict(json.loads(row[1]), id=row[0], created_at=row[2], read_at=row[3], delivery=row[4]) for row in rows],
                    unread=unread, next_cursor=rows[-1][0] if len(rows) == limit else None)

    def claim(self, jobs, clock=None):
        feedback = JobFeedback(self.store).state()
        jobs = [job for job in jobs if not JobFeedback.effect(job, feedback)['hidden']]
        clock = clock or datetime.now(timezone.utc)
        if clock.astimezone(IST).hour >= 22 or clock.astimezone(IST).hour < 8:
            return dict(token=None, items=[])
        current = {alias: job for job in jobs for alias in [job['id'], *job.get('aliases', [])]}
        token = secrets.token_hex(16)
        items = []
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            rows = connection.execute("SELECT id,data FROM alerts WHERE delivery_at<=? AND (state='pending' OR (state='claimed' AND lease_until<?)) ORDER BY id LIMIT 20", (clock.isoformat(), clock.isoformat())).fetchall()
            for identifier, raw in rows:
                data = json.loads(raw)
                if data['kind'] == 'digest':
                    data['items'] = [item for item in data.get('items', []) if item.get('job_id') in current]
                    if not data['items']:
                        connection.execute("UPDATE alerts SET state='cancelled' WHERE id=?", (identifier,))
                        continue
                    data['title'] = f"{len(data['items'])} leads to review"
                if data['kind'] == 'strong' and not strong_match(current.get(data['job_id'], {})):
                    connection.execute("UPDATE alerts SET state='cancelled' WHERE id=?", (identifier,))
                    continue
                connection.execute("UPDATE alerts SET state='claimed',token=?,lease_until=? WHERE id=?", (token, (clock + timedelta(seconds=90)).isoformat(), identifier))
                items.append(dict(data, id=identifier))
        return dict(token=token if items else None, items=items)

    def acknowledge(self, ids, token, release=False):
        with self.store.connect() as connection:
            result = connection.executemany("UPDATE alerts SET state=?,token=?,lease_until=NULL WHERE id=? AND token=? AND state IN ('claimed','requested')",
                                   [('pending' if release else 'requested', None if release else token, identifier, token) for identifier in ids])
            changed = result.rowcount
        if changed:
            EventLog(self.store).write('Browser notification request failed; claim released and inbox preserved' if release else 'Browser requested notification display; this is not proof of delivery or reading',
                                      'warning' if release else 'info', 'alerts', details=dict(count=changed))

    def read(self, ids):
        with self.store.connect() as connection:
            connection.executemany('UPDATE alerts SET read_at=? WHERE id=?', [(datetime.now(timezone.utc).isoformat(), identifier) for identifier in ids])
